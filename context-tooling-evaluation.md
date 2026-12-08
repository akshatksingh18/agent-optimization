# Context routing and code retrieval evaluation

**Status:** Research proposal, not an accepted implementation plan. No tool installation,
WHOOP cleanup, checkout move, hook, model or settings change is authorized by this document.
Primary sources checked on 2026-11-01; no comparative runtime benchmark was performed.

**Recommendation:** Keep canonical files and prototype a small local context router around those files. Reuse an
existing symbol/navigation backend rather than building another memory system or starting by
forking Codebase Memory. Compare Serena with Codebase Memory on Dart-specific tasks. Add document
search only if explicit topic routes prove insufficient. MCP is an optional adapter.

## Scope and relationship to the cleanup

The workspace routing/content cleanup is finished: its standards live in the workspace's
documentation-rules and folder-structure guides, and its inventory and no-loss tools in
`.claude/tools/`. This analysis does not change those rules or approve deletions.

Your goal has four parts: one discoverable owner for each durable fact; efficient access to
relevant code; small task-specific context; and checks that stop the same bloat returning.
An indexed code graph addresses only part of that goal.

## What the local evidence establishes

The historical WHOOP checkout is `personal-project/whoop` on `build-90-codex`. Current work is
the linked `build/worktrees/build95-repairs` checkout on `ownership-cleanup`. The latter's
instruction file explicitly protects the historical checkout. Do not move/reset either as an
incidental optimization. The cleanup plan owns the recovery and approval gates for changing this.

| Locally observed item | Bytes / count | Implication |
|---|---:|---|
| Workspace instruction file | 16,478 bytes | Common overhead deserves its own budget. |
| Personal-project container instructions | 6,596 bytes | Keep container routing separate from child state. |
| Historical WHOOP instructions | 101,434 bytes | Stale ancestor content can dominate orientation. |
| Active WHOOP instructions | 16,835 bytes | Current work still has a substantial startup file. |
| Sum of those four files | 141,343 bytes | File total, not observed injected tokens or billed usage. |
| Active TODO / setup / coverage / bugs | 49,281 / 45,060 / 111,930 / 19,384 bytes | On-demand documents can still be expensive when read whole. |
| Active metrics map | 64,047 bytes | Distinct headings are useful retrieval units. |
| Active tracked source/test counts | 200 app Dart, 73 analytics Dart, 12 protocol Dart, 507 app-test Dart files | Symbol-level retrieval is worth evaluating. |

Counts come from the active checkout's tracked paths, including nested files in each named
source area. Earlier chat counts described the historical checkout, not current development.
The active tree has existing edits; none was changed in this research.

Actual instruction loading depends on the client, Git root, explicit reads and exclusions.
Do not sell bytes/4 as measured tokens. A retrieval server cannot prevent a client loading a
large mandatory instruction ancestor. A blanket `build/` exclusion from the historical root
can also hide this active worktree. Resolve the correct checkout before applying exclusions.

## The system to aim for

```text
Task + explicit project/worktree
       -> small canonical instruction chain
       -> topic route: owning docs, source areas, test entry points
       -> exact document sections and source symbols
       -> callers/helpers/tests when the question requires them
       -> implementation and verification
       -> update affected owners + fast checks on changed files
```

There are five different concerns:

| Concern | Authority / mechanism |
|---|---|
| Intent, accepted scope, rules, decisions | Human-reviewable canonical Markdown files. |
| Where to look | Compact topic routes and generated filename/heading indexes. |
| What the source currently contains | Parser/LSP indexes and exact source reads. |
| What has been verified | Current evidence pointers, tests, CI and device checks. |
| Whether documents are growing or drifting | Small mechanical checks plus semantic review. |

Do not make a generated wiki, graph ADR store or session-memory database a second owner of
decisions. Index canonical documents and return their paths/sections. Generated descriptions
are navigation aids, never new instructions or proof of implemented behavior.

## File ownership without another manual source catalogue

Use the draft standard roles as defaults: instructions route; architecture explains design;
features explains current behavior; TODO holds open work; bugs holds active problems and useful
regression patterns; setup holds current operations. Retain specialized documents such as a
coverage map when they answer a distinct question. Split by topic/read trigger, not date.

Maintain a small topic map, not one hand-written entry for every function. For example:

| Task | Likely owning document | Code area to inspect |
|---|---|---|
| BLE history/ACK handling | Architecture/invariants and current bugs | `lib/ble`, protocol package, sync tests |
| Recovery or sleep calculation | Metric contract and applicable open review | Analytics package, compute orchestration, relevant regressions |
| A stale number on a screen | Metric reader/layout contract | Repository read seam, AppState, affected screen |
| Release/install question | Setup and the applicable iOS guide | Personal build validator/workflow only if needed |
| Remaining coverage | Current coverage map and TODO item | Named ranges and owning tests |

