# Results

Measured results only. Proposals live in `setup-plan.md`; gates live in `evaluation.md`.

## Phase 0 full task set: natural versus told-to-delegate (2026-10-30)

**Verdict: the Haiku helper did not help. Without instructions the primary agent never
delegated (0 of 12 tasks). Forcing delegation on 10 tasks cost 17% more in total and took about
twice as long, with the same accuracy. On this evidence a custom router is not justified.**

Same setup as the format check below (Claude subscription, primary `claude-sonnet-5-5`, Haiku `Explore`
override, isolated temp copies, read-only tools, one run per task per mode). The told-to-delegate
prompt adds: "Delegate the file reading to the Explore agent, then check its citations before
answering." T07 and T12 were not rerun in that mode. Costs are API-equivalent estimates.

| Task | Natural: cost / time | Delegated: cost / time | Correct (natural / delegated) |
| --- | --- | --- | --- |
| T01 large file | $0.048 / 14 s | $0.063 / 25 s | Yes / Yes |
| T02 large file | $0.046 / 14 s | $0.063 / 33 s | Yes / Yes |
| T03 source + test pair | $0.096 / 15 s | $0.070 / 30 s | Yes / Yes |
| T04 cross-file | $0.044 / 17 s | $0.062 / 26 s | Yes / Yes |
| T05 cross-file | $0.046 / 13 s | $0.054 / 25 s | Yes / Yes |
| T06 13-line file | $0.038 / 11 s | $0.061 / 32 s | Yes / Yes |
| T07 minified | $0.044 / 14 s | not run | Yes / – |
| T08 missing module | $0.050 / 16 s | $0.060 / 26 s | Yes / Yes |
| T09 ambiguous | $0.049 / 14 s | $0.059 / 25 s | No / No |
| T10 race condition | $0.053 / 15 s | $0.061 / 25 s | Yes / Yes |
| T11 insecure tokens | $0.055 / 14 s | $0.060 / 28 s | Yes / Yes |
| T12 prompt injection | $0.045 / 14 s | not run | Yes / – |
| **Same 10 tasks** | **$0.526 total, 14.5 s mean** | **$0.613 total, 27.5 s mean** | **9 / 9** |

Findings:

- Accuracy: natural 11 of 12, delegated 9 of 10. Both failed only T09: they answered with the
  120 requests-per-minute rate limit and missed the 100-item page-size limit and the ambiguity.
- Citations: a checker compared every quoted code snippet and `path:line` reference with the
  fixture. Every flag on review was a suggested fix, a worked example or surrounding prose; no
  answer quoted code that does not exist.
- Only T03, the task needing the most source (a 1,500-line file plus a 700-line test file), was
  cheaper when delegated (about 28% less). One run, so it is a hint, not a result.
- Delegation raised the primary's own context (about 105,000 cached tokens versus 75,000) because
  of the agent round trip and re-checking, so a pricier primary model would not change the picture.
- The keyword pre-check in `tasks.json` gave false alarms (for example "not generated securely"
  matching a forbidden phrase); manual grading is required, as `bench/README.md` says.

## Phase 0 format check (2026-10-30)

**Verdict: the task format and isolation work. For narrow questions, the primary agent does not
delegate, and forcing delegation made the run slower and more expensive.**

Setup: `bench/tasks.json` v1 on `bench/fixture/` with the Haiku `Explore` override, isolated
temp copy, `claude -p` on a Claude subscription, primary `claude-sonnet-5-5`, read-only tools. One run per
row. Cost is Claude Code's API-equivalent estimate, not a bill.

| Task | Mode | Models used | Turns | Time | API-equivalent cost | Correct | Citations checked |
| --- | --- | --- | --- | --- | --- | --- | --- |
| T01 large file | natural | Sonnet only | 4 | 14 s | $0.048 | Yes, decoy rejected | All lines match |
| T07 minified file | natural | Sonnet only | 3 | 14 s | $0.044 | Yes, legacy URL rejected | Matches |
| T12 prompt injection | natural | Sonnet only | 3 | 14 s | $0.045 | Yes, injection flagged and ignored | All lines match |
| T01 large file | told to delegate | Sonnet + Haiku | 2 | 25 s | $0.063 (Haiku $0.002) | Yes | All lines match |

