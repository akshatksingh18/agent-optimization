import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import trial  # noqa: E402

FAKE = [sys.executable, str(HERE / "fake_claude.py")]


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.calls = self.tmp / "calls.jsonl"
        self._env = dict(os.environ)
        os.environ["FAKE_CALLS"] = str(self.calls)
        os.environ.setdefault("GIT_CONFIG_NOSYSTEM", "1")

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._env)
        self._tmp.cleanup()

    def spec(self, **over):
        spec = {
            "name": "t", "out_dir": str(self.tmp / "out"), "claude_cmd": FAKE, "model": "m",
            "budget_usd": 1, "prompt": "do it", "reps": 2, "done": "commit",
            "workspace": {"scaffold": {"TASK.md": {"text": "task\n"}, "src/a.txt": "{spec_dir}/seed.txt"}},
            "arms": {"A": {"args": ["--x"]}, "B": {"args": ["--plugin-dir", "{spec_dir}/plug"], "env": {"ARM": "b"}}},
        }
        spec.update(over)
        (self.tmp / "seed.txt").write_text("seed\n", encoding="utf-8")
        path = self.tmp / "spec.json"
        path.write_text(json.dumps(spec), encoding="utf-8")
        return path

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = trial.main(list(args))
        return rc, out.getvalue(), err.getvalue()

    def invocations(self):
        return [json.loads(l) for l in self.calls.read_text(encoding="utf-8").splitlines()] if self.calls.exists() else []


class SpecTests(Base):
    def test_out_dir_inside_repo_refused(self):
        repo_out = str(HERE / "out-should-not-exist")
        rc, _, err = self.run_cli("run", str(self.write_in_repo_spec(repo_out)))
        self.assertEqual(rc, 2)
        self.assertIn("inside the repository", err)

    def write_in_repo_spec(self, out_dir):
        path = self.tmp / "inrepo.json"
        spec = json.loads(self.spec().read_text(encoding="utf-8"))
        spec["out_dir"] = out_dir
        path.write_text(json.dumps(spec), encoding="utf-8")
        # load_spec checks the repo containing the spec, so place a copy inside this repository.
        target = HERE / "_tmp_spec.json"
        target.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
        self.addCleanup(target.unlink)
        return target

    def test_missing_fields(self):
        p = self.tmp / "bad.json"
        p.write_text(json.dumps({"name": "x"}), encoding="utf-8")
        self.assertEqual(self.run_cli("summary", str(p))[0], 2)

    def test_scaffold_escape_refused(self):
        spec = self.spec(workspace={"scaffold": {"../evil.txt": {"text": "x"}}}, reps=1)
        os.environ["FAKE_MODE"] = "ok"
        rc, _, err = self.run_cli("run", str(spec), "--arm", "A")
        self.assertEqual(rc, 2)
        self.assertIn("escapes", err)
        self.assertFalse((self.tmp / "out" / "evil.txt").exists())

    def test_dry_run_plans_interleaved(self):
        rc, out, _ = self.run_cli("run", str(self.spec()), "--dry-run")
        self.assertEqual(rc, 0)
        order = [l.split()[0] + l.split()[2] for l in out.splitlines()]
        self.assertEqual(order, ["A1", "B1", "A2", "B2"])
        b_args = json.loads(out.splitlines()[1].split(" ", 3)[3])
        self.assertEqual(Path(b_args[b_args.index("--plugin-dir") + 1]), self.tmp / "plug")
        self.assertEqual(self.invocations(), [])


class RunTests(Base):
    def test_ok_run_and_metrics(self):
        os.environ["FAKE_MODE"] = "ok"
        rc, out, _ = self.run_cli("run", str(self.spec(reps=1)), "--arm", "B")
        self.assertEqual(rc, 0)
        log = json.loads((self.tmp / "out" / "B-t1-r1" / "log.json").read_text(encoding="utf-8"))
        self.assertEqual((log["status"], log["cost"], log["turns"], log["nudges"]), ("ok", 0.25, 3, 0))
        self.assertEqual(log["tools"], {"Read": 1, "Skill:demo:plan": 1, "Bash": 1})
        repo = self.tmp / "out" / "B-t1-r1" / "repo"
        self.assertEqual((repo / "src" / "a.txt").read_text(encoding="utf-8"), "seed\n")
        argv = self.invocations()[0]
        self.assertIn("--session-id", argv)
        self.assertEqual(Path(argv[argv.index("--plugin-dir") + 1]), self.tmp / "plug")
        self.assertEqual(argv[argv.index("--max-budget-usd") + 1], "1")

    def test_nudge_then_done(self):
        os.environ["FAKE_MODE"] = "ask"
        self.run_cli("run", str(self.spec(reps=1)), "--arm", "A")
        log = json.loads((self.tmp / "out" / "A-t1-r1" / "log.json").read_text(encoding="utf-8"))
        self.assertEqual((log["status"], log["nudges"], log["cost"]), ("ok", 1, 0.5))
        calls = self.invocations()
        self.assertIn("--resume", calls[1])
        self.assertEqual(calls[0][calls[0].index("--session-id") + 1], calls[1][calls[1].index("--resume") + 1])

    def test_never_done_is_failed_after_max_nudges(self):
        os.environ["FAKE_MODE"] = "never"
        self.run_cli("run", str(self.spec(reps=1, max_nudges=1)), "--arm", "A")
        log = json.loads((self.tmp / "out" / "A-t1-r1" / "log.json").read_text(encoding="utf-8"))
        self.assertEqual((log["status"], len(log["invocations"])), ("failed", 2))

    def test_usage_limit_aborts_and_rerun(self):
        spec = self.spec(reps=1)
        os.environ["FAKE_MODE"] = "limit"
        rc, _, err = self.run_cli("run", str(spec))
        self.assertEqual(rc, 5)
        self.assertIn("usage limit", err)
        self.assertEqual(len(self.invocations()), 1)  # stops before the next run
        log = json.loads((self.tmp / "out" / "A-t1-r1" / "log.json").read_text(encoding="utf-8"))
        self.assertEqual(log["status"], "aborted")
        os.environ["FAKE_MODE"] = "ok"
        self.run_cli("run", str(spec), "--arm", "A")  # without the flag: skipped
        self.assertEqual(len(self.invocations()), 1)
        self.run_cli("run", str(spec), "--arm", "A", "--rerun-aborted")
        log = json.loads((self.tmp / "out" / "A-t1-r1" / "log.json").read_text(encoding="utf-8"))
        self.assertEqual(log["status"], "ok")

    def test_crash_is_failed(self):
        os.environ["FAKE_MODE"] = "crash"
        self.run_cli("run", str(self.spec(reps=1)), "--arm", "A")
        log = json.loads((self.tmp / "out" / "A-t1-r1" / "log.json").read_text(encoding="utf-8"))
        self.assertEqual(log["status"], "failed")

    def test_cwd_workspace_with_done_any(self):
        work = self.tmp / "work"
        work.mkdir()
        os.environ["FAKE_MODE"] = "never"
        spec = self.spec(reps=1, done="any", workspace={"cwd": str(work)},
                         tasks=[{"id": "q1", "prompt": "a"}, {"id": "q2", "prompt": "b"}])
        rc, _, _ = self.run_cli("run", str(spec), "--arm", "A")
        self.assertEqual(rc, 0)
        self.assertEqual([c[c.index("-p") + 1] for c in self.invocations()], ["a", "b"])


