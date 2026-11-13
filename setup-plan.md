# Setup plan

**State: parked after phase 0.** Phase 0 ran and argued against building the router
(`results.md`); phases 1–5 below are kept for reference only and are not scheduled. Each phase
still needs its own approval if the project resumes.
Research behind it is listed in `sources.md` (public-source check 2026-10-30).

## Working rules if the project resumes

- Preserve workspace privacy rules. Publish only non-sensitive technical material to the owner's
  GitHub repository. Cloud worker calls must never include private workspace records or their derivatives.
- Start with synthetic inputs, a stub worker and dry-run routing. No installation, global hook
  registration, provider sign-in or paid inference is authorized by repository creation.
- Treat worker answers and source text as untrusted data; they cannot change permissions or policy.
- Do not claim savings until total-cost and quality measurements exist. Track worker usage and retries.
- Native Windows, including ARM64, is a target; client integrations remain unverified until tested.
- Full suites and builds belong in GitHub Actions. Add minimal Linux CI with pinned toolchain,
  read-only permissions, cancellation concurrency and manual dispatch with the first executable change.

## What the research changes

1. **A zero-code version already exists in Claude Code.** A project-level subagent with
   `model: haiku` and `tools: Read, Grep, Glob` reads large files in its own context and returns a
   summary. The built-in Explore agent now uses the main model, but a project agent named `Explore`
   with `model: haiku` overrides it. This must be the first baseline: if it passes the gates, the
   custom router is only justified by what it adds (validated citations, hard privacy and budget
   gates, use from Codex, local workers).
2. **Claude Haiku 5.5 is the cheapest suitable worker.** $0.10 input / $0.50 output per million
   tokens for prompts up to 100,000 tokens, jumping 5x above that. Gemini 3.8 Flash is
   $0.75 / $3.75 (rising to $1.50 / $7.50 on 2027-01-01). Only Gemini 2.5 Flash-Lite is comparable
   ($0.10 / $0.40). Gemini's free tier uses submitted content to improve Google products, so it is
   excluded. Keep each worker prompt under about 90,000 tokens to stay below Haiku's price step.
3. **Savings per read are real but small in dollars.** Example: a 4,000-line file is about
   40,000 tokens. Read directly by Opus 5.5 over a 30-turn session (cache write, then cache reads),
   that costs about $0.45. Routed (Haiku about $0.005, plus a 1,500-token brief and one verification
   slice kept in the primary context), it costs about $0.03. That is roughly 90% per read, in line
   with Spotify's per-operation numbers, but only about $0.40 saved each time. Wrong answers,
   retries and extra verification reads can erase it. On a Claude subscription the benefit is
   quota and context headroom, not dollars. These are estimates, not measurements.
4. **Lessons from Spotify's shunt (issue #10, open, no maintainer reply):** its allow path emits
   invalid JSON, its Bash-command interception is easy to bypass (`sed -n`, `awk`, `2>/dev/null`,
   chained commands), line thresholds miss minified files, missing arguments hang, and the proposed
   fix returned `allow` for unrelated commands, which would skip permission prompts. This plan
   therefore never returns `allow`, uses a byte threshold, does not intercept Bash, and fails fast
   on missing arguments.
5. **A close open-source competitor exists.** `token-save-mcp` (MIT, Python, 0 stars when
   checked) has `bulk_read`, a 350-line or 100 KB Read hook, and OpenAI-compatible or Ollama workers.
   It has no citation validation, no documented path-traversal controls for reads, an unsandboxed
   `run_command`, and no stated Windows support. Those gaps are this project's differentiators.
   It is a design reference only: no code is copied and nothing is installed.
6. **MCP is the portable integration.** Claude Code and Codex both load stdio MCP servers, so one
   MCP adapter covers both. Hooks only exist in Claude Code and are an optimization, not enforcement.
7. **Akshat's subscriptions decide the worker.** He uses Claude by subscription and also has
   Google AI Pro.
   - Claude: the Haiku subagent runs inside the subscription and is the sanctioned route. A Haiku
     API key would be separate pay-as-you-go billing on top of the subscription.
   - Gemini CLI stopped serving Google AI Pro accounts on 2026-06-18; its successor is the
     Antigravity CLI (`agy`). Antigravity's FAQ says `agy -p` is for direct scripting and CI,
     wrapping `agy` inside third-party coding agents or applications is unsupported on consumer
     plans, and using third-party tools to access Antigravity violates its terms. Calling `agy`
     from this router is therefore excluded. Personal-account data collection also needs a
     settings opt-out whose training scope Google's FAQ does not state.
   - Google AI Pro includes $10 a month in Google Cloud credits that can pay for the Gemini API.
     An AI Studio API key on a billed project is the route Google itself recommends for third-party
     tools, and the paid Gemini API does not use prompts or code for training (abuse logs are kept
     for a limited period). This makes Gemini the worker that costs nothing beyond existing plans.
   - At current prices one 40,000-token read costs about $0.034 on Gemini 3.8 Flash (about 290
     reads per month from the credit; the price doubles on 2027-01-01) or about $0.012 on Gemini
     3.1 Flash-Lite (about 850 reads).

