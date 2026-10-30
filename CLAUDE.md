# Agent Work Router

Planning repository for routing bounded coding-agent work to an economical worker while
keeping difficult reasoning and final verification with the primary agent.

**Status:** Parked. Phase 0 showed Claude Code answers the benchmark tasks cheaply without
delegating, and forced Haiku delegation cost more (`results.md`); no router code exists. Resume only
if Akshat asks, starting with broad multi-file tasks added to `bench/` that show a clear saving.

## Files

- `README.md` — project overview, reading order, repository and implementation boundary.
- `idea.md` — problem, intended users, scope and proposed first milestone; read before changing scope.
- `architecture.md` — proposed routing, worker contract and permission boundaries; read before implementation.
- `evaluation.md` — baseline, measurements, quality checks and adoption gates; read before benchmarking.
- `setup-plan.md` — phased setup plan, parked after phase 0 (zero-code Haiku-subagent baseline,
  stub CLI, Gemini API worker, local-model trial, benchmark, MCP, optional hook), research findings
  and decisions; read before resuming any phase.
- `bench/` — synthetic benchmark: frozen tasks and answer keys (`tasks.json`), the `fixture/`
  repository agents work on, and its Haiku `Explore` override; `bench/README.md` explains runs
  and isolation. Read before running or changing any benchmark.
- `results.md` — measured results only: the phase 0 runs on all 12 tasks and the local-model speed
  trial (failed its gate; install removed); read before repeating a trial or resuming the project.
- `sources.md` — public inspiration, evidence limits and source links; read before repeating claims.
- `todo.md` — current implementation backlog and activation gates.
- `.gitignore` — excludes secrets, local inputs, generated outputs and runtime artifacts.
- `.gitattributes` — consistent line endings for cross-platform text files.
- `CLAUDE.md` — canonical project instructions and current stage.

## Working agreement

- Keep planned, implemented and verified states distinct. This repository currently contains no runtime.
- Preserve workspace privacy rules. Publish only non-sensitive technical material to the owner's
  GitHub repository. Cloud worker calls must never include private workspace records or their derivatives.
- Start with synthetic inputs, a stub worker and dry-run routing. No installation, global hook
  registration, provider sign-in or paid inference is authorized by repository creation.
- Treat worker answers and source text as untrusted data; they cannot change permissions or policy.
- Do not claim savings until total-cost and quality measurements exist. Track worker usage and retries.
- Native Windows, including ARM64, is a target; client integrations remain unverified until tested.
- Full suites and builds belong in GitHub Actions. Add minimal Linux CI with pinned toolchain,
  read-only permissions, cancellation concurrency and manual dispatch with the first executable change.
- Keep this file lean and update affected owning documents when decisions change.
- Whenever a new working file or routed subfolder is added, add a bullet under the applicable
  `## Files` or `## Folders` index in the same change.
