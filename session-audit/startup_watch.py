"""Claude Code SessionStart hook: say once when the startup context gains a tool or MCP server.

Every session carries its tool definitions in every request, so a tool that arrives with an app
update or a new connector raises the cost of all later sessions without any notice (an unused
11k-token tool went unnoticed for days, `session-audit.md`). This hook compares the startup tool
list of the newest session with the parts seen at startup over the last 30 days, and shows a
one-line notice when a new part of 500+ tokens appears or a known one grows by 1,000+ tokens, and
when a tool denied in settings is still loaded by a session started after the settings were last
saved (a deny rule does not remove every tool). Each change
is reported once; tools a session loads later (through tool search) are not startup and are ignored.

The notice goes to the user only (a `systemMessage`), not into the model's context. It reads tool
names and sizes only, never message text; any error stays silent. Standard library only.

    settings.json: {"hooks": {"SessionStart": [{"matcher": "startup|clear", "hooks": [{"type":
        "command", "command": "python -I <path>/startup_watch.py", "timeout": 10}]}]}}
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime
from itertools import islice
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit import STARTUP_CHANGE_MIN_TOKENS, TOOL_CHARS_PER_TOKEN, deny_rules, denied, tool_part  # noqa: E402

GROWTH_TOKENS = 1_000
FORGET_DAYS = 30
NEWEST_FILES = 6
HEAD_LINES = 2_000  # the startup tool list comes before the first reply, within ~300 records
STATE = Path(os.environ.get("STARTUP_WATCH_STATE") or Path.home() / ".claude" / "state" / "startup-watch.json")
SETTINGS = Path.home() / ".claude" / "settings.json"


def startup_tools(transcript: Path) -> tuple[float, dict[str, int]] | None:
    """A session's startup tool list, logged before its first reply: (time, tool name -> characters)."""
    with transcript.open(encoding="utf-8", errors="replace") as fh:
        for line in islice(fh, HEAD_LINES):
            if '"api-request-shape"' not in line:
                if '"type": "assistant"' in line or '"type":"assistant"' in line:
                    return None  # replied before any logged tool list
                continue
            try:
                ev = json.loads(line)
                ts = datetime.fromisoformat(str(ev["timestamp"]).replace("Z", "+00:00")).timestamp()
                tools = ev["shape"]["tools"]
            except (ValueError, KeyError, TypeError):
                continue
            if ev.get("type") == "api-request-shape" and isinstance(tools, list):
                return ts, {str(t.get("name", "?")): len(json.dumps(t)) for t in tools if isinstance(t, dict)}
    return None


def recent(root: Path, skip: str) -> list[tuple[float, dict[str, int]]]:
    """Startup tool lists of the most recently written sessions except `skip`, oldest first."""
    files = [p for p in root.glob("*/*.jsonl") if p.stem != skip]
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return sorted((x for x in (startup_tools(p) for p in files[:NEWEST_FILES]) if x), key=lambda x: x[0])


def parts(tools: dict[str, int]) -> dict[str, int]:
    """Tokens per startup part: a built-in tool, or all of one MCP server's tools."""
    out: dict[str, float] = {}
    for name, chars in tools.items():
        out[tool_part(name)] = out.get(tool_part(name), 0) + chars / TOOL_CHARS_PER_TOKEN
    return {k: round(v) for k, v in out.items()}


def label(part: str) -> str:
    return part.replace("MCP tools: ", "MCP server ").replace("tool: ", "")


def k(tokens: int) -> str:
    return f"{tokens / 1000:.1f}k"


def check(hook: dict, now: float | None = None) -> str | None:
    """The notice to show, or None. Remembers what it has seen either way; the first run, with nothing
    remembered, records recent sessions' tools and reports only denied tools still loaded."""
    now = time.time() if now is None else now
    path = hook.get("transcript_path")
    root = Path(path).parent.parent if path else Path.home() / ".claude" / "projects"
    lists = recent(root, str(hook.get("session_id") or ""))
    try:
        state = json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    lists = [x for x in lists if x[0] > state.get("checked", 0)]
    if not lists:
        return None
    fresh = lambda seen: now - seen <= FORGET_DAYS * 86400
    known = {p: v for p, v in (state.get("parts") or {}).items() if fresh(v.get("seen", 0))}
    warned = {n: t for n, t in (state.get("denied_warned") or {}).items() if fresh(t)}
    first_run = not state.get("checked")
    try:  # a session that started before the last settings change does not show its deny rules
        settings_saved = SETTINGS.stat().st_mtime
    except OSError:
        settings_saved = 0
    added, grown, sent = {}, {}, {}
    for i, (ts, tools) in enumerate(lists):  # each session started since the last check, oldest first
        current = parts(tools)
        if not first_run:
            for p, t in current.items():
                if p not in known and t >= STARTUP_CHANGE_MIN_TOKENS:
                    added[p] = t
                elif p in known and t - known[p]["tokens"] >= GROWTH_TOKENS:
                    grown[p] = t - known[p]["tokens"]
        if (not first_run or i == len(lists) - 1) and ts > settings_saved:  # the first run reports only these
            sent.update({n: c for n, c in tools.items() if denied(n, deny_rules(SETTINGS)) and n not in warned})
        for p, t in current.items():
            known[p] = {"tokens": max(t, known.get(p, {}).get("tokens", 0)), "seen": now}
    notes = []
    if added:
        notes.append("new " + ", ".join(f"{label(p)} ({k(t)} tokens)" for p, t in sorted(added.items())))
    if grown:
        notes.append("larger " + ", ".join(f"{label(p)} (+{k(t)})" for p, t in sorted(grown.items())))
    if sent:
        notes.append(f"denied in settings but still loaded: {', '.join(sorted(sent))} "
                     f"({k(round(sum(sent.values()) / TOOL_CHARS_PER_TOKEN))} tokens; the deny rule does not remove them)")
        warned.update({n: now for n in sent})
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps({"checked": lists[-1][0], "parts": known, "denied_warned": warned}), encoding="utf-8")
    if not notes:
        return None
    return ("Startup context changed: " + "; ".join(notes) + ". Every new session carries these in every "
            "request; run session-audit/audit.py for details.")


def main() -> int:
    try:
        notice = check(json.loads(sys.stdin.read() or "{}"))
    except Exception:  # a check must never get in the way of starting a session
        return 0
    if notice:
        print(json.dumps({"systemMessage": notice}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
