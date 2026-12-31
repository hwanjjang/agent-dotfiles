# SDLC rule inventory

Read this reference when maintaining SDLC guidance or assessing a rule change.
Use the linked authorities to run the workflow. The [amendment history](amendment-history.md)
records earlier decisions. Preserve recorded contracts and actual observations
when interpreting older tasks.

## Ownership and enforcement

The checks below cover specific evidence and state invariants. The coordinator
still judges whether the artifacts and actual actions satisfy the task, and the
maintainer owns new authority and consequential human decisions. Test files are
under [SDLC scripts](../scripts/) unless linked elsewhere.

| Rule and authoritative source | Mechanical check or judgment | Representative failure |
| --- | --- | --- |
| **Intake, scope and methods.** [Intake](intake.md), [stage routing](skill-routing.md) and [issue workflow integration](workflow.md#issue-workflow-integration) own the endpoint, existing evidence, method and permitted writes. [Public scope](policy/sdlc-playbook.md#public-distribution-scope-amendment) and [provenance](../provenance.json) govern distribution. | Judge scope and authority from the actual request and inspected work. The [intake rubric](../../../docs/verification/verify-repository/features/sdlc-intake.md#drive-and-judge) checks selection, execution and outcome separately. | Implementing a review-only request, opening a child issue without authority, or dropping a settled plan when resuming. |
| **Iterations and retry.** [Iterations](state-contract.md#iterations-and-route-changes), the [retry marker](state-contract.md#retry-check-2026-12-13) and [routing decision](assignment-routing.md#retry-decisions) own the five-attempt limit for new tasks, historical ten-attempt records and the failed-attempt answer. | [Retry tests](../scripts/test_retry_check.py) cover recorded limits, stale facts, replay requirements and human resolution. Assess the actual state before retrying an uncertain operation. Route below-confidence answers, including `continue`, to a human. | Starting a sixth attempt, resetting the counter on resumption, or treating an abstention as permission to build again. |
| **Role separation and attribution.** [Role assignments](subagents.md) and the [role marker](state-contract.md#role-contract-2026-12-13) assign all tracked edits to the routed builder and finding dispositions to the coordinator. Use [actual execution attribution](../../../policies/pr-workflow.md#record-actual-execution). | [Role tests](../scripts/test_role_contract.py) cover distinct contexts and a replayed build route bound to the completed plan. Check actual authors, contributors and observed settings before publication. | The coordinator applies a small fix, or a builder receipt uses a route for an earlier plan. |
| **Pre-build design and plan review.** [Review gate](verification.md#pre-build-design-and-plan-review-gate) and [state marker](state-contract.md#design-and-plan-review-gate-2026-12-09) own the frozen inputs, different-provider review, arena reuse and five-trigger skip. | [Design review tests](../scripts/test_design_review_gate.py) check receipts and eligible variants. Judge whether the reviewed materials cover the plan and whether the skip is justified. | An arena result covers design only, or a skipped design hides an unresolved finding. |
| **Paired code review and correction.** [Reviewer selection](optional-reviewers.md#one-assignment-per-reviewer), [paired evidence](state-contract.md#paired-review-evidence) and [finding handoff](verification.md#pr-review-and-reviewer-fallback) own provider exclusions, recovery and the iteration through PASS. | [Paired review tests](../scripts/test_paired_review.py) exercise provider, evidence and fallback checks. Confirm full review coverage, real availability and finding resolution before renewing approval. | Counting dissent as an outage, using Grok or an author provider, or retaining a PASS from an earlier candidate. |
| **Reviewer execution and historical effort.** [Host settings and isolation](host-adapters.md#read-only-review-with-optional-mode-settings), [preflight](host-adapters.md#reviewer-execution-readiness), [recipes](reviewer-execution.md), [effort authority](state-contract.md#reviewer-effort-authority) and [shared-review records](state-contract.md#shared-review-records) own execution and compatibility. | [Workspace](../scripts/test_review_workspace.py), [isolation](../scripts/test_reviewer_isolation.py) and [effort tests](../scripts/test_reviewer_effort.py) cover integrity records and receipt rules. Observe the actual mode and checks. Verify boundary evidence for an explicit isolation opt-in and the authority for an effort override. | Counting a reviewer's unrun check as a pass, inventing isolation proof, or rewriting an old medium receipt as high. |
| **TDD, smoke and user docs.** [Verification](verification.md#test-design-and-execution) owns candidate-bound checks, and the [TDD evidence rules](verification.md#tdd-method-and-alternative-evidence) govern alternatives. [Plan scenarios and documentation](state-contract.md#2026-10-01-pr-workflow-and-compatibility) cover scenarios and manual triggers. | [Verification mode tests](../scripts/test_verification_modes.py) cover focused evidence and separate local smoke. Judge assertion relevance, whether smoke exercises the combined user path, and whether manuals and diagrams reflect the candidate. | A stale or mocked smoke result, a Red caused by setup failure, or a user-facing feature with missing screenshot documentation. |
| **Readiness, integration and CI.** The [endpoint contract](workflow.md#endpoint-contract), [merge stop rules](state-contract.md#merge-gono-go-stop-rules-2026-12-12) and [CI evidence gate](state-contract.md#ci-evidence-gate-2026-12-31) own current head/base, required CI, risk and authority. | [Merge and readiness tests](../scripts/test_merge_stop_rules.py) cover both endpoints and legacy replay. The coordinator checks protections, actual run provenance and deployment coupling. Only authorized `main` work may merge. | A successful check for an older base, a contradictory CI observation, or using readiness to enable auto-merge. |
| **Retention and cleanup.** [Artifact retention](artifact-retention.md) and the [cleanup policy](../../../policies/pr-workflow.md#post-merge-cleanup) own handoff, disposable resources and receipt retention. | Inspect outgoing content, actual remote integration and the durable receipt before cleanup. Judge ownership and preserve evidence through completion validation. | Publishing private run files, deleting a referenced receipt too early, or removing a pre-existing worktree. |

## Choose verification for a guidance change

Follow the [intent and side-effect rubric](verification.md#intent-and-side-effect-decision-rubric)
and the [maintained intake recipe](../../../docs/verification/verify-repository/features/sdlc-intake.md).
Use each layer that can expose a failure in the change.

1. **Structure and wording.** Check the changed entry and references, incoming
   and outgoing links, skill metadata, source hashes and generated maps. Compare
   required reading against the baseline when shortening guidance.
2. **Mechanical contracts.** Run affected unit checks with positive and
   negative controls when evidence, routing, fallback, compatibility or a stage
   gate is involved. Exercise the actual affected CLI paths, including both
   readiness and integration if they share a gate. Where a behavior probe
   exists, [calibrate it](../../../docs/verification/verify-repository/features/sdlc-intake.md#calibrate-the-independent-behavior-check)
   against working and deliberately defective fixtures.
3. **Affected behavior.** For a bounded change to an agent decision, compare
   matched baseline and candidate cases that exercise it, including a failure
   and any applicable authority boundary. Pin inputs and permissions. Judge
   route, observed actions and outcomes independently of elapsed time and tokens.
4. **Shared entry or cross-stage behavior.** Run the full applicable scenario
   set when a change can affect multiple decisions or stages. Freeze the
   candidate, fixtures, rubric and scoring controls before execution. Isolate
   runs, compare matched cases with blinded assessment, and retain per-case
   evidence including failures and skips. Measure observed reads separately
   from mandatory source size and report the actual client and coverage limits.

Reject a demonstrated critical regression. Hold on missing critical evidence,
drift, failed controls or unresolved judgments. Smaller source, lower token use
and passing structural checks cannot substitute for preserved behavior.
