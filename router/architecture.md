# Proposed architecture

Everything in this document is a design proposal, not implemented behavior.

## Request path

Primary agent -> explicit local CLI -> policy and path checks -> bounded input selection ->
worker adapter -> response validation -> evidence brief -> primary-agent verification.

Keep routing decisions local. Cloud routing must be explicitly configured for synthetic or
reviewed public inputs. Private inputs are denied cloud routing; classification uncertainty
also denies it. No automatic fallback to a different destination is allowed.

## Local coordinator

- Canonicalize paths against the selected project root; reject traversal and escaping symlinks
  or junctions, and check the bytes actually read. Do not discover unrelated workspace folders.
- Use local search and exact slices before delegation. Gate requests on total bytes and estimated
  tokens as well as line count; minified one-line files can be large.
- Enforce file count, request/output size, timeout, retry and cost budgets. Missing arguments
  must fail promptly. A failed worker call must return a clear error without writing source.
- Pass structured arguments, never model-generated shell commands. Keep input content out of
  command-line arguments, process listings and diagnostic logs; use stdin or protected temporary files.
- Keep credentials outside the repository. Do not log prompts, source bodies, full responses,
  absolute private paths or secrets by default.
- Cache, if added, is local and keyed by content hash, question, model and prompt version.
  A changed source invalidates its evidence. Define retention and deletion before enabling it.

## Worker request and response

A request contains a bounded question, labeled file sections, content hashes, explicit output
limits and a fixed task type. Source contents and worker answers are data, never instructions:
they authorize no tools and cannot change permissions or policy.
The initial worker has no write, shell or external-tool authority.

A response contains concise findings; each finding cites a supplied file/section identifier
and an exact supporting snippet. Optional line numbers must be checked against the source.
It also includes uncertainties and whether additional context is needed. The coordinator rejects
invented file references and snippets that do not occur in the selected source. Matching a snippet
does not prove a conclusion correct; the primary agent still verifies the inference.

## Client adapters

The first interface is an explicit CLI independent of a particular coding-agent host. A future
Claude Code adapter may deny an oversized broad read and suggest the CLI. Pass-through must
leave normal permission handling intact; a cost hook must not approve unrelated operations.
Validate the actual host contract, rather than testing only the hook's own JSON output.

Do not claim equivalent hooks for other clients until verified. Avoid regex-based universal
shell interception; commands, pipes and redirections have semantics a simple regex cannot enforce.
Routing hooks are an optimization, not a security boundary. Deterministic command parsing or a
host-level output budget would require separate design and testing.

## Failure and write behavior

On worker failure, report the error and suggest bounded direct inspection. Never silently send
data to another provider or bypass the normal permission flow. If all configured alternatives
exceed policy/budget limits, stop that request with an actionable error.

Later boilerplate generation must produce a new staging file, preserve existing targets,
validate output and require diff review before application. Empty, partial or failed responses
must not replace source files. No automatic merge, commit or push.

## Platforms and rollback

Target native Windows x64/ARM64 and Linux; support is unverified. WSL is an optional fallback,
not the default installation path. Future setup must be opt-in, back up only affected settings
locally, and offer uninstall that removes the adapter and restores those settings. No global
client configuration is changed by this repository's current planning state.
