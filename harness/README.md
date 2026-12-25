# Trial harness

`trial.py` runs headless Claude Code (`claude -p`) A/B trials from a JSON spec and summarizes
them: cost, wall time, turns, tool and skill calls, nudges and an optional grade per run, plus
per-arm medians. Python 3.14, standard library only. Every trial here has a spec beside its
tasks: `../superpowers-trial/spec.json` (build a feature, hidden tests),
`../router/bench/spec.json` (fixture questions, keyword keys) and `../code-nav-trial/spec.json`
(questions on a pinned public repo, MCP arms). `grade_answers.py` grades question runs.

```
python harness/trial.py run SPEC [--arm A] [--rep 1] [--task ID] [--rerun-aborted] [--dry-run]
python harness/trial.py summary SPEC [--markdown]
```

- `run` goes through every arm × task × repetition, interleaving arms (A1, B1, A2, B2) so drift in
  the service or the machine hits both alike. A run that already exists is skipped, so an
  interrupted batch resumes where it stopped.
- When a session reports a usage limit, the run is marked `aborted` and the batch stops (exit 5).
  `--rerun-aborted` later replaces aborted and failed runs.
- `--dry-run` prints the planned runs and commands without starting anything.
- Each run writes `OUT/<arm>-<task>-r<rep>/`: `inv<N>.jsonl` (raw stream), `log.json`, `grade.log`,
  and `repo/` for scaffolded or cloned workspaces. Exit code 2 means a spec error.

## Spec

| Key | Meaning |
| --- | --- |
| `name`, `out_dir` | Trial name; output folder, which must be outside this repository |
| `arms` | `{"A": {"args", "env", "prompt_suffix", "exclude", "append"}}`: per-arm CLI arguments, environment, text appended to the first prompt, workspace paths deleted before the run, and `{"CLAUDE.md": "text"}` added to the end of workspace files |
| `prompt` or `tasks` | One prompt, or `[{"id": "q1", "prompt": "..."}]` (ids name the run folders) |
| `tasks_file`, `prompt_template` | Or read tasks from a benchmark file (`{"tasks": [{"id": ...}], ...}`); the template fills `{field}` from the task, then the file's shared fields (default `{question}`) |
| `reps` | Repetitions per arm and task (default 1) |
| `model`, `budget_usd` | `--model` and `--max-budget-usd` for every session |
| `args`, `env` | CLI arguments and environment shared by all arms |
| `workspace` | `{"cwd": dir}` (shared, unchanged), `{"copy": dir}` (fresh copy per run, no Git), `{"template_repo": git dir}` (fresh clone per run) or `{"scaffold": {dest: source path or {"text": ...}}}` (fresh repo per run, committed); `ref` pins a commit (checked out in a clone, required at HEAD for `cwd`) |
| `done` | `any` (default) or `commit`: the run counts as finished only once HEAD moved |
| `max_nudges`, `nudge` | Resume a session that stopped before `done` with `nudge` up to this many times (default 2; each resume counts as an intervention) |
| `grade` | `{"cmd": [...], "cwd", "env", "parse": "unittest" \| "json" \| "exit"}`; `json` reads a JSON object from the last stdout line |
| `claude_cmd`, `timeout_s` | Override the `claude` command (tests use a fake); session timeout (default 5400 s) |

Strings in `out_dir`, `args`, `env`, `workspace` and `grade` expand `~`, environment variables
(an unset one is an error) and the placeholders `{spec_dir}` and `{python}` (this interpreter),
plus `{repo}`, `{run_dir}` and `{task}` in `grade`.

`grade_answers.py --tasks FILE --task {task} --run-dir {run_dir}` (with `"parse": "json"`) writes
`answer.md` beside each run (question, key, notes and the final answer) and returns a first-pass
keyword result from `required`, `required_any` and `forbidden`. Keyword checks raise false
alarms, so every run is marked `needs_review` and the final grade is a person reading `answer.md`.

## Rules

- Trials use synthetic or public code only; `out_dir` and any third-party checkout stay outside
  the repository. Delete the output and the run sessions' logs under `~/.claude/projects` when a
  trial ends, or pass `--no-session-persistence` in `args` when no nudges are needed.
- Fix the success measure in the trial's doc and commit it before the first run.
- Tests: `python -m unittest discover -s harness/tests` (no network, no `claude` needed); CI runs
  them on changes under `harness/` or to any `spec*.json` or `tasks.json` (`.github/workflows/ci.yml`).
