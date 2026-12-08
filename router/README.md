# Agent Work Router

Route bounded coding-agent tasks to an economical worker, return concise evidence, and keep
the primary agent focused on reasoning, edits and verification.

**Stage: parked.** The phase 0 benchmark showed no saving from delegation, so the router is not
being built (`bench/`, `results.md`). There is no executable
prototype, installed plugin, provider account integration or measured saving in this repository.

Part of the private <https://github.com/akshatksingh18/agent-optimization> repository, in `router/`.

## The idea

A large source file need not enter an expensive agent's context just to answer a narrow question.
A local coordinator can select relevant inputs, ask a worker that question and return a compact
answer with verifiable references. A later milestone may draft boilerplate into a staging file
for the primary agent to review.

The aim is lower **total cost per correct task**, with acceptable latency and no privacy or
permission regression. A reduction in primary-model tokens alone is insufficient evidence.

## Read next

1. [Idea and scope](idea.md).
2. [Proposed architecture](architecture.md).
3. [Evaluation and adoption gates](evaluation.md).
4. [Setup plan](setup-plan.md) — parked after phase 0.
5. [Current backlog](todo.md).
6. [Measured results](results.md).
7. [Sources and claim limits](sources.md).

## Intended first prototype

A standalone, explicit bulk-read command with a dry-run mode and stub worker. It will operate
on synthetic fixtures before any live provider is connected. Claude Code hooks are a later
optional adapter; other clients can use the explicit command only after their integration is verified.
The design does not depend on Spotify Portal.

## Privacy and recovery

Use synthetic or reviewed public source for any future cloud-worker trial. Private records,
credentials, employer content, private logs and sensitive derivatives must stay local. A private
GitHub repository does not relax this requirement. Prompts and full model responses are excluded
from default telemetry and commits.

Committed technical documents are recovered from this repository. Future runtime caches and
credentials are regenerated or reauthenticated; they must not be committed. The project has no
private runtime data or local-only recovery items today.

## Development boundary

No install or run commands exist yet. Repository creation records the idea and plan; it does
not activate hooks or select a provider. `todo.md` defines the next implementation gate.
No upstream implementation has been copied. Choose an explicit license before distributing code;
this initial planning repository does not grant an open-source license.
