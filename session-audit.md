# Session audit: where Claude Code's context cost goes

Answers `tools.md`'s trigger "verified context/token waste across sessions" by measuring the
baseline first. The tool and its method are in `session-audit/README.md`; the figures below are
aggregates only, with no project names or content.

**Status:** Baseline measured; unused startup tools removed and the idle-resume guard installed on
December 11. The auto-compact window trial runs to December 26, 2026. Shell-output filtering is the next candidate trial.

## Data

94 main sessions and 44 subagent threads from November 2 to December 11, 2026: 13,167 API
requests, $1,210 at published API prices (98% Claude Opus 5.5). On a subscription this is not a
bill, but the same tokens count against usage limits, which this research has hit twice.

## Findings

| Where the cost goes | Share of cost |
| --- | --- |
| Cache writes / cache reads / output | 40% / 39% / 20% |
| Requests sent with more than 100k tokens of context | 95% |
| Cache reads of context beyond 100k (beyond 150k) | 19% (10%), the ceiling on earlier compaction |
| Startup context (median 75.5k tokens, max 84k) carried through each session | 13%, about $3.20 per 1,000 tokens over the period |
| Cache rebuilt after an idle gap past the one-hour TTL (100 times) | 11% |
| Bash output carried in context (7.6M tokens; 201 outputs over 5,000 tokens) | 10% |
| Read output carried in context | 2% |
| Rebuilds after compaction (62) / model switch (25) | 3% / 3% |
| Repeated file reads (16, about 200 tokens) | under 0.1% |

Cache hit ratio is 97%, compaction fires at a median of 231k tokens, and tool errors are rare (Bash
2%, Edit 3%). Sessions opened at the workspace root carry 75% of the cost.

## What to change

1. **Don't resume a large context after a break of over an hour.** Resuming makes Claude Code write
   the whole prompt to the cache again: about $1.60 for 200k tokens, against about $0.60 for a fresh
   session's startup. Finish or hand over before a long break. After one, start a new session from
   the owning docs or a short hand-over note. The idle-resume guard (below) now pauses the first
   message to such a session once, as a reminder.
2. **Keep sessions smaller by splitting work, not by compacting sooner.** Split unrelated tasks
   into their own sessions and `/clear` between them. Compaction only shrinks a session to about
   104k tokens (75k of startup plus a 29k summary) and rewrites that to the cache, so a window below
   about 260k costs more than it saves (see the trial below).
3. **Trim Bash output.** Use quiet flags, `| tail`/`head`, and filter logs before printing them. If
   that doesn't cut the Bash share, trial a shell-output filter such as rtk: it is now the
   best-supported tool candidate.
4. **Keep the startup context free of unused tools.** Each 1,000 tokens removed saves about 0.3% of
   cost. The unused tools are now removed (see below); recheck the startup parts when a new tool or
   connector appears, before shortening the `CLAUDE.md` chain, which carries rules.

Not worth doing: transcript memory or read-deduplication tools, because repeated reads cost
almost nothing.

## Startup context trim

**Finding.** Claude Code logs each session's first request: its tool definitions, system prompt and
opening messages. The auditor sizes their parts, scaled to the logged token count. Mean tokens per
session over 96 desktop sessions:

| Part | Tokens | Used in the period? |
| --- | --- | --- |
| Built-in system prompt | 11,600 | fixed |
| `Artifact` tool | 10,900 | never called |
| Built-in browser tools | 7,500 | 433 calls, kept |
| Skill listing | 6,800 | kept: descriptions trigger skills |
| `CLAUDE.md` chain | 6,700 | kept: carries the rules |
| PowerShell tool | 3,300 | 272 calls, kept |
| Plugin and skill suggestion tools | 2,000 | never called |
| Inline widget tools (`visualize`) | 1,400 | never called |

**Change (applied December 11, 2026).** User settings now set `enableArtifact: false` and deny the
`Artifact`, `SuggestPluginInstall`, `SearchPlugins`, `SuggestSkills` and `mcp__visualize` tools by
name, which removes their definitions from context. Artifacts would also upload workspace content
to claude.ai, which the data egress policy rules out. A headless run's first request fell from
36,244 to 23,591 tokens with only the `Artifact` change. Expected effect: about 16k fewer startup
tokens (75.6k to about 60k) and about 4% lower cost. Undo by removing those entries.

## Idle-resume guard

**Finding.** In the period, 109 requests resumed a main session of 100k+ tokens after its cache
expired, and rewriting those caches cost $140 (about 11% of all cost). Below 100k, 39 more cost $45.

**Change (installed December 11, 2026).** `session-audit/idle_guard.py` runs as a user-level
`UserPromptSubmit` hook. When the session holds 100k+ tokens (`IDLE_GUARD_MIN_TOKENS`) and has been
idle past its cache lifetime, it blocks the first prompt once with the size, idle time and rewrite
cost, and suggests a new session; sending the message again goes through. It never blocks slash
commands (so `/clear` and `/loop` work) or prompts that start with a tag (app events, subagent and
session reports), and any error lets the prompt through. Verified by tests, by running the installed
command on a synthetic idle transcript (blocked once, then allowed) and by a normal headless run.
A real pause in the desktop app is not yet observed. Undo by removing the hook from user settings.

## Auto-compact window trial

**Finding.** The user settings intend `autoCompactWindow: 260000`, and until December 2 Claude Code
compacted at a median 229k tokens. From December 3 it compacted at 367k: per-model
`modelSettings.<model>.autoCompactWindow: "auto"` entries, which take precedence over the top-level
key, restored the 1M models' default window of about 400k. Comparing the two periods:

| Window | Period | $ per request (incl. compaction calls) | Mean prompt | Share of cost at 200k+ |
| --- | --- | --- | --- | --- |
| 260k | Nov 14 – Dec 2 | $0.091 | 159k | 23% |
| auto (~400k) | Dec 3 – Dec 11 | $0.101 | 225k | 69% |

The periods' work differs, so `--what-if` replays the auto period under other windows. Compared
with its own 400k row, 260k is about 4% cheaper, 200k about the same, and 150k over 60% dearer
(constant compaction). On the 260k period, 200k is 16% dearer. The simulation is rough: it holds the
work constant and estimates the unlogged compaction calls from one session's cost record.

**Change (applied December 11, 2026).** Every `modelSettings` entry is now `autoCompactWindow:
260000`, matching the top-level key; undo by setting them back to `"auto"`. Sessions already
running keep their old window until restarted.

**Success measure, fixed before the trial.** On December 26, run
`python session-audit/audit.py --since 2026-12-12 --what-if 200k,260k,400k`. Keep 260k if:

1. it took effect: the median compaction happens at 215k–245k tokens (near 367k means something
   rewrote the per-model entries; find what before retrying);
2. cost per request, compaction calls included, is no higher than $0.097: the auto period's $0.101
   less about 4% for the startup trim applied the same day (the idle-resume guard may lower cost
   further, so if this is the only criterion met, decide on 1 and the `--what-if` rows);
3. no session visibly lost context it needed after a compaction (note any that do).

Otherwise set the per-model entries back to `"auto"`. Either way, record the result here.

## Re-measure

After a change has been in use for a few weeks, run `python session-audit/audit.py --since <date>`
and compare these shares. Replace the figures above in place.
