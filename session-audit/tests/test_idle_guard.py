import contextlib
import io
import json
import sys
import tempfile
import unittest
import unittest.mock
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import idle_guard  # noqa: E402

SECRET = "PRIVATE-NOTE-7f3a"
T0 = datetime(2026, 12, 1, 10, tzinfo=timezone.utc).timestamp()


def record(minute, prompt, w1h=0, w5m=0, model="claude-opus-5-5", rid=None, sidechain=False):
    usage = {"input_tokens": 2, "cache_read_input_tokens": prompt - 2 - w1h - w5m,
             "cache_creation_input_tokens": w1h + w5m,
             "cache_creation": {"ephemeral_1h_input_tokens": w1h, "ephemeral_5m_input_tokens": w5m}}
    stamp = datetime.fromtimestamp(T0 + minute * 60, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    return json.dumps({"type": "assistant", "timestamp": stamp, "requestId": rid or f"r{minute}", "isSidechain": sidechain,
                       "message": {"model": model, "usage": usage, "content": [{"type": "text", "text": SECRET}]}})


class GuardTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self._state = idle_guard.STATE
        idle_guard.STATE = self.dir / "state" / "guard.json"
        self.transcript = self.dir / "s.jsonl"

    def tearDown(self):
        idle_guard.STATE = self._state
        self._tmp.cleanup()

    def write(self, *records):
        lines = [json.dumps({"type": "user", "message": {"content": SECRET}})] + list(records)
        self.transcript.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def decide(self, minutes_later, prompt="carry on", session="s"):
        hook = {"session_id": session, "transcript_path": str(self.transcript), "prompt": prompt}
        return idle_guard.decide(hook, now=T0 + minutes_later * 60)

    def test_pauses_once_after_idle_large_session(self):
        self.write(record(0, 150_000, w1h=150_000), record(5, 200_000, w1h=2_000))
        self.assertIsNone(self.decide(50))                 # within the hour
        reason = self.decide(130)
        self.assertIn("about 200k tokens", reason)
        self.assertIn("idle 2h 05m", reason)
        self.assertIn("$1.60", reason)                     # 200k tokens at the 1h write price, $8/M
        self.assertNotIn(SECRET, reason)
        self.assertIsNone(self.decide(131))                # the resend goes through
        self.write(record(0, 150_000, w1h=150_000), record(5, 200_000, w1h=2_000), record(132, 201_000, w1h=201_000))
        self.assertIsNone(self.decide(140))
        self.assertIsNotNone(self.decide(200))             # a new gap pauses again

    def test_small_sessions_commands_and_events_pass(self):
        self.write(record(0, 60_000, w1h=60_000))
        self.assertIsNone(self.decide(300))                # below the size threshold
        self.write(record(0, 150_000, w1h=150_000))
        self.assertIsNone(self.decide(300, prompt="/clear"))
        self.assertIsNone(self.decide(300, prompt="  <task-notification>done</task-notification>"))
        self.assertIsNotNone(self.decide(300))

    def test_five_minute_ttl_and_sidechains(self):
        self.write(record(0, 120_000, w5m=120_000), record(1, 120_500, w5m=500))
        self.assertIsNone(self.decide(5))
        self.assertIn("past its 5 min prompt cache", self.decide(7))
        # A subagent's later request does not count as activity in the main session.
        self.write(record(0, 120_000, w5m=120_000), record(30, 9_000, w5m=9_000, sidechain=True))
        self.assertIsNotNone(self.decide(20, session="other"))

    def test_fails_open(self):
        self.assertIsNone(idle_guard.decide({"prompt": "hi", "transcript_path": str(self.dir / "missing.jsonl")}))
        self.transcript.write_text("not json\n", encoding="utf-8")
        self.assertIsNone(self.decide(500))
        for stdin in ("not json", json.dumps({"transcript_path": 5})):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), unittest.mock.patch("sys.stdin", io.StringIO(stdin)):
                self.assertEqual(idle_guard.main(), 0)
            self.assertEqual(out.getvalue(), "")

    def test_main_prints_block_decision(self):
        self.write(record(0, 150_000, w1h=150_000))
        hook = {"session_id": "s", "transcript_path": str(self.transcript), "prompt": "go"}
        out = io.StringIO()
        with contextlib.redirect_stdout(out), unittest.mock.patch("sys.stdin", io.StringIO(json.dumps(hook))):
            self.assertEqual(idle_guard.main(), 0)
        decision = json.loads(out.getvalue())
        self.assertEqual(decision["decision"], "block")
        self.assertIn("send the message again", decision["reason"])


if __name__ == "__main__":
    unittest.main()
