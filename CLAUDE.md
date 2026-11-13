# Agent Work Router

Planning repository for routing bounded coding-agent work to an economical worker while
keeping difficult reasoning and final verification with the primary agent.

**Status:** Parked. Phase 0 showed Claude Code answers the benchmark tasks cheaply without
delegating, and forced Haiku delegation cost more (`results.md`); no router code exists. Resume only
if Akshat asks, starting with broad multi-file tasks added to `bench/` that show a clear saving.

## Files

- `README.md` — overview, reading order, repository link and boundaries.
- `idea.md` — problem, users, scope, first milestone; read before changing scope.
- `architecture.md` — proposed routing, worker contract, permissions; read before implementation.
- `evaluation.md` — baseline, measurements, quality checks, adoption gates; read before benchmarking.
- `setup-plan.md` — resume rules, phases, research, decisions; read before resuming any phase.
- `bench/` — frozen tasks and answer keys, fixture, Haiku `Explore` override; read
  `bench/README.md` before running or changing any benchmark.
- `results.md` — measured results only; read before repeating a trial or resuming the project.
- `sources.md` — sources and claim limits; read before repeating claims.
- `todo.md` — resume steps and activation gates.
- `.gitignore`, `.gitattributes` — ignored secrets, inputs, outputs and runtime files; line endings.

## Working agreement

- Rules for resumed work are in `setup-plan.md`; read them before any implementation.
- Keep this file lean and update affected owning documents when decisions change.
- Whenever a new working file or routed subfolder is added, add a bullet under the applicable
  `## Files` or `## Folders` index in the same change.
