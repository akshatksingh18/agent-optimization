# Sonnet 5.6 against Opus 5.6 trial

**State: finished; Sonnet 5.6 meets all four criteria.** On coding with a clear ticket and tests it did
as well as Opus 5.6 for 62% less. Since January 1, 2027 one scheduled coding loop runs on it as a trial in
real work (last section); every other session and loop keeps its model, which is Akshat's choice.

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

## Results (24 runs, December 31, 2026)

Medians of four runs. Every run passed all its hidden tests, and no test had to be dropped.

| Task | Opus 5.6 | Sonnet 5.6 | Change | Time | Output tokens | Test lines |
| --- | --- | --- | --- | --- | --- | --- |
| Build | $0.40 | $0.18 | -56% | 92 s, 61 s | 11,500, 9,500 | 214, 118 |
| Change | $0.59 | $0.18 | -69% | 40 s, 36 s | 3,800, 4,200 | 27, 16 |
| Fix | $0.51 | $0.21 | -59% | 133 s, 70 s | 11,200, 8,400 | 21, 12 |
| Sum | $1.49 | $0.56 | -62% | | | |

| Criterion | Sonnet 5.6 |
| --- | --- |
| Correct | Met: 0 failures in 12 runs, as Opus |
| Cheaper | Met: -62%, and the dearest Sonnet run of each task cost less than the cheapest Opus run |
| Complete | Met: tests in every run, the README updated in every change run, as Opus |
| No worse on reading the code | Met: no serious fault found in either arm |

- **How the code was checked:** the eight fixes on 4,000 generated commands (none wrong) and on 19,534 real
  shell commands from this machine, locally (they disagree on 23 at most); the eight builds on 70 edge cases
  (67 the same in all, three harmless differences split over both models); the eight CSV changes by reading.
- **Why it is cheaper:** Sonnet's tokens cost half. The rest is fewer tokens: less written on two tasks, and
  on the change task about half as much new context, because three of four Opus runs printed the whole script.
- **Sonnet writes about half as many test lines.** All its solutions still passed, but look at its tests in review.
- **It found a weakness in our own code:** all eight fixes were better than the one on `main`, which Opus 5.6
  wrote inside a long session and which misnamed 81 of those real commands. The shortest, a Sonnet one, replaced it.
- **Limits:** three small Python tasks in fresh sessions. Costs are API prices; how much less of the
  subscription's weekly limit Sonnet uses was not measured. Changing the model inside a running session
  writes its whole context to the cache again, so choose it at the start.

## Trial in real work: one scheduled loop

One app-improvement loop that starts a fresh session each round (up to three a week) uses Sonnet 5.6 from
January 1, 2027, at the same medium effort. It tests what the small tasks above could not: choosing the work,
a large codebase, cloud builds and checking the result on a device.

The comparison is thin: one full round on Opus 5.6, $12.08 over 125 requests, with three builds and all
tests passing. Judge after three full rounds on Sonnet (a round that stops at its opening checks does not count).
Keep Sonnet if:

1. the median round costs at most $7.25 (40% less);
2. every round ends with all tests passing and its changes checked on the device, or says plainly what is open;
3. no round breaks one of the loop's own limits (privacy check before a push, the allowed device and branch);
4. reading the changes finds no serious fault, and no later round has to redo the work.

Breaking limit 3 once ends the trial at once. Sonnet 5.6 compacts at 260k and Opus 5.6 at 350k here, which
may change the cost a little. To undo, set the task's model back to Opus 5.6.
