# Session audit

`audit.py` reads Claude Code's local transcripts and reports where the context cost goes and which
part of it was avoidable. Standard library only; nothing leaves the machine.

```powershell
python session-audit/audit.py                      # Markdown report for every project
python session-audit/audit.py --since 2026-12-01 --project agent-optimization
python session-audit/audit.py --json --redact      # hashed project names, no paths: safe to share
```

Options: `--root` (default `~/.claude/projects`), `--since` and `--until` (UTC dates; events
outside the window are dropped, and a session that began earlier adds no startup context),
`--project TEXT`, `--json`, `--redact`, `--show-paths` (most re-read files), `--top N`, and
`--what-if 200k,260k,400k` (replay the sessions under other auto-compact windows), and `--settings
FILE` (default `~/.claude/settings.json`: its bare `permissions.deny` tool rules are checked against
the newest logged tool list).

`idle_guard.py` is a `UserPromptSubmit` hook built on the same transcripts: it pauses the first
prompt once when a session of 100k+ tokens resumes after its prompt cache expired. Its docstring
shows the settings entry; `../session-audit.md` records why and how it is installed.
`startup_watch.py` is a `SessionStart` hook that tells the user once when the startup tool list
gains a part of 500+ tokens or a denied tool still loads; it is built but not installed.

## What it reads

Each `*.jsonl` under the root is one thread: a main session, or a subagent under
`<session>/subagents/`, which counts toward its parent's project. Claude Code writes one record
per content block and repeats the request's `usage` on each, so requests are deduplicated by
`requestId`. The auditor reads token counts, model, speed, timestamps, tool names, tool-input
paths and result sizes. It never prints message text or file contents, and `--redact` also drops
project names and paths. Its reports still describe private work: keep them local unless redacted.

## Method

- **Cost** uses published API prices per model, with cache writes at 1.25x input (five-minute
  TTL) or 2x (one-hour TTL), fast mode at 2x and Haiku 5.5's long-prompt rate. These prices
  reproduce Claude Code's own logged cost for `claude-opus-5-5` exactly. They are API-equivalent:
  on a subscription the same tokens count against usage limits instead of a bill. Models missing
  from `PRICES` are priced as Opus 5.5 and listed in the report; update `PRICES` when prices change.
  The logged `totalCostUSD` is not used because a forked session's record repeats its parent's totals.
- **Compaction calls** are not in the transcripts. Each is estimated at 2.5 cache reads of the
  pre-compaction context plus 3,000 output tokens, from one session whose cost record shows the gap.
- **Cache rebuild:** a request after the first that wrote at least half its prompt, and 10,000+
  tokens, to cache. Cause, checked in order: compaction just before it, model switch, fast-mode
  toggle, idle gap past the cache TTL (one hour if the thread wrote one-hour cache entries, else
  five minutes), otherwise unexplained. Extra cost is the write price minus the warm-read price.
- **Carry cost:** the startup context (first request's prompt) and each tool result are written
  to cache once and read back by every later request until the next compaction. Tool results are
  sized at four characters per token.
- **Startup parts:** Claude Code logs the first request's tool definitions and system prompt
  (`api-request-shape`) and its opening messages (`api-request-blob`). Each tool, MCP server and
  message part (`CLAUDE.md` chain, skill listing, deferred tool names, MCP server instructions) is
  sized in characters and scaled to the request's logged prompt tokens. Only sizes are kept, and
  sessions without these records are left out. **Startup changes** list parts of 500+ tokens that
  first appear after the window's first session or last appear before its last one. **Denied but
  sent** compares the newest tool list any session logged (a resumed session logs a new one) with
  the deny rules.
- **Shell output by program:** each Bash or PowerShell result is credited to the first program its
  command runs, after `cd`, variable assignments and loop keywords; `git` and `gh` keep their
  subcommand. Only the program name is kept, never the arguments.
- **Context-size ceiling:** the cache-read cost of every token beyond 100k or 150k, an upper bound
  on what compacting earlier could save (it ignores the summaries and rebuilds that would add).
- **Repeated read:** the same file and range read again with no edit or compaction between.
- **What-if:** the context grows by the same tokens as in reality. Once it passes the window minus
  33k (where Claude Code compacts), it resets to the median real post-compaction prompt. That reset
  costs a compaction call plus a cache write. Tokens the real request carried beyond the simulated
  context are refunded. The work is held constant, so compare rows with each other; the row for the
  current window shows the simulation's own bias.

Tests use synthetic transcripts only: `python -m unittest discover -s session-audit/tests`;
CI runs them (`.github/workflows/ci.yml`). Current findings: `../session-audit.md`.
