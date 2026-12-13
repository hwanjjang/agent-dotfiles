# Paired code reviews

Use this contract for PRs and direct code reviews. The filename is retained for
existing links. This replaces the optional roster and ordered single-review
fallback for new code reviews. The [pre-build design gate](verification.md#pre-build-design-and-plan-review-gate)
remains a separate assessment.

## One assignment per reviewer

Identify who wrote the code, even when another agent requests review. Resolve
the actual model provider from the execution record. Claude running through
Antigravity is Anthropic. Gemini running there is Google. Neither a launcher
nor an account name establishes independence. Record contributing contexts
and exclude them all from review. Resolve the actual primary author and
disclose additional authors. Do not guess an unknown author. Exclude all
contributing providers from eligibility. If a required pair cannot be formed,
report that limitation.

Run from the SDLC skill directory with the actual author vendor.

```sh
python3 scripts/reviewer_selection.py plan openai
```

The [policy](../assets/reviewer-policy.json) returns the two other providers.
For each, follow [assignment routing](assignment-routing.md) separately.
Jev selects the model and effort within that provider. Verify the actual
model and effort against the saved decision. Never use Grok, reuse the
author provider, or substitute a profile default. Recheck eligibility and
renew the decision when the assignment changes.

1. Request **both** primary reviews independently, even when the first passes.
   They may run concurrently or sequentially. Give each the full candidate,
   requirements, tests and evidence under the [host contract](host-adapters.md).
   Keep the assessments independent until both return. Reviewers inspect and
   report only. Use [code-review-and-quality](../../code-review-and-quality/SKILL.md)
   in each context. Do not launch a third optional review.
2. Reconcile both outcomes. Every available reviewer must cover the entire
   change and approve it. If one cannot proceed, record that provider's
   observed failure. The other must still complete the entire review.
   A pending response, reviewer disagreement or unresolved finding never
   qualifies as unavailability. Diagnose wrapper errors before counting an
   outage. Never reuse one failure observation for two providers.
3. If both providers are unavailable, hold for recovery or human review.
   Never fall back to the author provider. A router abstention leaves selection
   pending. A failed execution allows rerouting among remaining eligible pairs
   within that provider. Keep operational failure evidence for every attempt.
4. Reconcile findings using globally unique stable IDs such as `ANT-1` and
   `GEM-1`. Preserve every origin and carry earlier IDs through corrections.
   Verify impact before editing and discuss ambiguous tradeoffs with reviewers.
   A dissenting finding needs a response and independent resolution. Never
   settle it by vote. Follow [finding handoff](verification.md#pr-review-and-reviewer-fallback)
   and renew the pair on changed candidates.

## Evidence and publication

For each PR round record the [paired receipt](../assets/paired-review.json)
in `receipt.review`. Publish one concise attributed PR summary covering both
reviews, unavailability, corrections and the exact head. The coordinator owns
publication. Include [actual execution](../../../policies/pr-workflow.md#record-actual-execution)
for each contributor and reviewer. Append `--attribution TASK` to the offline
check below to render the primary builder and completed code reviewers for
that head. Add other contributors, earlier attempts and design reviews separately.
A published `role=reviewer` line denotes a code reviewer; add a design review
as `role=design-reviewer` and the builder as `role=builder`, following the
[role contract](subagents.md#stage-roles).
Check for earlier comments and preserve failed publication records.
Keep the detailed evidence private and durable under the existing retention rules.

For a direct request use the same pair and report in the requested destination.
Do not start a PR lifecycle. For an offline check, prepare a snapshot JSON with
`author`, `candidate`, `base_sha`, `head` and `outputs` containing one
`change-record` reference. Include all requested files, including uncommitted
and new files in a working-tree review. Use the checked-out commit as `head`
and identify uncommitted bytes with the full diff digest. For a new repository
without a commit, report the missing pin and the actual scope reviewed.

```sh
python3 scripts/reviewer_selection.py check --root REPO --snapshot SNAPSHOT.json --review REVIEW.json
```

See [paired review evidence](state-contract.md#paired-review-evidence) for the
fields and limits. No helper launches reviewers or verifies a remote session.
