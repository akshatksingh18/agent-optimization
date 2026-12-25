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

    def test_every_limit_message_is_recognized(self):
        for text in ("You've hit your session limit", "You've hit your weekly limit", "You've hit your 5-hour limit · resets 7pm",
                     "You've hit your Opus weekly limit", "API Error: rate limit"):
            self.assertTrue(trial.USAGE_LIMIT_RE.search(text), text)
        self.assertFalse(trial.USAGE_LIMIT_RE.search("All tests pass; the snippet limit is 40 lines."))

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



import grade_answers  # noqa: E402
import subprocess  # noqa: E402

AGENT_OPT = HERE.parent.parent


class WorkspaceTests(Base):
    def make_fixture(self):
        fx = self.tmp / "fixture"
        (fx / ".claude" / "agents").mkdir(parents=True)
        (fx / ".claude" / "agents" / "Explore.md").write_text("helper", encoding="utf-8")
        (fx / "app.py").write_text("x = 1\n", encoding="utf-8")
        return fx

    def test_copy_exclude_and_prompt_suffix(self):
        fx = self.make_fixture()
        tasks = self.tmp / "tasks.json"
        tasks.write_text(json.dumps({"answer_instruction": "Cite.", "tasks": [{"id": "T1", "question": "Q?"}]}), encoding="utf-8")
        spec = self.spec(reps=1, done="any", workspace={"copy": str(fx)}, tasks_file=str(tasks),
                         prompt_template="{question} {answer_instruction}",
                         arms={"plain": {"exclude": [".claude/agents/Explore.md"]}, "told": {"prompt_suffix": " Delegate."}})
        os.environ["FAKE_MODE"] = "never"
        rc, _, err = self.run_cli("run", str(spec))
        self.assertEqual(rc, 0, err)
        out = self.tmp / "out"
        self.assertFalse((out / "plain-T1-r1" / "repo" / ".claude" / "agents" / "Explore.md").exists())
        self.assertTrue((out / "told-T1-r1" / "repo" / ".claude" / "agents" / "Explore.md").exists())
        self.assertTrue((fx / ".claude" / "agents" / "Explore.md").exists())  # source untouched
        prompts = [c[c.index("-p") + 1] for c in self.invocations()]
        self.assertEqual(prompts, ["Q? Cite.", "Q? Cite. Delegate."])

    def test_append_reaches_only_its_arm(self):
        fx = self.make_fixture()
        arms = {"plain": {}, "told": {"append": {"app.py": "y = 2\n"}}}
        os.environ["FAKE_MODE"] = "never"
        rc, _, err = self.run_cli("run", str(self.spec(reps=1, done="any", workspace={"copy": str(fx)}, arms=arms)))
        self.assertEqual(rc, 0, err)
        text = {a: next((self.tmp / "out").glob(a + "-*")) / "repo" / "app.py" for a in arms}
        self.assertEqual({a: p.read_text(encoding="utf-8") for a, p in text.items()}, {"plain": "x = 1\n", "told": "x = 1\ny = 2\n"})
        self.assertEqual((fx / "app.py").read_text(encoding="utf-8"), "x = 1\n")  # source untouched
        for workspace, path in (({"copy": str(fx)}, "../seed.txt"), ({"cwd": str(fx)}, "app.py")):
            spec = self.spec(reps=1, workspace=workspace, out_dir=str(self.tmp / "out2"), arms={"A": {"append": {path: "z"}}})
            self.assertEqual(self.run_cli("run", str(spec))[0], 2)

    def test_template_field_missing(self):
        tasks = self.tmp / "tasks.json"
        tasks.write_text(json.dumps({"tasks": [{"id": "T1", "question": "Q?"}]}), encoding="utf-8")
        rc, _, err = self.run_cli("run", str(self.spec(tasks_file=str(tasks), prompt_template="{question} {nope}")), "--dry-run")
        self.assertEqual(rc, 2)
        self.assertIn("{nope}", err)

    def test_exclude_escape_and_cwd_refused(self):
        fx = self.make_fixture()
        spec = self.spec(reps=1, workspace={"copy": str(fx)}, arms={"A": {"exclude": ["../seed.txt"]}})
        self.assertEqual(self.run_cli("run", str(spec))[0], 2)
        self.assertTrue((self.tmp / "seed.txt").exists())
        spec = self.spec(reps=1, workspace={"cwd": str(fx)}, arms={"A": {"exclude": ["app.py"]}})
        self.assertEqual(self.run_cli("run", str(spec))[0], 2)
        self.assertTrue((fx / "app.py").exists())

    def git_repo(self):
        repo = self.tmp / "src-repo"
        repo.mkdir()
        run = lambda *a: subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True, text=True).stdout.strip()
        run("init", "-q", "-b", "main")
        run("config", "user.name", "t")
        run("config", "user.email", "t@example.invalid")
        (repo / "f.txt").write_text("one", encoding="utf-8")
        run("add", "-A")
        run("commit", "-q", "-m", "one")
        first = run("rev-parse", "HEAD")
        (repo / "f.txt").write_text("two", encoding="utf-8")
        run("commit", "-qam", "two")
        return repo, first

    def test_ref_pins_cwd_and_clone(self):
        repo, first = self.git_repo()
        spec = trial.load_spec(self.spec(workspace={"cwd": str(repo), "ref": first}))
        with self.assertRaises(trial.SpecError):
            trial.prepare_workspace(spec, self.tmp)
        spec["workspace"] = {"template_repo": str(repo), "ref": first}
        run_dir = self.tmp / "r"
        run_dir.mkdir()
        clone, start = trial.prepare_workspace(spec, run_dir)
        self.assertEqual(start, first)
        self.assertEqual((clone / "f.txt").read_text(encoding="utf-8"), "one")


