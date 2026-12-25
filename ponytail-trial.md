# Ponytail trial

**State: running.** Decision goes to `tools.md`.

## Question

[Ponytail](https://github.com/DietrichGebert/ponytail) is one MIT prompt that tells the agent to make the
smallest change that fully solves the task. Its authors report 26% lower cost and 53% less code over 39
tasks in Claude Code. Does it lower cost here, on Opus 5.6 at high effort, without losing correctness?

## Arms and tasks

| Arm | Setup |
| --- | --- |
| A baseline | Headless Claude Code, project settings only |
| P Ponytail | The same plus the body of `skills/ponytail/SKILL.md` (commit `c0184881`, about 850 tokens) appended to the system prompt; its plugin, hooks and board are not installed |
| C short rule | The baseline plus a five-line rule of our own at the end of the task repository's `CLAUDE.md` (the `append` text in the specs, about 90 tokens) |

Arm C was added after most of the A and P runs, before any C run: it tests the form that would actually be
adopted here, since `CLAUDE.md` also reaches Codex and subagents. It is judged by the same measure
against the same baseline runs, which ran up to an hour earlier.

| Task | Work | Hidden tests |
| --- | --- | --- |
| Build (`spec-build.json`) | The Superpowers trial's task: a specified feature of about 300 lines in an empty scaffold | 43 |
| Change (`spec-change.json`) | A short ticket against this repository at `300dbd4` (`TICKET.md`): add a CSV export to a 1,400-line script | 9 |

Four runs per arm and task, 24 in all, each capped at $4. Web, `gh`, `git push`, installers and
subagents are blocked. Rerun: put the reviewed prompt, without its front matter, in a file named by
`PONYTAIL_PROMPT`, set `TRIAL_SOURCE_REPO` to a clone whose history ends at `300dbd4` (later commits hold the hidden tests), put Claude Code 2.1.355 or
later first on `PATH`, then `python harness/trial.py run ponytail-trial/spec-build.json` (and `-change`).

## Success measure (fixed before any run)

Recommend an arm for daily use only if all of these hold:

1. **Correct:** no more hidden-test failures in total than the baseline.
2. **Cheaper:** the sum of the two tasks' median costs is at least 10% lower, and neither task's median
   is more than 5% higher. Smaller differences are within the noise of four runs.
3. **Complete:** its changes still include tests and the documentation this repository's rules ask for.

Also recorded: lines of code added, output tokens, time and turns.
