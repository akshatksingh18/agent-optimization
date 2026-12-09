# Code-navigation trial: Serena versus Codebase Memory

**State: running.** Akshat approved the installs and runs under "Approval gate". Setup and idle
costs are measured; the question runs wait for the standalone CLI sign-in. Results replace the
"Results" section in place; the decision goes to `tools.md`.

## Question

Does a local code-navigation MCP server make Claude Code answer real "where / who calls / what
breaks" questions on a real repository more cheaply or faster, at equal accuracy, without a
standing background cost? If one does, which is simpler to keep: Serena (language servers) or
Codebase Memory (persistent code graph)?

## Repository

`voice-workspace-desktop` at a pinned commit (the tip when the trial starts). It is Akshat's
active Tauri app, about 64,000 lines of TypeScript/React and Rust, so it has the cross-language
lookups (React UI calling Rust Tauri commands) where navigation tools should help most. The repo is
public on GitHub, so it meets the project rule that trials use synthetic or public code.

Runs use a fresh local clone in a temp folder, never the working tree, so the app's own sessions
are not disturbed.

## Success measure (fixed before any run)

A tool is **kept** only if all of these hold:

1. **Accuracy:** at least 8 of 10 questions correct, and no question the baseline answers
   correctly becomes wrong. No quoted code or `path:line` that does not exist.
2. **Saving:** median API-equivalent cost per question at least 25% lower than baseline, or median
   time at least 25% lower with cost no higher.
3. **Setup cost:** first index finishes in under 10 minutes on this laptop.
4. **Standing cost:** after 10 minutes idle, its processes use under 300 MB RAM in total and
   average under 1% CPU.
5. **Footprint:** it writes nothing outside its trial folder, its cache and the temp clone: no
   `AGENTS.md`, `.agents/`, global Claude or Codex settings, startup entries or PATH changes
   beyond the documented install. Uninstall leaves nothing behind.

If both pass, keep the one with fewer moving parts; if still tied, the lower median cost. If
neither passes, the baseline is enough: record that in `tools.md` and close the comparison.

## Variants

| Variant | Tools available to Claude Code | Prompt hint |
| --- | --- | --- |
| A baseline | `Read`, `Grep`, `Glob` | none |
| B Codebase Memory | A + its MCP tools | one line: prefer the graph tools for code navigation |
| C Serena | A + Serena's read-only symbol tools | one line: prefer Serena's symbol tools for code navigation |

The hint stands in for the one-line `CLAUDE.md` pointer a real setup would use; the router trial
showed that without one the agent ignores a helper. Editing, shell and web tools are off in every
variant.

Each run is headless and isolated, like the router benchmark (`router/bench/README.md`):
`claude -p` in the clone with `--setting-sources project`, `--strict-mcp-config` and a per-variant
`--mcp-config` file in the trial folder, `--output-format json`, primary `claude-sonnet-5-5`, no
session persistence. MCP servers are registered only through that per-run file, so no global Claude
or Codex configuration changes.

## Tasks

Ten questions with answer keys, written from the source at the pinned commit **before** any run
and stored outside the clone (`code-nav-trial/tasks.json`):

- 2 definition lookups (a Rust manager type, a React settings component);
- 2 cross-language references (which UI code invokes a given Tauri command, and the reverse);
- 2 impact questions (what breaks if a struct field or exported function changes);
- 2 flow traces (dictation hotkey to transcript insertion; a setting from UI to Rust storage);
- 1 configuration lookup (where a default value is set and overridden);
- 1 absent-symbol control (the honest answer is that it does not exist).

One run per question per variant (30 runs). Questions where variants differ in correctness or by
more than 25% in cost get two more runs each, capped at 90 runs in total. Grading is manual
against the keys; citations are checked against the clone.

## Measurements

- Per run: correct (yes/no), citations valid, `total_cost_usd`, wall time, turns, which tools were
  called (from the JSON output).
