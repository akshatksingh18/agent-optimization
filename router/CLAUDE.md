# Agent Work Router

Parked experiment (part of `agent-optimization`) for routing bounded coding-agent work to an economical worker while
keeping difficult reasoning and final verification with the primary agent.

**Status:** Parked. Phase 0 showed Claude Code answers the benchmark tasks cheaply without
delegating, and forced Haiku delegation cost more (`results.md`); no router code exists. Resume only
if Akshat asks, starting with broad multi-file tasks added to `bench/` that show a clear saving.

## Files

- `README.md` — overview, reading order and boundaries.
- `idea.md` — problem, users, scope, first milestone; read before changing scope.
- `architecture.md` — proposed routing, worker contract, permissions; read before implementation.
- `evaluation.md` — baseline, measurements, quality checks, adoption gates; read before benchmarking.
- `setup-plan.md` — phases, research, decisions; read before resuming any phase.
- `bench/` — frozen tasks, answer keys, fixture, Haiku `Explore` override and harness spec; read
  `bench/README.md` first.
- `results.md` — measured results only; read before repeating a trial or resuming.
- `sources.md` — sources and claim limits; read before repeating claims.
- `todo.md` — resume steps and activation gates.
- `.gitignore`, `.gitattributes` — ignores and line endings.

## Working agreement

- Index each new working file or subfolder under `## Files` in the same change.
