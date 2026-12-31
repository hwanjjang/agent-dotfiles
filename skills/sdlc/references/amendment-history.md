# SDLC amendment history

This archive preserves the 13 dated amendments from the former SDLC entry
point and their source attribution. Statements about requirements and precedence
describe the decisions at the dates shown. For current work, follow the
[SDLC entry](../SKILL.md), the [normative policy](policy/sdlc-playbook.md) and
the authorities listed in the [rule inventory](rule-inventory.md). Use the
[state contract](state-contract.md) to interpret existing task markers and receipts.

## 2026-09-08 amendment

Source: AK requested completion at pre-merge with scoped account/agent collaboration, latest GA reviewer model, medium effort, auto/full mode and concise PR comments. This supersedes this entrypoint's earlier flagship/maximum-effort/auto-only reviewer rule. Existing local, PR and main endpoint meanings remain unchanged; the new pre-merge endpoint stops with verified readiness and no merge authority.

## 2026-10-01 amendment

Source: AK confirmed issue updates, mandatory planning scenarios, removal of the separate independent-verification stage, screenshot PDF manuals, iterative Required/Recommended PR review, reviewer fallback with finding handoff, and final documentation checks. This supersedes conflicting verification/provider/comment rules in older amendments. Unselected recommendations receive no follow-up management. Non-PR work receives no new management unless explicitly requested. Existing authority boundaries and per-stage iteration limits remain.

## 2026-10-03 reviewer effort authority amendment

