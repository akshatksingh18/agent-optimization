"""Claude Code SessionStart hook: say once when the startup context gains a tool or MCP server.

Every session carries its tool definitions in every request, so a tool that arrives with an app
update or a new connector raises the cost of all later sessions without any notice (an unused
11k-token tool went unnoticed for days, `session-audit.md`). This hook compares the startup tool
list of the newest session with the parts seen at startup over the last 30 days, and shows a
one-line notice when a new part of 500+ tokens appears or a known one grows by 1,000+ tokens, and
when a tool denied in settings is still loaded by a session started after the settings were last
saved (a deny rule does not remove every tool). It also says when recent sessions compact at a size
the configured `autoCompactWindow` does not explain, because a per-model setting can override it
without notice. Each change
is reported once; tools a session loads later (through tool search) are not startup and are ignored.

The notice goes to the user only (a `systemMessage`), not into the model's context. It reads tool
names and sizes only, never message text; any error stays silent. Standard library only.

    settings.json: {"hooks": {"SessionStart": [{"matcher": "startup|clear", "hooks": [{"type":
        "command", "command": "python -I <path>/startup_watch.py", "timeout": 10}]}]}}
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from datetime import datetime
from itertools import islice
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit import (COMPACT_RESERVE, STARTUP_CHANGE_MIN_TOKENS, TOOL_CHARS_PER_TOKEN, deny_rules, denied,  # noqa: E402
                   median, off_window, tool_part)

GROWTH_TOKENS = 1_000
FORGET_DAYS = 30
NEWEST_FILES = 6
TAIL_BYTES = 8_000_000  # how much of each newest file is searched for compactions
WINDOW_MIN_COMPACTIONS = 3
HEAD_BYTES = 200_000  # enough to reach the first dated line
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


def newest(root: Path, skip: str) -> list[Path]:
    """The most recently written sessions except `skip`."""
    files = [p for p in root.glob("*/*.jsonl") if p.stem != skip]
    return sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)[:NEWEST_FILES]


def recent(files: list[Path]) -> list[tuple[float, dict[str, int]]]:
    """Startup tool lists of these sessions, oldest first."""
    return sorted((x for x in (startup_tools(p) for p in files) if x), key=lambda x: x[0])


def started(path: Path) -> float:
    """Time of a transcript's first dated line; 0 if none is near the start."""
    with path.open("rb") as fh:
        found = re.search(rb'"timestamp": ?"([^"]+)"', fh.read(HEAD_BYTES))
    try:
        return datetime.fromisoformat(found[1].decode().replace("Z", "+00:00")).timestamp() if found else 0
    except ValueError:
        return 0


def compaction_sizes(files: list[Path], after: float) -> dict[str, list[int]]:
    """Context sizes at the automatic compactions of sessions started since `after`, by the model in use.

    `after` is when the settings were saved: a session already open then keeps the old window."""
    out: dict[str, list[int]] = {}
    for path in files:
        if path.stat().st_mtime <= after or started(path) <= after:
            continue
        with path.open("rb") as fh:
            fh.seek(max(0, path.stat().st_size - TAIL_BYTES))
            model = None
            for line in fh:
                if b'"compact_boundary"' not in line:
                    found = b'"requestId"' in line and re.search(rb'"model": ?"(claude-[^"]+)"', line)
                    model = found[1].decode() if found else model
                    continue
                try:
                    ev = json.loads(line)
                    ts = datetime.fromisoformat(str(ev["timestamp"]).replace("Z", "+00:00")).timestamp()
                    meta = ev["compactMetadata"]
                    if model and ts > after and ev.get("subtype") == "compact_boundary" and meta["trigger"] == "auto":
                        out.setdefault(model, []).append(int(meta["preTokens"]))
                except (ValueError, KeyError, TypeError):
                    continue
    return out


def window_notes(files: list[Path], settings_saved: float, warned: dict, now: float) -> list[str]:
    """A note for each model that does not compact at its configured window; marks them in `warned`."""
    try:
        data = json.loads(SETTINGS.read_text(encoding="utf-8-sig"))
        found = {m: s for m, s in compaction_sizes(files, settings_saved).items() if len(s) >= WINDOW_MIN_COMPACTIONS}
        off = {m: (off_window(data, m, s), s) for m, s in found.items()}
    except (OSError, ValueError, AttributeError):
        return []
    notes = []
    for model, (window, sizes) in sorted(off.items()):
        key = f"{model} {window}"
        if window and key not in warned:
            warned[key] = now
            notes.append(f"{model} compacts at about {k(round(median(sizes)))} tokens, not the {k(window - COMPACT_RESERVE)} that the "
                         f"{k(window)} autoCompactWindow in settings should give")
    return notes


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
    files = newest(root, str(hook.get("session_id") or ""))
    lists = recent(files)
    try:
        state = json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    lists = [x for x in lists if x[0] > state.get("checked", 0)]
    fresh = lambda seen: now - seen <= FORGET_DAYS * 86400
    known = {p: v for p, v in (state.get("parts") or {}).items() if fresh(v.get("seen", 0))}
    warned = {n: t for n, t in (state.get("denied_warned") or {}).items() if fresh(t)}
    first_run = not state.get("checked")
    try:  # a session that started before the last settings change does not show its deny rules
        settings_saved = SETTINGS.stat().st_mtime
    except OSError:
        settings_saved = 0
    window_warned = {n: t for n, t in (state.get("window_warned") or {}).items() if fresh(t)}
    off = window_notes(files, settings_saved, window_warned, now)
    if not lists and not off:
        return None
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
    STATE.write_text(json.dumps({"checked": lists[-1][0] if lists else state.get("checked", 0), "parts": known,
                                 "denied_warned": warned, "window_warned": window_warned}), encoding="utf-8")
    window = "Compact window not applied: " + "; ".join(off) + "." if off else ""
    if not notes:
        return window or None
    return (window + " " if window else "") + ("Startup context changed: " + "; ".join(notes) + ". Every new session carries these in every "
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
