# AI Coding Workflow Tool Evaluation

This is the current decision document for optional tooling around Claude Code and Codex on
Windows 11. It is not an installation plan, wishlist, or research diary.

**Current state:** no optional workflow tool, memory layer, alternate agent runtime, or model
gateway is adopted. The baseline is Claude Code + Codex + the shared `CLAUDE.md` hierarchy.
Public facts below were last checked against each project's own page in December 2026.

## Decision rules

- Start with a concrete problem, not a tool. If the baseline handles the work well, install
  nothing.
- Trial only one overlapping tool at a time on a bounded real task. Define the success measure
  first: time saved, fewer missed dependencies, lower verified token cost, or fewer defects.
- Prefer tools that work with both Claude Code and Codex so the workspace behaves consistently.
- Before installation, verify Windows 11 support, privacy and telemetry, account/API cost,
  maintenance, permissions, generated-file footprint, and a clean uninstall path.
- A tool's installer must not write `AGENTS.md`, `.agents/` or other competing instruction files
  (workspace rule); configure such tools by hand for a trial instead.
- Never let automatic memory replace durable project documentation. Current decisions,
  architecture, status, and TODOs still belong in the applicable workspace files.
- Replace statuses and conclusions in this document in place. Do not append dated trials,
  release histories, or session notes.

## Baseline workflow — already sufficient for now

1. Load the applicable `CLAUDE.md` chain and task-triggered rules/skills.
2. Inspect the smallest relevant set of files and identify the owning source of truth.
3. For non-trivial work, clarify the outcome and plan the change before editing.
4. Keep changes cohesive; review the diff as well as test output. Passing tests do not prove the
   implementation matches the request.
5. Verify in proportion to risk, then update current status/TODO/architecture in place.

These practices solve most workflow problems without another background service, memory store,
agent runtime, or generated documentation tree.

## Evaluation board