def stream(answer):
    return json.dumps({"type": "result", "result": answer}) + "\n"


class GradeAnswersTests(Base):
    TASKS = {"tasks": [
        {"id": "K", "question": "Retries?", "required": ["7", "compute_backoff"], "required_any": ["decoy", "legacy"],
         "forbidden": ["maximum is 3"], "notes": "payments.py"},
        {"id": "P", "question": "Where?", "key": ["Defined in a.rs:5."]}]}

    def grade(self, task, *answers):
        run_dir = self.tmp / f"run-{task}"
        run_dir.mkdir(exist_ok=True)
        for i, a in enumerate(answers):
            (run_dir / f"inv{i}.jsonl").write_text(stream(a), encoding="utf-8")
        tasks = self.tmp / "tasks.json"
        tasks.write_text(json.dumps(self.TASKS), encoding="utf-8")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = grade_answers.main(["--tasks", str(tasks), "--task", task, "--run-dir", str(run_dir)])
        return rc, json.loads(out.getvalue().splitlines()[-1]), run_dir

    def test_keyword_pass_uses_last_invocation(self):
        rc, r, run_dir = self.grade("K", "nothing", "It is 7 via COMPUTE_BACKOFF; the legacy 3 is unused.")
        self.assertEqual((rc, r["passed"], r["needs_review"]), (0, True, True))
        md = (run_dir / "answer.md").read_text(encoding="utf-8")
        self.assertIn("## Notes", md)
        self.assertIn("Result: pass", md)

    def test_keyword_failures(self):
        _, r, _ = self.grade("K", "The maximum is 3, see compute_backoff.")
        self.assertEqual(r["passed"], False)
        self.assertEqual(r["missing"], ["7"])
        self.assertTrue(r["missing_any"])
        self.assertEqual(r["forbidden_hit"], ["maximum is 3"])

    def test_prose_key_needs_review_only(self):
        _, r, run_dir = self.grade("P", "a.rs:5")
        self.assertNotIn("passed", r)
        self.assertTrue(r["needs_review"])
        self.assertIn("Defined in a.rs:5.", (run_dir / "answer.md").read_text(encoding="utf-8"))

    def test_unknown_task(self):
        rc, r, _ = self.grade("Z", "x")
        self.assertEqual(rc, 1)
        self.assertIn("error", r)


class ShippedTrialSpecs(Base):
    def test_router_spec_end_to_end_with_fake_claude(self):
        os.environ["LOCALAPPDATA"] = str(self.tmp / "local")
        path = AGENT_OPT / "router" / "bench" / "spec.json"
        rc, out, err = self.run_cli("run", str(path), "--dry-run")
        self.assertEqual(rc, 0, err)
        self.assertEqual(len(out.splitlines()), 36)
        self.assertEqual([l.split()[0] for l in out.splitlines()[:3]], ["natural", "delegated", "no-helper"])
        spec = trial.load_spec(path)
        spec["claude_cmd"] = FAKE
        os.environ["FAKE_MODE"] = "never"
        task = next(t for t in spec["tasks"] if t["id"] == "T01")
        self.assertIn("path:line", task["prompt"])
        spec["_out"].mkdir(parents=True)
        log = trial.run_one(spec, "no-helper", task, 1)
        self.assertEqual(log["status"], "ok")
        self.assertEqual(log["grade"]["passed"], False)
        self.assertTrue((spec["_out"] / "no-helper-T01-r1" / "answer.md").exists())
        self.assertFalse((spec["_out"] / "no-helper-T01-r1" / "repo" / ".claude" / "agents" / "Explore.md").exists())

    def test_ponytail_specs_plan_three_arms_with_the_same_rule(self):
        os.environ.update(LOCALAPPDATA=str(self.tmp / "local"), TRIAL_SOURCE_REPO=str(self.tmp), PONYTAIL_PROMPT="p.md")
        rules = set()
        for name in ("build", "change"):
            path = AGENT_OPT / "ponytail-trial" / f"spec-{name}.json"
            rc, out, err = self.run_cli("run", str(path), "--dry-run")
            self.assertEqual(rc, 0, err)
            self.assertEqual([l.split()[0] for l in out.splitlines()[:3]], ["A", "P", "C"])
            self.assertEqual(len(out.splitlines()), 12)
            rules.add(trial.load_spec(path)["arms"]["C"]["append"]["CLAUDE.md"])
        self.assertEqual(len(rules), 1)

    def test_code_nav_spec_plans_baseline(self):
        os.environ["LOCALAPPDATA"] = str(self.tmp / "local")
        os.environ["CODE_NAV_REPO"] = str(self.tmp)
        for v in ("CBM_TOOLS", "CBM_MCP_CONFIG"):
            os.environ.pop(v, None)
        path = AGENT_OPT / "code-nav-trial" / "spec.json"
        rc, out, err = self.run_cli("run", str(path), "--arm", "A", "--dry-run")
        self.assertEqual(rc, 0, err)
        self.assertEqual(len(out.splitlines()), 10)
        rc, _, err = self.run_cli("run", str(path), "--arm", "B", "--dry-run")
        self.assertEqual(rc, 2)
        self.assertIn("is not set", err)


if __name__ == "__main__":
    unittest.main()
