# Sonnet 5.6 against Opus 5.6 trial

**State: running.** No result yet.

## Question

[claude-model-router](https://github.com/Manuele-T/claude-model-router/blob/main/findings-recap/5.6-findings.md)
reports that Sonnet 5.6 alone passed every fair hidden test in 66 coding runs on 15 jobs in two public
projects, for 27-56% of what Opus 5.6 cost. Nearly all work here runs on Opus 5.6. Does Sonnet 5.6 do
this workspace's kind of coding as well, for clearly less?

## Arms and tasks

Both arms: headless Claude Code 2.1.358, medium effort (what most work here uses), project settings only,
and the "Smallest complete change" rule in the repository's `CLAUDE.md`. O is Opus 5.6, S is Sonnet 5.6.

| Task | Work | Hidden tests |
| --- | --- | --- |
| Build (`model-trial/spec-build.json`) | The Superpowers trial's task: a specified feature in an empty scaffold | 43 |
| Change (`model-trial/spec-change.json`) | The Ponytail trial's ticket: a CSV export for a 1,400-line script | 9 |
| Fix (`model-trial/spec-fix.json`) | A real bug in this repository at `deef96e`, whose first fix by Opus 5.6 was wrong: naming the program after a shell assignment with quotes and substitutions | 9 (`model-trial/test_fix.py`) |

Four runs per arm and task, 24 in all, each capped at $3. Rerun: set `TRIAL_SOURCE_REPO` to a clone whose
history ends at the spec's `ref` (later commits hold the answers), put the Claude Code version above first
on `PATH`, then `python harness/trial.py run model-trial/spec-fix.json` (and the other two).

## Success measure (fixed before any run)

Recommend Sonnet 5.6 for coding work with a clear ticket and tests only if all of these hold:

1. **Correct:** no more runs with a hidden-test failure than Opus. A test that rejects a right solution
   is dropped for both arms, and the doc says so.
2. **Cheaper:** the sum of the three tasks' median costs is at least 30% lower, and no task's median is
   higher.
3. **Complete:** its changes include tests and the documentation the repository's rules ask for, as often
   as Opus's.
4. **No worse on reading the code:** no more serious faults (wrong behaviour the tests miss) than Opus.

It says nothing about planning, research, long sessions or unclear requests.
