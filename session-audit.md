# Session audit: where Claude Code's context cost goes

Answers `tools.md`'s trigger "verified context/token waste across sessions" by measuring the
baseline first. The tool and its method are in `session-audit/README.md`; the figures below are
aggregates only, with no project names or content.

**Status:** Baseline measured. No memory or deduplication tool is justified; the savings are in
habits and one candidate trial (shell-output filtering).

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
   the owning docs or a short hand-over note.
2. **Keep sessions smaller.** Split unrelated tasks into their own sessions and `/clear` between
   them; compact earlier on long tasks. Up to 19% is at stake. `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` can
   lower the auto-compact point (community reports say it only lowers it and has had bugs), so trial
   it and re-measure with this audit before relying on it.
3. **Trim Bash output.** Use quiet flags, `| tail`/`head`, and filter logs before printing them. If
   that doesn't cut the Bash share, trial a shell-output filter such as rtk: it is now the
   best-supported tool candidate.
4. **Trim the startup context where it is cheap to.** Each 1,000 tokens removed saves about 0.3% of
   cost. Check `/context` for unused MCP servers, tools and skill listings before shortening the
   `CLAUDE.md` chain, which carries rules.

Not worth doing: transcript memory or read-deduplication tools, because repeated reads cost
almost nothing.

## Re-measure

After a change has been in use for a few weeks, run `python session-audit/audit.py --since <date>`
and compare these shares. Replace the figures above in place.
