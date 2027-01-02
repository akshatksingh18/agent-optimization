# Session audit: where Claude Code's context cost goes

Answers `tools.md`'s trigger "verified context/token waste across sessions" by measuring the
baseline first. The tool and its method are in `session-audit/README.md`; the figures below are
aggregates only, with no project names or content.

**Status:** Baseline measured; unused startup tools cut, startup watch on, idle-resume guard removed.
Compact window 260k confirmed; a 350k trial for Opus 5.6 only is running. Startup trim applied.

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
2%, Edit 3%). Shell output by program: file reads (`cat`, `sed`, `grep`, `head`, `wc` and similar)
77%, Python scripts 7%, and command output a filter such as rtk compresses (`git`, `gh`, `ls`,
`find`, package managers) 11%. Sessions opened at the workspace root carry 75% of the cost.

## What to change

1. **Don't resume a large context after a break of over an hour.** Resuming makes Claude Code write
   the whole prompt to the cache again: about $1.60 for 200k tokens, against about $0.60 for a fresh
   session's startup. Finish or hand over before a long break. After one, start a new session from
   the owning docs or a short hand-over note when that is convenient; resuming is still fine when
   the context is needed (the guard below was removed because the pause got in the way).
2. **Keep sessions smaller by splitting work, not by compacting sooner.** Split unrelated tasks
   into their own sessions and `/clear` between them. Compaction only shrinks a session to about
   104k tokens (75k of startup plus a 29k summary) and rewrites that to the cache, so a window below
   about 260k costs more than it saves (see the trial below).
3. **Trim file reads in Bash, not command output.** Most shell output is file content read with
   `cat`, `sed` and `grep`: search first, then read line ranges rather than whole files. Command
   output a filter such as rtk compresses is about 1% of cost, too little to justify installing one.
4. **Keep the startup context free of unused tools.** Each 1,000 tokens removed saves about 0.3% of
   cost. The unused tools are now removed (see below); the startup watch reports a new tool or
   connector. Check those before shortening the `CLAUDE.md` chain, which carries rules.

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
name. Artifacts would also upload workspace content to claude.ai, which the data egress policy
rules out. A headless run's first request fell from 36,244 to 23,591 tokens with only the
`Artifact` change. Tool lists logged since show the `Artifact`, artifact-server, `visualize`
and suggestion tools gone; the artifact server's instructions still arrive (about 1.2k tokens). The
median startup fell from 75.5k to 58.7k tokens. Undo by removing those entries.

## Idle-resume guard

**Finding.** In the period, 109 requests resumed a main session of 100k+ tokens after its cache
expired, and rewriting those caches cost $140 (about 11% of all cost). Below 100k, 39 more cost $45.

**Change (uninstalled December 13, 2026).** `session-audit/idle_guard.py` is a
`UserPromptSubmit` hook. It was installed December 11 and removed from user settings December 13:
pausing every resumed session interrupted work Akshat meant to continue, which cost more than the
cache rewrite it saved. The code and tests stay for reference. When the session holds 100k+ tokens (`IDLE_GUARD_MIN_TOKENS`) and has been
idle past its cache lifetime, it blocks the first prompt once with the size, idle time and rewrite
cost, and suggests a new session; sending the message again goes through. It never blocks slash
commands (so `/clear` and `/loop` work) or prompts that start with a tag (app events, subagent and
session reports), and any error lets the prompt through.

## Startup watch

**Finding.** Startup tools change without notice, and each change costs every later session. From
November 2 to December 11 the auditor's startup-change report shows the unused `Artifact` tool
(12.9k tokens) in 80 sessions until it was removed, `AskUserQuestion` (1.7k) from November 10 and
the artifact server's tools (6.6k) from December 7; each was found only by measuring by hand. Deny
rules can also fail silently: the suggestion tools still loaded at first after they were denied.

**Change (installed December 13, 2026).** `session-audit/startup_watch.py` is a user-level
`SessionStart` hook. It compares the startup tool list of the newest other session with the parts
seen at startup in the last 30 days, and shows a one-line notice to the user when a new part of
500+ tokens appears, a known one grows by 1,000+ tokens, or a denied tool still loads in a session
started after the settings were last saved. It also says when a model's recent compactions, in
sessions started since that save, miss the configured compact window by over 10%, the silent change
that began the window trial below. Each change is reported once, the first run only
records, and any error stays silent. Replayed over the period's 94 session startups it gave 5
notices: `AskUserQuestion` and the artifact server on the days they arrived, plus three that come
from the replay itself (its first list was a small headless one, and today's deny rules applied to
older sessions). A headless run showed the notice in the transcript as a hook message and in no API
request; a run takes about one second. Its first real run recorded 28 startup parts. Undo by
removing the `SessionStart` entry from user settings.

