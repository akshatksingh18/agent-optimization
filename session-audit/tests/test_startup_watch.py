import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
import unittest.mock
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import startup_watch  # noqa: E402

SECRET = "PRIVATE-NOTE-7f3a"
T0 = datetime(2026, 12, 1, 10, tzinfo=timezone.utc).timestamp()
DAY = 86400


def tool(name, tokens):
    """A tool definition about `tokens` long."""
    base = len(json.dumps({"name": name, "description": ""}))
    return {"name": name, "description": "d" * round(tokens * startup_watch.TOOL_CHARS_PER_TOKEN - base)}


class WatchTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "projects"
        self.patches = [unittest.mock.patch.object(startup_watch, "STATE", Path(self._tmp.name) / "state" / "watch.json"),
                        unittest.mock.patch.object(startup_watch, "SETTINGS", Path(self._tmp.name) / "settings.json")]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self._tmp.cleanup()

    def session(self, name, day, tools, project="C--work-demo"):
        """A transcript whose newest logged tool list is `tools`, written `day` days after T0."""
        folder = self.root / project
        folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.fromtimestamp(T0 + day * DAY, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        lines = [{"type": "user", "timestamp": stamp, "message": {"content": SECRET}},
                 {"type": "api-request-shape", "timestamp": stamp, "shape": {"tools": tools, "system": [SECRET]}},
                 {"type": "assistant", "timestamp": stamp, "message": {"content": [{"type": "text", "text": SECRET}]}}]
        (folder / f"{name}.jsonl").write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")

    def check(self, day, current="now"):
        hook = {"session_id": current, "transcript_path": str(self.root / "C--work-demo" / f"{current}.jsonl")}
        return startup_watch.check(hook, now=T0 + day * DAY + 60)

    def test_reports_each_new_or_larger_part_once(self):
        self.session("a", 0, [tool("Read", 800), tool("mcp__browser__click", 2_000)])
        self.assertIsNone(self.check(0))  # first run only records
        self.session("b", 1, [tool("Read", 800), tool("mcp__browser__click", 2_000), tool("mcp__browser__type", 1_500),
                              tool("Artifact", 11_000), tool("mcp__docs__x", 300), tool("mcp__fresh__a", 400),
                              tool("mcp__fresh__b", 400)])
        notice = self.check(1)
        self.assertIn("new MCP server fresh (0.8k tokens), Artifact (11.0k tokens)", notice)
        self.assertIn("larger MCP server browser (+1.5k)", notice)
        self.assertNotIn("docs", notice)  # under 500 tokens
        self.assertNotIn(SECRET, notice)
        self.assertIsNone(self.check(1))  # same tool list: already reported
        self.session("c", 2, [tool("Read", 800)])  # parts that go are not reported
        self.assertIsNone(self.check(2))
        self.session("d", 3, [tool("Read", 800), tool("Artifact", 11_000)])
        self.assertIsNone(self.check(3))  # seen within 30 days

    def test_forgets_parts_after_thirty_days(self):
        self.session("a", 0, [tool("Read", 800), tool("Artifact", 11_000)])
        self.check(0)
        self.session("b", 40, [tool("Read", 800), tool("Artifact", 11_000)])
        self.assertIn("new Artifact", self.check(40))

    def test_denied_tools_still_loaded(self):
        startup_watch.SETTINGS.write_text(json.dumps({"permissions": {"deny": ["SuggestSkills", "mcp__viz", "Read(./x)"]}}))
        os.utime(startup_watch.SETTINGS, (T0 - DAY, T0 - DAY))
        self.session("a", 0, [tool("Read", 800), tool("SuggestSkills", 700), tool("mcp__viz__show", 600)])
        notice = self.check(0)
        self.assertEqual(notice.count("denied in settings but still loaded: SuggestSkills, mcp__viz__show (1.3k tokens"), 1)
        self.session("b", 1, [tool("Read", 800), tool("SuggestSkills", 700), tool("mcp__viz__show", 600)])
        self.assertIsNone(self.check(1))  # reported once

    def test_denied_ignores_sessions_started_before_settings_saved(self):
        startup_watch.SETTINGS.write_text(json.dumps({"permissions": {"deny": ["Artifact"]}}))
        os.utime(startup_watch.SETTINGS, (T0 + 1.5 * DAY, T0 + 1.5 * DAY))
        self.session("a", 1, [tool("Read", 800), tool("Artifact", 11_000)])
        self.assertIsNone(self.check(1))  # started before the deny rule was saved
        self.session("b", 2, [tool("Read", 800), tool("Artifact", 11_000)])
        self.assertIn("still loaded: Artifact", self.check(2))

    def test_uses_newest_list_and_skips_current_session(self):
        self.session("a", 0, [tool("Read", 800)])
        self.check(0)
        self.session("now", 2, [tool("Huge", 50_000)])  # the session starting now: its list is old or absent
        self.session("b", 1, [tool("Read", 800), tool("Bash", 1_500)], project="C--other")
        self.assertIn("new Bash", self.check(2))

    def compactions(self, name, day, sizes, model="claude-opus-5-6", trigger="auto"):
        """Append compactions to a session, each after a reply from `model`."""
        stamp = datetime.fromtimestamp(T0 + day * DAY, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        with (self.root / "C--work-demo" / f"{name}.jsonl").open("a", encoding="utf-8") as fh:
            for size in sizes:
                fh.write(json.dumps({"type": "assistant", "requestId": "r", "timestamp": stamp, "message": {"model": model}}) + "\n")
                fh.write(json.dumps({"type": "system", "subtype": "compact_boundary", "timestamp": stamp, "content": SECRET,
                                     "compactMetadata": {"trigger": trigger, "preTokens": size}}) + "\n")

    def settings(self, body, day):
        startup_watch.SETTINGS.write_text(json.dumps(body), encoding="utf-8")
        os.utime(startup_watch.SETTINGS, (T0 + day * DAY,) * 2)

    def test_compact_window_not_applied(self):
        self.settings({"autoCompactWindow": 260_000}, -1)
        self.session("a", 0, [tool("Bash", 4_000)])
        self.compactions("a", 0.1, [366_000, 367_000])
        self.assertIsNone(self.check(1))                              # too few to judge
        self.compactions("a", 0.2, [368_000])
        notice = self.check(2)                                        # reported although no new session started
        self.assertIn("claude-opus-5-6 compacts at about 367.0k tokens, not the 227.0k", notice)
        self.assertNotIn(SECRET, notice)
        self.assertNotIn("Startup context changed", notice)
        self.assertIsNone(self.check(3))                              # once
        self.settings({"autoCompactWindow": 300_000}, 4)              # compactions before the change do not count
        self.assertIsNone(self.check(5))
        self.compactions("a", 5, [368_000] * 4)                       # nor later ones in a session opened before it
        self.assertIsNone(self.check(6))
        self.session("b", 5, [tool("Bash", 4_000)])
        self.compactions("b", 5.1, [368_000] * 3)
        self.assertIn("not the 267.0k", self.check(6))

    def test_compact_window_applied(self):
        self.settings({"autoCompactWindow": 260_000, "modelSettings": {"claude-sonnet-5-6": {"autoCompactWindow": "auto"}}}, -1)
        self.session("a", 0, [tool("Bash", 4_000)])
        self.compactions("a", 0.1, [228_000, 229_000, 231_000])
        self.compactions("a", 0.1, [100_000] * 3, trigger="manual")
        self.compactions("a", 0.1, [367_000] * 3, model="claude-sonnet-5-6")
        self.assertIsNone(self.check(1))

    def test_fails_silently(self):
        self.assertIsNone(self.check(0))  # no transcripts
        (self.root / "C--work-demo").mkdir(parents=True)
        (self.root / "C--work-demo" / "x.jsonl").write_text('{"type": "api-request-shape", "timestamp": "bad"\nnot json\n')
        self.assertIsNone(self.check(0))
        startup_watch.STATE.parent.mkdir(parents=True)
        startup_watch.STATE.write_text("not json")
        self.session("a", 0, [tool("Read", 800)])
        self.assertIsNone(self.check(0))
        out = io.StringIO()
        with contextlib.redirect_stdout(out), unittest.mock.patch.object(sys, "stdin", io.StringIO("not json")):
            self.assertEqual(startup_watch.main(), 0)
        self.assertEqual(out.getvalue(), "")

    def test_main_prints_system_message(self):
        self.session("a", 0, [tool("Read", 800)])
        self.check(0)
        self.session("b", 1, [tool("Read", 800), tool("Artifact", 11_000)])
        hook = json.dumps({"session_id": "now", "transcript_path": str(self.root / "C--work-demo" / "now.jsonl")})
        out = io.StringIO()
        with contextlib.redirect_stdout(out), unittest.mock.patch.object(sys, "stdin", io.StringIO(hook)):
            self.assertEqual(startup_watch.main(), 0)
        self.assertEqual(list(json.loads(out.getvalue())), ["systemMessage"])


if __name__ == "__main__":
    unittest.main()
