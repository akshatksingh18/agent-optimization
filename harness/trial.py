"""Run headless Claude Code A/B trials from a JSON spec and summarize them.

Standard library only. Usage (see harness/README.md for the spec format):

    python harness/trial.py run SPEC [--arm A] [--rep 1] [--task ID] [--rerun-aborted]
    python harness/trial.py summary SPEC [--markdown]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import stat
import statistics
import subprocess
import sys
import time
import uuid
from pathlib import Path

USAGE_LIMIT_RE = re.compile(r"hit your (session|usage|weekly) limit|rate limit|usage limit", re.I)
DEFAULT_NUDGE = "Approved. Continue to completion without further questions."


class SpecError(Exception):
    pass


# ---------------------------------------------------------------- spec


def load_spec(path: str | Path) -> dict:
    path = Path(path).resolve()
    try:
        spec = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise SpecError(f"cannot read spec {path}: {e}") from e
    spec["_dir"] = path.parent
    for key in ("name", "out_dir", "arms"):
        if key not in spec:
            raise SpecError(f"spec is missing '{key}'")
    if not isinstance(spec["arms"], dict) or not spec["arms"]:
        raise SpecError("'arms' must be a non-empty object")
    if "tasks_file" in spec:
        spec["tasks"] = load_tasks_file(spec)
    tasks = spec.get("tasks")
    if tasks is None:
        if "prompt" not in spec:
            raise SpecError("spec needs 'prompt' or 'tasks'")
        spec["tasks"] = [{"id": "t1", "prompt": spec["prompt"]}]
    ids = [t.get("id") for t in spec["tasks"]]
    if not all(isinstance(i, str) and re.fullmatch(r"[\w.-]+", i) for i in ids) or len(set(ids)) != len(ids):
        raise SpecError("task ids must be unique and use letters, digits, '_', '-' or '.'")
    for arm in spec["arms"]:
        if not re.fullmatch(r"[\w-]+", arm):
            raise SpecError(f"bad arm name: {arm}")
    out = expand(spec["out_dir"], spec)
    repo = git_toplevel(spec["_dir"])
    if repo and is_inside(Path(out), repo):
        raise SpecError(f"out_dir {out} is inside the repository {repo}; trial output must stay outside it")
    spec["_out"] = Path(out)
    return spec


class _Strict(dict):
    def __missing__(self, key):
        raise SpecError(f"prompt_template uses {{{key}}}, which the task does not have")


def load_tasks_file(spec: dict) -> list[dict]:
    """Read tasks from a benchmark file: {"tasks": [{"id": ...}, ...], <shared fields>}."""
    path = Path(expand(spec["tasks_file"], spec))
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise SpecError(f"cannot read tasks_file {path}: {e}") from e
    template = spec.get("prompt_template", "{question}")
    shared = {k: v for k, v in data.items() if k != "tasks" and isinstance(v, (str, int, float))}
    tasks = []
    for t in data.get("tasks", []):
        fields = _Strict({**shared, **{k: v for k, v in t.items() if isinstance(v, (str, int, float))}})
        tasks.append({"id": t.get("id"), "prompt": template.format_map(fields)})
    if not tasks:
        raise SpecError(f"tasks_file {path} has no tasks")
    return tasks


def expand(value: str, spec: dict, **extra) -> str:
    """Expand ~, environment variables and {spec_dir}/{python}/{repo}/{run_dir}/{task} placeholders."""
    names = {"spec_dir": str(spec["_dir"]), "python": sys.executable, **{k: str(v) for k, v in extra.items()}}
    value = re.sub(r"\{(\w+)\}", lambda m: names.get(m.group(1), m.group(0)), value)
    value = os.path.expanduser(os.path.expandvars(value))
    unset = re.search(r"\$\{?(\w+)\}?|%(\w+)%", value)
    if unset:
        raise SpecError(f"environment variable {unset.group(1) or unset.group(2)} is not set (in {value!r})")
    return value


def git_toplevel(path: Path) -> Path | None:
    p = subprocess.run(["git", "-C", str(path), "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    return Path(p.stdout.strip()).resolve() if p.returncode == 0 else None


def is_inside(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


# ---------------------------------------------------------------- workspace


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout.strip()


def prepare_workspace(spec: dict, run_dir: Path, arm: dict | None = None) -> tuple[Path, str | None]:
    """Return (working directory, starting commit or None)."""
    ws = spec.get("workspace", {})
    exclude, append = (arm or {}).get("exclude", []), (arm or {}).get("append", {})
    if "cwd" in ws:
        if exclude or append:
            raise SpecError("'exclude' and 'append' need a fresh workspace ('copy', 'template_repo' or 'scaffold'), not 'cwd'")
        cwd = Path(expand(ws["cwd"], spec))
        if not cwd.is_dir():
            raise SpecError(f"workspace cwd does not exist: {cwd}")
        if ws.get("ref"):
            head = subprocess.run(["git", "-C", str(cwd), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
            want = subprocess.run(["git", "-C", str(cwd), "rev-parse", "--verify", "--quiet", ws["ref"] + "^{commit}"],
                                  capture_output=True, text=True).stdout.strip()
            if not want or head != want:
                raise SpecError(f"workspace cwd {cwd} is not at {ws['ref']} (HEAD {head[:12] or 'unknown'})")
        return cwd, None
    repo = run_dir / "repo"
    if "copy" in ws:
        src = Path(expand(ws["copy"], spec))
        if not src.is_dir():
            raise SpecError(f"workspace copy source does not exist: {src}")
        shutil.copytree(src, repo)
        remove_paths(repo, exclude)
        append_text(repo, append)
        return repo, None
    if "template_repo" in ws:
        subprocess.run(["git", "clone", "-q", expand(ws["template_repo"], spec), str(repo)], check=True)
        git(repo, "remote", "remove", "origin")
        if ws.get("ref"):
            git(repo, "checkout", "-q", "--detach", ws["ref"])
    elif "scaffold" in ws:
        repo.mkdir(parents=True)
        for dest, src in ws["scaffold"].items():
            target = repo / dest
            if not is_inside(target, repo):
                raise SpecError(f"scaffold path escapes the workspace: {dest}")
            target.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(src, dict):
                target.write_text(src["text"], encoding="utf-8", newline="\n")
            else:
                shutil.copyfile(Path(expand(src, spec)), target)
        git(repo, "init", "-q", "-b", "main")
    else:
        raise SpecError("workspace needs 'cwd', 'template_repo' or 'scaffold'")
    git(repo, "config", "user.name", "trial")
    git(repo, "config", "user.email", "trial@example.invalid")
    if "scaffold" in ws:
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "Trial scaffold")
    if exclude or append:
        remove_paths(repo, exclude)
        append_text(repo, append)
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "Change files for this arm")
    return repo, git(repo, "rev-parse", "HEAD")


def remove_paths(repo: Path, rel_paths: list[str]) -> None:
    for rel in rel_paths:
        target = repo / rel
        if not is_inside(target, repo) or target.resolve() == repo.resolve():
            raise SpecError(f"exclude path escapes the workspace: {rel}")
        if target.is_dir():
            remove_tree(target)
        elif target.exists():
            target.unlink()


def append_text(repo: Path, texts: dict[str, str]) -> None:
    for rel, text in texts.items():
        if not is_inside(repo / rel, repo):
            raise SpecError(f"append path escapes the workspace: {rel}")
        with (repo / rel).open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(text)


# ---------------------------------------------------------------- one session


def parse_stream(text: str) -> dict:
    """Pull cost, turns, tool counts and the final result from stream-json output."""
    tools: dict[str, int] = {}
    result: dict | None = None
    for line in text.splitlines():
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(ev, dict):
            continue
        if ev.get("type") == "assistant":
            for c in ev.get("message", {}).get("content", []) or []:
                if isinstance(c, dict) and c.get("type") == "tool_use":
                    name = c.get("name", "?")
                    if name == "Skill":
                        name += ":" + str((c.get("input") or {}).get("skill", "?"))
                    tools[name] = tools.get(name, 0) + 1
        elif ev.get("type") == "result":
            result = ev
    text_out = str((result or {}).get("result", ""))
    return {
        "cost": (result or {}).get("total_cost_usd"),
        "turns": (result or {}).get("num_turns"),
        "is_error": bool((result or {}).get("is_error")) or result is None,
        "usage_limited": bool(USAGE_LIMIT_RE.search(text_out)),
        "tools": tools,
        "result": text_out[-800:],
    }


def claude_cmd(spec: dict, arm: dict, prompt: str, session: str, resume: bool) -> list[str]:
    cmd = list(spec.get("claude_cmd", ["claude"])) + ["-p", prompt, "--output-format", "stream-json", "--verbose"]
    if spec.get("model"):
        cmd += ["--model", spec["model"]]
    if spec.get("budget_usd") is not None:
        cmd += ["--max-budget-usd", str(spec["budget_usd"])]
    cmd += ["--resume", session] if resume else ["--session-id", session]
    cmd += [expand(a, spec) for a in spec.get("args", [])]
    cmd += [expand(a, spec) for a in arm.get("args", [])]
    return cmd


def check_done(spec: dict, cwd: Path, start: str | None) -> bool:
    done = spec.get("done", "any")
    if done == "any":
        return True
    if done == "commit":
        return start is not None and git(cwd, "rev-parse", "HEAD") != start
    raise SpecError(f"unknown 'done' rule: {done}")


def run_one(spec: dict, arm_name: str, task: dict, rep: int, rerun_aborted: bool = False) -> dict:
    arm = spec["arms"][arm_name]
    run_dir = spec["_out"] / f"{arm_name}-{task['id']}-r{rep}"
    log_path = run_dir / "log.json"
    if run_dir.exists():
        old = json.loads(log_path.read_text(encoding="utf-8")) if log_path.exists() else {"status": "incomplete"}
        if old.get("status") == "ok" or not rerun_aborted:
            print(f"skip {run_dir.name}: already {old.get('status')}", file=sys.stderr)
            return old
        remove_tree(run_dir)
    run_dir.mkdir(parents=True)
    try:
        cwd, start = prepare_workspace(spec, run_dir, arm)
    except BaseException:
        remove_tree(run_dir)  # a half-made run would otherwise be skipped as existing
        raise
    env = dict(os.environ, **{k: expand(v, spec) for k, v in spec.get("env", {}).items()})
    env.update({k: expand(v, spec) for k, v in arm.get("env", {}).items()})
    session = str(uuid.uuid4())
    log = {"arm": arm_name, "task": task["id"], "rep": rep, "cwd": str(cwd), "start": start, "invocations": []}
    t0 = time.time()
    max_nudges = int(spec.get("max_nudges", 2))
    for i in range(max_nudges + 1):
        prompt = task["prompt"] + arm.get("prompt_suffix", "") if i == 0 else spec.get("nudge", DEFAULT_NUDGE)
        ti = time.time()
        p = subprocess.run(claude_cmd(spec, arm, prompt, session, resume=i > 0), cwd=cwd, env=env,
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=int(spec.get("timeout_s", 5400)), stdin=subprocess.DEVNULL)
        (run_dir / f"inv{i}.jsonl").write_text(p.stdout, encoding="utf-8")
        inv = parse_stream(p.stdout)
        inv.update(i=i, rc=p.returncode, wall_s=round(time.time() - ti, 1))
        if p.returncode != 0 and not inv["result"]:
            inv["result"] = p.stderr[-800:]
        log["invocations"].append(inv)
        if inv["usage_limited"] or p.returncode != 0 or check_done(spec, cwd, start):
            break
    invs = log["invocations"]
    log.update(
        wall_s=round(time.time() - t0, 1),
        cost=round(sum(x["cost"] or 0 for x in invs), 4),
        turns=sum(x["turns"] or 0 for x in invs),
        nudges=len(invs) - 1,
        tools=merge_counts(x["tools"] for x in invs),
        done=check_done(spec, cwd, start),
    )
    if any(x["usage_limited"] for x in invs):
        log["status"] = "aborted"
    elif not log["done"] or invs[-1]["rc"] != 0:
        log["status"] = "failed"
    else:
        log["status"] = "ok"
    if log["status"] == "ok" and spec.get("grade"):
        log["grade"] = grade(spec, cwd, run_dir, task["id"])
    log_path.write_text(json.dumps(log, indent=1), encoding="utf-8")
    return log


def remove_tree(path: Path) -> None:
    """Delete a run folder; git marks its object files read-only on Windows."""
    def retry(func, name, _exc):
        os.chmod(name, stat.S_IWRITE)
        func(name)
    shutil.rmtree(path, onexc=retry)


def merge_counts(dicts) -> dict:
    out: dict[str, int] = {}
    for d in dicts:
        for k, v in d.items():
            out[k] = out.get(k, 0) + v
    return out


# ---------------------------------------------------------------- grading


def grade(spec: dict, cwd: Path, run_dir: Path, task_id: str) -> dict:
    g = spec["grade"]
    names = {"repo": cwd, "run_dir": run_dir, "task": task_id}
    cmd = [expand(a, spec, **names) for a in g["cmd"]]
    gcwd = expand(g.get("cwd", "{repo}"), spec, **names)
    env = dict(os.environ, **{k: expand(v, spec, **names) for k, v in g.get("env", {}).items()})
    p = subprocess.run(cmd, cwd=gcwd, env=env, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=int(g.get("timeout_s", 900)), stdin=subprocess.DEVNULL)
    (run_dir / "grade.log").write_text(p.stdout + "\n--- stderr ---\n" + p.stderr, encoding="utf-8")
    return parse_grade(g.get("parse", "exit"), p.returncode, p.stdout, p.stderr)


def parse_grade(kind: str, rc: int, stdout: str, stderr: str) -> dict:
    if kind == "exit":
        return {"passed": rc == 0}
    if kind == "unittest":
        text = stdout + "\n" + stderr
        ran = re.search(r"^Ran (\d+) tests?", text, re.M)
        bad = sum(int(n) for n in re.findall(r"(?:failures|errors)=(\d+)", text))
        total = int(ran.group(1)) if ran else 0
        failed = re.findall(r"^(?:FAIL|ERROR): (\w+)", text, re.M)
        return {"tests": total, "failed": bad if total else None, "failed_tests": failed}
    if kind == "json":
        lines = [l for l in stdout.splitlines() if l.strip()]
        try:
            out = json.loads(lines[-1])
        except (IndexError, json.JSONDecodeError):
            return {"error": "grader printed no JSON object on its last line"}
        return out if isinstance(out, dict) else {"error": "grader's last line is not a JSON object"}
    raise SpecError(f"unknown grade parser: {kind}")


# ---------------------------------------------------------------- summary


def collect(spec: dict) -> list[dict]:
    logs = []
    for p in sorted(spec["_out"].glob("*/log.json")):
        try:
            logs.append(json.loads(p.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            continue
    return logs


def summarize(logs: list[dict]) -> dict:
    arms: dict[str, dict] = {}
    for arm in sorted({l["arm"] for l in logs}):
        ok = [l for l in logs if l["arm"] == arm and l.get("status") == "ok"]
        row = {
            "runs_ok": len(ok),
            "runs_other": sum(1 for l in logs if l["arm"] == arm and l.get("status") != "ok"),
            "median_cost": median([l["cost"] for l in ok]),
            "median_wall_s": median([l["wall_s"] for l in ok]),
            "median_turns": median([l["turns"] for l in ok]),
            "nudges": sum(l["nudges"] for l in ok),
        }
        failed = [l["grade"]["failed"] for l in ok if isinstance(l.get("grade", {}).get("failed"), int)]
        if failed:
            row["mean_failed"] = round(sum(failed) / len(failed), 2)
        passed = [l["grade"]["passed"] for l in ok if isinstance(l.get("grade", {}).get("passed"), bool)]
        if passed:
            row["passed"] = f"{sum(passed)}/{len(passed)}"
        review = sum(1 for l in ok if l.get("grade", {}).get("needs_review"))
        if review:
            row["needs_review"] = review
        arms[arm] = row
    return arms


def median(values: list) -> float | None:
    values = [v for v in values if v is not None]
    return round(statistics.median(values), 4) if values else None


def grade_text(g: dict) -> str:
    if isinstance(g.get("failed"), int):
        return f"{g['tests'] - g['failed']}/{g['tests']}"
    parts = []
    if isinstance(g.get("passed"), bool):
        parts.append("pass" if g["passed"] else "fail")
    if g.get("needs_review"):
        parts.append("review")
    if parts:
        return ", ".join(parts)
    return json.dumps(g) if g else ""


def markdown(logs: list[dict], arms: dict) -> str:
    lines = ["| Run | Status | Cost | Wall s | Turns | Nudges | Grade |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for l in sorted(logs, key=lambda l: (l["arm"], l["task"], l["rep"])):
        g = l.get("grade", {})
        gtxt = grade_text(g)
        lines.append(f"| {l['arm']} {l['task']} r{l['rep']} | {l.get('status')} | {l.get('cost')} | "
                     f"{l.get('wall_s')} | {l.get('turns')} | {l.get('nudges')} | {gtxt} |")
    lines += ["", "| Arm | OK runs | Other | Median cost | Median wall s | Median turns | Nudges | Result |",
              "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for arm, r in arms.items():
        result = r.get("mean_failed", r.get("passed", ""))
        if r.get("needs_review"):
            result = f"{result} ({r['needs_review']} to review)".strip()
        lines.append(f"| {arm} | {r['runs_ok']} | {r['runs_other']} | {r['median_cost']} | {r['median_wall_s']} | "
                     f"{r['median_turns']} | {r['nudges']} | {result} |")
    return "\n".join(lines)


# ---------------------------------------------------------------- CLI


def plan_runs(spec: dict, arm: str | None, rep: int | None, task: str | None) -> list[tuple[str, dict, int]]:
    arms = [arm] if arm else list(spec["arms"])
    for a in arms:
        if a not in spec["arms"]:
            raise SpecError(f"no such arm: {a}")
    tasks = [t for t in spec["tasks"] if task in (None, t["id"])]
    if not tasks:
        raise SpecError(f"no such task: {task}")
    reps = [rep] if rep else list(range(1, int(spec.get("reps", 1)) + 1))
    # Interleave arms so drift in the service or the machine hits both arms alike.
    return [(a, t, r) for r in reps for t in tasks for a in arms]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="trial", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run the planned sessions (skips runs that already exist)")
    r.add_argument("spec")
    r.add_argument("--arm")
    r.add_argument("--rep", type=int)
    r.add_argument("--task")
    r.add_argument("--rerun-aborted", action="store_true", help="replace runs that hit a usage limit or failed")
    r.add_argument("--dry-run", action="store_true", help="print the planned runs and commands only")
    s = sub.add_parser("summary", help="summarize finished runs")
    s.add_argument("spec")
    s.add_argument("--markdown", action="store_true")
    ns = ap.parse_args(argv)
    try:
        spec = load_spec(ns.spec)
        if ns.cmd == "run":
            for arm, task, rep in plan_runs(spec, ns.arm, ns.rep, ns.task):
                if ns.dry_run:
                    print(arm, task["id"], rep, json.dumps(claude_cmd(spec, spec["arms"][arm], task["prompt"] + spec["arms"][arm].get("prompt_suffix", ""), "<id>", False)))
                    continue
                spec["_out"].mkdir(parents=True, exist_ok=True)
                log = run_one(spec, arm, task, rep, ns.rerun_aborted)
                print(json.dumps({k: log.get(k) for k in ("arm", "task", "rep", "status", "cost", "wall_s", "nudges", "grade")}), flush=True)
                if log.get("status") == "aborted":
                    print("usage limit reached; stopping. Rerun later with --rerun-aborted.", file=sys.stderr)
                    return 5
            return 0
        logs = collect(spec)
        arms = summarize(logs)
        print(markdown(logs, arms) if ns.markdown else json.dumps({"arms": arms, "runs": len(logs)}, indent=1))
        return 0
    except SpecError as e:
        print(f"trial: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