## Auto-compact window trial

**Finding.** The user settings intend `autoCompactWindow: 260000`, and until December 2 Claude Code
compacted at a median 229k tokens. From December 3 it compacted at 367k: per-model
`modelSettings.<model>.autoCompactWindow: "auto"` entries, which take precedence over the top-level
key, restored the 1M models' default window of about 400k. Comparing the two periods:

| Window | Period | $ per request (incl. compaction calls) | Mean prompt | Share of cost at 200k+ |
| --- | --- | --- | --- | --- |
| 260k | Nov 14 – Dec 2 | $0.091 | 159k | 23% |
| auto (~400k) | Dec 3 – Dec 11 | $0.101 | 225k | 69% |

The periods' work differs, so `--what-if` replays each period under other windows (cost change
against what really happened):

| Replayed period | 200k | 260k | 300k | 400k |
| --- | --- | --- | --- | --- |
| Dec 3–11, auto window, Opus 5.5 | -9% | -13% | -11% | -1% |
| Dec 12–21, 260k window, mostly Opus 5.5 | +5% | +5% | +8% | +20% |
| Dec 22–24, 260k window, Opus 5.6 | +36% | +6% | +1% | +6% |

The row for the window in use shows the simulation's error: it lands within 5% of the real cost and
15% of the real number of compactions, except for eight extra ones in the auto period. The simulation
holds the work constant and estimates the unlogged compaction calls from one session's cost record.

**Judge Opus 5.6 per tool call, not per request.** Sessions on it compact about every 20 requests
instead of every 120; the next section shows why.

**Change (applied December 11, 2026).** Every `modelSettings` entry is now `autoCompactWindow:
260000`, matching the top-level key; undo by setting them back to `"auto"`. Sessions already
running keep their old window until restarted.

**Result: keep 260k.** Checked December 24, two days before the planned end, against the measure fixed
before the trial (December 12–24, 11,771 requests):

| Criterion | Result |
| --- | --- |
| Median compaction at 215k–245k tokens | Met: 229k |
| At most $0.098 per request, compaction calls included | Met: $0.095, 5% below the auto period, although Opus 5.6 costs more per request |
| No session visibly lost context it needed | None reported; not checked session by session |

**Running trial: 350k for Opus 5.6 only (applied December 24, 2026).** Its replay over December 22–24
gives -1% at 350k against +6% at 260k, so about 7% less, which is close to the simulation's error and
rests on three days. The setting is `modelSettings.claude-opus-5-6.autoCompactWindow: 350000`; a debug
log confirmed that new Opus 5.6 sessions use it and Opus 5.5 keeps 260k. Sessions already running may
keep the old window until restarted. To undo, remove that entry.

Success measure, fixed before the trial. Check it once Opus 5.6 has compacted at least 50 times near the
new size, over at least three sessions, with
`python session-audit/audit.py --since 2026-12-25 --what-if 260k,300k,350k,400k --compare session-audit/baselines/2026-12-22-to-12-24.json`.
Keep 350k if:

1. the median Opus 5.6 compaction in sessions started after the change happens at 300k–335k tokens;
2. the replay of the trial period puts 350k at least 3 points below 260k;
3. cost per tool call is no higher than before at the same effort ($0.087 high, $0.064 medium);
4. no session visibly got worse with the longer context.

Otherwise remove the entry. The startup trim and the short-code rule (`ponytail-trial.md`), applied the
same day, also lower cost per tool call a little, so criterion 2 decides and criterion 3 only guards
against a rise.

So far (January 2, 2027): 22 compactions in five sessions, median 324,000 tokens, so criterion 1 is on
course. The replay puts 350k 2 points below 260k, short of criterion 2, but nearly all of it comes from
sessions still on the old window. Too early to decide.

## Opus 5.6 works in bigger steps

| Since December 12, by effort | Opus 5.5 high | Opus 5.6 high | Opus 5.6 medium |
| --- | --- | --- | --- |
| Requests | 9,291 | 1,819 | 734 |
| Cost per request / per tool call | $0.071 / $0.064 | $0.168 / $0.084 | $0.131 / $0.073 |
| Tool calls per request | 1.1 | 2.0 | 1.8 |
| Tool output per call | 350 tokens | 1,350 tokens | 1,040 tokens |
| Context added per request | 1.5k tokens | 6.2k tokens | 4.7k tokens |

