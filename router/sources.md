# Sources and evidence limits

Public-source check: 2026-10-26. These links are references, not executable setup instructions.

## Inspiration

[Spotify Engineering: Portal by Spotify cut my Claude Code token usage by 90%](https://engineering.atspotify.com/2026/9/portal-by-spotify-cut-my-claude-code-token-usage-by-90)
describes routing bulk reading and boilerplate to Gemini Flash through Portal/AiKA. It also
reports latency and cases requiring primary-agent reasoning. This is the author's demonstration,
not independent evidence of savings for this project or a general guarantee.

[Spotify shunt README](https://github.com/spotify/portal-ai-plugins/blob/main/plugins/shunt/README.md)
reports three bulk-read examples at 82%, 94% and 94%, with a stated mean of about 90%.
Those numbers concern Claude tokens for the delegated operations. They do not establish a 92%
reduction in total cost, all-model tokens, subscription usage or complete coding sessions.
The implementation depends on Portal/AiKA; the proposed project here does not.

## Implementation caution

[Spotify issue #10](https://github.com/spotify/portal-ai-plugins/issues/10) contains reports
of hook-schema errors and bypass cases. Later comments distinguish a working legacy block path
from invalid allow-path output on particular versions. Treat these as version-specific issue
reports, not proof that every installation fails or that a proposed patch is safe. Recheck current
official client contracts and exact source before implementing hooks.

## Setup-plan research (public-source check 2026-10-30)

These support `setup-plan.md`. Prices change; recheck before any spending decision.

- [Claude Code hooks reference](https://code.claude.com/docs/en/hooks) — `PreToolUse`
  `permissionDecision` values (`allow` skips prompts; `deny` reason goes to Claude), exit 0 with no
  output means no decision, timeouts fail open unless `onFailure: "block"` (v2.1.295+), Windows
  `shell` options.
- [Claude Code subagents](https://code.claude.com/docs/en/sub-agents) — per-agent `model`
  (`haiku`, etc.) and `tools` allowlists; built-in Explore uses the main model unless overridden by a
  user or project agent named `Explore`.
- [Claude pricing](https://platform.claude.com/docs/en/about-claude/pricing) — Haiku 5.5
  $0.10/$0.50 per million tokens up to 100,000-token prompts, $0.50/$2.50 above; Opus 5.5
  $4/$20, cache hits 0.05x input.
- [Gemini API pricing](https://ai.google.dev/gemini-api/docs/pricing) — 3.8 Flash $0.75/$3.75
  through 2026-12-31, then $1.50/$7.50; 2.5 Flash-Lite $0.10/$0.40; 3.1 Flash-Lite $0.25/$1.50 (checked 2026-11-16); free-tier content is used to
  improve Google products.
- [token-save-mcp](https://github.com/Habartru/token_save_mcp) — MIT Python MCP server with
  `bulk_read`, a Read hook and OpenAI-compatible/Ollama workers; self-reported savings, no answer-
  quality evaluation, no citation validation described. Design reference only.
- [Google: transitioning Gemini CLI to Antigravity CLI](https://developers.googleblog.com/an-important-update-transitioning-gemini-cli-to-antigravity-cli/)
  — Gemini CLI stopped serving Google AI Pro/Ultra and free individual accounts on 2026-06-18.
- [Antigravity FAQ](https://antigravity.google/docs/faq/) — `agy -p` is for direct scripting and
  CI; wrapping `agy` in third-party coding agents or applications is unsupported on consumer
  plans; recommends a Gemini Enterprise or AI Studio API key for third-party agents.
- [Gemini CLI terms and privacy](https://google-gemini.github.io/gemini-cli/docs/tos-privacy.html)
  — paid Gemini Developer API and Vertex AI prompts and code are not used to train models; unpaid
  API and Code Assist for individuals may be.
- [Google: developer benefits in AI Pro and Ultra](https://blog.google/innovation-and-ai/technology/developers-tools/gdp-premium-ai-pro-ultra/)
  (2026-01-27) — $10 a month in Google Cloud credits for AI Pro, usable for the Gemini API,
  activated through the Google Developer Program. Billing-account requirements not stated there.
- [Google Developer Program benefits FAQ](https://developers.google.com/profile/help/benefits) —
  credit applied to one billing account from "My Benefits", usable on any Google Cloud product,
  expires a year after grant; says nothing about promotional plans.
- [Forum: credit visible in Cloud Billing but AI Studio forces prepay](https://discuss.ai.google.dev/t/10-monthly-developer-program-credits-visible-in-gcp-billing-but-ai-studio-forces-prepay-top-up-no-available-credits/143815)
  — user reports May–June 2026, no official resolution; support suggested Vertex AI.
- [llama.cpp on Snapdragon X Elite/Plus (discussion #8273)](https://github.com/ggml-org/llama.cpp/discussions/8273)
  and [snapbench](https://github.com/everyai-com/snapbench) — 7B Q4_0 on the Elite CPU about 177
  tokens/s prompt and 25 generation; the Adreno OpenCL path is often slower than the CPU. No
  published numbers found for the 8-core X1-26-100.
- [Foundry Local NPU context issue #1227](https://github.com/microsoft/foundry-local/issues/1227)
  — users report Phi NPU models limited to 4,096 tokens despite larger advertised windows.
- [Ollama qwen3.5](https://ollama.com/library/qwen3.5) and [gemma4](https://ollama.com/library/gemma4)
  — tag sizes and advertised context windows (checked 2026-10-30).
- Other look-alikes seen, not reviewed in depth: ashlr-plugin, Token Pilot, claude-code-llm-router,
  claude-code-router (backend proxy) and several Gemini MCP bridges. Their savings claims are
  self-reported.

## Attribution boundary

This repository records an independently written plan inspired by a public routing pattern.
It is unaffiliated with Spotify and copies no upstream code. If source is incorporated later,
review that source's actual license and preserve required notices. No benchmark replication,
installed functionality or product endorsement is implied.
