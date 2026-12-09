# Trial harness

`trial.py` runs headless Claude Code (`claude -p`) A/B trials from a JSON spec and summarizes
them: cost, wall time, turns, tool and skill calls, nudges and an optional grade per run, plus
per-arm medians. Python 3.14, standard library only. The Superpowers trial is the worked example
(`../superpowers-trial/spec.json`).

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
| `arms` | `{"A": {"args": [...], "env": {...}}, ...}`: per-arm CLI arguments and environment |
| `prompt` or `tasks` | One prompt, or `[{"id": "q1", "prompt": "..."}]` (ids name the run folders) |
| `reps` | Repetitions per arm and task (default 1) |
| `model`, `budget_usd` | `--model` and `--max-budget-usd` for every session |
| `args`, `env` | CLI arguments and environment shared by all arms |
| `workspace` | `{"cwd": dir}` (shared, unchanged), `{"template_repo": git dir}` (fresh clone per run) or `{"scaffold": {dest: source path or {"text": ...}}}` (fresh repo per run, committed) |
| `done` | `any` (default) or `commit`: the run counts as finished only once HEAD moved |
| `max_nudges`, `nudge` | Resume a session that stopped before `done` with `nudge` up to this many times (default 2; each resume counts as an intervention) |
| `grade` | `{"cmd": [...], "cwd", "env", "parse": "unittest" \| "json" \| "exit"}`; `json` reads a JSON object from the last stdout line |
| `claude_cmd`, `timeout_s` | Override the `claude` command (tests use a fake); session timeout (default 5400 s) |

Strings in `out_dir`, `args`, `env`, `workspace` and `grade` expand `~`, environment variables
(an unset one is an error) and the placeholders `{spec_dir}`, `{repo}` and `{run_dir}` (the last
two in `grade` only).

## Rules

- Trials use synthetic or public code only; `out_dir` and any third-party checkout stay outside
  the repository. Delete the output and the run sessions' logs under `~/.claude/projects` when a
  trial ends, or pass `--no-session-persistence` in `args` when no nudges are needed.
- Fix the success measure in the trial's doc and commit it before the first run.
- Tests: `python -m unittest discover -s harness/tests` (no network, no `claude` needed); CI runs
  them on changes under `harness/` or a trial spec (`.github/workflows/harness-ci.yml`).
