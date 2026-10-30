# Evaluation plan

The full three-run comparison below has not been run. The measurements so far, all in
`results.md`, are a one-run phase 0 comparison of the primary agent alone versus Haiku delegation
on all 12 tasks, and the local-model speed trial. Thresholds below are proposed prototype gates, not achieved results or claims
about existing tools.

## Compare against a fair baseline

Use a primary agent with ordinary local search and targeted reads, not deliberately wasteful
full-file dumps. Compare it with the same primary model plus the proposed router. Include an
extraction-only local-search variant to learn whether a second model is needed at all.

Use at least 12 synthetic or reviewed public tasks with 3 independent runs per variant. The
frozen task set is `bench/tasks.json` (version 1) on the `bench/fixture/` repository. Freeze
task definitions, source revision, primary/worker models, prompts, settings, success criteria,
and accounting method before running. Report every run, including failures and timeouts.

Task coverage: single large file, related source/test pair, cross-file lookup, small-file
overhead control, minified input, missing dependency, ambiguous question, and a subtle concurrency
or security trap whose correct result requires direct primary-agent inspection. Ground truth
must exist independently of the worker answer. Reserve later boilerplate tasks for their own phase.

## Measure

- Correctness against predefined answers, exact citation validity, omissions, and critical defects.
- Primary and worker input/output tokens, cached/uncached distinctions where available, all retries,
  verification reads, repair calls, routing overhead and failed calls.
- End-to-end elapsed time, delegation count, timeout rate and manual intervention.
- Actual billed usage where available, separated from API-equivalent estimates. State the pricing
  source, date and model. Subscription quota changes cannot be inferred from API token prices.

Total cost = primary calls + worker calls + retries + verification/repair + billable infrastructure.
Cost per correct task = total spending across all attempts / number of correct completions.
Report completion rate beside it so cheap failures cannot look like a success. Report distributions
and paired comparisons; a small pilot is evidence for another trial, not a general savings claim.

## Proposed continuation gates

Continue to a larger trial only if there are no critical regressions, all required evidence
references validate, at least 95% of runs meet predefined correctness criteria, and quality is no
worse than baseline. Seek at least 20% lower total cost per correct task and no more than a 25%
increase in median elapsed time. Keep per-task and tail-latency results visible. Revise thresholds
only before a new experiment, with the reason recorded in this document.

Privacy violations, secret exposure, permission bypass, destructive writes or unsupported claims
of client enforcement block adoption regardless of cost. Do not install a global hook until the
explicit CLI passes the pilot and uninstall behavior has been verified.

## Verification placement

With the first executable change, add Linux GitHub Actions using a pinned toolchain, read-only
permissions, concurrency cancellation and workflow dispatch. Full synthetic test suites run there
without secrets or provider calls. Keep local checks short and targeted.

Actual Windows ARM64 client/packaging behavior needs a small device check; Linux CI cannot prove it.
Live inference trials require a separately requested bounded run, an explicit spending cap and
eligible inputs. Keep raw private traces out of the repository and publish only sanitized results.
