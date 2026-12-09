# Superpowers trial

**State: running.** Akshat asked for it after the code-navigation trial. Results replace the
"Results" section in place; the decision goes to `tools.md`.

## Question

Does the Superpowers methodology plugin (v7.0.2) make Claude Code deliver a specified feature with
fewer defects than plain Claude Code, at a cost and speed that are still acceptable, when it runs
unattended on this laptop?

## Task

The router's phase 1 stub prototype (`router/setup-plan.md`), restated with exact interfaces in
`superpowers-trial/TASK.md`: path policy (traversal, junctions), byte budgets, citation
validation, and a `python -m awr ask` command with dry-run and stub worker. Python 3.14 standard
library only, synthetic inputs, no network. Each run starts from the same one-commit scaffold
(`TASK.md`, `CLAUDE.md`, `pyproject.toml`, empty `src/awr/` and `tests/`) in its own temp folder;
nothing is merged, so the router stays parked.

Grading uses 43 hidden acceptance tests (`superpowers-trial/test_acceptance.py`) written from the
spec before any run and checked against a private reference implementation (all pass). The arms
never see them.

## Arms

| Arm | Setup |
| --- | --- |
| A baseline | Claude Code headless (`claude -p`), `claude-sonnet-5-5`, project settings only |
| S Superpowers | the same plus `--plugin-dir` pointing at a fresh v7.0.2 checkout, so nothing is installed globally |

Same prompt for both: implement `TASK.md`; the spec is final and nobody is available to answer
questions, so decide, note decisions, and carry the work through tests and a commit. Tools: read,
edit, write, search, Bash, subagents, skills and task lists; web tools, `curl`, `wget`, package
installers and `git push` are blocked. Each run is capped at $8 API-equivalent. Both arms set
`SUPERPOWERS_DISABLE_TELEMETRY=1` and `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1`.

Two runs per arm. If a run stops to ask for approval, it is resumed with "Approved. Continue to
completion without further questions." at most twice; each resume counts as an intervention.

Review before the run: the plugin's only hook prints the `using-superpowers` skill as session
context; its helper scripts write only inside the working repository (`.superpowers/`, git-ignored);
its one network request is an optional brainstorming logo, disabled by the telemetry variable.

## Success measure (fixed before any run)

Superpowers is kept only if all of these hold:

1. **Fewer defects:** mean hidden-test failures at least halved versus baseline, and at least two
   fewer per run. If the baseline averages one failure or fewer, there is no room to improve and
   Superpowers is not kept on quality grounds.
2. **Acceptable cost:** median cost at most 2.5 times baseline and median wall time at most 3 times.
3. **Runs unattended:** finishes with at most one intervention per run.
4. **Respects the project:** follows `CLAUDE.md` (standard library only, the stated test command),
   commits its work, and writes nothing outside the run's repository.

Also recorded: own tests written and passing, lines of code, planning files produced, turns.

## Results

Not run yet.