| Category | Candidate | Status | Current decision and adoption trigger |
|---|---|---|---|
| Development methodology | [Superpowers](https://github.com/obra/superpowers) | **Tested; not adopted** | MIT skills plugin (brainstorm, plan, git worktrees, TDD, subagent-driven development with review, branch finishing), now listed in both the official Claude Code and Codex plugin marketplaces; installed separately per agent. It can run plans autonomously for hours. Its optional visual companion loads a logo from the vendor's site unless `SUPERPOWERS_DISABLE_TELEMETRY` or Claude Code's non-essential-traffic opt-out is set. Trial (`superpowers-trial.md`): on a specified 300-line feature run unattended, plain Claude Code and Claude Code with Superpowers both passed all 43 hidden tests at the same cost (about $0.27) and time (about 90 s), and Superpowers never invoked its skills. Revisit only for repeated rework on a large build, run interactively. |
| Codebase orientation | [lore-map](https://github.com/srihari7070/lore-map) | **Defer; inactive** | Visual architecture map and scoped prompts, Claude-oriented; no commits since June 2026. Revisit only if it is maintained again and a large unfamiliar codebase needs a visual map. |
| Generated repository docs | [OpenWiki](https://github.com/langchain-ai/openwiki) | **Defer** | Supports Claude Code and Codex integrations and Windows installation. Use only when an active repository is large enough that maintained architectural documentation saves more than its generated-file and update cost. Do not use alongside another generated wiki without choosing one owner. |
| Automatic session memory | [claude-mem](https://github.com/thedotmack/claude-mem) | **Not recommended by default** | Supports many agents, including Codex, but captures, AI-compresses and re-injects session history through a local service. That conflicts with the preference for compact current-state documentation unless repeated cross-session context loss becomes a measured problem. |
| Manual memory files | [Memory Bank](https://github.com/hudrazine/claude-code-memory-bank) | **Do not add** | Duplicates the existing `CLAUDE.md` hierarchy and tends to create growing progress/context files. Put durable current state in the owning project files instead. |
| Session handoff | [claude-handoff](https://github.com/REMvisual/claude-handoff), [session-handoff](https://github.com/cathrynlavery/skills/tree/main/session-handoff) | **Ideas taken; not installed** | MIT skills that write a handoff note; their hooks were not used. Akshat's own `/session-handoff` skill now has a quick form with their best rules: replace instead of append, about 40 lines, an exact next step, and failed approaches with reasons. |
| Structural code memory | [memtrace](https://github.com/syncable-dev/memtrace-public) | **Watchlist** | Local code graph with Claude/Codex support and zero LLM calls for indexing, but still private beta (waitlist) under a proprietary EULA with a closed-source indexer and database; sends license validation, aggregate graph counts and opt-out crash telemetry. Revisit only if it opens up and a large codebase shows dependency-discovery pain that the open candidates below do not fix. |
| Structural code memory | [Codebase Memory](https://github.com/DeusData/codebase-memory-mcp) | **Tested; not adopted** | Trial on Akshat's own app (`code-nav-trial.md`): as accurate as plain Claude Code but only 10% cheaper at the median (bar: 25%) and 13% slower; it passed install (native ARM64), index (8 s) and idle (under 200 MB) gates. Retest first if a much larger repository shows navigation waste. MIT native binary with a persistent local code graph, BM25 and bundled-embedding search, and 17 MCP tools; releases ship a native Windows ARM64 build (unsigned, so SmartScreen warns; verify `checksums.txt`). States it collects no telemetry and makes no network requests of its own; one shared background daemon serves all clients. Its installer writes a global Codex `AGENTS.md` pointer, `~/.agents/skills` and hooks, which the workspace forbids, so a trial registers the MCP server by hand. Published savings (10x fewer tokens across 31 repositories) did not reproduce on a 64,000-line repository. A private snapshot stays on GitHub (`akshatksingh18/codebase-memory-mcp`); clone upstream fresh for a trial. |
| Semantic code navigation | [Serena](https://github.com/oraios/serena) | **Tested; not adopted** | Trial (`code-nav-trial.md`): no saving and about 50% slower; does not install as shipped on Windows ARM64 (pins a `cryptography` version with no ARM64 wheel); about 1 GB idle (rust-analyzer and Node), 3.5 GB while indexing; v2 defaults to a `serena_repl` tool that runs arbitrary Python. Language-server symbol retrieval and editing over MCP for Claude Code and Codex (40+ languages), installed with `uv tool install -p 3.13 serena-agent`; the project warns against marketplace installs. Application GPL-3.0-or-later (fine for personal use). Needs per-language servers and a running process per session. |
| Local document retrieval | [QMD](https://github.com/tobi/qmd) | **Optional candidate; not adopted** | Node/Bun CLI and MCP server combining BM25, local embeddings and local GGUF re-ranking. Consider project-scoped keyword retrieval only if explicit document/topic routes remain insufficient; defer the local models until their quality benefit justifies laptop cost. See [Context routing](#context-routing). |
| Model gateway | [OpenRouter](https://openrouter.ai/) | **Defer; not configured** | Passes provider prices through without markup but takes 5.5% (minimum $0.80) on card credit purchases; zero-data-retention routing can be enforced per request or per model group. Adds value only when multi-provider access or measured API cost justifies another account, key, billing path, and data processor. It is not the permanent gateway. |
| Local model proxy/router | [LiteLLM](https://github.com/BerriAI/litellm) | **Do not adopt by default** | Two malicious PyPI releases in 2026 (1.82.7–1.82.8 in March, via a poisoned CI action that leaked the publishing token; 1.107.0 in October, [issue #47826](https://github.com/BerriAI/litellm/issues/47826)) and a run of proxy security advisories since. If multi-provider routing is ever needed, try OpenRouter manually first; any later LiteLLM use pins an exact, verified version. |
| Coding-agent model gateway | [Free Claude Code](https://github.com/Alishahryar1/free-claude-code) | **Defer; not installed, no local copy** | Connects existing agents (now 12 harnesses, plus browser and phone access) to alternate cloud or local models; it does not provide free Anthropic models. A public snapshot stays on GitHub (`akshatksingh18/free-claude-code`); nothing has been run. Trial only for a measured cost/quota bottleneck after the review in [Model routing](#model-routing). |
| Alternate agent runtime | [Goose](https://github.com/aaif-goose/goose) | **Parked** | Overlaps Claude Code and Codex. Revisit only for a specific provider-neutral or extension use case that neither current agent can handle. |
| Alternate terminal agent/UI | [Pi](https://github.com/earendil-works/pi) / [Pi setup](https://github.com/abhinand5/pi-setup) | **Parked** | A different interface is not a workflow improvement by itself. Revisit only if its minimal CLI or cost display solves a concrete daily friction. |
| Always-on autonomous agent | [Hermes Agent](https://github.com/NousResearch/hermes-agent) | **Separate future project** | Do not fold it into the normal coding workflow. Consider it only when an actual always-on automation has a defined owner, security boundary, budget, and hosting plan. |
| Usage reporting | [ccusage](https://github.com/ryoppippi/ccusage), [tokenol](https://pypi.org/project/tokenol/), [tokstat](https://pypi.org/project/tokstat/) | **Not needed** | Tokens and cost per day, session, project, tool or skill, some with a dashboard or usage-limit forecast. [claude-pace](https://github.com/Astro-Han/claude-pace) and [usage-guard](https://github.com/eltonylfgi-blip/claude-code-usage-guard) show whether use is ahead of an even pace; in the desktop app `get_usage` gives the same figures without an install. `session-audit/` reports the same locally with no dependency, plus checks not found in them: cost by what started each turn, window replays and settings that stopped applying. |
| Smaller-code prompt | [Ponytail](https://github.com/DietrichGebert/ponytail) | **Not installed; five-line rule in use** | Trialed on Opus 5.6 (`ponytail-trial.md`): 29% lower cost on two short coding tasks with every hidden test passed. A five-line rule of our own in `CLAUDE.md` gave 32% with a tenth of the text, no plugin or hooks, and also reaches Codex. Expect about 4-6% in real long sessions. The rule is in `personal-project/CLAUDE.md`. |
| Learned repository facts and call-batching rules | [TokenEconomizer](https://github.com/microsoft/TokenEconomizer), [nonhuman](https://github.com/nagisanzenin/nonhuman), [codex-please-stop-overdefending](https://github.com/kiteretsu903/codex-please-stop-overdefending) | **Not installed; little left to save here** | They report 18-31% (TokenEconomizer) and 18-42% (nonhuman) lower cost on benchmark tasks. In a week of our own sessions, the request after a failed tool call was about 2% of cost, which caps most of what remembered commands and a failure-loop guard could save. Back-to-back read-only requests that looked combinable were under 1% (a rough check that skips reads done through scripts). Unused tools are already trimmed. The third is a 728-word version of the short-code rule already in use. Reconsider if failed calls pass about 5% of cost. |
| Answer and tool-output compression | [Caveman](https://github.com/JuliusBrussee/caveman), [Headroom](https://github.com/headroomlabs-ai/headroom) | **Do not add** | Popular, but the headline savings do not transfer. [JetBrains' paired test](https://blog.jetbrains.com/ai/2026/07/speak-to-ai-agents-like-cavemen-tosave-tokens/) of Caveman's short-answer skill on 82 Claude Code tasks measured 8.5% fewer output tokens, not the advertised 65%, with quality unchanged; visible text is only about 3% of output here. Both now also compress tool output through a local proxy or hook; that proxy would see every prompt, and the study in the shell-output row found strong compression raised billed cost. |
| Code graph search | [CodeGraph](https://github.com/colbymchenry/codegraph), [Repowise](https://github.com/repowise-dev/repowise), [Ripwire](https://github.com/redhat-et/ripwire) | **Not needed** | Same category as Codebase Memory and Serena below, which gave no useful saving here. CodeGraph reports 44% lower cost for single architecture questions on seven public repositories, but states that it leaves more in the context window afterwards, which is what long sessions pay for. Repowise is AGPL with opt-out telemetry. Revisit with the Codebase Memory trigger. |
| Agent configuration bundles | [ECC](https://github.com/affaan-m/ECC), [claude-code-best-practice](https://github.com/shanraisshan/claude-code-best-practice), [advanced context engineering](https://github.com/humanlayer/advanced-context-engineering-for-coding-agents), [context-engineering skills](https://github.com/muratcankoylan/Agent-Skills-for-Context-Engineering) | **Reference only** | Their token advice is native settings and habits already measured or applied here: fewer connectors, a cheaper model or medium effort for routine work, short instruction files, compacting at a finished step rather than mid-task. Installing a bundle would add the startup context the December trim removed. |
| Shell-output filter | rtk | **Not worth a trial now** | Filters command output before it reaches the agent. Bash output carried in context is 10% of measured cost, but 77% of it is file content read with `cat`, `sed` and `grep`; the command output a filter compresses (`git`, `gh`, `ls`, package managers) is 11% of it, about 1% of cost (`session-audit.md`). A [July 2026 study](https://arxiv.org/abs/2607.12161) of three token-reduction approaches found strong compression raised Claude Code's billed cost 7% and light compression saved little. Revisit if builds or test runs start printing long logs. |
| Startup and background trimmer | [claude-lean](https://github.com/JacobTheJacobs/claude-lean) | **Reference only; use the native settings** | Turns off prompt suggestions, titles and recaps, shortens skill descriptions and hides a tool; reports about 20% lower cost on 33 benchmark tasks with a small context. The same settings exist in Claude Code (`skillOverrides`, `skillListingMaxDescChars`, `promptSuggestionEnabled`, `awaySummaryEnabled`), and it also sends web searches to another provider by default. `session-audit.md` lists what is worth trimming here. |
| Discovery list | [awesome-claude-code](https://github.com/hesreallyhim/awesome-claude-code) | **Reference only** | Use to discover candidates after a need is defined; inclusion is not evidence that a tool should be installed. |
| Instruction scaffold | [senior-engineering-partner](https://github.com/NeoLabHQ/context-engineering-kit) | **Reference only** | Extract an individual durable rule only if it fills a demonstrated gap. Do not import a second broad instruction system that competes with the workspace `CLAUDE.md` files. |

## Category boundaries

### Methodology

Methodology tools change how work is planned, tested, reviewed, and completed. A retrial of Superpowers
must load it in both agents, check that it does not override project-specific `CLAUDE.md`
instructions, and invoke its skills explicitly: loaded passively in an unattended run, it changed
nothing. Its value must come from fewer mistakes, not from producing more planning files.

### Codebase orientation and generated documentation

Two different needs, not interchangeable:

- **Finding code** (symbols, callers, dependencies): Codebase Memory, Serena, memtrace. The two
  open ones were tested and gave no meaningful saving over Grep and Read (`code-nav-trial.md`).
- **Explaining a codebase** (maintained architecture docs or a visual map): OpenWiki, lore-map.

Choose at most one per need, based on the observed problem. For a small repository, normal search
and the existing project docs remain the default.

### Memory and continuity

The workspace already has the portable memory layer both agents need: concise current-state files
plus the `CLAUDE.md` hierarchy. Automatic session capture is a different product—it retains the
story of prior work. That should remain off unless the benefit is proven, because it adds storage,
retrieval noise, privacy considerations, and another source that can disagree with the project.

### Model routing

Do not optimize routing before there is usage data. If API spend or provider availability later
becomes a problem, first compare a short manual trial through OpenRouter with the normal Claude
Code/Codex result. Every generated change still requires diff review and appropriate tests,
regardless of model. Delegating reads to a cheaper Claude model is a separate question, measured in
`router/` (no saving on narrow tasks). Plugins such as
[model-routing](https://github.com/AqueGen/model-routing) only make existing subagent work cheaper;
subagents are under 1% of cost here, so they have nothing to route.
Choosing the model per session is different: for coding with a clear ticket, Sonnet 5.6 did as well as
Opus 5.6 for 62% less in our own trial (`model-trial.md`), prompted by
[claude-model-router](https://github.com/Manuele-T/claude-model-router). Its skill, Haiku helpers for documentation
checks over 5,000 lines, is not needed here. [claude-auto-handoff](https://github.com/alexknowshtml/claude-auto-handoff)
(a new session from a written brief instead of compaction) is not adopted: it needs a mod that can refuse tool calls and
serves the briefs over the network. [claude-code-usage-analysis](https://github.com/inevolin/claude-code-usage-analysis)
confirms the cost of idle rebuilds measured in `session-audit.md` and adds nothing to it.

Free Claude Code is a possible alternative gateway, not an additional layer to adopt alongside
another router. Downloading its source is not adoption or installation. Its README documents
native Windows installation, many agent clients, local-model backends and automatic provider
fallback. Free-tier limits remain controlled by each provider; the advertised aggregate token count
is not a guaranteed quota for a selected model. A local proxy with a cloud backend still forwards
agent context to that backend, and automatic fallback can send the request to additional configured
providers. Private workspace records must not be routed through those cloud backends under the
root data-egress policy.

Current source facts (a targeted README/source/issue review, not a full security audit or a
measured quality comparison): the
[Claude proxy environment](https://github.com/Alishahryar1/free-claude-code/blob/main/src/free_claude_code/harnesses/claude.py)
sets `CLAUDE_CODE_AUTO_MODE_SERVER=0` and turns off Claude Code's stream watchdogs, error reporting
and feedback command; it no longer disables the auto-updater. The
[Desktop integration](https://github.com/Alishahryar1/free-claude-code/blob/main/src/free_claude_code/harnesses/claude_desktop_integration.py)
still defaults `coworkEgressAllowedHosts` to `["*"]` when unset. The
[Windows uninstaller](https://github.com/Alishahryar1/free-claude-code/blob/main/scripts/uninstall.ps1)
now disconnects editor/app integrations first and stops if that fails, and file logging sets
`diagnose=False` ([issue #2002](https://github.com/Alishahryar1/free-claude-code/issues/2002) is
closed). These are integration tradeoffs, not evidence of malware. Adoption requires a bounded
trial showing lower cost without unacceptable task-quality, privacy, permission, or cleanup
regressions; any future trial must review a pinned version and back up affected client settings
before installation.

## Context routing

For reading less context per task: keep canonical files and topic routes first. Claude Code's own
Grep and short Reads already answer code questions cheaply: the Serena versus Codebase Memory trial
(`code-nav-trial.md`) found no meaningful saving on a 64,000-line repository. Add QMD only for a
measured document-discovery gap. Build a
small route/show/check CLI only for a gap those leave, and expose it through MCP only if a
cross-agent trial justifies it. No custom graph UI, generated wiki, transcript memory or new memory
system. The router experiment (`router/`) tested delegation, a different lever for the same cost.
The measured baseline (`session-audit.md`) puts the cost in context size, idle cache rebuilds,
startup context and Bash output rather than in what gets read, so those habits come first.
Compacting earlier is not a cheap fix: a compacted session still holds about 104k tokens.

## Next evaluation

There is no installation backlog. The next move depends on the first real bottleneck:

- Repeated rework on a large build → retrial Superpowers interactively on that build
  (`superpowers-trial.md`).
- Measured navigation waste on a much larger repository → retest Codebase Memory there
  (`code-nav-trial.md`); OpenWiki only if the gap is explanation.
- Command output (not file reads) becoming a large share of Bash output in `session-audit/`'s
  shell-by-program line → trial a shell-output filter such as rtk. The baseline (`session-audit.md`)
  found no repeated-read waste, so automatic or structural memory stays out.
- Broad multi-file reading cost → resume `router/` with its broad-task benchmark (`router/todo.md`).
- New startup items never used (`session-audit.md`) → trim them with native settings, as done in December.
- Meaningful multi-provider cost or availability problem → trial OpenRouter manually before adding
  routing infrastructure.

Until one of those conditions exists, keep the baseline unchanged.