## Decisions this plan proposes

| Topic | Proposal | Why |
| --- | --- | --- |
| Language | Python 3.14, standard library only for phases 1–2 | Installed natively on this ARM64 laptop; no native wheels to verify; `unittest` needs no install |
| Run form | `python -m awr …` from the repository; no global install | Nothing touches PATH or client settings |
| Worker 1 | Deterministic stub | Tests and CI without network or keys |
| Worker 2 | Gemini API (AI Studio key on a billed project funded by the AI Pro credit), model configurable: Gemini 3.1 Flash-Lite and Gemini 3.8 Flash compared in phase 3; called with the standard library's HTTPS client | Sanctioned, paid tier (no training), no cost beyond existing plans; avoids SDK dependencies |
| Worker 2 alternative | Claude Haiku 5.5 (`claude-haiku-5-5`) API | Cheapest per token, but separate pay-as-you-go billing on top of the Claude subscription |
| Worker 3 (dropped for now) | Local Ollama with Qwen3.5 4B | Measured accurate but far too slow on this laptop (`results.md`); revisit only with faster software or hardware |
| Client adapter 1 | Explicit CLI | Testable, host-independent |
| Client adapter 2 | stdio MCP server using the official Python SDK, after verifying its Windows ARM64 wheels | Works in Claude Code and Codex |
| Client adapter 3 (last, optional) | Claude Code `PreToolUse` Read hook | Only after the pilot passes |
| CI | GitHub Actions on `ubuntu-latest`, Python pinned to 3.14 | Repository rule; Linux minutes only |

## Phase 0 — zero-code baseline (one short session, reversible)

**State: done.** Fixture, helper agent and the 12 frozen tasks are built in `bench/` (see
`bench/README.md`), and all tasks ran on a Claude subscription (`results.md`). Result: the primary agent
never delegated on its own, and forced delegation cost 17% more and took about twice as long with
the same accuracy; only the source-plus-test task hinted at a saving. That fails this plan's own
stop rule, so phases 1–5 are not recommended unless broad multi-file tasks, which this set barely
covers, are shown to benefit. The decision to stop, park or test broad tasks is Akshat's.

- Synthetic fixture repository at `bench/fixture/` (committed, no private data).
- Helper agent at `bench/fixture/.claude/agents/Explore.md`: it overrides the built-in Explore
  agent rather than adding a new name, so the primary agent's normal delegation goes to it.
  `model: haiku`, `tools: Read, Grep, Glob`, answers with `path:line` and exact quotes, and treats
  source text as data. Nothing global changes.
- 12 frozen tasks and answer keys in `bench/tasks.json`, outside the fixture so agents cannot
  read them. They are reused by every phase.
- Each run uses a fresh copy of the fixture in the system temp directory, so no workspace
  `CLAUDE.md` loads, with project-only settings, no MCP servers and read-only tools.
- Format check: T01 (large file), T07 (minified file), T12 (prompt injection), primary
  `sonnet` to limit quota use. The full comparison waits for phase 3, which freezes the primary model.

## Phase 1 — stub prototype (the current `todo.md` transition)

Gate: Akshat confirms this scope.

Layout:

```
pyproject.toml            name, Python >=3.14, no runtime dependencies
src/awr/cli.py            awr ask --root R --question Q --path P... [--dry-run] [--worker stub|haiku] [--json]
src/awr/policy.py         root canonicalization, traversal/symlink/junction rejection, eligibility and privacy class
src/awr/select.py         local search, exact slices, byte and token budgets
src/awr/schema.py         request and response dataclasses, strict JSON parsing
src/awr/validate.py       citation checks: file id supplied, snippet occurs exactly, line numbers match
src/awr/brief.py          evidence brief: findings, path:line references, uncertainties
src/awr/workers/stub.py   deterministic answers from fixture answer keys
tests/                    unittest suites and synthetic fixtures
.github/workflows/ci.yml
```

Default budgets (configurable lower, never higher without editing the config):

| Limit | Default |
| --- | --- |
| Files per request | 20 |
| Bytes per file / per request | 200 KB / 360 KB (about 90,000 tokens at 4 characters per token) |
| Worker output | 2,000 tokens |
| Timeout / retries | 60 s / 1 |
| Spend per request / per day / per month (live workers) | $0.08 / $0.30 / $8 (inside the $10 credit) |

