---
name: jev-routing
description: Use for an explicitly requested grouped Jev pilot or offline replay that selects an exact model and effort for one ready SDLC assignment. Covers role inputs, eligibility, abstention and matched outcome checks.
---

# Route one SDLC assignment

Minimize total cost per accepted task while preserving the required quality.
Use [the routing principle](../sdlc/references/assignment-routing.md#routing-principle).
This opt-in experiment needs Python 3.11+, the matching SDLC source and a
reviewed local pair policy. A live call also requires approved sanitized
text, billing authority, fresh host inventory and TypeSafe credentials.
The Coordinator owns scope, constraints, provider selection, dispatch and
verification. Keep the Coordinator fixed for one trial. Never route it here.

## Prepare the work

Use the [assignment contract](../sdlc/references/assignment-routing.md#prepare-one-unit)
and its input format. Honor explicit pins. Verify builder readiness or the
independent review provider first. Set `strategy` to `grouped-v1`. Give Jev
one deliverable, relevant constraints and observable checks. State known
facts separately from questions. Omit prior route suggestions, model names,
prices, quotas, private identifiers, raw logs and prompt instructions.
Pass only the receiving role's instructions to a worker.
For a verified handoff, optionally add a `handoff` object with exactly two
sanitized strings. Use `settled` for decisions supported by reviewed artifacts
and `remaining` for work and checks the receiving role must still perform.
For a grouped comparison, use the
[role-specific depth rubric](../sdlc/references/assignment-routing.md#calibrate-depth-by-role)
and score the role's deliverable independently. Use `build-v1` for implementation
and `role-v1` for other roles. Keep an unchanged control and a separate holdout.
This changes the depth question. Failure impact still covers the full task.

| kind | Summarize | Check |
| --- | --- | --- |
| investigation | Research question, available sources, unknowns | Reproduction or cited observations, uncertainty |
| plan | Scope, dependencies, invariants, tradeoffs | Ordering, ownership, failure paths and verification |
| build | Ready change, boundaries and existing behavior | Failure before, success after, regressions |
| design-review | Frozen plan, assumptions and interfaces | Missing cases, actionable handoffs, recovery |
| review | Frozen change, externally visible risks | Defects, evidence, test coverage and regressions |

For example, describe how same-key loads must share a promise even during
reentry. Check object identity, immediate retry after a failure and progress
on other keys. Keep private code and the grading implementation local.

## Resolve eligible pairs

From the repository root, use the [full catalog audit](../../scripts/assignment_pool.py)
for a cross-provider pilot. Supply a private catalog and a candidate-free brief
with the same role. These commands read live inventory without sending work to
Jev. Protect output paths and use a new file for each frozen task.

```sh
python3 -m scripts.assignment_pool "$CONFIG" build --reserve 5
python3 -m scripts.assignment_pool "$CONFIG" plan --explore-review-only
python3 -m scripts.assignment_pool "$CONFIG" review --author anthropic --provider openai
python3 -m scripts.assignment_pool "$CONFIG" build --reserve 5 --task "$BRIEF" > "$TASK"
python3 -m skills.sdlc.scripts.route_assignment "$TASK" --catalog "$CONFIG" --check
```

The catalog enumerates configured families, resolving each launcher's latest
release. Inspect every exclusion, including a placeholder for a missing family.
For ordinary routing, reserve review-only entries for code and design reviews.
The simulation flag shows hypothetical review-only availability and cannot
produce a dispatch task.
Apply the [catalog mode and manual-only rules](../../docs/guides/model-effort-router/README.md#live-paseo-catalog).
Unknown or exhausted quota and unrated releases or efforts are ineligible. The
optional reserve is a percentage, zero by default.
A newly introduced family needs explicit catalog review.

Use [six-tier routing](../sdlc/references/assignment-routing.md#opt-in-to-six-tier-routing)
only when the host explicitly selects `--six-tier`. For an unresolved attempt
that failed acceptance and passed the retry gates, attest its executed tier
with `--unresolved-tier`. For a build retry at tier 5 or 6, also declare
`--builder-provider` after verifying the vendor of all retained authored
changes or confirming a clean attempt. Hold when the declaration or capacity
cannot be verified.

For an isolated benchmark, use `--evaluation-tier` with an optional
`--evaluation-model astra|fable` pin and dispatch the reserved recommendation.
New upper-tier routes prefer eligible Astra pairs to eligible Fable pairs.
Keep the modifier, controls and order local. Follow the contract's exact-tier,
independence and replay rules.

The default pilot fixes four provisional bands for each exact pair. Within the lowest
qualifying band prefer efforts within budget (low, medium, high, high), then
the standard text price for 1,000 uncached input and 200 output tokens, then
lower effort and stable model ID. This synthetic workload is a tie-breaker for
a cold start. It misses differences in token volume, retries and task success.
Inspect concentration and validate against held-out results. Never promote
a policy using simulated selections alone.

For ordinary measured comparisons attach a complete [comparable cohort](../../docs/guides/model-effort-router/README.md#prepare-one-comparable-group)
to every candidate. Keep the role, workload, test harness and retry budget fixed.
For a historical fixed-pool experiment without `pool`, preserve the original
candidate order, integer `tier` from 1 to 4, `remainingPct` and `supported_efforts`.
Keep its evidence separate from the full-pool pilot.

For repeated trials or promotion decisions, follow the
[group validation procedure](../sdlc/references/assignment-routing.md#validate-a-group-on-repeated-tasks).
Verify the response belongs to the dispatched request before archiving a worker.

## Decide and verify

Follow the [check, send and replay procedure](../sdlc/references/assignment-routing.md).
Every grouped preflight and live send needs the repository module and `--catalog`.
Rebuild when fresh eligibility, pair order, tiers or supported efforts change.
Percentage drift within the eligible pool preserves the frozen task. For approved live work replace `--check`
with `--send-to-jev --record "$RECORD"`. Use [the offline CLI guide](../../docs/guides/jev-routing/README.md)
to replay historical fixed-pool records without a catalog. The request includes only work kind,
scope, summary, checks and any explicit handoff. Jev returns primary domain, reasoning depth and
failure impact. Treat probabilities as judgments, never as task success rates.

[Grouped routing](../sdlc/scripts/grouped_routing.py) applies provisional
depth, review, repair, uncertainty and risk floors. With comparable outcomes,
rank above-floor pairs by cost per acceptance within the allowed success
margin (zero by default). For an optional [reviewed comparison](../sdlc/references/assignment-routing.md#compare-reviewed-evidence-in-the-grouped-pilot),
compare matched internal outcomes before external scores. Keep these inputs
separate from legacy measured candidates. Without applicable evidence, use
the first pair in the lowest eligible tier and label the result provisional. A low tier alone
cannot establish savings. Never descend below a floor on exhaustion.

Stop on invalid inputs, a missing recommendation or a host mismatch. Preserve
the gap and retry only on changed evidence. Verify the effective pair and
mode before work. Keep the replay record, actual assignment and independent
quality results. Compare identical inputs against a fixed control, include
failures and rework in [whole-task accounting](../sdlc/references/execution-records.md#audit-whole-tasks),
and report coverage gaps. Require comparable quality and complete costs
before recommending rollout.
