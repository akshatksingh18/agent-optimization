"""Audit local Claude Code session logs for avoidable context cost.

Reads ~/.claude/projects/**/*.jsonl (main sessions and their subagents) and reports, per project
and overall: spend, what started the turns (you, a schedule, another session), effort and skills, usage
limits reached, cache hit ratio, startup context and its parts, startup changes and denied tools that
still load, cache rebuilds and their likely causes, compactions, repeated file reads, the largest tool
outputs, shell output by program and tool errors. It reads token counts, tool, skill and program names,
sizes and file paths only; it never prints message text, commands' arguments or file contents.
Standard library only.

    python session-audit/audit.py [--root DIR] [--since DATE] [--until DATE] [--project SUBSTR]
                                  [--by day|week] [--compare SINCE:UNTIL|FILE] [--save FILE] [--sessions N]
                                  [--what-if WINDOWS] [--idle-compact SIZES] [--output-cap CHARS]
                                  [--json] [--redact] [--show-paths] [--top N] [--settings FILE] [--workers N]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from itertools import repeat, takewhile
from pathlib import Path

# Published API prices in dollars per million tokens: (input, output, cache read). Cache writes cost
# 1.25x input (five-minute TTL) or 2x input (one-hour TTL). Verified against Claude Code's own logged
# cost for claude-opus-5-5 (exact); the others are the published list prices
# (platform.claude.com/docs/en/about-claude/pricing). On a subscription these are API-equivalent
# figures, not a bill. Newest first within a family: a model missing here is priced as the first of its family.
PRICES = {
    "claude-fable-5-2": (8.0, 40.0, 0.20),
    "claude-fable-5-1": (10.0, 50.0, 0.25),
    "claude-fable-5": (10.0, 50.0, 1.00),
    "claude-opus-5-6": (4.0, 20.0, 0.20),
    "claude-opus-5-5": (4.0, 20.0, 0.20),
    "claude-opus-5": (5.0, 25.0, 0.50),
    "claude-opus-4-8": (5.0, 25.0, 0.50),
    "claude-opus-4-7": (5.0, 25.0, 0.50),
    "claude-opus-4-6": (5.0, 25.0, 0.50),
    "claude-opus-4-5": (5.0, 25.0, 0.50),
    "claude-sonnet-5-6": (2.0, 10.0, 0.10),
    "claude-sonnet-5-5": (2.0, 10.0, 0.10),
    "claude-sonnet-5": (2.0, 10.0, 0.20),
    "claude-sonnet-4-6": (3.0, 15.0, 0.30),
    "claude-sonnet-4-5": (3.0, 15.0, 0.30),
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
    "claude-haiku-4-5": (1.0, 5.0, 0.10),
}
HAIKU_LONG = {"claude-haiku-5-5": (100_000, 5.0)}  # prompts above this many tokens cost this multiple
FAST_MULTIPLIER = 2.0
DEFAULT_MODEL = "claude-opus-5-6"  # prices a model whose name matches no family
# The summary call behind each compaction is not written to the transcript. Claude Code's own cost
# record for a compacting session shows it reading about 2.5x the pre-compaction context from cache
# and writing about 3,000 output tokens (calibrated on one session, so treat it as a rough estimate).
COMPACT_READ_PASSES = 2.5
COMPACT_OUTPUT_TOKENS = 3_000
REBUILD_MIN_TOKENS = 10_000      # smaller writes are normal turn-by-turn growth
REBUILD_MIN_SHARE = 0.5          # a rebuild rewrites at least half the prompt
BIG_OUTPUT_CHARS = 20_000        # about 5,000 tokens
CHARS_PER_TOKEN = 4
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
# Startup context parts. Claude Code logs the first request's tool definitions and system prompt
# ("api-request-shape") and its opening messages ("api-request-blob"). Message text is split into
# parts at these line markers and only the part sizes are kept.
STARTUP_MARKERS = [
    (re.compile(r"^Contents of .*CLAUDE"), "CLAUDE.md chain"),
    (re.compile(r"^The following skills"), "skill listing"),
    (re.compile(r"^The following deferred tools"), "deferred tool names"),
    (re.compile(r"^The following MCP servers are still connecting"), "MCP servers still connecting"),
    (re.compile(r"^(# MCP Server Instructions|The following MCP servers have provided)"), "MCP server instructions"),
    (re.compile(r"^# (Environment|userEmail|gitStatus|currentDate)\b"), "environment and git status"),
]
CONNECTOR_ID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-")
SHELL_TOOLS = {"Bash", "PowerShell"}
# Leading words that only set up the shell; the program after them is the one counted.
SHELL_SETUP = {"cd", "set", "export", "source", ".", "pushd", "popd", "set-location", "mkdir", "true", "env",
               "for", "while", "until", "if", "case", "done", "fi", "esac", "}"}
SHELL_PREFIX = {"do", "then", "else", "{", "(", "!", "&", "time", "exec"}  # dropped before the program name
TOOL_CHARS_PER_TOKEN = 2.9  # measured on Claude Code's tool definitions
# A shell word's quoted parts and `$(...)`. Each alternative starts differently, so matching cannot blow up.
_SINGLE = r"'[^']*'"
_PLAIN_DOUBLE = r'"(?:[^"\\]|\\.)*"'
_PARENS = rf"""\((?:[^()'"\\]|\\.|{_SINGLE}|{_PLAIN_DOUBLE})*\)"""
_SUBSTITUTION = rf"""\$\((?:[^()'"\\]|\\.|{_SINGLE}|{_PLAIN_DOUBLE}|{_PARENS})*\)"""
_DOUBLE = rf'"(?:[^"\\$]|\\.|\$(?!\()|{_SUBSTITUTION})*"'
_VALUE = rf"""(?:[^\s;|&<>()'"\\$]|\\.|\$(?!\()|{_SINGLE}|{_DOUBLE}|{_SUBSTITUTION})*"""
# Variable assignments where a command starts (group 1: any words before them, which are kept).
ASSIGNMENTS = re.compile(
    r"(?:(?<![^;\n])(?<!\\;)|(?<=&&)|(?<=\|\|))([ \t]*(?:(?:do|then|else|if|while|until|export|time|exec|[{(!&])[ \t]+)*)"
    rf"(?:[A-Za-z_]\w*={_VALUE}(?=[\s;|&<>)]|\Z)(?:[ \t]|\\\r?\n)*)+(?:(?<=[ \t])#[^\n]*)?", re.S)
SUBCOMMAND_PROGRAMS = {"git", "gh", "npm", "npx", "cargo", "dotnet", "docker", "claude"}
# Who or what started a turn, from the transcript's `turnOrigin` (older records: `origin.kind`).
TURN_STARTERS = {"human": "you", "scheduled": "schedule or loop", "task_notification": "background task finished",
                 "task-notification": "background task finished", "peer": "another session",
                 "host_synthetic": "the app", "system": "the app", "sdk": "script"}
CAP_PREVIEW_CHARS = 2_000  # what Claude still gets of a shell output over `bashOutputMaxChars`
REREAD_OUTPUT_TOKENS = 150  # a short tool call to read the saved output
WINDOW_TOLERANCE = 0.1  # share of the window by which compaction may miss its expected size
PARALLEL_MIN_BYTES = 20_000_000  # below this, starting worker processes costs more than it saves
IDLE_COMPACT_DEFAULT = 200_000  # Claude Code compacts an idle session from this size (env CLAUDE_CODE_IDLE_COMPACT_MIN_TOKENS)
STARTUP_CHANGE_MIN_TOKENS = 500  # smaller startup parts that appear or go are not reported
NEWEST_SESSIONS = 5  # an item fewer than half of the newest sessions load is history, not waste
UNUSED_MIN_TOKENS = 200  # smaller unused items are left out of the report
CONNECTOR_NAME = re.compile(r'This connector is named "([^"\n]{1,60})"')
SKILL_ENTRY = re.compile(r"^- ([\w:. ()-]+?): .*?(?=^- [\w:. ()-]+?: |\Z)", re.S | re.M)
COMMAND_NAME = re.compile(r"<command-name>/?([\w:-]+)</command-name>")
READ_PROGRAMS = {"cat", "sed", "grep", "rg", "head", "tail", "awk", "nl", "less", "get-content", "select-string"}
FILE_NAME = re.compile(r"""[^\s"'`|;&<>()*?=,:\\/]+\.[A-Za-z][A-Za-z0-9]{0,5}(?![\w/\\])""")
# Tool calls that show a turn did something: anything that can change a file, a repository or another session.
ACTING_TOOLS = EDIT_TOOLS | {"Agent", "Task", "SendMessage", "CronCreate", "CronDelete", "SendUserFile", "PushNotification"}
ACTING_COMMAND = re.compile(
    r"\bgit\b[^|;&\n]*\b(?:commit|push|merge|tag|revert)\b|\bsed\s+-i|\bgh\s+\w+\s+(?:create|merge|comment|edit|close|rerun|run|upload)\b"
    r"|\b(?:Set|Add|Clear)-Content\b|\bOut-File\b|\b(?:New|Remove|Move|Copy|Rename)-Item\b|\b(?:rm|mv|cp|tee)\s"
    r"|\.write(?:_text|_bytes)?\(|(?<![-=&0-9])>{1,2}\s*(?!/dev/null|\$null|[&=])[\w\"'$./~]", re.I)
TRANSIENT_PARTS = ("other messages", "environment and git status", "MCP servers still connecting")


# ---------------------------------------------------------------- data


def priced_as(model: str) -> str:
    """The PRICES entry used for a model: itself, else the newest listed model of its family."""
    model = re.sub(r"(\[1m\]|-\d{8})$", "", model)
    if model in PRICES:
        return model
    family = re.match(r"claude-[a-z]+-", model)
    return next((m for m in PRICES if family and m.startswith(family[0])), DEFAULT_MODEL)


@dataclass
class Request:
    ts: float | None
    model: str
    input: int
    read: int
    write5m: int
    write1h: int
    output: int
    after_compact: bool = False
    speed: str = "standard"
    starter: str = "not recorded"  # what started the turn this request belongs to
    effort: str = "not recorded"
    skill: str | None = None
    auto_compacted_from: int = 0  # context size when auto-compaction ran just before this request, else 0
    turn: int = 0  # number of the turn within its thread

    @property
    def prompt(self) -> int:
        return self.input + self.read + self.write5m + self.write1h

    @property
    def written(self) -> int:
        return self.write5m + self.write1h

    @property
    def rates(self) -> dict:
        """Dollars per token for each token class of this request."""
        name = priced_as(self.model)
        inp, out, read = (0.0, 0.0, 0.0) if self.model == "<synthetic>" else PRICES[name]
        mult = FAST_MULTIPLIER if self.speed == "fast" else 1.0
        limit = HAIKU_LONG.get(name)
        if limit and self.prompt > limit[0]:
            mult *= limit[1]
        m = mult / 1e6
        return {"input": inp * m, "read": read * m, "write5m": 1.25 * inp * m, "write1h": 2.0 * inp * m, "output": out * m}

    @property
    def cost(self) -> float:
        r = self.rates
        return (self.input * r["input"] + self.read * r["read"] + self.write5m * r["write5m"]
                + self.write1h * r["write1h"] + self.output * r["output"])

    @property
    def write_rate(self) -> float:
        r = self.rates
        return r["write1h"] if self.write1h >= self.write5m else r["write5m"]


@dataclass
class Thread:
    """One transcript file: a main session or one of its subagents."""
    session: str
    project: str
    kind: str  # "main" or "subagent"
    started: bool = True  # False when the thread began before the audited window
    requests: list[Request] = field(default_factory=list)
    compactions: list[dict] = field(default_factory=list)
    tool_calls: Counter = field(default_factory=Counter)
    tool_errors: Counter = field(default_factory=Counter)
    tool_output_chars: Counter = field(default_factory=Counter)
    big_outputs: list[tuple[str, int]] = field(default_factory=list)
    repeated_reads: list[tuple[str, int]] = field(default_factory=list)  # (path, chars re-read)
    results: list[tuple[int, str, int]] = field(default_factory=list)  # (next request index, tool, chars)
    startup_parts: Counter = field(default_factory=Counter)  # part of the first request -> characters
    startup_tools: set[str] = field(default_factory=set)  # tool names sent with the first request
    shell_output_chars: Counter = field(default_factory=Counter)  # shell program -> output characters
    last_tools: tuple[float, dict[str, int]] | None = None  # newest logged tool list: (time, name -> characters)
    first_ts: float | None = None
    turns: Counter = field(default_factory=Counter)  # what started a turn -> prompts
    limit_hits: set[tuple[str, int]] = field(default_factory=set)  # (limit type, reset time) of refused requests
    request_ids: list[str] = field(default_factory=list)
    acting_turns: set[int] = field(default_factory=set)  # turns that edited, committed, sent or delegated something
    listed: dict[str, dict[str, int]] = field(default_factory=dict)  # connector -> {"names", "instructions": characters}
    skill_uses: Counter = field(default_factory=Counter)  # skill -> times Claude or the user started it
    connector_names: dict[str, str] = field(default_factory=dict)  # connector ID -> the name it gives itself
    kept_skills: list[tuple[int, str, int]] = field(default_factory=list)  # (next request index, skill, chars) after a compaction
    file_reads: list[tuple[int, str, int]] = field(default_factory=list)  # (next request index, file name, chars)
    reread: list[tuple[int, int]] = field(default_factory=list)  # (next request index, chars last shown before a compaction)


# ---------------------------------------------------------------- parsing


def parse_ts(value) -> float | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def result_chars(block: dict) -> int:
    c = block.get("content")
    if isinstance(c, str):
        return len(c)
    if isinstance(c, list):
        return sum(len(x.get("text", "")) for x in c if isinstance(x, dict) and isinstance(x.get("text"), str))
    return 0


def result_lines(block: dict) -> list[str]:
    c = block.get("content")
    parts = [c] if isinstance(c, str) else [x.get("text") for x in c or [] if isinstance(x, dict)]
    return [line for p in parts if isinstance(p, str) for line in p.splitlines()]


def norm_path(p: str) -> str:
    p = p.replace("\\", "/")
    return p.lower() if os.name == "nt" or re.match(r"^[A-Za-z]:/", p) else p


def project_of(cwd: str | None, folder: str) -> str:
    if cwd:
        return cwd.replace("\\", "/").rstrip("/").split("/")[-1] or cwd
    return folder


def tool_part(name: str) -> str:
    if name.startswith("mcp__"):
        server = name.split("__")[1] if name.count("__") >= 2 else name[5:]
        return "MCP tools: " + ("account connector" if CONNECTOR_ID.match(server) else server)
    return "tool: " + name


def connector_of(name: str) -> str | None:
    """The MCP server a tool belongs to, or None for a built-in tool."""
    return name.split("__")[1] if name.startswith("mcp__") and name.count("__") >= 2 else None


def files_read(name: str, inp: dict) -> list[str]:
    """Names (without folders) of the files a tool call printed; empty when it did not read files."""
    if name == "Read":
        return [re.split(r"[\\/]", str(inp.get("file_path") or "?"))[-1]]
    command = str(inp.get("command", ""))
    if name not in SHELL_TOOLS or shell_program(command) not in READ_PROGRAMS:
        return []
    return sorted(set(FILE_NAME.findall(command)))


def acts(name: str, inp: dict) -> bool:
    """True when a tool call may have changed something. Unclear shell commands count as acting."""
    return name in ACTING_TOOLS or (name in SHELL_TOOLS and bool(ACTING_COMMAND.search(str(inp.get("command", "")))))


def listed_connectors(attachment: dict, th: Thread) -> None:
    """Record how many characters each connector and skill adds to the lists every context starts with."""
    sizes: Counter = Counter()
    if attachment.get("type") == "deferred_tools_delta":
        kind = "names"
        for entry in attachment.get("addedLines") or attachment.get("addedNames") or []:
            server = connector_of(str(entry))
            if server:
                sizes[server] += len(str(entry)) + 1
    elif attachment.get("type") == "mcp_instructions_delta":
        kind = "instructions"
        blocks = [str(b) for b in attachment.get("addedBlocks") or []]
        for server, text in zip(attachment.get("addedNames") or [], blocks):
            server = re.sub(r"[^\w-]", "_", str(server))
            sizes[server] += len(text)
            own = CONNECTOR_NAME.search(text)
            if own:
                th.connector_names[server] = own[1]
    elif attachment.get("type") == "skill_listing" and isinstance(attachment.get("content"), str):
        kind = "instructions"
        sizes.update({"skill: " + m[1]: len(m[0]) for m in SKILL_ENTRY.finditer(attachment["content"])})
    else:
        return
    for server, size in sizes.items():
        row = th.listed.setdefault(server, {})
        row[kind] = max(row.get(kind, 0), size)


def turn_starter(ev: dict) -> str | None:
    """What started a turn, when this user record is a prompt; None for tool results and app notes."""
    if ev.get("isCompactSummary"):
        return None
    kind = ev.get("turnOrigin")
    if not isinstance(kind, str):
        origin = ev.get("origin")
        kind = origin.get("kind") if isinstance(origin, dict) else None
        if kind is None:
            return None
    return TURN_STARTERS.get(kind, str(kind))


def shell_program(command: str) -> str:
    """Name of the first real program a shell command runs (git and gh with their subcommand).

    Only the program name is kept, never its arguments."""
    for segment in re.split(r"&&|\|\||;|\n", ASSIGNMENTS.sub(r"\1", command)):
        words = [w for w in segment.strip().split() if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", w)]
        while words and words[0].lower() in SHELL_PREFIX:
            words.pop(0)
        if not words or words[0].lower() in SHELL_SETUP:
            continue
        name = re.split(r"[\\/]", words[0].strip("\"'&"))[-1].lower()
        name = re.sub(r"\.(exe|cmd|bat)$", "", name) or "?"
        if re.match(r"^python[0-9.]*$|^py$", name):
            return "python"
        if name in SUBCOMMAND_PROGRAMS:
            rest, sub_ = iter(words[1:]), ""
            for w in rest:
                if w in ("-C", "-c", "-R", "--repo"):  # options that take a value
                    next(rest, None)
                elif not w.startswith("-"):
                    sub_ = w
                    break
            return f"{name} {sub_}" if re.fullmatch(r"[a-z][a-z-]*", sub_) else name
        return name
    return "?"


def text_parts(text: str) -> Counter:
    """Characters of a startup message by part, using STARTUP_MARKERS; never keeps the text."""
    out, label = Counter(), "other messages"
    for line in text.splitlines(keepends=True):
        for pattern, name in STARTUP_MARKERS:
            if pattern.match(line):
                label = name
                break
        out[label] += len(line)
    return out


def lines(path: Path):
    with path.open(encoding="utf-8", errors="replace") as fh:
        yield from fh


LINE_PREFIX = re.compile(r"^\s*(?:\S*?:)?\d+[:\t-]")  # "12<tab>", "12:" or "path:12:" before the line itself
REREAD_LINE_CHARS = 30  # shorter lines (braces, blank lines) repeat by chance


def parse_thread(path: Path, kind: str, since: float | None = None, until: float | None = None,
                 copied: frozenset[str] = frozenset()) -> Thread | None:
    """Parse one transcript, keeping only events timestamped in [since, until).

    `copied` names the requests at its start that belong to another session; they and everything
    before the last of them are left out."""
    uncopied = set(copied)
    usage_by_req: dict[str, tuple[dict, dict]] = {}
    order: list[str] = []
    tool_names: dict[str, tuple[str, dict]] = {}
    seen_reads: dict[tuple, int] = {}
    cwd = None
    session = path.stem
    th = Thread(session=session, project="", kind=kind)
    compact_pending = None  # context size at a compaction no request has followed yet (0 unless automatic)
    starter = "not recorded"
    turn = 0
    compact_marks: dict[str, int] = {}
    shown: dict[int, int] = {}  # hash of an output line -> compactions so far when it was last shown
    for line in lines(path):
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(ev, dict):
            continue
        t = ev.get("type")
        cwd = cwd or ev.get("cwd")
        if ev.get("sessionId"):
            th.session = ev["sessionId"]
        ts = parse_ts(ev.get("timestamp"))
        if ts and th.first_ts is None:
            th.first_ts = ts
        # Tracked before the window filter: a turn can start before the window and run into it.
        content = (ev.get("message") or {}).get("content") if t == "user" else None
        prompt = t == "user" and not (isinstance(content, list) and any(
            isinstance(c, dict) and c.get("type") == "tool_result" for c in content))
        started_by = turn_starter(ev) if prompt and kind == "main" else None
        starter = started_by or starter
        turn += bool(started_by)
        if ts is not None and ((since is not None and ts < since) or (until is not None and ts >= until)):
            continue
        if copied and t == "assistant" and ev.get("requestId") in copied:
            uncopied.discard(ev["requestId"])
            continue
        if uncopied:
            continue
        if started_by:
            th.turns[started_by] += 1
        quota = ev.get("quotaLimits")
        if isinstance(quota, dict) and quota.get("status") == "rejected" and isinstance(quota.get("resetsAt"), (int, float)):
            th.limit_hits.add((str(quota.get("rateLimitType") or "unknown"), int(quota["resetsAt"])))
        if t == "attachment" and isinstance(ev.get("attachment"), dict):
            listed_connectors(ev["attachment"], th)
            if ev["attachment"].get("type") == "invoked_skills":
                th.kept_skills += [(len(order), str(s.get("name")), len(s.get("content") or ""))
                                   for s in ev["attachment"].get("skills") or [] if isinstance(s, dict)]
        if t == "api-request-shape" and ts is not None:
            tools = [x for x in (ev.get("shape") or {}).get("tools") or [] if isinstance(x, dict)]
            th.last_tools = (ts, {str(x.get("name", "?")): len(json.dumps(x)) for x in tools})
        if t == "api-request-shape" and not order and not th.startup_parts:
            shape = ev.get("shape") or {}
            for tool in shape.get("tools") or []:
                if isinstance(tool, dict):
                    th.startup_parts[tool_part(str(tool.get("name", "?")))] += len(json.dumps(tool))
                    th.startup_tools.add(str(tool.get("name", "?")))
            for block in shape.get("system") or []:
                if isinstance(block, dict) and isinstance(block.get("text"), str):
                    th.startup_parts["system prompt"] += len(block["text"])
        elif t == "api-request-blob" and not order and th.startup_parts:
            content = (ev.get("message") or {}).get("content")
            blocks = [{"text": content}] if isinstance(content, str) else content or []
            for block in blocks:
                if isinstance(block, dict) and isinstance(block.get("text"), str):
                    th.startup_parts.update(text_parts(block["text"]))
        elif t == "system" and ev.get("subtype") == "compact_boundary":
            meta = ev.get("compactMetadata") or {}
            th.compactions.append({"pre": meta.get("preTokens"), "post": meta.get("postTokens"),
                                   "trigger": meta.get("trigger"), "ts": ts,
                                   "model": usage_by_req[order[-1]][1]["model"] if order else None})
            compact_pending = int(meta.get("preTokens") or 0) if meta.get("trigger") == "auto" else 0
            seen_reads.clear()  # re-reading after a compaction restores lost context; not waste
        elif t == "assistant":
            msg = ev.get("message") or {}
            u = msg.get("usage")
            rid = ev.get("requestId") or msg.get("id")
            if isinstance(u, dict) and rid:
                if rid not in usage_by_req:
                    order.append(rid)
                    if compact_pending is not None:
                        compact_marks[rid] = compact_pending
                        compact_pending = None
                usage_by_req[rid] = (u, {"ts": ts, "model": msg.get("model", "?"), "speed": u.get("speed") or "standard",
                                         "starter": "subagents" if kind == "subagent" else starter,
                                         "effort": str(ev.get("effort") or "not recorded"),
                                         "skill": ev.get("attributionSkill"), "turn": turn})
            for c in msg.get("content") or []:
                if isinstance(c, dict) and c.get("type") == "tool_use":
                    name = c.get("name", "?")
                    th.tool_calls[name] += 1
                    tool_names[c.get("id", "")] = (name, c.get("input") or {})
                    if name == "Skill":
                        th.skill_uses[str((c.get("input") or {}).get("skill"))] += 1
                    if acts(name, c.get("input") or {}):
                        th.acting_turns.add(turn)
                    if name in EDIT_TOOLS:
                        target = norm_path(str((c.get("input") or {}).get("file_path", "")))
                        for key in [k for k in seen_reads if k[0] == target]:
                            del seen_reads[key]
        elif t == "user":
            msg = ev.get("message") or {}
            content = msg.get("content")
            if isinstance(content, str):
                th.skill_uses.update(COMMAND_NAME.findall(content))
            if not isinstance(content, list):
                continue
            for c in content:
                if not (isinstance(c, dict) and c.get("type") == "tool_result"):
                    continue
                name, inp = tool_names.get(c.get("tool_use_id", ""), ("?", {}))
                size = result_chars(c)
                th.tool_output_chars[name] += size
                th.results.append((len(order), name, size))
                files = files_read(name, inp)
                th.file_reads += [(len(order), f, size // len(files)) for f in files]
                if c.get("is_error"):
                    th.tool_errors[name] += 1
                if size >= BIG_OUTPUT_CHARS:
                    th.big_outputs.append((name, size))
                if name in SHELL_TOOLS:
                    th.shell_output_chars[shell_program(str(inp.get("command", "")))] += size
                if name in SHELL_TOOLS or name in ("Read", "Grep"):
                    again, now = 0, len(th.compactions)
                    for line_text in result_lines(c):
                        text = LINE_PREFIX.sub("", line_text).strip()
                        if len(text) >= REREAD_LINE_CHARS:
                            again += len(line_text) if shown.get(hash(text), now) < now else 0
                            shown[hash(text)] = now
                    if again:
                        th.reread.append((len(order), again))
                if name == "Read" and not c.get("is_error") and inp.get("file_path"):
                    key = (norm_path(str(inp["file_path"])), inp.get("offset"), inp.get("limit"), inp.get("pages"))
                    if key in seen_reads:
                        th.repeated_reads.append((key[0], size))
                    seen_reads[key] = size
    th.project = project_of(cwd, path.parent.name)
    th.started = not copied and (since is None or (th.first_ts or 0) >= since)
    th.request_ids = order
    for rid in order:
        u, meta = usage_by_req[rid]
        cc = u.get("cache_creation") or {}
        w5 = int(cc.get("ephemeral_5m_input_tokens") or 0)
        w1 = int(cc.get("ephemeral_1h_input_tokens") or 0)
        total_w = int(u.get("cache_creation_input_tokens") or 0)
        if w5 + w1 < total_w:  # older logs without the TTL split count as five-minute writes
            w5 += total_w - w5 - w1
        th.requests.append(Request(meta["ts"], meta["model"], int(u.get("input_tokens") or 0),
                                   int(u.get("cache_read_input_tokens") or 0), w5, w1,
                                   int(u.get("output_tokens") or 0), rid in compact_marks, meta["speed"],
                                   meta["starter"], meta["effort"], meta["skill"], compact_marks.get(rid, 0),
                                   meta["turn"]))
    return th if th.requests else None


def find_threads(root: Path) -> list[tuple[Path, str]]:
    out = []
    for p in sorted(root.rglob("*.jsonl")):
        kind = "subagent" if p.parent.name == "subagents" else "main"
        out.append((p, kind))
    return out


def copied_requests(threads: list[Thread | None]) -> dict[int, frozenset[str]]:
    """Which threads begin with another session's requests, by index, and those requests.

    A session branched from another starts with a copy of its history under a new session ID. The
    copy is the thread whose first requests are the shared ones. If both start alike, the shorter counts
    as the copy: totals stay right, but which session gets the shared part is then a guess."""
    owners = Counter(rid for th in threads if th for rid in th.request_ids)
    if not any(n > 1 for n in owners.values()):
        return {}
    shared = lambda th: len(list(takewhile(lambda rid: owners[rid] > 1, th.request_ids)))
    claimed: set[str] = set()
    out = {}
    for i, th in sorted(((i, th) for i, th in enumerate(threads) if th), key=lambda x: (shared(x[1]), -len(x[1].request_ids), x[0])):
        run = frozenset(takewhile(claimed.__contains__, th.request_ids))
        if run:
            out[i] = run
        claimed.update(th.request_ids)
    return out


def load_threads(root: Path, since: float | None, until: float | None, project: str | None = None,
                 workers: int | None = None) -> list[Thread]:
    """Parse every transcript with activity in the window, in parallel when there is much to read."""
    jobs = []
    for path, kind in find_threads(root):
        try:
            info = path.stat()
        except OSError:
            continue
        if since is None or info.st_mtime >= since:  # a file last written before the window has nothing in it
            jobs.append((info.st_size, path, kind))
    jobs.sort(key=lambda j: -j[0])  # largest first, so no worker is left with a big file at the end
    paths, kinds = [j[1] for j in jobs], [j[2] for j in jobs]
    workers = min(4, os.cpu_count() or 1) if workers is None else workers
    if workers > 1 and sum(j[0] for j in jobs) >= PARALLEL_MIN_BYTES:
        with ProcessPoolExecutor(workers) as pool:
            parsed = list(pool.map(parse_thread, paths, kinds, repeat(since), repeat(until)))
    else:
        parsed = [parse_thread(p, k, since, until) for p, k in zip(paths, kinds)]
    for i, copied in copied_requests(parsed).items():
        parsed[i] = parse_thread(paths[i], kinds[i], since, until, copied)
    threads = [th for _, th in sorted(zip(map(str, paths), parsed), key=lambda x: x[0]) if th]
    # Subagent threads belong to the project of their parent session folder.
    by_session = {t.session: t.project for t in threads if t.kind == "main"}
    for t in threads:
        if t.kind == "subagent":
            t.project = by_session.get(t.session, t.project)
    return [t for t in threads if not project or project.lower() in t.project.lower()]


# ---------------------------------------------------------------- analysis


def rebuilds(th: Thread) -> list[dict]:
    """Requests after the first that wrote again what the cache already held, with a likely cause.

    Only tokens the previous request had sent count: a small prompt that grows by a large tool result
    writes mostly new tokens, which is not a rebuild."""
    out = []
    ttl = 3600 if any(r.write1h for r in th.requests) else 300
    for prev, r in zip(th.requests, th.requests[1:]):
        again = r.written if r.after_compact else min(r.written, max(0, prev.prompt - r.read))
        if again < REBUILD_MIN_TOKENS or r.written < REBUILD_MIN_SHARE * r.prompt:
            continue
        gap = (r.ts - prev.ts) if (r.ts and prev.ts) else None
        if r.after_compact:
            cause = "compaction"
        elif r.model != prev.model:
            cause = "model switch"
        elif r.speed != prev.speed:
            cause = "fast mode toggle"
        elif gap is not None and gap > ttl:
            cause = "idle past cache TTL"
        else:
            cause = "unexplained"
        # Extra cost over reading the same tokens from a warm cache.
        out.append({"cause": cause, "tokens": again, "gap_s": gap, "ts": r.ts,
                    "extra_cost": again * (r.write_rate - r.rates["read"])})
    return out


def segments(th: Thread) -> list[int]:
    """For each request index, the index where its context ends (the next compaction or the end)."""
    end = len(th.requests)
    out = [end] * end
    for i in range(end - 1, -1, -1):
        out[i] = end
        if th.requests[i].after_compact:
            end = i
    return out


def carry_prices(th: Thread) -> list[float]:
    """For each request index, what one new token arriving there costs: its cache write, then a read by
    every later request until the next compaction drops it."""
    reqs = th.requests
    later = [0.0] * (len(reqs) + 1)  # read price summed over requests i..end
    for i in range(len(reqs) - 1, -1, -1):
        later[i] = later[i + 1] + reqs[i].rates["read"]
    return [r.write_rate + later[i + 1] - later[max(end, i + 1)] for i, (r, end) in enumerate(zip(reqs, segments(th)))]


def carry_costs(th: Thread) -> tuple[float, float, Counter]:
    """Cost of holding context: (startup context, price of 1,000 startup tokens, per-tool outputs).

    A tool output is written to the cache once and then read back on every later request until
    the next compaction drops it. The startup context (system prompt, tool list, CLAUDE.md chain,
    skills, first message) is written once and read by every later request in the thread.
    """
    reqs = th.requests
    if not reqs:
        return 0.0, 0.0, Counter()
    per_token = reqs[0].write_rate + sum(r.rates["read"] for r in reqs[1:]) if th.started else 0.0
    startup = reqs[0].prompt * per_token
    prices = carry_prices(th)
    by_tool: Counter = Counter()
    for pos, name, chars in th.results:
        if pos < len(reqs):
            by_tool[name] += chars / CHARS_PER_TOKEN * prices[pos]
    return startup, per_token * 1000, by_tool


COMPACT_RESERVE = 33_000  # Claude Code compacts this far below the window (228k at 260k, 367k at 400k)


def compaction_call(tokens: int, r: Request) -> float:
    """Estimated cost of the unlogged summary call for a context of `tokens`."""
    return tokens * COMPACT_READ_PASSES * r.rates["read"] + COMPACT_OUTPUT_TOKENS * r.rates["output"]


def what_if(threads: list[Thread], window: int) -> dict:
    """Replay each thread as if auto-compaction used `window`; a rough estimate, not a measurement.

    The simulated context grows by the same tokens as the real one. Past `window - COMPACT_RESERVE`
    it is compacted to the median real post-compaction prompt, which costs an estimated summary
    call plus a cache write of that prompt. Real automatic compactions are taken out: their summary
    call and cache write are refunded and the context keeps growing. Compactions the user asked for
    stay. A context larger or smaller than the real one is charged or refunded at the read price, or
    the write price when the real request rebuilt its cache. It assumes the work itself (output, tool
    calls, re-reads after compaction) is unchanged.
    """
    posts = sorted(r.prompt for t in threads for r in t.requests if r.after_compact)
    post = posts[len(posts) // 2] if posts else 100_000
    trigger = window - COMPACT_RESERVE
    real = simulated = 0.0
    compactions = 0
    for th in threads:
        size = prev = None
        for r in th.requests:
            cost = r.cost + (compaction_call(r.auto_compacted_from, r) if r.auto_compacted_from else 0.0)
            real += cost
            rate = r.write_rate if r.written >= REBUILD_MIN_SHARE * r.prompt else r.rates["read"]
            if size is None:
                size = r.prompt
            elif r.auto_compacted_from:
                size += max(0, r.auto_compacted_from - prev)
                cost = r.cost - r.written * (r.write_rate - r.rates["read"])  # the same prompt, still cached
                rate = r.rates["read"]
            elif r.after_compact:
                size = min(size, r.prompt)
            else:
                size += max(0, r.prompt - prev)
            prev = r.prompt
            if size > trigger and size > post:
                cost += compaction_call(size, r) + post * (r.write_rate - rate)
                size = post
                compactions += 1
            simulated += cost + (size - r.prompt) * rate
    return {"window": window, "change": share(simulated - real, real), "compactions": compactions,
            "post_compaction_prompt": post}


def idle_compaction(threads: list[Thread], sizes: list[int]) -> dict:
    """Estimate compacting idle sessions from each context size, just before their cache expires.

    A session that comes back pays for the summary and a cache write of the compacted prompt instead of
    a write of the whole prompt, then reads the smaller prompt until its next compaction. One that never
    comes back pays for the summary with nothing in return. Replays only pauses that were not compacted.
    """
    posts = sorted(r.prompt for t in threads for r in t.requests if r.after_compact)
    post = posts[len(posts) // 2] if posts else 100_000
    total = sum(r.cost for t in threads for r in t.requests)
    end = max((r.ts for t in threads for r in t.requests if r.ts), default=0)
    pauses = []  # (context size, saving)
    for t in threads:
        if t.kind != "main" or not any(r.write1h for r in t.requests):
            continue  # idle compaction applies only to the one-hour cache
        ends = segments(t)
        idle = {x["ts"] for x in rebuilds(t) if x["cause"] == "idle past cache TTL"}
        for i, (prev, r) in enumerate(zip(t.requests, t.requests[1:]), 1):
            if r.ts in idle and prev.prompt > post:
                smaller = prev.prompt - post
                later = sum(x.rates["read"] for x in t.requests[i + 1:ends[i]])
                pauses.append((prev.prompt, smaller * (r.write_rate + later) - compaction_call(prev.prompt, prev), True))
        last = t.requests[-1]
        if last.ts and end - last.ts > 3600:
            pauses.append((last.prompt, -compaction_call(last.prompt, last), False))
    rows = []
    for size in sizes:
        hit = [p for p in pauses if p[0] >= size]
        rows.append({"from_tokens": size, "resumed": sum(p[2] for p in hit), "never_resumed": sum(not p[2] for p in hit),
                     "change": share(-sum(p[1] for p in hit), total)})
    return {"rows": rows, "post_compaction_prompt": post}


def output_caps(threads: list[Thread], caps: list[int]) -> list[dict]:
    """What a lower `bashOutputMaxChars` could save on shell output, for each cap in characters.

    Output over the cap goes to a file and Claude gets a short preview. When Claude then reads the file
    anyway, nothing is saved and one more request reads the whole context, so each cap has a share of
    such re-reads above which it costs more than it saves (`break_even`)."""
    total = sum(r.cost for t in threads for r in t.requests)
    rows = []
    for cap in caps:
        saved = extra = 0.0
        cut = calls = 0
        for t in threads:
            prices = carry_prices(t)
            for pos, name, chars in t.results:
                if name not in SHELL_TOOLS or pos >= len(t.requests):
                    continue
                calls += 1
                if chars > cap:
                    r = t.requests[pos]
                    cut += 1
                    saved += (chars - CAP_PREVIEW_CHARS) / CHARS_PER_TOKEN * prices[pos]
                    extra += r.prompt * r.rates["read"] + REREAD_OUTPUT_TOKENS * r.rates["output"]
        rows.append({"cap": cap, "calls_cut": cut, "calls_cut_share": share(cut, calls), "saving_at_most": share(saved, total),
                     "break_even": share(saved, saved + extra)})
    return rows


def model_rows(threads: list[Thread]) -> list[dict]:
    """How each model works at each effort level: tool calls and output per request, and what a request
    adds to the context."""
    rows: dict[tuple[str, str], Counter] = defaultdict(Counter)
    for t in threads:
        for r in t.requests:
            rows[r.model, r.effort].update(requests=1, cost=r.cost, output=r.output)
        for prev, r in zip(t.requests, t.requests[1:]):
            if r.model == prev.model and not r.after_compact and r.prompt >= prev.prompt:
                rows[r.model, r.effort].update(steps=1, growth=r.prompt - prev.prompt)
        for pos, _, chars in t.results:
            if 0 < pos <= len(t.requests):
                caller = t.requests[pos - 1]
                rows[caller.model, caller.effort].update(calls=1, chars=chars)
    return [{"model": m, "effort": effort, "requests": v["requests"], "cost_usd": round(v["cost"], 2),
             "cost_per_request": round(v["cost"] / v["requests"], 4), "calls_per_request": round(v["calls"] / v["requests"], 2),
             "cost_per_call": round(v["cost"] / v["calls"], 4) if v["calls"] else None,
             "output_tokens_per_request": round(v["output"] / v["requests"]),
             "tool_output_tokens_per_call": round(v["chars"] / v["calls"] / CHARS_PER_TOKEN) if v["calls"] else None,
             "context_growth_per_request": round(v["growth"] / v["steps"]) if v["steps"] else None}
            for (m, effort), v in sorted(rows.items(), key=lambda x: -x[1]["cost"]) if m != "<synthetic>"]


def session_rows(threads: list[Thread], count: int) -> list[dict]:
    """The sessions that cost most, each with its subagents."""
    groups: dict[str, list[Thread]] = defaultdict(list)
    for t in threads:
        groups[t.session].append(t)
    rows = []
    for session, ths in groups.items():
        reqs = [r for t in ths for r in t.requests]
        cost = sum(r.cost for r in reqs)
        starters: Counter = Counter()
        for r in reqs:
            starters[r.starter] += r.cost
        days = sorted(r.ts for r in reqs if r.ts)
        rows.append({"session": session[:8], "project": ths[0].project, "requests": len(reqs), "cost_usd": round(cost, 2),
                     "first_day": str(datetime.fromtimestamp(days[0], timezone.utc).date()) if days else None,
                     "last_day": str(datetime.fromtimestamp(days[-1], timezone.utc).date()) if days else None,
                     "compactions": sum(len(t.compactions) for t in ths),
                     "main_starter": starters.most_common(1)[0][0] if starters else None,
                     "main_starter_share": share(max(starters.values(), default=0), cost)})
    return sorted(rows, key=lambda x: -x["cost_usd"])[:count]


def constant_price(th: Thread) -> float:
    """What one token present in every context of a thread costs: written at the start and after each
    compaction, read by every other request."""
    return sum(r.write_rate if i == 0 or r.after_compact else r.rates["read"] for i, r in enumerate(th.requests))


def loaded_items(threads: list[Thread]) -> list[dict]:
    """Connectors and built-in tools every session carries: tokens, share of cost and calls, costliest first."""
    total = sum(r.cost for t in threads for r in t.requests)
    calls: Counter = Counter()
    names: dict[str, str] = {}
    tokens, cost = defaultdict(list), Counter()
    carried = [t for t in threads if t.kind == "main" and (t.last_tools or t.listed)]
    newest = {id(t) for t in sorted(carried, key=lambda t: t.requests[-1].ts or 0)[-NEWEST_SESSIONS:]}
    current: Counter = Counter()
    at_start = set().union(*(t.startup_tools for t in threads))  # others are loaded on demand, only where wanted
    for t in threads:
        names.update(t.connector_names)
        for tool, n in t.tool_calls.items():
            calls[connector_of(tool) or "tool: " + tool] += n
        for skill, n in t.skill_uses.items():
            calls["skill: " + skill] += n
        if t.kind != "main":
            continue
        here: Counter = Counter()
        for tool, chars in (t.last_tools[1] if t.last_tools else {}).items():
            if tool in at_start:
                here[connector_of(tool) or "tool: " + tool] += chars / TOOL_CHARS_PER_TOKEN
        for server, sizes in t.listed.items():
            here[server] += sizes.get("names", 0) / TOOL_CHARS_PER_TOKEN + sizes.get("instructions", 0) / CHARS_PER_TOKEN
        price = constant_price(t)
        if id(t) in newest:
            current.update(here.keys())
        for item, size in here.items():
            tokens[item].append(size)
            cost[item] += size * price
    for k in [k for k in tokens if k.startswith("skill: ") and ":" in k[7:]]:  # a plugin skill can be started by its short name
        calls[k] += calls["skill: " + k.rsplit(":", 1)[1]]
    return [{"item": names.get(k, k), "tokens_mean": round(sum(tokens[k]) / len(tokens[k])), "sessions": len(tokens[k]),
             "calls": calls[k], "still_loaded": 2 * current[k] >= len(newest) > 0, "share_of_cost": share(v, total)} for k, v in cost.most_common()]


def quiet_turns(threads: list[Thread], starter: str = "schedule or loop") -> dict | None:
    """Turns of one kind that edited, committed, sent and delegated nothing, and what they cost."""
    cost: Counter = Counter()
    acting = set()
    for i, t in enumerate(threads):
        for r in t.requests:
            if r.starter == starter:
                cost[i, r.turn] += r.cost
        acting |= {(i, n) for n in t.acting_turns}
    quiet = [v for k, v in cost.items() if k not in acting]
    total = sum(r.cost for t in threads for r in t.requests)
    return {"turns": len(cost), "quiet": len(quiet), "quiet_cost": round(sum(quiet), 2), "quiet_share_of_cost": share(sum(quiet), total),
            "cost_per_quiet_turn": round(sum(quiet) / len(quiet), 2) if quiet else None} if cost else None


def kept_skills(threads: list[Thread]) -> dict | None:
    """Skills used earlier in a session, whose text Claude Code adds back after every later compaction."""
    total = sum(r.cost for t in threads for r in t.requests)
    times, chars, cost = Counter(), Counter(), Counter()
    for t in threads:
        prices = carry_prices(t)
        for pos, name, size in t.kept_skills:
            if pos < len(prices):
                times[name] += 1
                chars[name] += size
                cost[name] += size / CHARS_PER_TOKEN * prices[pos]
    return {"share_of_cost": share(sum(cost.values()), total),
            "skills": [{"skill": k, "times": times[k], "tokens_mean": round(chars[k] / times[k] / CHARS_PER_TOKEN),
                        "share_of_cost": share(v, total)} for k, v in cost.most_common()]} if cost else None


def after_compaction(threads: list[Thread]) -> dict | None:
    """What the first request after each compaction has to write to the cache again."""
    reqs = [r for t in threads for r in t.requests if r.after_compact]
    total = sum(r.cost for t in threads for r in t.requests)
    return {"count": len(reqs), "prompt_median": median([r.prompt for r in reqs]), "written_median": median([r.written for r in reqs]),
            "write_share_of_cost": share(sum(r.written * r.write_rate for r in reqs), total)} if reqs else None


def file_rows(threads: list[Thread], count: int) -> list[dict]:
    """Files whose printed contents cost most to carry, by project and file name (same names add up)."""
    total = sum(r.cost for t in threads for r in t.requests)
    cost, reads, chars = Counter(), Counter(), Counter()
    for t in threads:
        prices = carry_prices(t)
        for pos, name, size in t.file_reads:
            key = (t.project, name)
            reads[key] += 1
            chars[key] += size
            if pos < len(prices):
                cost[key] += size / CHARS_PER_TOKEN * prices[pos]
    rows = [{"project": k[0], "file": k[1], "reads": reads[k], "tokens_per_read": round(chars[k] / reads[k] / CHARS_PER_TOKEN),
             "cost_usd": round(v, 2), "share_of_cost": share(v, total)} for k, v in cost.most_common(count)]
    return rows + [{"project": "", "file": f"all {len(cost)} files", "reads": sum(reads.values()),
                    "tokens_per_read": round(sum(chars.values()) / max(sum(reads.values()), 1) / CHARS_PER_TOKEN),
                    "cost_usd": round(sum(cost.values()), 2), "share_of_cost": share(sum(cost.values()), total)}]


def periods(threads: list[Thread], by: str) -> list[dict]:
    """Main figures per UTC day, or per week starting Monday."""
    def key(ts: float) -> str:
        d = datetime.fromtimestamp(ts, timezone.utc).date()
        return str(d - timedelta(days=d.weekday()) if by == "week" else d)
    rows: dict[str, Counter] = defaultdict(Counter)
    sessions: dict[str, set] = defaultdict(set)
    for t in threads:
        for r in t.requests:
            if r.ts:
                row = rows[key(r.ts)]
                row.update(requests=1, cost=r.cost, prompt=r.prompt, read=r.read)
                sessions[key(r.ts)].add(t.session)
                if r.starter == "schedule or loop":
                    row["scheduled"] += r.cost
        for x in rebuilds(t):
            if x["ts"] and x["cause"] != "compaction":
                rows[key(x["ts"])]["rebuild"] += x["extra_cost"]
        for c in t.compactions:
            if c["ts"]:
                rows[key(c["ts"])]["compactions"] += 1
    return [{"period": k, "sessions": len(sessions[k]), "requests": v["requests"], "cost_usd": round(v["cost"], 2),
             "cost_per_request": round(v["cost"] / v["requests"], 4), "prompt_tokens_mean": round(v["prompt"] / v["requests"]),
             "cache_hit_ratio": share(v["read"], v["prompt"]), "rebuild_share": share(v["rebuild"], v["cost"]),
             "scheduled_share": share(v["scheduled"], v["cost"]), "compactions": v["compactions"]}
            for k, v in sorted(rows.items()) if v["requests"]]


COMPARED = [("cost_usd", "Cost, $", ",.2f"), ("requests", "Requests", ",.0f"), ("cost_per_request", "$ per request, compaction calls included", ".4f"),
            ("prompt_tokens_mean", "Mean prompt tokens", ",.0f"), ("startup_tokens_median", "Startup tokens, median", ",.0f"),
            ("cache_hit_ratio", "Cache hit ratio", ".1%"), ("large_prompt_share", "Cost of requests at 200k+ tokens", ".1%"),
            ("avoidable_rebuild_share", "Cache rebuilds except compaction", ".1%"),
            ("compactions", "Compactions", ",.0f"), ("compaction_pre_tokens_median", "Compaction at, median tokens", ",.0f")]


# What --save keeps: headline figures and model names, never projects, sessions, tools, skills or paths.
SAVED = ("sessions", "requests", "cost_usd", "cost_per_request", "prompt_tokens_mean", "startup_tokens_median", "cache_hit_ratio",
         "cost_by_prompt_size", "rebuild_share_of_cost", "compactions", "compaction_pre_tokens_median", "models")


def reread_after_compaction(threads: list[Thread]) -> dict | None:
    """Output lines the same thread had last been shown before a compaction, so read a second time."""
    if not any(t.compactions for t in threads):
        return None
    cost = sum(chars / CHARS_PER_TOKEN * prices[pos] for t in threads if t.reread for prices in [carry_prices(t)]
               for pos, chars in t.reread if pos < len(prices))
    chars = sum(c for t in threads for _, c in t.reread)
    output = sum(v for t in threads for k, v in t.tool_output_chars.items() if k in SHELL_TOOLS or k in ("Read", "Grep"))
    return {"tokens": chars // CHARS_PER_TOKEN, "share_of_output": share(chars, output),
            "share_of_cost": share(cost, sum(r.cost for t in threads for r in t.requests))}


def compare(now: dict, before: dict) -> list[dict]:
    """The COMPARED figures of two reports side by side; `change` is relative, or in points for shares."""
    def figures(row: dict) -> dict:
        return row | {"large_prompt_share": row["cost_by_prompt_size"]["200k+"], "avoidable_rebuild_share": sum(
            v or 0 for k, v in row["rebuild_share_of_cost"].items() if k != "compaction")}
    a, b = figures(before), figures(now)
    rows = []
    for key, name, fmt in COMPARED:
        x, y = a.get(key), b.get(key)
        change = None if x is None or y is None else (y - x if fmt.endswith("%") else share(y - x, x))
        rows.append({"figure": name, "before": x, "now": y, "change": change, "format": fmt})
    return rows


CONTEXT_CAPS = (100_000, 150_000)
BUCKETS = [(0, 50_000, "<50k"), (50_000, 100_000, "50-100k"), (100_000, 200_000, "100-200k"), (200_000, 10**9, "200k+")]


def summarize(threads: list[Thread], show_paths: bool, top: int) -> dict:
    groups: dict[str, list[Thread]] = defaultdict(list)
    for th in threads:
        groups[th.project].append(th)
    groups["ALL"] = threads
    report = {}
    for name, ths in groups.items():
        reqs = [r for t in ths for r in t.requests]
        if not reqs:
            continue
        mains = [t for t in ths if t.kind == "main"]
        cost = sum(r.cost for r in reqs)
        prompt = sum(r.prompt for r in reqs)
        reads = sum(r.read for r in reqs)
        by_cause, cause_cost = Counter(), Counter()
        for t in ths:
            for x in rebuilds(t):
                by_cause[x["cause"]] += 1
                cause_cost[x["cause"]] += x["extra_cost"]
        rep = [x for t in ths for x in t.repeated_reads]
        startup = [t.requests[0].prompt for t in mains if t.started]
        out_chars, calls, errors, shell = Counter(), Counter(), Counter(), Counter()
        for t in ths:
            out_chars.update(t.tool_output_chars)
            shell.update(t.shell_output_chars)
            calls.update(t.tool_calls)
            errors.update(t.tool_errors)
        comp = [c for t in ths for c in t.compactions]
        turns, by_starter, by_effort, by_skill = Counter(), Counter(), Counter(), Counter()
        for t in ths:
            turns.update(t.turns)
        for r in reqs:
            by_starter[r.starter] += r.cost
            by_effort[r.effort] += r.cost
            if r.skill:
                by_skill[r.skill] += r.cost
        limits = {x for t in ths for x in t.limit_hits}
        startup_cost, per_1k, tool_cost = 0.0, 0.0, Counter()
        for t in ths:
            sc, p1k, tc = carry_costs(t)
            startup_cost += sc
            tool_cost.update(tc)
            if t.kind == "main":
                per_1k += p1k
        by_bucket = Counter()
        for r in reqs:
            by_bucket[next(lbl for lo, hi, lbl in BUCKETS if lo <= r.prompt < hi)] += r.cost
        comp_cost = 0.0
        for t in ths:
            if t.compactions and t.requests:
                rates = t.requests[-1].rates
                comp_cost += sum((c["pre"] if isinstance(c.get("pre"), int) else 0) * COMPACT_READ_PASSES * rates["read"]
                                 + COMPACT_OUTPUT_TOKENS * rates["output"] for c in t.compactions)
        # Startup parts in tokens: each session's part sizes scaled to its first request's prompt.
        measured = [t for t in mains if t.started and t.startup_parts]
        part_tokens = Counter()
        for t in measured:
            scale = t.requests[0].prompt / sum(t.startup_parts.values())
            for k, v in t.startup_parts.items():
                part_tokens[k] += v * scale / len(measured)
        unpriced = sorted({r.model for r in reqs if priced_as(r.model) not in r.model and r.model != "<synthetic>"})
        row = {
            "sessions": len(mains),
            "subagent_threads": len(ths) - len(mains),
            "requests": len(reqs),
            "cost_usd": round(cost, 2),
            "compaction_calls_cost_est": round(comp_cost, 2),
            "cost_per_request": round((cost + comp_cost) / len(reqs), 4),
            "prompt_tokens_mean": round(prompt / len(reqs)),
            "cost_split": {
                "output": share(sum(r.output * r.rates["output"] for r in reqs), cost),
                "cache_reads": share(sum(r.read * r.rates["read"] for r in reqs), cost),
                "cache_writes": share(sum(r.write5m * r.rates["write5m"] + r.write1h * r.rates["write1h"] for r in reqs), cost),
                "uncached_input": share(sum(r.input * r.rates["input"] for r in reqs), cost),
                "subagents": share(sum(r.cost for t in ths if t.kind == "subagent" for r in t.requests), cost),
            },
            "cost_by_model": {m: share(c, cost) for m, c in Counter({m: sum(r.cost for r in reqs if r.model == m) for m in {r.model for r in reqs}}).most_common(top)},
            "cost_by_turn_starter": {k: share(v, cost) for k, v in by_starter.most_common(top)},
            "turns": dict(turns.most_common(top)),
            "cost_per_turn": {k: round(by_starter[k] / v, 2) for k, v in turns.most_common(top)},
            "cost_by_effort": {k: share(v, cost) for k, v in by_effort.most_common(top)},
            "cost_by_skill": {k: share(v, cost) for k, v in by_skill.most_common(top)},
            "usage_limits_reached": dict(Counter(k for k, _ in limits).most_common()),
            "cache_hit_ratio": share(reads, prompt),
            "startup_tokens_median": median(startup),
            "startup_tokens_max": max(startup) if startup else None,
            "startup_carry_share": share(startup_cost, cost),
            "cost_per_1k_startup_tokens": round(per_1k, 2),
            "startup_parts_sessions": len(measured),
            "startup_parts_tokens_mean": {k: round(v) for k, v in part_tokens.most_common(top)},
            "tool_output_carry_share": {k: share(v, cost) for k, v in tool_cost.most_common(top)},
            "cost_by_prompt_size": {lbl: share(by_bucket[lbl], cost) for _, _, lbl in BUCKETS},
            # Ceiling on what keeping context below a size could save: the cache-read cost of every
            # token above it (ignores the summaries and rebuilds an earlier compaction would add).
            "read_cost_above": {f"{k // 1000}k": share(sum(max(0, r.read - k) * r.rates["read"] for r in reqs), cost)
                                for k in CONTEXT_CAPS},
            "peak_prompt_tokens": max(r.prompt for r in reqs),
            "requests_per_session_median": median([len(t.requests) for t in mains]),
            "rebuilds": dict(by_cause),
            "rebuild_share_of_cost": {k: share(v, cost) for k, v in cause_cost.items()},
            "compactions": len(comp),
            "compaction_post_tokens_median": median([c["post"] for c in comp if isinstance(c.get("post"), int)]),
            "compaction_pre_tokens_median": median([c["pre"] for c in comp if isinstance(c.get("pre"), int)]),
            "compaction_pre_tokens_by_model": {m: median([c["pre"] for c in comp if c["model"] == m and isinstance(c.get("pre"), int)])
                                               for m in sorted({c["model"] for c in comp if c["model"]})},
            "reread_after_compaction": reread_after_compaction(ths),
            "repeated_reads": len(rep),
            "repeated_read_tokens": sum(sz for _, sz in rep) // CHARS_PER_TOKEN,
            "tool_output_tokens_by_tool": {k: v // CHARS_PER_TOKEN for k, v in out_chars.most_common(top)},
            "shell_output_tokens_by_program": {k: v // CHARS_PER_TOKEN for k, v in shell.most_common(top)},
            "big_outputs_by_tool": dict(Counter(n for t in ths for n, _ in t.big_outputs).most_common(top)),
            "tool_calls": dict(calls.most_common(top)),
            "tool_errors": {k: f"{v}/{calls[k]}" for k, v in errors.most_common(top)},
            "unpriced_models": {m: priced_as(m) for m in unpriced},
        }
        if show_paths:
            row["most_reread_paths"] = dict(Counter(p for p, _ in rep).most_common(top))
        report[name] = row
    return report


def denied(name: str, rules: list[str]) -> bool:
    """True when a bare permissions.deny rule names this tool or its MCP server."""
    return any(name == r or (r.startswith("mcp__") and name.startswith(r + "__")) for r in rules)


def off_window(data: dict, model: str, sizes: list[int]) -> int | None:
    """The configured auto-compact window when a model's compactions do not happen where it puts them."""
    window = ((data.get("modelSettings") or {}).get(model) or {}).get("autoCompactWindow", data.get("autoCompactWindow"))
    if sizes and isinstance(window, int) and abs(median(sizes) - (window - COMPACT_RESERVE)) > WINDOW_TOLERANCE * window:
        return window
    return None


def window_drift(settings: Path, threads: list[Thread]) -> list[dict]:
    """Models whose automatic compactions do not happen where the settings say they should.

    A per-model `modelSettings.<model>.autoCompactWindow` wins over the top-level key, and Claude Code
    can add such an entry itself, so a configured window can stop applying without notice."""
    try:
        data = json.loads(settings.read_text(encoding="utf-8-sig"))
        out = []
        sizes: dict[str, list[int]] = defaultdict(list)
        for t in threads:
            for c in t.compactions:
                if c["model"] and c["trigger"] == "auto" and isinstance(c["pre"], int):
                    sizes[c["model"]].append(c["pre"])
        for model, pre in sorted(sizes.items()):
            window = off_window(data, model, pre)
            if window:
                out.append({"model": model, "window": window, "compacts_at": round(median(pre)), "compactions": len(pre)})
        return out
    except (OSError, ValueError, AttributeError):
        return []


def deny_rules(settings: Path) -> list[str]:
    """Bare tool rules (no parenthesised specifier) from a settings file's permissions.deny."""
    try:
        data = json.loads(settings.read_text(encoding="utf-8"))
        rules = (data.get("permissions") or {}).get("deny") or []
    except (OSError, ValueError, AttributeError):
        return []
    return [r for r in rules if isinstance(r, str) and "(" not in r]


def startup_changes(threads: list[Thread], rules: list[str]) -> dict:
    """Startup parts that appeared or went during the window, and denied tools still being sent."""
    measured = sorted((t for t in threads if t.kind == "main" and t.started and t.startup_parts and t.first_ts),
                      key=lambda t: t.first_ts)
    if not measured:
        return {}
    day = lambda t: datetime.fromtimestamp(t.first_ts, timezone.utc).strftime("%Y-%m-%d")
    seen: dict[str, list] = {}  # part -> [first day, last day, token sum, sessions]
    for t in measured:
        scale = t.requests[0].prompt / sum(t.startup_parts.values())
        for k, v in t.startup_parts.items():
            row = seen.setdefault(k, [day(t), day(t), 0.0, 0])
            row[1] = day(t)
            row[2] += v * scale
            row[3] += 1
    first, last = day(measured[0]), day(measured[-1])
    changes = []
    for k, (a, b, tok, n) in seen.items():
        mean = round(tok / n)
        if mean >= STARTUP_CHANGE_MIN_TOKENS and (a > first or b < last) and k not in TRANSIENT_PARTS:
            changes.append({"part": k, "first": a, "last": b, "tokens_mean": mean, "sessions": n})
    # Denied tools: judged on the newest tool list any session logged, which follows settings changes
    # (a resumed session logs a new list) rather than on the newest session start.
    latest = max((t.last_tools for t in threads if t.last_tools), default=None, key=lambda x: x[0])
    sent = sorted(n for n in (latest[1] if latest else {}) if denied(n, rules))
    return {"window": [first, last], "changes": sorted(changes, key=lambda c: (c["first"], c["part"])),
            "denied_but_sent": sent,
            "denied_but_sent_tokens": round(sum(latest[1][n] for n in sent) / TOOL_CHARS_PER_TOKEN) if sent else 0,
            "latest_tools_at": datetime.fromtimestamp(latest[0], timezone.utc).strftime("%Y-%m-%d %H:%M UTC") if latest else None}


def share(part: float, whole: float) -> float | None:
    return round(part / whole, 3) if whole else None


def median(values: list) -> float | None:
    values = sorted(v for v in values if v is not None)
    if not values:
        return None
    n = len(values)
    return values[n // 2] if n % 2 else (values[n // 2 - 1] + values[n // 2]) / 2


def redact(report: dict) -> dict:
    out = {}
    for name, row in report.items():
        key = name if name == "ALL" else "project-" + hashlib.sha256(name.encode()).hexdigest()[:8]
        row = dict(row)
        row.pop("most_reread_paths", None)
        row.pop("costliest_files", None)
        row.pop("loaded_items", None)  # connector names can identify accounts
        row.pop("kept_skills", None)
        if row.get("costliest_sessions"):
            code = lambda text: hashlib.sha256(text.encode()).hexdigest()[:8]
            row["costliest_sessions"] = [x | {"session": code(x["session"]), "project": "project-" + code(x["project"])}
                                         for x in row["costliest_sessions"]]
        out[key] = row
    return out


# ---------------------------------------------------------------- output


def pct(x) -> str:
    return "–" if x is None else f"{x * 100:.0f}%"


def num(x) -> str:
    return "–" if x is None else f"{x:,.0f}"


def listing(d: dict, fmt) -> str:
    return ", ".join(f"{k} {fmt(v)}" for k, v in d.items()) or "none"


def markdown(report: dict) -> str:
    a = report.get("ALL")
    if not a:
        return "No sessions with usage found."
    s = a["cost_split"]
    L = ["# Session audit", "",
         f"{a['sessions']} sessions, {a['subagent_threads']} subagent threads, {a['requests']:,} API requests, "
         f"${a['cost_usd']:,.2f} at published API prices (a subscription is not billed this), plus about "
         f"${a['compaction_calls_cost_est']:,.2f} of unlogged compaction calls: ${a['cost_per_request']:.3f} per request, "
         f"mean prompt {num(a['prompt_tokens_mean'])} tokens.", "",
         "## Where the cost goes", "",
         f"- Output {pct(s['output'])}, cache reads {pct(s['cache_reads'])}, cache writes {pct(s['cache_writes'])}, "
         f"uncached input {pct(s['uncached_input'])}; subagents {pct(s['subagents'])}. By model: {listing(a['cost_by_model'], pct)}.",
         f"- By prompt size when sent: {listing(a['cost_by_prompt_size'], pct)}. Peak prompt {num(a['peak_prompt_tokens'])} "
         f"tokens; median {num(a['requests_per_session_median'])} requests per session.",
         f"- By what started the turn: " + (", ".join(
             k + f" {pct(v)}" + (f" ({num(a['turns'][k])} prompts, ${a['cost_per_turn'][k]:,.2f} each)" if a["turns"].get(k) else "")
             for k, v in a["cost_by_turn_starter"].items()) or "none") + ".",
         f"- By effort: {listing(a['cost_by_effort'], pct)}. Requests made under a skill: {listing(a['cost_by_skill'], pct)}.",
         f"- Usage limits reached (separate windows): {listing(a['usage_limits_reached'], str)}.",
         f"- Cache hit ratio {pct(a['cache_hit_ratio'])}. Cache reads of context beyond "
         + ", ".join(f"{k} {pct(v)}" for k, v in a["read_cost_above"].items())
         + " of cost: the most that keeping sessions below that size could save.", "",
         "## What fills the context (cost to write it and read it back until compaction)", "",
         f"- Startup context (system prompt, tools, CLAUDE.md chain, skills, first message): median "
         f"{num(a['startup_tokens_median'])} tokens, max {num(a['startup_tokens_max'])}; {pct(a['startup_carry_share'])} of cost. "
         f"Each 1,000 startup tokens cost ${a['cost_per_1k_startup_tokens']:,.2f} over these sessions.",
         f"- Largest startup parts (mean tokens per session, {a['startup_parts_sessions']} sessions with a logged "
         f"first request): {listing(a['startup_parts_tokens_mean'], num)}.",
         f"- Tool outputs: {listing(a['tool_output_carry_share'], pct)}.",
         f"- Raw tool output tokens: {listing(a['tool_output_tokens_by_tool'], num)}; outputs over 5,000 tokens: "
         f"{listing(a['big_outputs_by_tool'], str)}.",
         f"- Shell output tokens by program: {listing(a['shell_output_tokens_by_program'], num)}."]
    idle = [x for x in a.get("loaded_items") or [] if not x["calls"] and x["still_loaded"]]
    unused = [x for x in idle if x["tokens_mean"] >= UNUSED_MIN_TOKENS and not x["item"].startswith("skill: ")]
    skills = [x for x in idle if x["item"].startswith("skill: ")]
    if skills:
        L.append(f"- Skills listed in current sessions but never used in the period: {len(skills)}, together "
                 f"{num(sum(x['tokens_mean'] for x in skills))} tokens, {sum(x['share_of_cost'] for x in skills) * 100:.1f}% of cost "
                 "(`--json` names them under `loaded_items`).")
    if unused:
        L.append("- Loaded in current sessions but never called in the period (tokens, share of cost): " + ", ".join(
            f"{x['item']} {num(x['tokens_mean'])}, {x['share_of_cost'] * 100:.1f}%" for x in unused) + ".")
    ac = a.get("after_compaction")
    if ac:
        L.append(f"- After a compaction the context starts at a median {num(ac['prompt_median'])} tokens, of which {num(ac['written_median'])} "
                 f"are written to the cache again; those writes are {pct(ac['write_share_of_cost'])} of cost ({ac['count']} compactions).")
    ks = a.get("kept_skills")
    if ks:
        L.append(f"- Skills used earlier in a session and added back after each later compaction: {ks['share_of_cost'] * 100:.1f}% of cost. Costliest "
                 "(times added back, tokens, share): " + ", ".join(
                     f"{x['skill']} {x['times']}, {num(x['tokens_mean'])}, {x['share_of_cost'] * 100:.1f}%" for x in ks["skills"][:4]) + ".")
    sc = a.get("startup_changes") or {}
    if sc.get("changes"):
        L.append(f"- Startup parts that appeared or went between {sc['window'][0]} and {sc['window'][1]} (mean tokens while "
                 "present): " + "; ".join(f"{c['part']} {num(c['tokens_mean'])}, {c['first']} to {c['last']}"
                                          for c in sc["changes"]) + ".")
    if sc.get("denied_but_sent"):
        L.append(f"- Denied in settings but still sent in the newest logged tool list ({sc['latest_tools_at']}): "
                 f"{', '.join(sc['denied_but_sent'])}, about {num(sc['denied_but_sent_tokens'])} tokens. "
                 "A deny rule does not remove these, so the rule saves nothing.")
    L += ["",
         "## Avoidable cost signals", ""]
    rb = ", ".join(f"{k} {v} ({pct(a['rebuild_share_of_cost'].get(k))})" for k, v in
                   sorted(a["rebuilds"].items(), key=lambda kv: -kv[1])) or "none"
    L += [f"- Cache rebuilds and their extra cost: {rb}.",
          f"- Compactions: {a['compactions']} (median {num(a['compaction_pre_tokens_median'])} tokens before, "
          f"{num(a['compaction_post_tokens_median'])} after). Median size before, by model: "
          f"{listing(a['compaction_pre_tokens_by_model'], num)}.",
          f"- Repeated file reads (same range, no edit or compaction between): {a['repeated_reads']}, about "
          f"{num(a['repeated_read_tokens'])} tokens.",
          f"- Tool errors (failed/calls): {listing(a['tool_errors'], str)}."]
    rr = a["reread_after_compaction"]
    if rr:
        L.append(f"- Read again after a compaction: {num(rr['tokens'])} tokens of output lines the session had already been shown, "
                 f"{pct(rr['share_of_output'])} of shell and file output, {pct(rr['share_of_cost'])} of cost.")
    qt = a.get("quiet_scheduled_turns")
    if qt:
        L.append(f"- Scheduled turns that edited, committed, sent and delegated nothing: {qt['quiet']} of {qt['turns']}, "
                 f"{pct(qt['quiet_share_of_cost'])} of cost" + (f", ${qt['cost_per_quiet_turn']:,.2f} each" if qt["quiet"] else "") + ".")
    if a["unpriced_models"]:
        L.append("- No list price here, so priced as another model: "
                 + ", ".join(f"{k} as {v}" for k, v in a["unpriced_models"].items()) + ".")
    for d in a.get("window_drift") or []:
        L.append(f"- Check the settings: {d['model']} compacts at about {num(d['compacts_at'])} tokens, but a "
                 f"{num(d['window'])} window should compact at about {num(d['window'] - COMPACT_RESERVE)}.")
    if a.get("what_if"):
        L.append("- Simulated auto-compact windows (cost change, simulated compactions): " + ", ".join(
            f"{w['window'] // 1000}k {w['change'] * 100:+.0f}% ({w['compactions']})" for w in a["what_if"])
            + f"; compaction resets to about {num(a['what_if'][0]['post_compaction_prompt'])} tokens. "
            "Rough: the row for the window in use shows "
            f"the error (it should read 0% and {num(a['compactions'])} compactions).")
    if a.get("idle_compaction"):
        ic = a["idle_compaction"]
        L.append("- Compacting idle sessions before their cache expires (estimated cost change, sessions that came back / did not): "
                 + ", ".join(f"from {x['from_tokens'] // 1000}k {(x['change'] or 0) * 100:+.1f}% ({x['resumed']}/{x['never_resumed']})"
                             for x in ic["rows"])
                 + f"; Claude Code does this by default from {IDLE_COMPACT_DEFAULT // 1000}k while the computer is awake.")
    if a.get("most_reread_paths"):
        L.append(f"- Most re-read paths: {listing(a['most_reread_paths'], str)}.")
    if a.get("output_caps"):
        L.append("- Capping shell output with `bashOutputMaxChars` (most it could save; outputs cut; it loses money if Claude reads "
                 "back more than this share of them): " + ", ".join(
                     f"{num(x['cap'])} characters {pct(x['saving_at_most'])}; {pct(x['calls_cut_share'])}; {pct(x['break_even'])}"
                     for x in a["output_caps"]) + ".")
    if a.get("models"):
        show = lambda v, fmt=",.0f": "–" if v is None else format(v, fmt)
        L += ["", "## By model", "", "| Model | Effort | Requests | Cost | $/request | Tool calls/request | $/tool call | Output tokens/request | "
              "Tool output tokens/call | Context added/request |", "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
        L += [f"| {x['model']} | {x['effort']} | {num(x['requests'])} | ${x['cost_usd']:,.2f} | {x['cost_per_request']:.3f} | {x['calls_per_request']:.2f} | "
              f"{show(x['cost_per_call'], '.3f')} | {num(x['output_tokens_per_request'])} | {show(x['tool_output_tokens_per_call'])} | "
              f"{show(x['context_growth_per_request'])} |" for x in a["models"]]
    if a.get("costliest_sessions"):
        L += ["", "## Costliest sessions", "", "| Session | Project | Days | Requests | Cost | Compactions | Mostly started by |",
              "| --- | --- | --- | --- | --- | --- | --- |"]
        L += [f"| {x['session']} | {x['project']} | {x['first_day']} to {x['last_day']} | {num(x['requests'])} | ${x['cost_usd']:,.2f} | "
              f"{x['compactions']} | {x['main_starter']} ({pct(x['main_starter_share'])}) |" for x in a["costliest_sessions"]]
    if a.get("costliest_files"):
        L += ["", "## Files whose contents cost most", "", "| Project | File | Reads | Tokens/read | Cost | Share |",
              "| --- | --- | --- | --- | --- | --- |"]
        L += [f"| {x['project']} | {x['file']} | {num(x['reads'])} | {num(x['tokens_per_read'])} | ${x['cost_usd']:,.2f} | "
              f"{(x['share_of_cost'] or 0) * 100:.1f}% |" for x in a["costliest_files"]]
    if a.get("compare"):
        L += ["", f"## Compared with {a['compare']['window']}", "", "| | Before | Now | Change |", "| --- | --- | --- | --- |"]
        for x in a["compare"]["rows"]:
            show = lambda v: "–" if v is None else format(v, x["format"])
            points = " points" if x["format"].endswith("%") else "%"
            L.append(f"| {x['figure']} | {show(x['before'])} | {show(x['now'])} | "
                     + ("–" if x["change"] is None else f"{x['change'] * 100:+.1f}{points}") + " |")
    if a.get("periods"):
        L += ["", f"## By {a['periods']['by']} (UTC)", "",
              "| Start | Sessions | Requests | Cost | $/request | Mean prompt | Hit ratio | Rebuilds | Scheduled | Compactions |",
              "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
        L += [f"| {x['period']} | {x['sessions']} | {num(x['requests'])} | ${x['cost_usd']:,.2f} | {x['cost_per_request']:.3f} | "
              f"{num(x['prompt_tokens_mean'])} | {pct(x['cache_hit_ratio'])} | {pct(x['rebuild_share'])} | {pct(x['scheduled_share'])} | "
              f"{x['compactions']} |" for x in a["periods"]["rows"]]
    L += ["", "## By project", "",
          "| Project | Sessions | Cost | Hit ratio | Startup median | Over 100k | Rebuilds | Compactions |",
          "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for name, r in sorted(report.items(), key=lambda kv: -kv[1]["cost_usd"]):
        if name == "ALL":
            continue
        over = sum(v or 0 for k, v in r["cost_by_prompt_size"].items() if k in ("100-200k", "200k+"))
        L.append(f"| {name} | {r['sessions']} | ${r['cost_usd']:,.2f} | {pct(r['cache_hit_ratio'])} | "
                 f"{num(r['startup_tokens_median'])} | {pct(over)} | {sum(r['rebuilds'].values())} | {r['compactions']} |")
    L += ["", "A rebuild is a request that wrote 10,000+ tokens the previous request had already sent, and at least "
          "half its prompt, to cache; its extra cost is the write price minus the warm-cache read price. Tool output tokens are "
          "estimated at four characters per token."]
    return "\n".join(L)


def day_start(value: str) -> float:
    return datetime.strptime(value, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp()


def token_sizes(value: str) -> list[int]:
    return [int(float(w.lower().rstrip("k")) * (1000 if w.lower().endswith("k") else 1)) for w in value.split(",")]


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):  # a redirected Windows console defaults to a legacy code page
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=str(Path.home() / ".claude" / "projects"))
    ap.add_argument("--since", help="only activity on or after this UTC date (YYYY-MM-DD)")
    ap.add_argument("--until", help="only activity before this UTC date (YYYY-MM-DD)")
    ap.add_argument("--project", help="only projects whose name contains this text")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--redact", action="store_true", help="hash project names and drop paths (for sharing)")
    ap.add_argument("--show-paths", action="store_true", help="list the most re-read file paths")
    ap.add_argument("--top", type=int, default=8)
    ap.add_argument("--what-if", help="comma-separated auto-compact windows to simulate, e.g. 200k,260k,400k")
    ap.add_argument("--idle-compact", metavar="SIZES", help="comma-separated context sizes from which to simulate "
                    "compacting idle sessions, e.g. 100k,150k,200k")
    ap.add_argument("--by", choices=("day", "week"), help="add a table of the main figures per day or week")
    ap.add_argument("--compare", metavar="SINCE:UNTIL", help="compare with an earlier window, e.g. "
                    "2026-12-03:2026-12-12, or with a file written by --save")
    ap.add_argument("--save", metavar="FILE", help="also write the headline figures (no project, session, tool or path names) "
                    "as a baseline for --compare; Claude Code deletes old transcripts")
    ap.add_argument("--sessions", type=int, default=0, metavar="N", help="list the N sessions that cost most")
    ap.add_argument("--files", type=int, default=0, metavar="N", help="list the N files whose printed contents cost most")
    ap.add_argument("--output-cap", metavar="CHARS", help="comma-separated character limits for shell output to evaluate, "
                    "e.g. 10k,15k,20k")
    ap.add_argument("--workers", type=int, help="processes that read the logs (default: up to 4)")
    ap.add_argument("--settings", default=str(Path.home() / ".claude" / "settings.json"),
                    help="settings file whose permissions.deny tool rules are checked against the latest session")
    ns = ap.parse_args(argv)
    root = Path(ns.root)
    if not root.is_dir():
        print(f"audit: no such folder: {root}", file=sys.stderr)
        return 2
    bounds = {}
    for name in ("since", "until"):
        value = getattr(ns, name)
        try:
            bounds[name] = day_start(value) if value else None
        except ValueError:
            print(f"audit: --{name} must be YYYY-MM-DD", file=sys.stderr)
            return 2
    saved = before = None
    try:
        if ns.compare and ns.compare.lower().endswith(".json"):
            saved = json.loads(Path(ns.compare).read_text(encoding="utf-8"))
            compare(saved["figures"], saved["figures"])  # a file --save did not write fails here
        elif ns.compare:
            before = [day_start(x) for x in ns.compare.split(":")]
        if before and (len(before) != 2 or before[0] >= before[1]):
            raise ValueError
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        print("audit: --compare takes two dates, YYYY-MM-DD:YYYY-MM-DD, the earlier first, or a file written by --save",
              file=sys.stderr)
        return 2
    try:
        windows, idle_sizes, caps = (token_sizes(v) if v else [] for v in (ns.what_if, ns.idle_compact, ns.output_cap))
    except ValueError:
        print("audit: --what-if, --idle-compact and --output-cap take counts such as 200k,260000", file=sys.stderr)
        return 2
    threads = load_threads(root, bounds["since"], bounds["until"], ns.project, ns.workers)
    report = summarize(threads, ns.show_paths and not ns.redact, ns.top)
    if report:
        total = report["ALL"]
        total["window_drift"] = window_drift(Path(ns.settings), threads)
        total["startup_changes"] = startup_changes(threads, deny_rules(Path(ns.settings)))
        if windows:
            total["what_if"] = [what_if(threads, w) for w in windows]
        if idle_sizes:
            total["idle_compaction"] = idle_compaction(threads, idle_sizes)
        if caps:
            total["output_caps"] = output_caps(threads, caps)
        total["models"] = model_rows(threads)
        total["loaded_items"] = loaded_items(threads)
        total["quiet_scheduled_turns"] = quiet_turns(threads)
        total["after_compaction"] = after_compaction(threads)
        total["kept_skills"] = kept_skills(threads)
        if ns.files:
            total["costliest_files"] = file_rows(threads, ns.files)
        if ns.sessions > 0:
            total["costliest_sessions"] = session_rows(threads, ns.sessions)
        if ns.by:
            total["periods"] = {"by": ns.by, "rows": periods(threads, ns.by)}
        if saved:
            total["compare"] = {"window": f"{saved.get('since') or 'the start'} to {saved.get('until') or 'the day it was saved'} (saved)",
                                "rows": compare(total, saved["figures"])}
        if ns.save:
            Path(ns.save).write_text(json.dumps({"since": ns.since, "until": ns.until, "figures": {k: total[k] for k in SAVED}},
                                                indent=1) + "\n", encoding="utf-8")
        if before:
            earlier = summarize(load_threads(root, *before, ns.project, ns.workers), False, ns.top)
            if earlier:
                total["compare"] = {"window": ns.compare.replace(":", " to "), "rows": compare(total, earlier["ALL"])}
            else:
                print(f"audit: no sessions between {ns.compare.replace(':', ' and ')}", file=sys.stderr)
    if ns.redact:
        report = redact(report)
    print(json.dumps(report, indent=1) if ns.json else markdown(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
