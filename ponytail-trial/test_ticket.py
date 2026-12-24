"""Hidden acceptance tests for TICKET.md. Run with TRIAL_REPO=<repo root>. The trial arms never see them."""
import csv
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(os.environ["TRIAL_REPO"]).resolve()
AUDIT = REPO / "session-audit" / "audit.py"


def request(day, n, out):
    usage = {"input_tokens": 2, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 50_000,
             "cache_creation": {"ephemeral_1h_input_tokens": 50_000, "ephemeral_5m_input_tokens": 0},
             "output_tokens": out, "speed": "standard"}
    return json.dumps({"type": "assistant", "sessionId": "s1", "cwd": "C:/work/demo", "requestId": f"q{n}",
                       "timestamp": f"2026-12-{day:02d}T10:00:00Z",
                       "message": {"id": f"m{n}", "model": "claude-opus-5-5", "usage": usage,
                                   "content": [{"type": "text", "text": "x"}]}})


class TicketTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        folder = self.tmp / "logs" / "C--work-demo"
        folder.mkdir(parents=True)
        lines = [request(d, i, 100 * (i + 1)) for i, d in enumerate((1, 1, 2, 9))]
        (folder / "s1.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")

    def audit(self, *args):
        return subprocess.run([sys.executable, "-B", str(AUDIT), "--root", str(self.tmp / "logs"), *args],
                              capture_output=True, text=True, encoding="utf-8", timeout=60)

    def table(self, by, *extra):
        out = self.tmp / "out.csv"
        done = self.audit("--by", by, "--csv", str(out), *extra)
        self.assertEqual(done.returncode, 0, done.stderr)
        with out.open(encoding="utf-8-sig", newline="") as fh:
            return list(csv.reader(fh)), done

    def test_one_row_per_day(self):
        rows, _ = self.table("day")
        self.assertEqual([r[0][:10] for r in rows[1:]], ["2026-12-01", "2026-12-02", "2026-12-09"])

    def test_one_row_per_week(self):
        rows, _ = self.table("week")
        self.assertEqual(len(rows), 3)

    def test_header_and_width(self):
        rows, _ = self.table("day")
        self.assertGreaterEqual(len(rows[0]), 5)
        self.assertEqual({len(r) for r in rows}, {len(rows[0])})
        self.assertFalse(any(c.replace(".", "").isdigit() for c in rows[0]))

    def test_figures_match_the_report(self):
        rows, done = self.table("day", "--json")
        for want, got in zip(json.loads(done.stdout)["ALL"]["periods"]["rows"], rows[1:], strict=True):
            self.assertIn(str(want["requests"]), got)
            self.assertIn(want["cost_usd"], [float(c) for c in got if c.replace(".", "", 1).isdigit()])

    def test_no_blank_lines(self):
        self.table("day")
        self.assertNotIn(b"\r\r\n", (self.tmp / "out.csv").read_bytes())
        self.assertNotIn(b"\n\r\n", (self.tmp / "out.csv").read_bytes())

    def test_report_still_printed(self):
        _, done = self.table("day")
        self.assertIn("2026-12-01", done.stdout)

    def test_without_by_is_an_error(self):
        out = self.tmp / "out.csv"
        done = self.audit("--csv", str(out))
        self.assertNotEqual(done.returncode, 0)
        self.assertNotIn("Traceback", done.stderr)
        self.assertIn("--by", done.stderr)
        self.assertFalse(out.exists())

    def test_without_csv_nothing_changes(self):
        before = set(self.tmp.iterdir())
        self.assertEqual(self.audit("--by", "day").returncode, 0)
        self.assertEqual(set(self.tmp.iterdir()), before)

    def test_repository_suite_passes(self):
        done = subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", "session-audit/tests"],
                              cwd=REPO, capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])


if __name__ == "__main__":
    unittest.main()