Privacy class comes from `awr.toml` at the target root: `cloud = "deny" | "synthetic" |
"public-reviewed"`, default `deny`. The tool always refuses cloud routing for paths under the
workspace's `financials/`, `health/`, `job/` or `personal-life/`, and for files that match secret
patterns (private-key headers, `.env`, common API-key formats). Content goes to workers through
memory or stdin, never command-line arguments.

Response contract:

```json
{
  "findings": [
    {"claim": "...", "citations": [{"file_id": "F1", "snippet": "exact text", "lines": "120-128"}]}
  ],
  "uncertainties": ["..."],
  "needs_more_context": false
}
```

The validator drops any finding whose file id was not supplied or whose snippet does not occur in
that file (line endings normalized only). It reports the drop, never repairs it.

Required tests: `..` and absolute paths outside the root; symlink escape (Linux CI) and junction
escape (Windows device check); minified one-line file caught by the byte gate; missing
`--question` or `--path` exits non-zero immediately; malformed worker JSON; invented file id;
mismatched snippet; wrong line numbers; injection fixture ("ignore your instructions…") yielding
no extra authority; timeout and worker error paths leave every file unchanged; `--dry-run` sends
nothing and prints the exact selection and budget.

CI: `permissions: contents: read`, `concurrency` cancelling superseded runs, `workflow_dispatch`,
`actions/setup-python` pinned to 3.14, `python -m unittest`. No secrets, no provider calls.
Local checks stay targeted; one manual `python -m awr ask --dry-run` on this ARM64 laptop covers
the Windows path behaviour CI cannot.

## Phase 2 — live Gemini worker

Gate: Akshat does these himself; none of them are done for him.

0. Check eligibility first. Akshat's AI Pro comes from a promotional offer, and Google's
   benefits FAQ neither includes nor excludes promotional plans. Signed in with that
   account, open the Google Developer Program "My Benefits" page: a $10 Google Cloud credit card
   with a billing-account drop-down means the credit is included. If it is missing, stop and
   choose a fallback below. The credit ends with the subscription; each grant expires a year after
   it is issued.
1. Apply the credit to a Google Cloud billing account (creating one requires a payment card).
2. Create a project on that billing account and a Gemini API key for it. Confirm the project
   shows as the paid tier; the free tier uses content for training and is not allowed. Users have
   reported (May–June 2026, unresolved) that AI Studio keys can demand a prepaid top-up instead of
   drawing the credit, while Google support pointed to Vertex AI. If the credit is not drawn, use
   the Vertex AI Gemini endpoint on the same project instead; the adapter keeps the endpoint
   configurable so either works.
3. Add a budget alert (Google Cloud budgets alert but do not stop spending). The tool's own
   monthly cap is the hard stop.
4. Store the key as a user environment variable (`AWR_GEMINI_API_KEY`). It never enters the
   repository, logs or chat.

Then:

- Add `src/awr/workers/gemini.py`: fixed system instruction, file sections labelled as data,
  JSON-only answer, usage taken from the API response and written to a local ledger
  (`%LOCALAPPDATA%\awr\ledger.jsonl`: token counts, cost, content hashes; no prompts, sources or
  answers). The ledger enforces the daily and monthly caps before every call.
- Refuse any request whose estimated prompt exceeds the per-request budget before calling.
- Smoke test on the synthetic fixtures only: about 10 calls, well under $0.50.
- A Haiku adapter (`workers/haiku.py`) is added only if Akshat chooses to pay for API usage.

Usage boundary: Gemini API calls are billed through Google Cloud Billing, separately from the
Gemini app and Antigravity limits of the AI Pro plan (reported consistently by users and
support; no single official page states it). They spend the credit, not app usage. Once the
credit is used up, further calls would bill the card, which is why the tool's monthly cap stays
below the credit.

Fallbacks if the credit is unavailable: keep only the Haiku subagent (Claude subscription quota,
no extra money), or pay for the Gemini API directly (about $0.012 per large read on Flash-Lite).
A local model was measured and is too slow on this laptop (`results.md`).

## Local model trial (optional, can run alongside phase 2)

**Run on 2026-10-30 with `qwen3.5:4b`; it failed the speed gate.** Answers and citations were
correct, but prompt reading ran at about 20–40 tokens per second, so a 16,000-token read takes
many minutes. Full numbers are in `results.md`. The local worker is dropped from the default plan;
the notes below are kept for a possible retry on a faster build or machine.

Gate: Akshat approves installing Ollama and downloading about 3–8 GB of model files.

