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
`--project TEXT`, `--json`, `--redact`, `--show-paths` (most re-read files), `--top N`, and:

- `--by day` or `--by week`: a table of the main figures per period.
- `--compare 2026-12-03:2026-12-12` or `--compare FILE.json`: the main figures beside those of an
  earlier window or a saved baseline.
- `--save FILE.json`: also write a baseline. It holds headline figures and model names only, never
  project, session, tool, skill or path names. `baselines/` keeps the ones worth comparing with.
- `--sessions N`: the N sessions that cost most (`--redact` hashes their names).
- `--files N`: the N files whose printed contents cost most, by project and file name (dropped by
  `--redact`).
- `--output-cap 10k,20k`: estimate a lower `bashOutputMaxChars`, in characters.
- `--what-if 200k,260k,400k`: replay the sessions under other auto-compact windows.
- `--idle-compact 100k,150k,200k`: estimate compacting idle sessions from each context size.
- `--settings FILE` (default `~/.claude/settings.json`): its bare `permissions.deny` tool rules are
  checked against the newest logged tool list, and its `autoCompactWindow` values against where each
  model's sessions really compact.
- `--workers N`: processes that read the logs (default up to 4; small sets are read in one).

`startup_watch.py` is an installed `SessionStart` hook that tells the user once when the startup
tool list gains a part of 500+ tokens, a denied tool still loads, or a model's last three or more
automatic compactions, in sessions started since the settings were last saved, miss the configured
`autoCompactWindow` by over 10%. `idle_guard.py`, a
`UserPromptSubmit` hook that paused the first prompt after a large session's cache expired, is not
installed. Each docstring shows its settings entry; `../session-audit.md` records why.

## What it reads

Each `*.jsonl` under the root is one thread: a main session, or a subagent under
`<session>/subagents/`, which counts toward its parent's project. Claude Code writes one record
per content block and repeats the request's `usage` on each, so requests are deduplicated by
`requestId`. The auditor reads token counts, model, speed, timestamps, tool names, tool-input
paths, file names in reading commands and result sizes. It never prints message text or file contents,
and `--redact` also drops project names, file names and paths. Its reports still describe private work: keep them local unless redacted.

## Method

- **Cost** uses published API prices per model, with cache writes at 1.25x input (five-minute
  TTL) or 2x (one-hour TTL), fast mode at 2x and Haiku 5.5's long-prompt rate. These prices
  reproduce Claude Code's own logged cost for `claude-opus-5-5` exactly. They are API-equivalent:
  on a subscription the same tokens count against usage limits instead of a bill. A model missing
  from `PRICES` is priced as the newest listed model of its family and listed in the report; update
  `PRICES` when prices change.
  The logged `totalCostUSD` is not used because a forked session's record repeats its parent's totals.
- **Compaction calls** are not in the transcripts. Each is estimated at 2.5 cache reads of the
  pre-compaction context plus 3,000 output tokens, from one session whose cost record shows the gap.
- **Turn starters:** each request counts toward the latest prompt before it, by the transcript's
  `turnOrigin`: you, a schedule or loop, a finished background task, another session, or the app.
  Subagent threads are their own group. Effort and skill come from each response's own record.
- **Usage limits:** refused requests, counted once per limit type and reset time.
- **Cache rebuild:** a request after the first that wrote at least half its prompt to cache, 10,000+
  tokens of it already sent by the previous request (growth alone does not count). Cause, checked in order: compaction just before it, model switch, fast-mode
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
- **Loaded but never used:** connectors, built-in tools and skills in the lists every context starts
  with, sized from the newest tool list, deferred tool names, connector instructions and skill
  listing. Their price is a cache write at the start and after each compaction plus a read by every
  other request. An item that fewer than half of the five newest sessions load is left out, as is a tool
  no session starts with (loaded on demand). `--redact` drops them,
  since connector names can identify accounts.
- **After a compaction:** size of the next request and the part of it written to the cache again.
- **Skills added back:** Claude Code keeps the text of each skill used in a session and adds it again
  after every compaction. Its cost is one cache write plus the reads until the next compaction.
- **Quiet scheduled turns:** no edit tool, delegation or message, and no shell command that looks as if
  it writes a file, commits or publishes. Unclear commands count as work, so the figure is a minimum.
- **Files:** a `Read` result, or the output of a shell command that starts with a reading program,
  shared equally between the file names in it. Files of the same name in one project add up.
- **Copied sessions:** a session branched from another starts with a copy of its history. The shared
  requests, turns, results and compactions count once, for the session that has them in its middle.
  If both start with them, the shorter session counts as the copy.
- **Falling totals:** a deleted transcript takes its requests out of every later report. Save a
  baseline for figures you need to keep.
- **By model:** one row per model and effort level. Tool calls and results belong to the request that made them. Context added is the
  growth from one request to the next on the same model, without compactions.
- **Output cap:** a shell result over the cap saves its carry cost beyond a 2,000-character preview.
  A read-back saves nothing and adds a request that reads the whole context, so the report gives the
  most a cap could save and the share of read-backs above which it loses money.
- **Shell output by program:** each Bash or PowerShell result is credited to the first program its
  command runs, after `cd`, variable assignments and loop keywords; `git` and `gh` keep their
  subcommand. Only the program name is kept, never the arguments.
- **Context-size ceiling:** the cache-read cost of every token beyond 100k or 150k, an upper bound
  on what compacting earlier could save (it ignores the summaries and rebuilds that would add).
- **Repeated read:** the same file and range read again with no edit or compaction between.
- **Read again after a compaction:** lines of 30 characters or more in Bash, PowerShell, Read or Grep
  output that the same session was last shown before a compaction, without line-number prefixes. Only
  a hash of each line is kept. An upper bound on the waste: some of it is checking an edited file.
- **What-if:** the context grows by the same tokens as in reality. Once it passes the window minus
  33k (where Claude Code compacts), it resets to the median real post-compaction prompt. That reset
  costs a compaction call plus a cache write. Real automatic compactions are taken out and refunded,
  so larger windows can be tried too; compactions the user asked for stay. Tokens above or below
  the real prompt are charged or refunded. The work is held constant, so compare rows with each
  other; the row for the current window shows the simulation's own error.
- **Idle compaction:** each pause past the one-hour cache that was not compacted is replayed as a
  summary plus a small cache write instead of a full one, with the smaller prompt read until the next
  compaction. A session that was never resumed counts as the cost of a wasted summary.

Tests use synthetic transcripts only: `python -m unittest discover -s session-audit/tests`;
CI runs them (`.github/workflows/ci.yml`). Current findings: `../session-audit.md`.