- Per tool: install steps and time, first-index time, index size on disk, peak RAM while indexing,
  RAM and CPU after 10 minutes idle, files written (a before/after listing of the user profile's
  config folders), uninstall result.
- Codex: if a tool passes, one manual question in Codex with the same per-run MCP configuration,
  to confirm it works there before any adoption.

## Steps

1. **Prepare.** Pin the commit, clone to `%TEMP%\code-nav-trial\vwd`, take the footprint snapshot,
   write and commit `code-nav-trial/tasks.json`.
2. **Baseline.** Run variant A.
3. **Codebase Memory.** Download the Windows ARM64 release zip from GitHub, verify it against
   `checksums.txt`, extract it into `%LOCALAPPDATA%\code-nav-trial\cbm` with `CBM_CACHE_DIR` set
   inside that folder. Do not run its installer (it writes a global Codex `AGENTS.md` and
   `~/.agents/skills`). Index the clone with its CLI, run variant B, measure idle, then stop its
   daemon and delete the folder.
4. **Serena.** Install `uv` (winget, `astral-sh.uv`), then `uv tool install -p 3.13 serena-agent`,
   and add the `rust-analyzer` rustup component if Serena needs it for Rust. Turn off the web
   dashboard's auto-open. Index the clone, run variant C, measure idle, then
   `uv tool uninstall serena-agent`, remove its `~/.serena` folder and any component added for the
   trial (keep `uv` only if Akshat wants it).
5. **Grade and decide.** Fill "Results", update the Serena and Codebase Memory rows in `tools.md`,
   and confirm the footprint snapshot matches the starting state.

Raw run output stays in the temp folder and out of Git; only the summary table is committed.

## Approval gate

Akshat's go approves exactly these, for this trial only:

- downloading the Codebase Memory Windows ARM64 release zip from its GitHub releases;
- installing `uv` with winget and `serena-agent` with `uv`, plus the `rust-analyzer` rustup
  component and the TypeScript language server Serena fetches for itself;
- about 30–90 headless Claude Code runs on his subscription (estimated a few dollars
  API-equivalent; quota, not a bill);
- local indexing on this laptop. This measures local resource use, so it cannot move to GitHub
  Actions; it runs in one sitting and leaves no process running afterwards.

## Results

Setup and standing cost are measured; the question runs wait for the standalone `claude` CLI to be
signed in (headless runs use it, and it was signed out).

Trial commit `07b014ca` of `voice-workspace-desktop`; questions frozen in `code-nav-trial/tasks.json`.

| Gate | Codebase Memory 0.12.1 | Serena 2.1.0 |
| --- | --- | --- |
| Installs as shipped on Windows ARM64 | Yes: native ARM64 zip, checksum verified; installer not run, MCP registered per run | **No**: pins `cryptography==50.0.0`, which has no ARM64 wheel and fails to compile; installed with that one dependency overridden to 51.0.1 |
| First index (gate: under 10 min) | 7.7 s, 149 MB peak, 22 MB index (6,079 nodes, 23,009 edges) | 119 s, **3.5 GB peak** (rust-analyzer compiles the app's build scripts with cargo/rustc); 8.8 MB project cache plus 26 MB in `~/.serena` |
| Idle after 10 min (gate: under 300 MB, under 1% CPU) | Pass: under 200 MB, about 0.3% CPU | **Fail: about 1,060 MB** (rust-analyzer and three Node processes), about 0% CPU |
| Footprint | Only its trial folder; no `AGENTS.md`, no global settings | `~/.local/bin` executables, `~/.serena`, a `.serena/` folder in the clone, and the `rust-analyzer` rustup component it added during the first index |

Codebase Memory's UI was turned off for the trial (it defaults to on, serving `127.0.0.1:9749`).
Serena's first index ran before rust-analyzer was ready and returned no Rust symbols; the figures
above are from the second, complete index.

Question runs (accuracy and cost per variant): pending.