These are proposed routes, not permission to reorganize WHOOP now. Do not index every old
build plan as equally current. Preserve unique rationale and live constraints in reachable owners
before retiring duplicates; Git recovery alone does not make knowledge discoverable.

Prefer deriving a machine index from the canonical Files index, explicit topic metadata and
headings. If a separate routing manifest becomes necessary, make it the single owner of routing
metadata and generate views from it. Do not manually maintain the same routes in several files.
Generate symbol inventories from source. Do not create a file per tiny function merely to reduce
read size: coherent code modules and symbol retrieval solve different problems.

## Open-source candidates and their actual roles

These are desk-review candidates, not measured winners. Pin a version and recheck its exact
license/dependencies before any installation or redistribution.

| Candidate | Fit | Qualification / current recommendation |
|---|---|---|
| [Codebase Memory](https://github.com/DeusData/codebase-memory-mcp) | Persistent structural graph; code and documentation links; CLI and MCP. MIT. | Keep as the graph comparator. Dart parsing exists, but Dart is absent from its listed full Hybrid LSP languages. Do not treat a missing edge as absence of a dependency. |
| [Serena](https://github.com/oraios/serena) | IDE-like symbol/reference navigation through real language servers. | Strong semantic candidate for Dart. Whole application GPL-3.0-or-later; its separately reusable SolidLSP component is MIT. Disable optional memory for a trial; preserve canonical docs. |
| [QMD](https://github.com/tobi/qmd) | Local Markdown search with CLI and MCP. MIT. | Optional document-discovery layer, not code intelligence. Start with keyword search if needed; defer its model-based modes. |
| [Aider repo map](https://aider.chat/docs/repomap.html) | Ranked, budget-conscious map of definitions and file relationships. Apache-2.0 project. | Useful architecture/design reference; no reason to replace existing coding agents just to get a map. |
| [mcp-language-server](https://github.com/isaacphi/mcp-language-server) | Smaller configurable bridge for definition/reference/hover operations. BSD-style license. | Alternative prototype component if Serena is too broad. General LSP configuration is documented; WHOOP/Dart support is not proven by that alone. |
| [SymLens](https://github.com/TtTRz/symlens) | CLI-first tree-sitter symbol retrieval; Dart listed; repository labels its license MIT. | Relevant lightweight design reference. Native Windows ARM64 operation and exact license file were not verified here; not the first adoption recommendation. |
| [munhq/codeindex](https://github.com/munhq/codeindex) | Structural index, source-symbol reads and shared workspace daemon; README advertises MIT and Dart. | Secondary comparator. Its caller matching is explicitly name-based; Windows ARM64 is cross-compiled rather than natively tested in the published matrix. Exact license file fetch was unavailable. |

Codebase Memory's [current capabilities/resolution list](https://github.com/DeusData/codebase-memory-mcp#hybrid-lsp)
support the first assessment. Our local source copy is still the earlier imported revision,
with only its personal instruction commit; current upstream documentation does not prove that
every feature exists in that pinned copy. Its optional ADR storage should not become an
alternative project-decision authority.

Serena's [Dart adapter](https://github.com/oraios/serena/blob/main/src/solidlsp/language_servers/dart_language_server.py)
has a Windows ARM64 dependency entry, but defaults to Dart 3.7.1. Active WHOOP declares
`sdk: ^3.11.4`. Configure a compatible SDK and verify Flutter/path-package resolution before
comparing retrieval. Default download success would not establish compatibility. Measure cold
analysis, idle CPU and peak memory. Its [configuration](https://github.com/oraios/serena/blob/main/docs/02-usage/050_configuration.md)
allows tool/mode customization; the REPL interface is not a read-only security boundary.
The [component license](https://github.com/oraios/serena/blob/main/LICENSE) makes SolidLSP an
interesting reusable foundation if we later build our own narrow Dart adapter.

QMD separates keyword search from local embedding/reranking/query-expansion modes; its default
model files total roughly 2 GB. A curated project collection and line-bounded retrieval are
closer to this need than indexing the whole workspace. Native Windows ARM64 runtime/dependency
behavior remains untested. Do not assume local model inference is free of laptop cost.
See its [README](https://github.com/tobi/qmd) and [MIT license](https://github.com/tobi/qmd/blob/main/LICENSE).

Aider's [repo-map design](https://aider.chat/docs/repomap.html) selects ranked context under a
target token budget, but that target can expand. Borrow the principle of compact orientation
followed by exact reads, not the assumption that a complete repository map belongs in every turn.

The smaller [LSP bridge](https://github.com/isaacphi/mcp-language-server) takes an explicit
language-server command and workspace. Its [license](https://github.com/isaacphi/mcp-language-server/blob/main/LICENSE)
is permissive; native behavior, Dart document synchronization and reference accuracy need a trial.
SymLens's own [comparison](https://github.com/TtTRz/symlens#why-not-just-cat-and-grep)
even shows a symbol search using more tokens than grep: richer retrieval is not automatically
cheaper. codeindex's [documented tools/platforms](https://github.com/munhq/codeindex) likewise
require scrutiny beyond its savings counters; its default routing plugin can refuse some scans,
which is not appropriate to adopt blindly across these clients.

### Attractive tools that do not meet the unrestricted open-source requirement

- [jCodeMunch](https://github.com/jgravelle/jcodemunch-mcp) and
  [jDocMunch](https://github.com/jgravelle/jdocmunch-mcp) closely match symbol/section retrieval.
  Their current [code license](https://github.com/jgravelle/jcodemunch-mcp/blob/main/LICENSE) and
  [documentation license](https://github.com/jgravelle/jdocmunch-mcp/blob/master/LICENSE) restrict
  commercial use; the code license also restricts redistribution. They are source-available,
  not candidates to label unrestricted OSS or use as an unrestricted derivative foundation.
- [GitNexus](https://github.com/abhigyanpatwari/GitNexus) has a CLI/MCP graph and an index-only
  mode, but its [PolyForm Noncommercial license](https://github.com/abhigyanpatwari/GitNexus/blob/main/LICENSE)
  excludes it from the strict OSS shortlist. Its normal analyze flow also writes agent context
  files, so the default integration does not fit the canonical-instructions requirement.
- [ASTral](https://github.com/Atypical-Consulting/ASTral#license-dual-use) retains the
  jCodeMunch-derived noncommercial dual-use model. It is not an unrestricted substitute.
- [RTK](https://github.com/rtk-ai/rtk#license) addresses command-output volume, not ownership or
  routing. Its CLI is Apache-2.0, but the linked engine and separate proxy are BUSL-1.1. Treat it
  as a separate mixed-license output-filter evaluation, not a wholly permissive base to embed.
  Retain complete diagnostics and an explicit raw-output escape hatch if such filtering is tested.

These license distinctions describe published terms; they do not establish a full dependency
license audit. No current tool's headline saving is an independent WHOOP benchmark.

## CLI versus MCP versus a skill

The retrieval engine, its interface and the instructions for using it are different layers.

| Layer | Proposed role |
|---|---|
| Ordinary files and scoped `rg` | Baseline and fallback; sufficient for many exact-name lookups. |
| One local CLI | Resolve project/topic, retrieve bounded evidence, check drift; easiest first prototype to inspect. |
| One short shared skill/workflow pointer | Teach agents when to route, search, expand and verify. Keep one canonical body with supported discovery adapters. |
| Optional stdio MCP adapter | Expose the same backend as a few typed tools if clients use them more reliably. |

No MCP server is necessary to make local files searchable. MCP can provide consistent typed
calls and connection lifecycle, but may add initialization, server instructions and result cost.
CLI can add shell friction or verbose help instead. Compare total task cost rather than asserting
one interface is inherently cheaper. Deferred tool definitions also mean available tool count
does not equal eager context cost.

Current official OpenAI documentation describes [progressive skill loading](https://learn.chatgpt.com/docs/build-skills)
and [MCP configuration/tool allowlists](https://learn.chatgpt.com/docs/extend/mcp). Use those
documented mechanisms only when a trial justifies them. Discovery behavior is client-specific;
the canonical `.claude/` file being present does not prove all clients discover it automatically.
Do not create a competing `.agents/` or `.codex/` instruction hierarchy.

## What to build ourselves, if approved

Build the thin routing/checking layer, not new parsers, a new vector database or a new agent.
Illustrative command names below are a proposed contract, not installed commands:

```text
context route --project whoop --task "sleep correction"
context show --project whoop --section <id>
context symbol --project whoop --name <symbol> --view signature
context refs --project whoop --symbol <id>
context check --project whoop --changed
```

Start with route/show/check. Reuse an existing symbol backend behind symbol/refs after choosing
one in a trial. A straightforward heading index or SQLite FTS5 is enough for the first document
fallback. Embeddings are a later option for demonstrated vocabulary mismatch, not a prerequisite.
If Codebase Memory is selected, test its existing document-section retrieval before adding QMD
or another index. Put project ownership, scope and output-budget policy in the wrapper; avoid
forking its parser/storage core unless a measured backend limitation requires a source change.

Each response should include project identity, canonical path, heading/symbol, source hash,
freshness and scope, reason for selection, and whether additional results were omitted.
Return signatures/locations first, exact bodies/sections on demand. Expand helpers, callers,
error paths, configuration and tests when needed for a correct answer. Small fragments without
their relevant contract can save tokens while making a wrong edit more likely.

Indexes must use the real worktree root and working-file hashes, not just remote/branch names
or HEAD: WHOOP currently has uncommitted changes. Detect changed/deleted files before returning
cached content, or explicitly reject stale results. Cache records are disposable and ignored;
canonical files and source remain recoverable separately. Avoid storing sensitive query text
or source-bearing diagnostic logs by default.

Use explicit project roots and relative subpaths, reject escape/symlink targets, and keep sensitive
domains and recovery copies out of ordinary retrieval. Derived indexes inherit the source's
privacy classification. No cloud embeddings, hosted ingestion or private repository uploads are
part of this proposal. Local indexing does not authorize disclosing retrieved content to a new
model/provider. Keep raw/complete local evidence accessible without routinely injecting it.

Do not write a permanent context-pack file for each task. Return a bounded response with source
pointers; retain a compact current handoff only when continuation needs it. Do not repeatedly
include unchanged source just because it was retrieved earlier. Reset session assumptions on a
new chat; never assume another agent has the same context or cache.

## Prevent regrowth with the existing cleanup machinery

Propose extensions to the existing `.claude/tools/` checkers rather than creating a competing inventory.
On changed managed files and the applicable instruction chain, check:

- budgets and change from baseline; required guidance is never silently truncated to pass;
- broken paths/heading pointers, missing parent indexing and obsolete active-checkout routes;
- missing owning destinations for relocated facts and unresolved preservation decisions;
- temporary plans/research with a retirement condition; current versus superseded status;
- generated/cache/evidence files accidentally included in routine context or tracked output.

Duplicate prose/status and semantic contradictions should be review candidates, not automatic
deletions. A link checker, hash check or fuzzy similarity score cannot prove semantic preservation.
The independent review's snapshot/manifest/no-loss limitations must be addressed before relying
on their acceptance claims. Check at ordinary task completion and pre-commit where applicable;
an opt-in handoff skill alone misses many sessions. Report actual enforcement per client.

## Trial design and decision gates

1. Keep the current baseline and record exact active worktree, commit plus dirty hashes, client,
   model/effort, available usage counters and expected answers. No full manifest rebuild is needed.
2. Compare current baseline against cleanup plus simple routes first. Otherwise a graph gets
   credit for savings produced by removing stale instructions.
3. Trial one code backend at a time on
   a bounded technical tree. Do not start several watchers or index all personal domains.
4. Compare explicit routes versus QMD keyword search only if document discovery remains costly.
5. Add an MCP adapter only if it improves measured use, integration or reliability over the CLI.

Use a fixed question set with independently checked expected paths/symbols: locate the ACK
contract; find a metric's computation and screen reader; identify notification emission paths;
find an applicable open bug; find current release instructions; retrieve one current coverage
item. Include a stale-file update, an absent symbol, and a Dart/Swift boundary where coverage is
known to be incomplete. None of these questions changes calculation policies or acceptance gates.

Record startup context, retrieved tokens/bytes, all model/tool/reasoning usage available, retries,
completion time, answer correctness, missed dependencies, and peak/idle laptop resources. Separate
cache-warm/cold runs and rotate condition order. Use at least a few comparable repetitions;
label missing counters unavailable. Subscription quota percentages are not dollar costs or a
common currency across clients. Whole-task savings must include indexing/tool setup and retries.
Codebase Memory's [measurement guide](https://github.com/DeusData/codebase-memory-mcp/blob/main/docs/MEASURING_SAVINGS.md)
also separates answer quality, runtime behavior and agent consumption.

Example acceptance target, to agree before the pilot: no loss of required guidance or correctness,
no new missed critical dependencies, and a meaningful reduction (for example 20%) in median
retrieved context or available whole-task consumption without unacceptable latency/resource cost.
This is a proposed threshold, not a claimed result or mandatory universal budget.

## Recommended sequence

1. Establish a small baseline and topic routes in the canonical file structure.
2. Compare Serena's compatible Dart LSP configuration with Codebase Memory for code questions.
3. Keep the simpler successful backend; add QMD only for unresolved document-discovery needs.
4. Implement a small route/show/check CLI only where existing features leave a real gap.
5. Reuse that backend through MCP if the cross-agent trial justifies it. No custom graph UI,
   generated wiki, transcript memory or model gateway is needed for the initial scope.

Retire/consolidate this report after the backend/interface decision and pilot are resolved:
move durable decisions into the evaluation board and the chosen implementation project's owning
architecture/setup documents. Do not make this report required startup reading or append session
histories to it. WHOOP code, cleanup assignments and source-copy adoption state remain unchanged.
