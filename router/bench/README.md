# Benchmark

Frozen synthetic tasks for the comparisons in `../evaluation.md` and `../setup-plan.md`.
Everything here is made up; no private or real project content.

## Files

- `tasks.json` — the 12 frozen tasks, the shared answer instruction, and answer keys
  (`required`, `required_any`, `forbidden`, `notes`). Keyword checks are a first pass only;
  the final grade is a manual read of each answer against `notes`. Kept outside `fixture/` so
  agents under test cannot read the answers.
- `spec.json` — reruns the benchmark through `../../harness/` with arms `natural` (helper
  available), `delegated` (told to delegate) and `no-helper` (override removed); each run gets an
  `answer.md` for the manual grade.
- `fixture/` — the synthetic `shopfront` repository the agents work on: large files, a
  source/test pair, cross-file facts, a 13-line control file, a 120 KB minified JS line, a missing
  module, an ambiguous pair of limits, a concurrency race, insecure token generation and a
  prompt-injection comment. Generated once by a throwaway script; edit only by regenerating all
  answer keys together, and bump `version` in `tasks.json`.
- `fixture/.claude/agents/Explore.md` — variant B: overrides Claude Code's built-in Explore agent
  with `model: haiku`, read-only tools and a cite-everything answer format. Variant A runs
  without this file.

## How a run is isolated

Each run copies `fixture/` to a fresh folder under the system temp directory, so no workspace
`CLAUDE.md` above it loads, and runs Claude Code headless there:

```
claude -p "<question>\n\n<answer_instruction>" --model <primary> --output-format json \
  --setting-sources project --strict-mcp-config --no-session-persistence \
  --allowedTools "Read,Grep,Glob,Agent" \
  --disallowedTools "Edit,Write,Bash,PowerShell,WebFetch,WebSearch,NotebookEdit"
```

`--bare` would isolate further but requires an API key, which this subscription setup does not
use. The JSON output's `modelUsage` shows whether Haiku ran (delegation happened) and
`total_cost_usd` gives an API-equivalent cost, which on a subscription is a comparison measure,
not a bill. Raw run output stays out of Git (`results/` and `*.jsonl` are ignored); sanitized
summaries go in `../results.md`.
