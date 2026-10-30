# Current backlog

**Current stage:** Parked after phase 0. The benchmark showed no saving from delegation
(`results.md`), so no router code is planned. No runtime, provider configuration or hooks exist.

## Done

- [x] Payment model: Claude subscription (comparisons measure quota and API-equivalent tokens).
- [x] Phase 0: synthetic fixture, Haiku `Explore` override and 12 frozen tasks (`bench/`).
- [x] Phase 0 runs: no natural delegation on any task; forced delegation 17% dearer and about
      twice as slow at the same accuracy; only T03 hinted at a saving (`results.md`).
- [x] Local-model speed trial on this laptop: accurate but too slow, dropped; its Ollama install
      and model were removed (`results.md`).
- [x] Decision: parked.

## To resume (only if Akshat asks)

- [ ] Add broad multi-file tasks (whole-module summaries, many-file comprehension) to `bench/`,
      bump `tasks.json` to version 2, and run them natural versus told-to-delegate.
- [ ] Continue to `setup-plan.md` phase 1 only if those tasks show a clear saving at equal accuracy.
- [ ] If a live worker is needed then, confirm the Gemini API key on the AI Pro credit (check
      eligibility on "My Benefits" first) or the paid Haiku API.

## Reference: later steps if the router is ever built

`setup-plan.md` phases 1–5 hold the detailed proposal: stub CLI with Linux CI, live worker with
spending caps, full three-run comparison, MCP adapter, optional Read hook, and a distribution
license before releasing code. None is scheduled.

## Current completion boundary

The repository holds the plan, the synthetic benchmark and measured results. No agent settings,
paid services or local models are enabled.