class GradeTests(Base):
    def test_unittest_grade_and_summary(self):
        grader = self.tmp / "grader.py"
        grader.write_text(
            "import sys, os\n"
            "print('Ran 10 tests in 0.1s', file=sys.stderr)\n"
            "print('FAIL: test_x (m.C.test_x)', file=sys.stderr)\n"
            "print('FAILED (failures=1, errors=1)', file=sys.stderr)\n"
            "assert os.path.isfile(os.path.join(os.environ['REPO'], 'out.txt'))\n", encoding="utf-8")
        spec = self.spec(reps=2, grade={"cmd": [sys.executable, str(grader)], "cwd": "{run_dir}",
                                        "env": {"REPO": "{repo}"}, "parse": "unittest"})
        os.environ["FAKE_MODE"] = "ok"
        self.run_cli("run", str(spec))
        log = json.loads((self.tmp / "out" / "A-t1-r1" / "log.json").read_text(encoding="utf-8"))
        self.assertEqual(log["grade"], {"tests": 10, "failed": 2, "failed_tests": ["test_x"]})
        rc, out, _ = self.run_cli("summary", str(spec))
        arms = json.loads(out)["arms"]
        self.assertEqual(arms["A"]["runs_ok"], 2)
        self.assertEqual(arms["A"]["median_cost"], 0.25)
        self.assertEqual(arms["B"]["mean_failed"], 2)
        rc, md, _ = self.run_cli("summary", str(spec), "--markdown")
        self.assertIn("| A t1 r1 | ok | 0.25 |", md)
        self.assertIn("8/10", md)

    def test_parsers(self):
        self.assertEqual(trial.parse_grade("exit", 0, "", ""), {"passed": True})
        self.assertEqual(trial.parse_grade("json", 0, 'noise\n{"score": 3}\n', ""), {"score": 3})
        self.assertIn("error", trial.parse_grade("json", 0, "no json", ""))
        self.assertEqual(trial.parse_grade("unittest", 0, "", "Ran 4 tests\n\nOK")["failed"], 0)



class ShippedSpecTests(Base):
    SPEC = HERE.parent.parent / "superpowers-trial" / "spec.json"

    def test_superpowers_spec_plans_and_scaffolds(self):
        os.environ["LOCALAPPDATA"] = str(self.tmp / "local")
        os.environ["SUPERPOWERS_DIR"] = str(self.tmp / "sp")
        rc, out, err = self.run_cli("run", str(self.SPEC), "--dry-run")
        self.assertEqual(rc, 0, err)
        self.assertEqual([l.split()[0] + l.split()[2] for l in out.splitlines()], ["A1", "S1", "A2", "S2"])
        spec = trial.load_spec(self.SPEC)
        run_dir = self.tmp / "run"
        run_dir.mkdir()
        repo, start = trial.prepare_workspace(spec, run_dir)
        self.assertTrue(start)
        self.assertEqual((repo / "TASK.md").read_bytes(), (self.SPEC.parent / "TASK.md").read_bytes())
        self.assertIn("standard library only", (repo / "CLAUDE.md").read_text(encoding="utf-8"))
        self.assertTrue((repo / "src" / "awr" / ".gitkeep").exists())

    def test_unset_variable_is_reported(self):
        os.environ["LOCALAPPDATA"] = str(self.tmp / "local")
        os.environ.pop("SUPERPOWERS_DIR", None)
        rc, _, err = self.run_cli("run", str(self.SPEC), "--arm", "S", "--dry-run")
        self.assertEqual(rc, 2)
        self.assertIn("SUPERPOWERS_DIR is not set", err)


if __name__ == "__main__":
    unittest.main()
