# Ponytail trial

**State: finished.** Both prompts pass; the short rule (arm C) does as well as Ponytail with a tenth of
the text, so it is the one adopted: in use since December 24, 2026 as "Smallest complete change" in
`personal-project/CLAUDE.md`, for every project there. To undo, delete that section.

First check on delivered work (December 24 to January 1, 106 code commits): no sign of skipped tests. New
test cases per 1,000 added lines held in two of the three busiest projects (14.3 to 17.0 and 8.2 to 7.3).
They fell in the third (11.8 to 3.2), where the largest commits without tests were a screen redesign.
Commits did not get shorter (242 to 291 added lines), so no saving shows in real work; the work differs
too much between the periods to measure one. Keep watching for missing tests or edge cases.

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
against the same baseline runs, most of which ran about three hours earlier.

| Task | Work | Hidden tests |
| --- | --- | --- |
| Build (`spec-build.json`) | The Superpowers trial's task: a specified feature of about 300 lines in an empty scaffold | 43 |
| Change (`spec-change.json`) | A short ticket against this repository at `300dbd4` (`TICKET.md`): add a CSV export to a 1,400-line script | 9 |

Four runs per arm and task, 24 in all, each capped at $4. Web, `gh`, `git push`, installers and
subagents are blocked. Rerun: put the reviewed prompt, without its front matter, in a file named by
`PONYTAIL_PROMPT`, set `TRIAL_SOURCE_REPO` to a clone whose history ends at `300dbd4` (later commits hold
the hidden tests), put Claude Code 2.1.355 or later first on `PATH`, then
`python harness/trial.py run ponytail-trial/spec-build.json` (and `-change`).

## Success measure (fixed before any run)

Recommend an arm for daily use only if all of these hold:

1. **Correct:** no more hidden-test failures in total than the baseline.
2. **Cheaper:** the sum of the two tasks' median costs is at least 10% lower, and neither task's median
   is more than 5% higher. Smaller differences are within the noise of four runs.
3. **Complete:** its changes still include tests and the documentation this repository's rules ask for.

Also recorded: lines of code added, output tokens, time and turns.

## Results (24 runs, Opus 5.6 at high effort)

Medians of four runs. Every run passed all its hidden tests.

| Task | Arm | Cost | Output tokens | Time | Code lines | Test lines |
| --- | --- | --- | --- | --- | --- | --- |
| Build | A baseline | $0.62 | 18,500 | 149 s | 348 | 387 |
| Build | P Ponytail | $0.49 (-21%) | 14,100 | 120 s | 252 | 262 |
| Build | C short rule | $0.48 (-23%) | 14,000 | 113 s | 250 | 245 |
| Change | A baseline | $0.60 | 4,900 | 60 s | 26 | 34 |
| Change | P Ponytail | $0.37 (-38%) | 3,900 | 49 s | 19 | 25 |
| Change | C short rule | $0.36 (-40%) | 3,800 | 48 s | 20 | 27 |

| Criterion | P Ponytail | C short rule |
| --- | --- | --- |
| Correct | Met: 0 failures, as the baseline | Met: 0 failures |
| Cheaper, sum of medians | Met: -29% | Met: -32% |
| Complete | Met: tests and README updated in every change run | Met: the same |

- **Build:** the saving is less code and thinking written, and every P and C run cost less than every
  baseline run. Both arms also wrote about half as many tests (about 17 against 31).
- **Change:** most of the saving is reading. Three of four baseline runs printed the whole 1,400-line
  script; no P run and one of four C runs did. Four runs cannot show how much of that is chance.
- **Real sessions will save far less.** These were short, fresh sessions. Opus 5.6 output is 18% of real
  cost, and up to 8% more is that output being cached and re-read, so 23% less output is worth about 4-6%,
  and only if the rule holds up in long sessions and work other than coding.
- **Limits:** two tasks, one model, small Python code. Whether less code is easier to maintain was not
  measured. The change runs also tried the script on the machine's own session logs, so aggregate usage
  figures reached the model; a later trial that runs the auditor should point it at made-up logs.