Part of the higher cost per request is more work per request; the rest is larger shell output. The
median Bash result is 4,200 characters against 700, and the change shows inside the same long
sessions after the model switch, so it comes from the model rather than the work or the effort level.
Medium effort looks about 13% cheaper per tool call than high, but on different sessions, so that is
a lead and not a measured saving.

Claude Code's `bashOutputMaxChars` setting (default 30,000 characters) saves longer output to a file
and shows Claude a 2,000-character preview. On the Opus 5.6 days a 10,000 limit would cut 30% of shell
results and save at most 9%, but it loses money if Claude reads back more than half of them, since
each read-back is another request over the whole context. Most of these results are file content
Claude goes on to use: after 93% of Opus 5.6 file reads over 8,000 characters, one of the next 40
tool calls names the same file again (83% read it again, 86% use it in another command or edit).
That matches file names, not the lines used, so it can't show how much of each read was needed.
**Don't lower the limit; ask for narrower reads instead** (point 3 above). A
[controlled study](https://arxiv.org/abs/2607.12161) found the same effect: the strongest compression
it tested cut tool output 38% and raised Claude Code's billed cost 7%, partly through extra
retrieval. If a later model or setting changes this, re-check with `--output-cap`.

## What starts the cost

From December 12 to 23 (13,169 requests, $1,051), by what started the turn: prompts typed by the user
51% ($1.72 each), schedules and loops 32% ($0.73 each, 461 of them), finished background tasks 13%
($0.40 each) and messages from other sessions 1%. The five-hour usage limit was reached in 16
separate windows and the weekly one once. A schedule in a large session is the costly case, because
every wake-up reads the whole context: run it in a small session, or at an interval that matches how
often there is something to do.

On December 24 and early 25, once several sessions worked together, messages from other sessions grew to
20% of cost (111 turns, $0.83 each). Most asked for real work, but 46 of them led to no edit, command
with an effect, reply or delegation and cost 2.4%. The workspace's `working-preferences.md` therefore
asks sessions to message each other only when the other must act or decide. The auditor's
"By what started the turn" line shows whether the share falls.

The weekly limit that reset on December 25 ran out ten hours early, after at least $896 at API prices
(some older transcripts are missing). Scheduled loops were 30% of that week and 62% of its last day.
In the desktop app a session can read the percent used and the reset time of both limits with the
`get_usage` tool, so a loop can check first and do a minimal round when usage runs ahead of the week.

Checking is not free. From December 26 to 30 one loop made 208 rounds, every 30 minutes, that only ran that
check in a conversation of about 168,000 tokens: about $18, 5% of the week's cost. Waiting in one go is cheaper
when the wait is long. A check round reads the cached context twice, and a round after more than an hour
writes it again once, which costs as much as 20 check rounds at Opus 5.6 prices, whatever the context size.
So a loop that is ahead of pace should:

- keep its schedule if use will be level with the week within 20 rounds (10 hours at 30 minutes);
- otherwise replace the schedule with a single round at that time, 1.68 hours after the reset for each percent
  used, which checks again and restores the schedule.

## Repository structure against loaded items

Since December 12 (11,200 requests, about $1,000), the auditor's newer lines compare the two places
where structure could matter:

| Where | Share of cost |
| --- | --- |
| Printed contents of all files, 11,800 different ones in 35,000 reads (273 tokens each on average) | 9.5% |
| The costliest single file | 0.3% |
| Connectors and tools loaded in current sessions but never called | 3.6% |
| 36 of 43 listed skills, never used (4,300 tokens) | 1.6% |
| Context written to the cache again after compactions (75k of a median 116k tokens, 244 times) | 14% |
| Scheduled turns that edited, committed, sent and delegated nothing (222 of 454) | 2% |

**Don't split or rearrange files to save tokens.** Agents already read slices, and the cost is
spread too thinly for any file or folder to matter. The `CLAUDE.md` chain is about 3,700 tokens, or
1.4% of cost, and carries rules. Studies disagree on what such files do: [one](https://arxiv.org/abs/2602.11988)
found they raise cost by over 20% without solving more tasks, [another](https://arxiv.org/abs/2601.20404)
found faster runs at about the same tokens. Both support keeping them short.

**Startup trim (applied December 24, 2026).** Loaded items that were never used cost an estimated 4.5%,
because each 1,000 tokens present in every context cost about 0.4% (they are written again after every
compaction). The user settings now:

- list 37 unused skills by name only with `skillOverrides` (1.6%); they stay usable by name, including
  those synced from claude.ai;
- register the reverse-engineering server in its own project only (3,700 tokens, 1.6%);
- deny `ReportFindings` (0.4%) and the document, music and Chrome connectors (1.1% together).

A one-word headless session on Claude Code 2.1.355 fell from 31,001 to 23,461 startup tokens (-24%). In
real desktop sessions the median fell from 58,679 to 52,779 (-10%; December 25 to January 1, few new
sessions), worth at most about 2% of cost. That is too small to see in cost per request, which moves far
more with the kind of work. The context after a compaction has not visibly shrunk: a median 112,000 tokens
in ten compactions of sessions started after the trim.
A claude.ai connector has a different tool prefix in the desktop app (its ID) and in the command line
(`mcp__claude_ai_<name>`), so deny both. Denying a connector removes its tools, but its instructions may
stay (about 465 tokens for the document connector). To undo, restore the settings backup made before it.

## What a compaction adds back

A compaction leaves about 45,000 tokens of conversation, but the next request holds a median 116,000.
Besides the system prompt and tools, Claude Code adds back (mean tokens, 258 compactions since
December 12): names of on-demand tools 7,600, skill list 5,900, server instructions 3,800, full text of
skills used earlier 3,600, instruction files 2,900. The startup trim shrinks the first three.

Used skills cost 1.2% of cost this way: each keeps up to about 5,000 tokens for the rest of the session.
One large bundled reference guide is 0.7% on its own, all from two long sessions that
opened it once. Continuing in a new session drops it. Next candidate: list that
guide by name only, so that it opens on request rather than whenever its topic comes up.

### What gets read again

A third of the shell and file output since December 25 (33%, 2.3M tokens) is lines the same session had
already been shown before a compaction; from December 12 to 23 it was 29%. Writing and carrying those
lines costs 4% of everything, against 12% for all shell output. That is an upper bound on the waste,
because part of it is checking a file that changed since. The auditor's "Read again after a compaction"
line tracks it.

After the 350k trial, which should lower it by itself, the thing to try is asking compaction summaries
to keep the file paths and line ranges still in use, so that a session goes back to those lines and not
to whole files. Changing that now would blur the trial.

## Later candidate: compact idle sessions from 100k

Claude Code compacts an idle session just before its cache expires, from 200k tokens by default.
`--idle-compact` estimates that starting at 100k (the lowest allowed) saves 1–2% more of the cost
since December 12, counting the summaries of sessions nobody returned to. It never interrupts a prompt,
unlike the removed guard. The setting is `env.CLAUDE_CODE_IDLE_COMPACT_MIN_TOKENS: "100000"` in the
user settings. Change it apart from the Opus 5.6 window, so that the two effects do not mix.

## Later candidate: start each loop round in a fresh session

Four long sessions with recurring prompts account for about 30% of the cost since December 12. A round
there starts on 145,000–158,000 tokens of old conversation, against about 60,000 for a new session.
Replaying their rounds as new sessions that read a hand-over file gives these estimates, not measurements:

| Tokens each round must read again | Start already cached | Effect on the cost of the loops |
|---|---|---|
| 20,000 | Yes | 14–36% less, about 5% of all cost |
| 40,000 | Yes | From 17% less to 15% more, about even overall |
| None | No | From 20% less to 33% more |

The start is usually cached if the schedule repeats within the hour: 110 Sonnet sessions started 5–60
minutes after the previous one had 97% of it cached; after longer gaps it was 35%. Rounds of one or two
requests are cheaper in the old session, so this suits rounds that do real work, on a schedule of an
hour or less, with a short hand-over file. A small published test agrees that neither extreme is best:
[new sessions for every task cost 33.5% more](https://hackernoon.com/an-experimental-comparison-of-six-ai-agent-session-reset-policies)
than for every third task. Try it on one loop first; it overlaps with idle compaction.

## Re-measure

After a change has been in use for a few weeks, run `python session-audit/audit.py --since <date>
--compare <earlier since>:<until>`. Replace the figures above in place. Claude Code deletes old
transcripts (30 days by default), so the November baseline can no longer be recomputed.
`session-audit/baselines/` keeps the headline figures of later periods, written with `--save` and
usable with `--compare <file>`; save one before each change that will be judged weeks later. Sessions
deleted before then disappear from reports at once, so a period's totals can fall; the saved file is then
the fuller record.
