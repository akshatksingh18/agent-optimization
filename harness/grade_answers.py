"""Grade one question-answering run against a benchmark tasks file.

Used as a harness `grade` command with `"parse": "json"`:

    python harness/grade_answers.py --tasks TASKS.json --task {task} --run-dir {run_dir}

It reads the run's final answer from its last `inv<N>.jsonl`, writes `answer.md` (question, key
and answer side by side) for the manual read, and prints one JSON object. Keyword keys
(`required`, `required_any`, `forbidden`, matched case-insensitively) give a first-pass `passed`;
keys written as prose (`key`) give none. Either way `needs_review` is true: keyword checks raise
false alarms, so the final grade is a person reading `answer.md`.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path


def final_answer(run_dir: Path) -> str:
    streams = sorted(run_dir.glob("inv*.jsonl"), key=lambda p: int(re.sub(r"\D", "", p.stem) or 0))
    if not streams:
        return ""
    answer = ""
    for line in streams[-1].read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(ev, dict) and ev.get("type") == "result":
            answer = str(ev.get("result", ""))
    return answer


def precheck(task: dict, answer: str) -> dict:
    low = answer.lower()
    out: dict = {}
    if not any(k in task for k in ("required", "required_any", "forbidden")):
        return out
    missing = [t for t in task.get("required", []) if t.lower() not in low]
    any_terms = task.get("required_any", [])
    missing_any = bool(any_terms) and not any(t.lower() in low for t in any_terms)
    hits = [t for t in task.get("forbidden", []) if t.lower() in low]
    out.update(passed=not missing and not missing_any and not hits, missing=missing, forbidden_hit=hits)
    if any_terms:
        out["missing_any"] = missing_any
    return out


def bullet_list(items) -> str:
    return "\n".join(f"- {i}" for i in items) if items else "- (none)"


def answer_md(task: dict, answer: str, result: dict) -> str:
    parts = [f"# {task['id']}", "", "## Question", "", str(task.get("question", "")), ""]
    if task.get("key"):
        parts += ["## Key", "", bullet_list(task["key"]), ""]
    if any(k in task for k in ("required", "required_any", "forbidden")):
        parts += ["## Keyword check", "",
                  f"- Required: {', '.join(task.get('required', [])) or '(none)'}",
                  f"- At least one of: {', '.join(task.get('required_any', [])) or '(none)'}",
                  f"- Forbidden: {', '.join(task.get('forbidden', [])) or '(none)'}",
                  f"- Result: {'pass' if result.get('passed') else 'fail'}"
                  + (f"; missing {result['missing']}" if result.get("missing") else "")
                  + ("; none of the alternatives" if result.get("missing_any") else "")
                  + (f"; forbidden {result['forbidden_hit']}" if result.get("forbidden_hit") else ""), ""]
    if task.get("notes"):
        parts += ["## Notes", "", str(task["notes"]), ""]
    parts += ["## Answer", "", answer or "(no answer)", ""]
    return "\n".join(parts)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tasks", required=True)
    ap.add_argument("--task", required=True)
    ap.add_argument("--run-dir", required=True)
    ns = ap.parse_args(argv)
    data = json.loads(Path(ns.tasks).read_text(encoding="utf-8"))
    task = next((t for t in data.get("tasks", []) if t.get("id") == ns.task), None)
    if task is None:
        print(json.dumps({"error": f"no task {ns.task} in {ns.tasks}"}))
        return 1
    run_dir = Path(ns.run_dir)
    answer = final_answer(run_dir)
    result = precheck(task, answer)
    result["needs_review"] = True
    result["answer_chars"] = len(answer)
    (run_dir / "answer.md").write_text(answer_md(task, answer, result), encoding="utf-8")
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