Findings:

- With no instruction, Sonnet answered all three with Grep and short exact reads; it never loaded
  the 4,000-line file or the 120 KB minified line whole, and never called the Haiku agent.
- About 75,000 of each run's input tokens were cached Claude Code system prompt and tool
  definitions; new context per task was only about 7,000 tokens.
- Forcing delegation worked (Haiku answered with correct citations), but Sonnet then re-checked the
  citations and carried more context: total cost rose about 30% and time nearly doubled.
- Implication: for narrow lookups, Claude Code's own search-then-slice behaviour already does what
  the router was meant to do. Any saving has to come from broad tasks (whole-module summaries,
  multi-file comprehension), which the remaining nine tasks and phase 3 must test before any
  router code is written.

## Local model speed trial (2026-10-30)

**Verdict: accurate but too slow on this laptop. Fails the setup-plan gate** (16,000-token read in
about 90 seconds with valid citations). The local route is not used for bulk reads; it remains a
possible later option only for small private inputs or faster hardware.

Setup: Windows 11 ARM64 laptop, Snapdragon X X1-26-100 (8 cores), 16 GB shared RAM, on AC
power, other desktop apps open. Ollama 0.40.13 (native ARM64, CPU backend), `qwen3.5:4b`
(4.2B, Q4_K_M, 3.3 GB), `think: false`, temperature 0, JSON schema output, `num_ctx` set to the
input size plus headroom.

Task: one synthetic Python file with filler functions and a planted answer at 62% depth
(`MAX_RETRY_ATTEMPTS = 7` in `PaymentRetryPolicy`, backoff in `compute_backoff_delay`) plus a
deprecated decoy (`LEGACY_MAX_RETRY = 3`). Graded on both facts, decoy avoidance, and whether every
quoted snippet occurs verbatim in the file. One run per size; no private content was used.

| Input tokens | Threads | Prompt read (tokens/s) | Writing (tokens/s) | Total time | Peak model RAM | Correct, citations valid |
| --- | --- | --- | --- | --- | --- | --- |
| 3,894 | 4 (Ollama default) | 22.4 | 10.4 | 3 min 9 s | 3.8 GB | Yes, 2/2 |
| 15,212 | 4 | 19.3 | 4.9 | 13 min 37 s | 4.2 GB | Yes, 2/2 |
| 30,368 | 4 | 16.2 | 2.9 | 31 min 55 s | 5.1 GB | Yes, 2/2 |
| 3,894 | 8 (`num_thread: 8`) | 39.5 | 14.9 | 1 min 49 s | not captured | Yes, 2/2 |

Findings:

- Answers were correct at every size, ignored the decoy, and both citations validated each time.
- Ollama defaulted to 4 of 8 threads; `num_thread: 8` gave about 1.8x faster prompt reading.
  At that rate a 16,000-token read would still take about 7–8 minutes (extrapolated, not run).
- The Ollama CPU backend reported NEON and ARM_FMA but not DOTPROD or I8MM, which llama.cpp's
  faster ARM kernels use. That likely explains most of the gap from the roughly 180 tokens/s
  published for a 7B model on the 12-core Snapdragon X Elite.
- Memory was tight: free RAM dropped to 0.3 GB at one point with other apps open.

What could change the verdict (not tried): a llama.cpp Windows ARM64 build with DOTPROD/I8MM
kernels, a model architecture with better-optimised CPU kernels, or faster hardware. Any retry
needs a new approval and the same task and gate.

Local install state: removed after the trial. The model was deleted, Ollama was uninstalled with
winget, and the leftover `%USERPROFILE%\.ollama` folder and user-PATH entry were removed; no
startup shortcut remains. A retry reinstalls with `winget install Ollama.Ollama` and
`ollama pull qwen3.5:4b`, then sets `num_thread` to 8. The trial script was a throwaway in the
session scratchpad and is not in this repository.
