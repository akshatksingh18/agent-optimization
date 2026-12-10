# Code-navigation trial: Serena versus Codebase Memory

**State: done. Neither tool is kept.** On real navigation questions about Akshat's own app, plain
Claude Code (Grep and Read) was about as accurate and as cheap. Codebase Memory saved 10% at the
median, against a 25% bar, and was slower; Serena saved nothing, was much slower and fails the idle
and install gates on this laptop. Both are uninstalled. The decision lives in `tools.md`.

## Question

Does a local code-navigation MCP server make Claude Code answer real "where / who calls / what
breaks" questions more cheaply or faster, at equal accuracy, without a standing background cost?

## Method

- **Repository:** the public `voice-workspace-desktop` at commit `07b014ca`: a Tauri app of about
  64,000 lines of TypeScript/React and Rust, with React-to-Rust command and event lookups. Runs used
  a fresh local clone in a temp folder.
- **Tasks:** ten questions with answer keys written from the source before any run
  (`code-nav-trial/tasks.json`): two definitions, two cross-language references, two impact
  questions, two flow traces, one configuration lookup and one absent-feature control.
- **Variants**, all read-only (editing, shell, web and subagent tools off):

  | Variant | Tools | Prompt hint |
  | --- | --- | --- |
  | A baseline | `Read`, `Grep`, `Glob` | none |
  | B Codebase Memory 0.12.1 | A + its 11 read-only MCP tools | prefer the graph tools for navigation |
  | C Serena 2.1.0 | A + its read-only symbol tools | prefer Serena's symbol tools for navigation |

- **Runs:** headless `claude -p` on Akshat's subscription, primary `claude-sonnet-5-5`,
  `--setting-sources project`, `--strict-mcp-config` with a per-variant MCP file, so no global Claude
  or Codex settings changed. One run per question per variant, plus two more runs of each of the
  four questions where variants differed by over 25% in cost or in correctness: 54 runs in total.
- **Grading:** manual, against the keys. Cost is Claude Code's API-equivalent estimate, not a bill.

## Success measure (fixed before any run)

A tool is kept only if all hold: (1) at least 8 of 10 correct and nothing the baseline gets right
turns wrong; (2) median cost per question at least 25% lower, or median time 25% lower at no higher
cost; (3) first index under 10 minutes; (4) under 300 MB RAM and under 1% CPU after 10 minutes idle;
(5) writes nothing outside its own folders and uninstalls cleanly.

## Results

| Gate | A baseline | B Codebase Memory | C Serena |
| --- | --- | --- | --- |
| Correct runs | 17 of 18 | 18 of 18 | 18 of 18 |
| Median cost per question | $0.072 | $0.065 (−10%) **fail** | $0.072 (+1%) **fail** |
| Median time per question | 16.0 s | 18.1 s (+13%) | 23.8 s (+49%) |
| Installs as shipped on Windows ARM64 | — | Yes: native ARM64 zip, checksum verified | **No**: pins `cryptography==50.0.0`, which has no ARM64 wheel; ran only with 51.0.1 forced |
| First index | — | 7.7 s, 149 MB peak, 22 MB index | 119 s, **3.5 GB peak** |
| Idle after 10 min | — | Under 200 MB, about 0.3% CPU | **About 1,060 MB**, about 0% CPU **fail** |
| Footprint | — | Only its trial folder | Added the `rust-analyzer` rustup component itself; rust-analyzer fetched 46 crates into `~/.cargo/registry` and built 1.5 GB in the clone |

Per-question medians summed: A $0.82, B $0.75, C $0.94. The baseline's one miss was a first run of
the impact question that did not trace the UI caller (`modelStore.ts`); its two repeats found it.
Serena's answer to the same question cited line numbers 3–7 lines off. No answer invented code or a
feature; all three said correctly that the absent CSV export does not exist.

What explains it:

- **Claude Code already navigates well.** With Grep and short Reads it answered every question,
  including cross-language ones, in 4–14 turns. This matches the router's phase 0 result.
- **The tools were used lightly.** Even with the hint, Codebase Memory was called in 14 of 18 runs
  and Serena in 10 of 18, about one call per run; the agent then confirmed with Grep and Read.
  MCP tools also load on demand through `ToolSearch`, which adds a round trip.
- **Serena pays startup per session.** Each run starts its language servers; three runs took
  68–78 s against 10–16 s for the baseline.
- **Serena's default interface is a Python REPL.** In v2 every context exposes only
  `serena_repl` (marked destructive: it runs arbitrary Python and can edit files) unless a project
  sets `agent_interface: tools`. The trial used the per-tool interface to stay read-only.
- **Codebase Memory defaults its web UI on** (`127.0.0.1:9749`); it was turned off for the trial.

**Cleanup:** Serena, its Python 3.13, `uv`, the `rust-analyzer` component, `~/.serena`, the uv
caches, the Codebase Memory folder and the clone are removed, and the user PATH is restored. A
before/after snapshot of Claude and Codex settings, skills, `~/.agents`, startup entries and PATH
matches. The 46 crates rust-analyzer downloaded stay in the shared `~/.cargo/registry` cache, which
other builds also write to.

**Rerun:** `code-nav-trial/spec.json` (`harness/README.md`) with `CODE_NAV_REPO` set to a clone at
the pinned commit. Arm A is the original setup; the exact B and C tool lists and hints were not
kept, so those arms take `CBM_MCP_CONFIG`/`CBM_TOOLS` and `SERENA_MCP_CONFIG`/`SERENA_TOOLS` and use
reworded hints. A retest on a larger repository copies the spec with a new tasks file.

**Revisit only if** a much larger repository makes Grep noisy enough to show measurable navigation
waste. Codebase Memory would then be the one to retest: native on ARM64, fast to index, small idle
cost, registered by hand. Serena would first need ARM64-installable dependencies and an idle
footprint under 300 MB.
