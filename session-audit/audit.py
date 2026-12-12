"""Audit local Claude Code session logs for avoidable context cost.

Reads ~/.claude/projects/**/*.jsonl (main sessions and their subagents) and reports, per project
and overall: spend, cache hit ratio, startup context and its parts, startup changes and denied tools that
still load, cache rebuilds and their likely causes, compactions, repeated file reads, the largest tool
outputs, shell output by program and tool errors. It reads token counts, tool and program names, sizes
and file paths only; it never prints message text, commands' arguments or file contents.
Standard library only.

    python session-audit/audit.py [--root DIR] [--since DATE] [--until DATE] [--project SUBSTR]
                                  [--json] [--redact] [--show-paths] [--top N] [--settings FILE]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

# Published API prices in dollars per million tokens: (input, output, cache read). Cache writes cost
# 1.25x input (five-minute TTL) or 2x input (one-hour TTL). Verified against Claude Code's own logged
# cost for claude-opus-5-5 (exact); the others are the published list prices. On a subscription these
# are API-equivalent figures, not a bill.
PRICES = {
    "claude-fable-5-2": (8.0, 40.0, 0.20),
    "claude-fable-5-1": (10.0, 50.0, 1.00),
    "claude-opus-5-5": (4.0, 20.0, 0.20),
    "claude-opus-5": (5.0, 25.0, 0.50),
    "claude-opus-4-8": (5.0, 25.0, 0.50),
    "claude-opus-4-7": (5.0, 25.0, 0.50),
    "claude-opus-4-6": (5.0, 25.0, 0.50),
    "claude-sonnet-5-5": (2.0, 10.0, 0.10),
    "claude-sonnet-5": (2.0, 10.0, 0.20),
    "claude-sonnet-4-6": (3.0, 15.0, 0.30),
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
    "claude-haiku-4-5": (1.0, 5.0, 0.10),
}
HAIKU_LONG = {"claude-haiku-5-5": (100_000, 5.0)}  # prompts above this many tokens cost this multiple
FAST_MULTIPLIER = 2.0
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
SUBCOMMAND_PROGRAMS = {"git", "gh", "npm", "npx", "cargo", "dotnet", "docker", "claude"}
STARTUP_CHANGE_MIN_TOKENS = 500  # smaller startup parts that appear or go are not reported
TRANSIENT_PARTS = ("other messages", "environment and git status", "MCP servers still connecting")


# ---------------------------------------------------------------- data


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

    @property
    def prompt(self) -> int:
        return self.input + self.read + self.write5m + self.write1h

    @property
    def written(self) -> int:
        return self.write5m + self.write1h

    @property
    def rates(self) -> dict:
        """Dollars per token for each token class of this request."""
        inp, out, read = PRICES.get(self.model, (0.0, 0.0, 0.0) if self.model == "<synthetic>" else PRICES["claude-opus-5-5"])
        mult = FAST_MULTIPLIER if self.speed == "fast" else 1.0
        limit = HAIKU_LONG.get(self.model)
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


def shell_program(command: str) -> str:
    """Name of the first real program a shell command runs (git and gh with their subcommand).

    Only the program name is kept, never its arguments."""
    for segment in re.split(r"&&|\|\||;|\n", command):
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


def parse_thread(path: Path, kind: str, since: float | None = None, until: float | None = None) -> Thread | None:
    """Parse one transcript, keeping only events timestamped in [since, until)."""
    usage_by_req: dict[str, tuple[dict, dict]] = {}
    order: list[str] = []
    tool_names: dict[str, tuple[str, dict]] = {}
    seen_reads: dict[tuple, int] = {}
    cwd = None
    session = path.stem
    th = Thread(session=session, project="", kind=kind)
    compact_pending = False
    compact_marks: set[str] = set()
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
        if ts is not None and ((since is not None and ts < since) or (until is not None and ts >= until)):
            continue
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
                                   "trigger": meta.get("trigger")})
            compact_pending = True
            seen_reads.clear()  # re-reading after a compaction restores lost context; not waste
        elif t == "assistant":
            msg = ev.get("message") or {}
            u = msg.get("usage")
            rid = ev.get("requestId") or msg.get("id")
            if isinstance(u, dict) and rid:
                if rid not in usage_by_req:
                    order.append(rid)
                    if compact_pending:
                        compact_marks.add(rid)
                        compact_pending = False
                usage_by_req[rid] = (u, {"ts": ts, "model": msg.get("model", "?"), "speed": u.get("speed") or "standard"})
            for c in msg.get("content") or []:
                if isinstance(c, dict) and c.get("type") == "tool_use":
                    name = c.get("name", "?")
                    th.tool_calls[name] += 1
                    tool_names[c.get("id", "")] = (name, c.get("input") or {})
                    if name in EDIT_TOOLS:
                        target = norm_path(str((c.get("input") or {}).get("file_path", "")))
                        for key in [k for k in seen_reads if k[0] == target]:
                            del seen_reads[key]
        elif t == "user":
            msg = ev.get("message") or {}
            content = msg.get("content")
            if not isinstance(content, list):
                continue
            for c in content:
                if not (isinstance(c, dict) and c.get("type") == "tool_result"):
                    continue
                name, inp = tool_names.get(c.get("tool_use_id", ""), ("?", {}))
                size = result_chars(c)
                th.tool_output_chars[name] += size
                th.results.append((len(order), name, size))
                if c.get("is_error"):
                    th.tool_errors[name] += 1
                if size >= BIG_OUTPUT_CHARS:
                    th.big_outputs.append((name, size))
                if name in SHELL_TOOLS:
                    th.shell_output_chars[shell_program(str(inp.get("command", "")))] += size
                if name == "Read" and not c.get("is_error") and inp.get("file_path"):
                    key = (norm_path(str(inp["file_path"])), inp.get("offset"), inp.get("limit"), inp.get("pages"))
                    if key in seen_reads:
                        th.repeated_reads.append((key[0], size))
                    seen_reads[key] = size
    th.project = project_of(cwd, path.parent.name)
    th.started = since is None or (th.first_ts or 0) >= since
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
                                   int(u.get("output_tokens") or 0), rid in compact_marks, meta["speed"]))
    return th if th.requests else None


def find_threads(root: Path) -> list[tuple[Path, str]]:
    out = []
    for p in sorted(root.rglob("*.jsonl")):
        kind = "subagent" if p.parent.name == "subagents" else "main"
        out.append((p, kind))
    return out


# ---------------------------------------------------------------- analysis


def rebuilds(th: Thread) -> list[dict]:
    """Requests after the first that rewrote most of the prompt into cache, with a likely cause."""
    out = []
    ttl = 3600 if any(r.write1h for r in th.requests) else 300
    for prev, r in zip(th.requests, th.requests[1:]):
        if r.written < REBUILD_MIN_TOKENS or r.written < REBUILD_MIN_SHARE * r.prompt:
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
        out.append({"cause": cause, "tokens": r.written, "gap_s": gap,
                    "extra_cost": r.written * (r.write_rate - r.rates["read"])})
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


def carry_costs(th: Thread) -> tuple[float, float, Counter]:
    """Cost of holding context: (startup context, price of 1,000 startup tokens, per-tool outputs).

    A tool output is written to the cache once and then read back on every later request until
    the next compaction drops it. The startup context (system prompt, tool list, CLAUDE.md chain,
    skills, first message) is written once and read by every later request in the thread.
    """
    reqs = th.requests
    if not reqs:
        return 0.0, 0.0, Counter()
    later_reads = [0.0] * (len(reqs) + 1)  # later_reads[i]: read price summed over requests i..end
    for i in range(len(reqs) - 1, -1, -1):
        later_reads[i] = later_reads[i + 1] + reqs[i].rates["read"]
    per_token = reqs[0].write_rate + later_reads[1] if th.started else 0.0
    startup = reqs[0].prompt * per_token
    ends = segments(th)
    by_tool: Counter = Counter()
    for pos, name, chars in th.results:
        if pos >= len(reqs):
            continue
        reads = later_reads[pos + 1] - later_reads[ends[pos]] if ends[pos] > pos + 1 else 0.0
        by_tool[name] += chars / CHARS_PER_TOKEN * (reqs[pos].write_rate + reads)
    return startup, per_token * 1000, by_tool


COMPACT_RESERVE = 33_000  # Claude Code compacts this far below the window (228k at 260k, 367k at 400k)


def what_if(threads: list[Thread], window: int) -> dict:
    """Replay each thread as if auto-compaction used `window`; a rough estimate, not a measurement.

    The simulated context grows by the same tokens as the real one. Past `window - COMPACT_RESERVE`
    it is compacted to the median real post-compaction prompt, which costs an estimated summary
    call plus a cache write of that prompt. Tokens the real request carried beyond the simulated
    context are refunded at the read price, or the write price when the real request rebuilt its
    cache. It assumes the work itself (output, tool calls, re-reads after compaction) is unchanged.
    """
    posts = sorted(r.prompt for t in threads for r in t.requests if r.after_compact)
    post = posts[len(posts) // 2] if posts else 100_000
    trigger = window - COMPACT_RESERVE
    real = simulated = 0.0
    compactions = 0
    for th in threads:
        size = prev = None
        for r in th.requests:
            real += r.cost
            if size is None or r.after_compact:
                size = r.prompt if size is None else min(size, r.prompt)
            else:
                size += max(0, r.prompt - prev)
            prev = r.prompt
            extra = 0.0
            if size > trigger and size > post:
                extra = (size * COMPACT_READ_PASSES * r.rates["read"] + COMPACT_OUTPUT_TOKENS * r.rates["output"]
                         + post * r.write_rate)
                size = post
                compactions += 1
            excess = max(0, r.prompt - size)
            rebuilt = r.written >= REBUILD_MIN_SHARE * r.prompt
            simulated += r.cost + extra - excess * (r.write_rate if rebuilt else r.rates["read"])
    return {"window": window, "change": share(simulated - real, real), "compactions": compactions,
            "post_compaction_prompt": post}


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
        unpriced = sorted({r.model for r in reqs if r.model not in PRICES and r.model != "<synthetic>"})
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
            "repeated_reads": len(rep),
            "repeated_read_tokens": sum(sz for _, sz in rep) // CHARS_PER_TOKEN,
            "tool_output_tokens_by_tool": {k: v // CHARS_PER_TOKEN for k, v in out_chars.most_common(top)},
            "shell_output_tokens_by_program": {k: v // CHARS_PER_TOKEN for k, v in shell.most_common(top)},
            "big_outputs_by_tool": dict(Counter(n for t in ths for n, _ in t.big_outputs).most_common(top)),
            "tool_calls": dict(calls.most_common(top)),
            "tool_errors": {k: f"{v}/{calls[k]}" for k, v in errors.most_common(top)},
            "unpriced_models": unpriced,
        }
        if show_paths:
            row["most_reread_paths"] = dict(Counter(p for p, _ in rep).most_common(top))
        report[name] = row
    return report


def denied(name: str, rules: list[str]) -> bool:
    """True when a bare permissions.deny rule names this tool or its MCP server."""
    return any(name == r or (r.startswith("mcp__") and name.startswith(r + "__")) for r in rules)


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
          f"{num(a['compaction_post_tokens_median'])} after).",
          f"- Repeated file reads (same range, no edit or compaction between): {a['repeated_reads']}, about "
          f"{num(a['repeated_read_tokens'])} tokens.",
          f"- Tool errors (failed/calls): {listing(a['tool_errors'], str)}."]
    if a["unpriced_models"]:
        L.append(f"- Priced at Opus 5.5 rates (no list price here): {', '.join(a['unpriced_models'])}.")
    if a.get("what_if"):
        L.append("- Simulated auto-compact windows (cost change, simulated compactions): " + ", ".join(
            f"{w['window'] // 1000}k {w['change'] * 100:+.0f}% ({w['compactions']})" for w in a["what_if"])
            + f"; compaction resets to about {num(a['what_if'][0]['post_compaction_prompt'])} tokens. Rough: compare rows with each other, not with zero.")
    if a.get("most_reread_paths"):
        L.append(f"- Most re-read paths: {listing(a['most_reread_paths'], str)}.")
    L += ["", "## By project", "",
          "| Project | Sessions | Cost | Hit ratio | Startup median | Over 100k | Rebuilds | Compactions |",
          "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for name, r in sorted(report.items(), key=lambda kv: -kv[1]["cost_usd"]):
        if name == "ALL":
            continue
        over = sum(v or 0 for k, v in r["cost_by_prompt_size"].items() if k in ("100-200k", "200k+"))
        L.append(f"| {name} | {r['sessions']} | ${r['cost_usd']:,.2f} | {pct(r['cache_hit_ratio'])} | "
                 f"{num(r['startup_tokens_median'])} | {pct(over)} | {sum(r['rebuilds'].values())} | {r['compactions']} |")
    L += ["", "A rebuild is a request after the first that wrote at least half its prompt (and 10,000+ tokens) to "
          "cache; its extra cost is the write price minus the warm-cache read price. Tool output tokens are "
          "estimated at four characters per token."]
    return "\n".join(L)


def main(argv: list[str] | None = None) -> int:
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
            bounds[name] = datetime.strptime(value, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp() if value else None
        except ValueError:
            print(f"audit: --{name} must be YYYY-MM-DD", file=sys.stderr)
            return 2
    threads = []
    for path, kind in find_threads(root):
        th = parse_thread(path, kind, bounds["since"], bounds["until"])
        if th is None or not th.requests:
            continue
        if ns.project and ns.project.lower() not in th.project.lower():
            continue
        threads.append(th)
    # Subagent threads belong to the project of their parent session folder.
    by_session = {t.session: t.project for t in threads if t.kind == "main"}
    for t in threads:
        if t.kind == "subagent":
            parent = t.session if t.session in by_session else None
            t.project = by_session.get(parent, t.project)
    report = summarize(threads, ns.show_paths and not ns.redact, ns.top)
    if report:
        report["ALL"]["startup_changes"] = startup_changes(threads, deny_rules(Path(ns.settings)))
    if ns.what_if and report:
        try:
            windows = [int(float(w.lower().rstrip("k")) * (1000 if w.lower().endswith("k") else 1)) for w in ns.what_if.split(",")]
        except ValueError:
            print("audit: --what-if takes token counts such as 200k,260000", file=sys.stderr)
            return 2
        report["ALL"]["what_if"] = [what_if(threads, w) for w in windows]
    if ns.redact:
        report = redact(report)
    print(json.dumps(report, indent=1) if ns.json else markdown(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
