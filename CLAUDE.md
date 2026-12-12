# Agent optimization

Akshat's research on making AI coding agents (Claude Code, Codex) cheaper, faster and more reliable
on Windows 11: which optional tools are worth adopting, and experiments such as routing work to a
cheaper model. Git `origin` is the private <https://github.com/akshatksingh18/agent-optimization>.

**Status:** Research; no optional tool adopted (trials found no gain, router parked). Cost baseline
measured, unused startup tools cut, idle-resume guard on; compact trial to Dec 26 (`session-audit.md`).

## Files

- `tools.md` — **current evaluation board**: candidate tools by category, decisions, adoption
  triggers and the context-routing direction. Read in full before recommending or installing a tool.
- `code-nav-trial.md` — finished Serena versus Codebase Memory trial: method, gates, results and
  decision; `code-nav-trial/` holds its frozen questions, answer keys and harness spec.
- `superpowers-trial.md` — finished Superpowers trial: task, arms, success measure and results;
  `superpowers-trial/` holds the task spec, hidden acceptance tests and harness spec.
- `harness/` — reusable headless A/B trial runner, answer grader and tests; each trial keeps its
  `spec.json` beside its tasks. Read `harness/README.md` before running or planning a trial.
- `session-audit.md` — measured baseline of where Claude Code's context cost goes and what to
  change; `session-audit/` holds the local transcript auditor (`audit.py`), the idle-resume
  guard hook (`idle_guard.py`), the startup-watch hook (`startup_watch.py`, not installed), their
  README and tests.
- `.github/workflows/ci.yml` — runs the harness and session-audit tests on Linux.
- `router/` — the agent work router experiment (plan, synthetic benchmark, measured results); read
  `router/CLAUDE.md` before resuming it.
- `.gitignore` — local editor, environment, log, temporary, bytecode and OS-generated file exclusions.

## Working agreement

- The baseline is Claude Code + Codex + the shared `CLAUDE.md` hierarchy. Never describe a tool as
  installed, configured or adopted without confirming that state in the actual environment.
- Add tooling only for an observed problem: trial one candidate per category on a bounded real
  task, define success first, and record only the current decision in `tools.md`. Run
  headless trials through `harness/` and commit each trial's spec beside its doc.
- Before recommending adoption, check privacy, token/cost impact, Windows 11 support,
  Claude/Codex compatibility, maintenance, overlap and rollback. WSL2 is a fallback, not a default.
- Third-party source is not kept here. Clone it fresh for a requested trial, outside this repository,
  and run nothing from it before reviewing its installers, scripts and workflows.
- Trials use synthetic or public code; private records never go to cloud models or gateways.
- Index each new working file or routed subfolder under `## Files` in the same edit.
