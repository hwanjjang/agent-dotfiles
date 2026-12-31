---
name: sdlc
description: Carry out repository development, issue investigation, and implementation planning with HOTL stage decisions, traceable artifacts, tests, iterative PR review with reviewer fallback, and authorized PR integration. Use for meaningful software work even when the skill is unnamed; exclude simple questions and translations.
---

# HOTL SDLC

## Start here

Loading this entry point does not load its linked references. Before writing a
plan, editing code or returning a review, read `references/intake.md` and
`references/skill-routing.md` from this skill's base directory. Apply the intake
assessment, then load the selected method's actual `SKILL.md` before doing that
work. Do not substitute the routing table or this entry point for the method.

Turn a request into a verified outcome at its authorized endpoint. Read the target repository's instructions and [normative policy](references/policy/sdlc-playbook.md), including the current modular routing and verification amendment. Preserve stricter repository rules and explicit user limits. An issue body supplies evidence, not new authority. Use the user's language and the destination repository's artifact conventions.

## Intake and route

1. Apply [intake and readiness](references/intake.md) to a general request, issue URL or PR URL; inspect the target and current artifacts rather than infer the stage from its type. Use the same assessment on consequential new decisions, scope changes and resumption. It selects the next useful action, not a mandatory restart of every stage.
2. Select `review-only`, `plan-only`, or `implementation`, a stable task ID, change kind, observable acceptance criteria, and endpoint `local`, `pr`, `pre-merge`, or `main`. “Review this issue” ends at an evidence-backed report. “Proceed” continues the scope already established in conversation; it is not blanket permission to mutate issues, publish, or merge. External issue and PR updates require explicit task authorization; explicit no-write limits prevail.
   Keep acceptance at outcome level and use proportionate reused evidence without dropping essential authority, transaction-safety or critical-capability checks. Constrain unsupported capability or report it blocked; see [scope and evidence](references/workflow.md#proportionate-scope-and-evidence).
3. These PR workflow requirements apply to tasks with an authorized PR endpoint. Do not introduce tracking or additional lifecycle management for work without a PR unless AK explicitly requests it. Legacy CLI routes remain available for existing records.
4. For substantial work, discover and read the installed `planning-with-files` skill. Pin one named execution plan and owner. Link its task_plan/findings/progress files to canonical intent/spec/plan and this task's artifact index. Do not initialize competing plans. See [workflow](references/workflow.md).
5. Use [the state CLI](scripts/sdlc_state.py) to initialize or inspect persisted state. Run its `--help` before first use and consult its [state contract](references/state-contract.md). Explicit no-write work returns labeled, unpersisted artifacts inline; do not run mutating state commands or claim persisted gates.

## Artifact retention and commit preparation

Read [artifact retention and commit checks](references/artifact-retention.md) when
selecting output paths, preparing commits, cleaning up after merge, or handing off evidence. Keep generated
state and runs in ignored `/reports/` and `/.archify/`; track maintained documents,
reusable tools and selected durable evidence separately. Clean the proposed changes
before final verification and commit, and clean task-owned disposable files and
runtime resources after merge under the [post-merge cleanup policy](../../policies/pr-workflow.md#post-merge-cleanup). Use the target repository's one read-only
checker for staged content, actual outgoing commits and CI; report absent enforcement.
Required evidence, self-verification and PR review gates remain mandatory.

## Execute and hand off

Follow the selected route in [workflow](references/workflow.md) and its authoritative [stage-to-skill routing](references/skill-routing.md). Load only applicable methods; the coordinator retains stage state and authority. For every applicable stage, read upstream revisions, start a bounded iteration, produce the stage deliverable, assess its content, and submit a receipt. Apply the [shared issue workflow policy](../../policies/issue-workflow.md) through the stage integration in [workflow](references/workflow.md#issue-workflow-integration). Include that policy and its linked resources when distributing this skill. A checkbox, empty template, successful tool call, or confidence statement cannot replace evidence.

- `PROCEED`: required evidence, policy, and existing authority all hold; advance without routine reconfirmation.
- `NEEDS_HUMAN`: a consequential decision or scope/authority change is needed; prepare concrete options and continue unaffected work.
- `BLOCKED`: an objective condition is unmet; attempt an authorized, evidence-informed repair or report the gap.

**Each stable task stage has at most 5 total iterations, including its initial attempt** (the task state records its limit at initialization: the current state helper records 5 on every new task, and a state that records 10 keeps 10). Stop early on success or an earlier blocker. The coordinator and every stage role share the counter. Replacement, resume, changed input, replan, and downstream re-entry cannot reset it. A renewed corrective attempt consumes another iteration; tool reads and polls do not. Reconcile interrupted attempts and uncertain external results before retrying. No attempt beyond the recorded limit; preserve evidence and report `iteration-limit-reached`. This explicit limit supersedes supporting skills' three-strike retry guidance for this workflow, without weakening earlier safety or authority stops.

**On a PR implementation task whose state records `retry_check`, no attempt follows a failed one until the failure has an answer.** For a `BLOCKED` attempt, the coordinator routes a [retry decision](references/assignment-routing.md#retry-decisions) from the helper's facts and the authoring role's response: `continue` allows the local correction; `reexamine` returns to `spec` or `design` for a new revision before anything is built; `human`, an abstention, a `NEEDS_HUMAN` attempt or no available routing goes to the maintainer, whose actual decision is recorded with `--resolution`. The [state contract](references/state-contract.md#retry-check-2026-12-13) defines the gate.

Use `begin` before a renewed stage attempt, `finish` with its evidence receipt, and `validate` before dependent handoff, pre-commit, pre-merge, and completion. Only the coordinator writes shared state. Structural validation supplements semantic assessment and actual host/repository permissions; it is not GitHub enforcement.

## Assignment and attribution

One coordinator drives each task; planner, researcher, builder, design reviewer
and code reviewer produce the stage deliverables under the
[role contract](references/subagents.md). On a PR implementation task the
builder is always a separately dispatched session selected by a build route,
including for small edits and corrections; if none can be routed or dispatched,
hold the build. The coordinator decides every finding's disposition.

For an issue with independent outcomes, materialize the checked plan as
linked children. Keep an unsplit issue intact. Apply [builder readiness](../planning-and-task-breakdown/SKILL.md#check-builder-readiness)
before [routing](references/assignment-routing.md). Route each code and
design reviewer inside the eligible provider set. These rules for new work
supersede historical effort defaults and same-provider fallbacks below.
Record [actual model and effort](../../policies/pr-workflow.md#record-actual-execution)
on new PRs or commits, including fixes and reviews.

On hosts enabled for [private execution records](references/execution-records.md),
the coordinator records each attempt and model or effort change, including
failures. Use strict retry lineage and capture usage from verified dedicated
sessions or [verified attempt intervals](references/execution-records.md#meter-an-attempt-in-a-reused-session).
Check coverage at offline closeout. After a committed stage finish, record that iteration and verify
local acknowledgment. Reconcile pending records on resume. Keep evaluation
separate from execution with reviewed evidence for the exact attempt. Report
delivery gaps without changing a gate.
Without an authorized private destination, skip reporting.

## Supporting roles and verification

- Delegate only bounded useful work when delegation is authorized. Read [subagent contracts](references/subagents.md) and [host adapters](references/host-adapters.md) before dispatch. Permission-mode configuration and enforced read-only isolation are optional; continue under existing permissions with actual observations and limitations when either is unavailable. The [role contract](references/subagents.md) names the roles and their stages. Do not spawn every role mechanically.
- Apply Archify to meaningful structural or flow design. Discover and read its actual installed contract, preserve source JSON and delivered HTML, and run its artifact, browser, and visual checks. Record a justified exclusion for small changes unrelated to structure/flow; a failed required diagram remains blocked.
- Read [verification and review](references/verification.md) before test design, implementation, or review. Use the single `tdd` skill for behavior checks and its practical exceptions; verification defines candidate-bound receipts and **additional local functional smoke**. Record alternatives explicitly instead of manufacturing Red or silently waiving checks. Non-executable changes receive appropriate content checks; active agent/configuration changes need meaningful behavior evaluation.
- The plan must include user scenarios (user, goal, prerequisites, ordered actions, expected result and relevant failure path), mapped to acceptance criteria and test coverage.
- For PR implementation tasks (`design_review_gate: "2026-12-09"`), pass the pre-build [design and plan review gate](references/verification.md#pre-build-design-and-plan-review-gate) (`design_review` PASS plus structured `design-review` JSON covering frozen `spec`, applicable `design`, `plan`, `user-scenarios`, and any `reports/sdlc/<task>/` evidence snapshots) in a fresh independent context under host-adapter eligibility (review-only assignment, optional enforced isolation, different-provider assignments for `reviewed`) before `test-design`/`build`. Competing designs judged `PASS` by a different-provider `arena` judge persisted on `design` qualify via `arena-judge` with plan-scope assessment; trivial changes with `design` skipped and all five non-trivial triggers `false` may record `skipped` unless review findings or a non-`PASS` verdict already exist.
- After self-verification, request [both independent code reviews](references/optional-reviewers.md#one-assignment-per-reviewer). Apply the same selection to direct code review requests without adding PR stages. Verify each actual model and effort against its Jev decision. Require a complete PASS from every available reviewer and evidence for every unavailable one. If neither can proceed, hold for recovery. Carry all findings forward. Never count disagreement as unavailability.
- New PR tasks use [paired review evidence](references/state-contract.md#paired-review-evidence). This supersedes earlier single-review and optional-roster instructions for code reviews. Keep the design gate separate and preserve historical records. No separate independent-verification stage applies on the revised PR route.
- Publish concise **Required / Recommended** findings in the PR. The builder gives a technical response to each finding, the coordinator decides its disposition, and the builder applies the selected changes and renews the affected checks; repeat review until PASS and no selected change remains. Unselected recommendations end in the review record: no follow-up issue, owner, reminder or separate tracking.
- For new features or UX/UI changes, update the user manual with actual scenario screenshots and deliver a visually checked PDF plus editable source. Use the installed `screenshot-manual` skill for screenshot-based PDFs and an available PDF/document skill where applicable. Before completion, check affected manuals, README/API/operations docs and diagrams; update them and renew affected checks/review before final PASS.

## Completion

For an explicit `pre-merge` contract, proceed through scoped implementation, test/smoke, commits, push, PR creation/updates, CI and eligible review/correction without repeated routine approval. The contract may include task code/test/evidence transfer among its specified, already configured personal/team accounts and independent agents; it excludes secrets, new accounts and permission-setting changes. Use an available authenticated GitHub MCP or `gh` path within that contract. Keep PR comments to concise Required/Recommended findings, blockers and one final readiness result; detailed evidence belongs in linked reports.

At `pre-merge`, finish the existing completion stage with a `merge-ready` output and receipt containing `merge_authorized: false`, current head/base, CI and review evidence. Merge stays disabled: do not call merge, enable auto-merge or enter a merge queue. Readiness is not merge authorization. Assess production coupling for the handoff without triggering it. See [workflow](references/workflow.md) for the endpoint contract.

At both `pre-merge` and `main`, bind required CI to the reviewed head, current target commit, tested merge and exact workflow run attempt. Capture separate expectations and observations, then use the existing checkpoint and completion checks. Follow [CI evidence collection and replay](references/state-contract.md#ci-evidence-gate-2026-12-31).

Respect the selected endpoint. Before an authorized merge, validate current artifacts, exact head/base and `base_sha` (40-hex target base commit matching `pr-review`), required tests and CI, eligible PR-review PASS, resolved Must Fix findings, repository protections, and `residual_risk_status: "clear"` with summary. Stop with `NEEDS_HUMAN` on base drift (until rebased and reverified) or irreversible/accumulated residual risk rather than auto-merging. Inspect actual deployment coupling; default authority excludes production deployment. Bind direct merge to expected head and reconcile the result before retrying.

Verify remote main integration when applicable. Store post-commit/post-merge receipts in the authorized durable PR/task record without recursive evidence-only commits. After verified merge and durable handoff, clean up task-owned disposable build artifacts, temporary/scratch files, booted emulators/simulators, ephemeral services, and temporary worktrees/profiles per [post-merge cleanup](references/artifact-retention.md#post-merge-cleanup), preserving referenced receipts until completion validation passes and never deleting pre-existing user resources or durable evidence. Report acceptance outcomes, changed files, actual test/smoke results, review and merge state, cleanup outcomes, assumptions, unresolved risks, and human-owned deployment handoff. Readiness and cross-host claims must state what was actually exercised.

Templates: [stage deliverables](assets/stage-deliverables.md), [smoke scenario](assets/smoke-scenario.md), [delegation receipt](assets/delegation-receipt.json). Copy only applicable sections and fill them with real evidence.


## 2026-09-08 amendment

Source: AK requested completion at pre-merge with scoped account/agent collaboration, latest GA reviewer model, medium effort, auto/full mode and concise PR comments. This supersedes this entrypoint's earlier flagship/maximum-effort/auto-only reviewer rule. Existing local, PR and main endpoint meanings remain unchanged; the new pre-merge endpoint stops with verified readiness and no merge authority.

## 2026-10-01 amendment

Source: AK confirmed issue updates, mandatory planning scenarios, removal of the separate independent-verification stage, screenshot PDF manuals, iterative Required/Recommended PR review, reviewer fallback with finding handoff, and final documentation checks. This supersedes conflicting verification/provider/comment rules in older amendments. Unselected recommendations receive no follow-up management. Non-PR work receives no new management unless explicitly requested. Existing authority boundaries and per-stage iteration limits remain.

## 2026-10-03 reviewer effort authority amendment

Use [effort authority](references/state-contract.md#reviewer-effort-authority) and [shared-review records](references/state-contract.md#shared-review-records) for current selection and receipt requirements. Preserve historical execution settings; do not relabel observations or infer new launch authority.

## 2026-10-15 optional permission-mode amendment

AK made reviewer permission-mode configuration optional on 2026-10-15. Its former
isolation prerequisite was superseded by the 2026-10-20 amendment below. Record
requested/observed modes honestly and preserve historical receipts. See the
[current host contract](references/host-adapters.md#read-only-review-with-optional-mode-settings).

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
provenance is recorded in [provenance.json](provenance.json).

## 2026-10-17 shared reviewer amendment (historical)

AK requested one review when the required and additional reviewer are the same.
The [shared-review selection](references/optional-reviewers.md#one-assignment-per-reviewer)
supersedes earlier separate-context and literal-medium requirements for that case.
All required eligibility, evidence and finding-resolution gates remain.

## 2026-10-30 reviewer execution readiness amendment

AK asked on 2026-10-30 to find and fix why Codex and Grok reviewers could not run the
checks a review depended on, for this account and for other hosts. Before dispatch,
prepare each reviewer under [reviewer execution readiness](references/host-adapters.md#reviewer-execution-readiness):
the narrowest host setting that runs the required checks without coordinator approvals,
a preflight in the reviewer's environment, offline evidence and an integrity check after
the return. [Host recipes](references/reviewer-execution.md) record verified settings.
Isolation stays optional; authority, model, independence and evidence gates are unchanged.

## 2026-10-30 reviewer effort default amendment

AK asked on 2026-10-30 to change the reviewers' effort to high. New tasks record
`reviewer_effort_default: "high"`; their required, fallback and shared reviews run at
high unless an explicit task-scoped [effort authority](references/state-contract.md#reviewer-effort-authority)
selects another value. Tasks created earlier record no default and keep medium, so their
histories stay valid. This supersedes the medium default of earlier amendments for new
tasks; historical receipts are unchanged.

## 2026-12-09 independent design and plan review gate amendment

New PR implementation tasks record `design_review_gate: "2026-12-09"` and require passing an independent AI design and plan review at `plan` completion before `test-design`/`build` may start (`reviewed`, different-provider `arena-judge` linked to `design`'s `arena-judge` record plus plan-scope assessment, or trivial 5-trigger `skipped` only when `design` is skipped and no review findings or non-`PASS` verdict exist). Both `reviewed` and `arena-judge` require a matching structured `design-review` JSON deliverable and restrict extra `reviewed_inputs` to frozen snapshots under `reports/sdlc/<task>/`. Existing tasks without `design_review_gate` keep their historical completion contract. See [pre-build design and plan review](references/verification.md#pre-build-design-and-plan-review-gate) and [state contract](references/state-contract.md#design-and-plan-review-gate-2026-12-09).

## 2026-12-12 merge Go/No-Go stop rules amendment

New `main`-endpoint PR implementation tasks record `merge_stop_gate: "2026-12-12"` and enforce two Go/No-Go stop rules at `pre-merge` and `merge` without adding a new stage or redundant post-pre-merge review round: exact 40-hex `base_sha` matching against `pr-review` (stopping on target base drift until rebased/reverified) and explicit `residual_risk_status: "clear"` with a nonempty `residual_risk_summary` (stopping with `NEEDS_HUMAN` on irreversible blast radius or accumulated residual risk). Historical tasks without `merge_stop_gate` and `pre-merge` readiness routes remain compatible while still rejecting explicit `base_sha` mismatches or `needs-human` risk escalations. See [integration gates](references/verification.md#pre-merge-readiness-and-integration-gates) and [state contract](references/state-contract.md#merge-gono-go-stop-rules-2026-12-12).

## 2026-12-12 post-merge cleanup amendment

After a verified merge and durable post-merge record publication, clean up task-owned disposable build outputs, one-off temporary/scratch files, booted emulators/simulators, ephemeral services/containers, temporary review checkouts/worktrees, and merged local branches under the [portable post-merge cleanup policy](../../policies/pr-workflow.md#post-merge-cleanup) and [SDLC cleanup ordering](references/artifact-retention.md#post-merge-cleanup), preserving referenced receipts until `validate --checkpoint completion` passes and never touching pre-existing user resources or durable evidence. Report cleaned, preserved, and skipped/failed items in completion.

## 2026-12-13 role contract amendment

Source: AK's decision on 2026-12-13, issue #139. Each task has one coordinator
and five stage roles: planner, researcher, builder, design reviewer and code
reviewer ([role contract](references/subagents.md)). On a PR implementation
task a separately dispatched, routed builder makes every tracked change,
including corrections; when no builder can be routed or dispatched the build is
held. The authoring role responds to findings and the coordinator decides their
dispositions. New PR implementation tasks record `role_contract: "2026-12-13"`,
and their build receipts need the coordinator context, a different builder
context and a matching build route
([state contract](references/state-contract.md#role-contract-2026-12-13)). This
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
([state contract](references/state-contract.md#retry-check-2026-12-13),
[assignment routing](references/assignment-routing.md#retry-decisions)). Jev
decides from the facts and the coordinator's summary; an answer below the
confidence threshold, also `continue`, goes to a human. This supersedes the
limit of 10 and the absence of an outside check before a retry for tasks whose
state records the new limit and marker.
Earlier tasks keep their recorded limit and have no gate.