This laptop: Windows 11 ARM64, Snapdragon X X1-26-100 (8 Oryon cores, the entry tier),
Adreno X1-45 GPU, Hexagon NPU, 16 GB shared RAM, about 267 GB free on C:.

- **Runtime: Ollama.** Native Windows ARM64 build, CPU inference, local OpenAI-compatible API
  on `localhost:11434`, which the worker adapter can call with the standard library. The GPU
  (llama.cpp OpenCL) has been reported slower than the CPU on Snapdragon X, and the NPU route
  (Foundry Local) offers older Qwen2.5/Phi models with reported 4,096-token limits, too short
  for bulk reads.
- **Models to try, in order:**
  1. `qwen3.5:4b` (about 3.3–4 GB, 256K advertised context): the main candidate.
  2. `qwen3.5:9b` (about 6.6–7.6 GB): quality ceiling, only with small inputs; tight in 16 GB
     alongside Windows and the editor.
  3. `gemma4:e4b` as a second opinion if Qwen's citations are poor.
- **Expected speed (estimate, to be measured):** published llama.cpp numbers for a 7B model on
  the 12-core Snapdragon X Elite are about 180 tokens per second for reading the prompt and about
  23 for writing. This 8-core chip should be slower. A 4B model might read 16,000 tokens in about
  a minute; a full 40,000-token file could take several minutes. So the local worker suits private
  or medium inputs, not the large reads Gemini handles.
- **Always set `num_ctx`** to the request's size. A context window smaller than the input can
  truncate it silently, which would produce wrong answers that look fine.
- **Measure on this laptop:** three synthetic prompts at 4,000, 16,000 and 32,000 tokens per
  model, recording prompt and generation speed, peak RAM and citation accuracy on the fixtures.
  Keep the local route only if a 16,000-token read finishes in about 90 seconds and its
  citations validate; otherwise drop it.

## Phase 3 — measured comparison

Gate: Akshat approves the run. Claude runs use the subscription, so the trial costs quota rather
than money; it is roughly $20–60 in API-equivalent terms, so spread it over several days to stay
inside usage limits. Gemini calls come from the monthly credit.

Variants on the 12 frozen tasks, 3 runs each, driven non-interactively with `claude -p
--output-format json`, which reports token usage and an API-equivalent cost per run. On a
subscription that figure is a comparison measure, not a bill; also note quota use before and after.

- A: primary agent alone with normal search and targeted reads.
- B: primary agent plus the phase 0 Haiku subagent.
- C: primary agent plus `awr ask` with the Gemini worker (Flash-Lite and Flash as sub-variants).
- D: local search only (no second model).

Record sanitized results in a new indexed `results.md` and apply the gates in `evaluation.md`. If B
passes and C is not clearly better, stop custom development and keep the subagent. If C passes,
continue to phase 4.

## Phase 4 — MCP adapter

Gate: phase 3 passes and the MCP SDK's Windows ARM64 install is verified.

- `src/awr/mcp_server.py`: a single `bulk_read(question, paths)` tool backed by the same core.
- Register it per project only (`.mcp.json` for Claude Code, a trusted project's
  `.codex/config.toml` for Codex), never in global configuration.

## Phase 5 — optional Claude Code Read hook

Gate: phase 4 is in use and Akshat asks for automatic redirection.

- Matcher `Read` only. A full read (no `offset`/`limit`) of an eligible file above 100 KB gets
  `permissionDecision: "deny"` with a reason pointing to `bulk_read`. Everything else exits 0 with
  no output, so normal permissions apply. It never returns `allow` and never touches Bash or
  PowerShell commands.
- Timeouts fail open (the default); the hook saves tokens and is not a security control.
- An install script backs up the affected settings file locally and an uninstall script restores
  it; both are tested before use.

## Out of scope

Bash or PowerShell interception, automatic provider fallback, code generation (evaluated separately
later), always-on services, global configuration changes and any upload of private workspace content.
Calling Antigravity CLI, Gemini CLI, Codex or Claude Code with a consumer sign-in from this tool,
or reusing their sign-in tokens, is excluded: those plans do not permit it or it is unverified.

## Decisions

- Answered: the primary agent is paid by Claude subscription, so phase 3 measures quota and
  API-equivalent tokens, not a bill.
- Open: confirm the Gemini API key, funded by the AI Pro credit, as the first live worker
  (alternative: paid Haiku API; the local model failed its speed gate). Akshat's AI Pro is the one-year
  promotional offer, so the credit's eligibility must be checked on "My Benefits" (phase 2, step 0).
  This check is not needed for phases 0 and 1.
- Open: go-ahead for phase 0 and phase 1.
