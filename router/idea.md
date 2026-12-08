# Idea and scope

## Problem

Coding agents can load large files for small questions and spend expensive output tokens on
predictable scaffolding. Some of this work may be handled by deterministic search or an economical
model without reducing the quality of the final result. That is a hypothesis to measure.

## Proposed approach

1. Search locally and read a small exact range whenever that is sufficient.
2. For broad comprehension, send only the necessary eligible files and a bounded question to a worker.
3. Return concise findings with source references and explicit uncertainty.
4. Let the primary agent inspect exact source before editing or accepting consequential conclusions.

Example: find where retry limits are configured across synthetic service files. The worker
returns the relevant symbol and supporting snippet; the primary agent verifies the cited section.

## Intended users and differentiation

Developers working in large repositories who have measured context or API-cost pressure.
The proposed differences from the source inspiration are an explicit standalone command,
provider adapters, native Windows support, verifiable references, privacy-first routing,
and evaluation based on total cost and correctness. None is implemented yet.

## Scope

First milestone: bulk reading and bounded extraction. Later candidate: boilerplate drafts based
on a reference file, written to a staging artifact for review.

Keep architecture decisions, debugging, security judgments, final review and actual source edits
with the primary agent. A line-count threshold alone cannot determine whether a task is easy.

Exclude automatic provider fallback, unrestricted shell interception, always-on background services,
full session capture, automatic commits and promises of subscription/quota savings.

## Constraints and open decisions

- The initial implementation language is undecided. Favor a small cross-platform CLI and test
  packaging on Windows ARM64 before choosing dependencies. `setup-plan.md` proposes
  standard-library Python 3.14; the project is parked before any code.
- Providers and models are undecided (`setup-plan.md` proposes a Gemini API key funded by the
  Google AI Pro credit, with a Claude Haiku subagent as the zero-code baseline); use a stub first, then a configured local worker or a
  cloud worker with synthetic/public-only inputs. Never download or start a model implicitly.
- Prefer explicit invocation before hooks. Client support and permission semantics must be
  checked against current official documentation at implementation time.
- Adopt only if the measured quality, cost, privacy, latency and rollback gates pass.