Use [effort authority](state-contract.md#reviewer-effort-authority) and [shared-review records](state-contract.md#shared-review-records) for current selection and receipt requirements. Preserve historical execution settings; do not relabel observations or infer new launch authority.

## 2026-10-15 optional permission-mode amendment

AK made reviewer permission-mode configuration optional on 2026-10-15. Its former
isolation prerequisite was superseded by the 2026-10-20 amendment below. Record
requested/observed modes honestly and preserve historical receipts. See the
[current host contract](host-adapters.md#read-only-review-with-optional-mode-settings).

## 2026-10-20 optional reviewer isolation amendment

Source: AK explicitly made “Read-only isolation remains mandatory” optional.
Enforced read-only isolation is recommended, not a prerequisite for required,
additional or explicitly requested reviews. Prefer supported restrictions when
available; otherwise proceed with existing permissions and an explicit review-only
assignment. Do not block, skip or repeatedly probe solely because isolation cannot
be configured or verified. Record `read_only_required: false` by default and the
actual `read_only_verified`/evidence/limitations; never claim verified isolation
without evidence. An assignment may explicitly opt in with
`read_only_required: true`, which requires verified boundary evidence. Reviewers
still inspect and report only; source edits, external publication, production
mutations and further delegation remain outside their assignment. Model/effort,
independence, candidate, findings, source-integrity checks and endpoint authority
remain unchanged. Preserve historical receipts and use existing authenticated
launchers without changing global permissions or accounts.

Public distribution follows the scope amendment in the normative policy. Package
provenance is recorded in [provenance.json](../provenance.json).

## 2026-10-17 shared reviewer amendment (historical)

AK requested one review when the required and additional reviewer are the same.
The [shared-review selection](optional-reviewers.md#one-assignment-per-reviewer)
supersedes earlier separate-context and literal-medium requirements for that case.
All required eligibility, evidence and finding-resolution gates remain.

## 2026-10-30 reviewer execution readiness amendment

AK asked on 2026-10-30 to find and fix why Codex and Grok reviewers could not run the
checks a review depended on, for this account and for other hosts. Before dispatch,
prepare each reviewer under [reviewer execution readiness](host-adapters.md#reviewer-execution-readiness):
the narrowest host setting that runs the required checks without coordinator approvals,
a preflight in the reviewer's environment, offline evidence and an integrity check after
the return. [Host recipes](reviewer-execution.md) record verified settings.
Isolation stays optional; authority, model, independence and evidence gates are unchanged.

## 2026-10-30 reviewer effort default amendment

AK asked on 2026-10-30 to change the reviewers' effort to high. New tasks record
`reviewer_effort_default: "high"`; their required, fallback and shared reviews run at
high unless an explicit task-scoped [effort authority](state-contract.md#reviewer-effort-authority)
selects another value. Tasks created earlier record no default and keep medium, so their
histories stay valid. This supersedes the medium default of earlier amendments for new
tasks; historical receipts are unchanged.

## 2026-12-09 independent design and plan review gate amendment

New PR implementation tasks record `design_review_gate: "2026-12-09"` and require passing an independent AI design and plan review at `plan` completion before `test-design`/`build` may start (`reviewed`, different-provider `arena-judge` linked to `design`'s `arena-judge` record plus plan-scope assessment, or trivial 5-trigger `skipped` only when `design` is skipped and no review findings or non-`PASS` verdict exist). Both `reviewed` and `arena-judge` require a matching structured `design-review` JSON deliverable and restrict extra `reviewed_inputs` to frozen snapshots under `reports/sdlc/<task>/`. Existing tasks without `design_review_gate` keep their historical completion contract. See [pre-build design and plan review](verification.md#pre-build-design-and-plan-review-gate) and [state contract](state-contract.md#design-and-plan-review-gate-2026-12-09).

## 2026-12-12 merge Go/No-Go stop rules amendment

New `main`-endpoint PR implementation tasks record `merge_stop_gate: "2026-12-12"` and enforce two Go/No-Go stop rules at `pre-merge` and `merge` without adding a new stage or redundant post-pre-merge review round: exact 40-hex `base_sha` matching against `pr-review` (stopping on target base drift until rebased/reverified) and explicit `residual_risk_status: "clear"` with a nonempty `residual_risk_summary` (stopping with `NEEDS_HUMAN` on irreversible blast radius or accumulated residual risk). Historical tasks without `merge_stop_gate` and `pre-merge` readiness routes remain compatible while still rejecting explicit `base_sha` mismatches or `needs-human` risk escalations. See [integration gates](verification.md#pre-merge-readiness-and-integration-gates) and [state contract](state-contract.md#merge-gono-go-stop-rules-2026-12-12).

## 2026-12-12 post-merge cleanup amendment

After a verified merge and durable post-merge record publication, clean up task-owned disposable build outputs, one-off temporary/scratch files, booted emulators/simulators, ephemeral services/containers, temporary review checkouts/worktrees, and merged local branches under the [portable post-merge cleanup policy](../../../policies/pr-workflow.md#post-merge-cleanup) and [SDLC cleanup ordering](artifact-retention.md#post-merge-cleanup), preserving referenced receipts until `validate --checkpoint completion` passes and never touching pre-existing user resources or durable evidence. Report cleaned, preserved, and skipped/failed items in completion.

## 2026-12-13 role contract amendment

Source: AK's decision on 2026-12-13, issue #139. Each task has one coordinator
and five stage roles: planner, researcher, builder, design reviewer and code
reviewer ([role contract](subagents.md)). On a PR implementation
task a separately dispatched, routed builder makes every tracked change,
including corrections; when no builder can be routed or dispatched the build is
held. The authoring role responds to findings and the coordinator decides their
dispositions. New PR implementation tasks record `role_contract: "2026-12-13"`,
and their build receipts need the coordinator context, a different builder
context and a matching build route
([state contract](state-contract.md#role-contract-2026-12-13)). This
supersedes the earlier permission for the driving session to build, the
main-agent fallback for building, the `plan`/`research`/`dev`/`qa` role names
and builder-selected finding dispositions. Earlier tasks keep their recorded
contract; historical receipts are unchanged.

## 2026-12-13 stage limit and retry check amendment

Source: AK's decisions on 2026-12-13, issue #138. A task records its limit and
marker when it is initialized. The state helper of this amendment records a limit
of 5 attempts per stage on every new task instead of 10, and
`retry_check: "2026-12-13"` on new PR implementation tasks only; a state that
records 10 keeps 10, and a state without the marker has no retry gate. With the
marker, after a `BLOCKED` or `NEEDS_HUMAN` attempt, every further `begin` needs a
replayed retry decision or
a recorded human decision, checked from the first retry
([state contract](state-contract.md#retry-check-2026-12-13),
[assignment routing](assignment-routing.md#retry-decisions)). Jev
decides from the facts and the coordinator's summary; an answer below the
confidence threshold, also `continue`, goes to a human. This supersedes the
limit of 10 and the absence of an outside check before a retry for tasks whose
state records the new limit and marker.
Earlier tasks keep their recorded limit and have no gate.
