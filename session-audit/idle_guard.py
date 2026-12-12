"""Claude Code UserPromptSubmit hook: pause once before resuming a large session whose cache expired.

After an idle gap longer than the prompt cache's lifetime (one hour when the session writes one-hour
cache entries, else five minutes), the next request writes the whole context to cache again. For a
large session that costs more than starting fresh (`session-audit.md`). This hook blocks the first
prompt after such a gap with a short explanation; sending the same message again goes through.

It never blocks slash commands (`/clear`, `/compact`, `/loop` wake-ups) or prompts that start with a
tag (app events, subagent and session reports), and any error lets the prompt through. It reads only
token counts and timestamps from the transcript's tail. Standard library only.

    settings.json: {"hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command",
        "command": "python -I <path>/idle_guard.py", "timeout": 10}]}]}}
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit import PRICES  # noqa: E402

MIN_TOKENS = int(os.environ.get("IDLE_GUARD_MIN_TOKENS", "100000"))
TAIL_BYTES = 8 * 1024 * 1024
STATE = Path(os.environ.get("IDLE_GUARD_STATE") or Path.home() / ".claude" / "state" / "idle-guard.json")
KEEP_SESSIONS = 200


def last_request(transcript: Path) -> dict | None:
    """The newest logged API request: its time, prompt size, model and cache lifetime."""
    with transcript.open("rb") as fh:
        fh.seek(0, os.SEEK_END)
        size = fh.tell()
        fh.seek(max(0, size - TAIL_BYTES))
        tail = fh.read().decode("utf-8", errors="replace").splitlines()
    found, hour_ttl = None, False
    for line in reversed(tail):
        if '"usage"' not in line:
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        msg = ev.get("message") if isinstance(ev, dict) else None
        usage = msg.get("usage") if isinstance(msg, dict) else None
        if ev.get("type") != "assistant" or not isinstance(usage, dict) or ev.get("isSidechain"):
            continue
        cc = usage.get("cache_creation") or {}
        hour_ttl = hour_ttl or bool(cc.get("ephemeral_1h_input_tokens"))
        if found is None:
            try:
                ts = datetime.fromisoformat(str(ev.get("timestamp")).replace("Z", "+00:00")).timestamp()
            except ValueError:
                return None
            found = {"ts": ts, "id": ev.get("requestId") or msg.get("id") or str(ts),
                     "model": msg.get("model", ""),
                     "prompt": sum(int(usage.get(k) or 0) for k in
                                   ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))}
        if hour_ttl:
            break
    if found:
        found["ttl"] = 3600 if hour_ttl else 300
    return found


def load_state() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_state(state: dict) -> None:
    items = sorted(state.items(), key=lambda kv: kv[1].get("at", 0))[-KEEP_SESSIONS:]
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(dict(items)), encoding="utf-8")


def duration(seconds: float) -> str:
    minutes = int(seconds // 60)
    return f"{minutes // 60}h {minutes % 60:02d}m" if minutes >= 60 else f"{minutes} min"


def decide(hook: dict, now: float | None = None) -> str | None:
    """The block reason, or None to let the prompt through."""
    prompt = str(hook.get("prompt") or "").lstrip()
    if prompt.startswith(("/", "<")):
        return None
    path = hook.get("transcript_path")
    if not path or not Path(path).is_file():
        return None
    last = last_request(Path(path))
    now = time.time() if now is None else now
    if not last or last["prompt"] < MIN_TOKENS or now - last["ts"] <= last["ttl"]:
        return None
    session = str(hook.get("session_id") or path)
    state = load_state()
    if state.get(session, {}).get("request") == last["id"]:
        return None  # already paused once for this gap: the resend goes through
    state[session] = {"request": last["id"], "at": now}
    save_state(state)
    inp = PRICES.get(last["model"], PRICES["claude-opus-5-5"])[0]
    rewrite = last["prompt"] * (2.0 if last["ttl"] == 3600 else 1.25) * inp / 1e6
    return (f"Paused once: this session holds about {last['prompt'] // 1000}k tokens and has been idle "
            f"{duration(now - last['ts'])}, past its {duration(last['ttl'])} prompt cache. Continuing writes "
            f"the whole context to cache again (about ${rewrite:.2f} at API prices; on a subscription it "
            f"counts against usage limits). To save that, start a new session from the owning docs or a "
            f"hand-over note. To continue here anyway, send the message again.")


def main() -> int:
    try:
        reason = decide(json.loads(sys.stdin.read() or "{}"))
    except Exception:  # never stand between the user and their session
        return 0
    if reason:
        print(json.dumps({"decision": "block", "reason": reason}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
