# Role contract and subagent assignments

Read this before assigning or accepting stage work. Each task has exactly one
**coordinator**: the session that drives it from triage to completion. Roles are
defined here once; any host registration must reference or be generated from
this revision. Metadata in `agents/openai.yaml` is not a subagent registry.
These rules do not change how tasks map to PRs. The
[PR workflow policy](../../../policies/pr-workflow.md) governs that mapping: a
task can span several PRs and several tasks can share one.

## Coordinator

The coordinator:

1. Keeps task state, iteration counters, the artifact index, shared planning
   files and execution records.
2. Prepares assignments and calls the [assignment router](assignment-routing.md).
3. Dispatches each assignment with the routed model and effort and the host's
   required mode, then observes the actual values before accepting work.
4. Checks returned work against its inputs, scope and evidence, including
   running checks itself.
5. Communicates with the maintainer and publishes to the issue and PR.
6. Makes gate decisions: stage decisions, the disposition of every review
   finding, the merge gate and integration.

The coordinator is the only writer of task state. It begins a stage before the
owning role works on it, accepts or rejects the return, writes every receipt and
validates the pre-commit checkpoint before it authorizes a commit. Triage, the
correction assessment, merge and completion have no stage role; their records
are coordinator gate records. The coordinator does not produce a stage role's
deliverable in its capacity as coordinator.

## Stage roles

| Role | Stages and work | Boundary and required return |
| --- | --- | --- |
| planner | `intent`; `spec`, `design` and `plan`, including task breakdown and user scenarios | No implementation edits. Return stage-ordered spec and plan, applicable diagram evidence, assumptions and unresolved decisions; revise them for design and plan review findings. |
| researcher | `investigation` | No product edits. Return verified facts with locations or sources, uncertainty and impact in the assigned evidence record. |
| builder | `test-design`, `build`, self-verification evidence and every correction to the candidate | Only the assigned files and worktree. No scope or acceptance changes and no self-approval. Return the test plan, diff, build record, distinct tdd or alternative evidence and additional local smoke. |
| design reviewer | The pre-build design and plan review gate | Review-only, under the eligibility in [host adapters](host-adapters.md). Return a complete configuration receipt, a fresh-context assessment and fixed-schema findings; no source edits or publication outside the assignment. |
| code reviewer | `pr-review`, two per candidate under [paired code review](optional-reviewers.md) | Review-only, with the same return. Reviewers do not implement corrections. |

The correction stage applies when a PR review fails or returns findings. The
builder makes the fixes through a renewed `build`; the correction record is the
coordinator's assessment of the dispositions and corrective evidence. There is
no verifier role and no separate independent-verification assignment on the PR
route. Roles do not mandate a fixed agent count, and changing a label does not
change a role: the builder never becomes its own reviewer. Use
[paired code reviews](optional-reviewers.md) for PRs and direct code requests;
the coordinator reconciles both results.

Published execution lines keep their labels under
[execution attribution](../../../policies/pr-workflow.md#record-actual-execution):
`role=builder` for the builder, `role=reviewer` for a code reviewer and
`role=design-reviewer` for the design reviewer.

## Who fills a role

- **Builder.** On a PR implementation task (`implementation` mode with endpoint
  `pr`, `pre-merge` or `main`) the builder is always a session dispatched
  separately from the coordinator and selected by a build route. This holds for
  small edits, corrections after review, conflict fixes and regenerated tracked
  files after a rebase, and when the router selects the coordinator's own model.
  If the router gives no recommendation or the host cannot dispatch a builder,
  hold the build and report the gap; do not build in the coordinator session.
- **Replacing a builder.** A replacement is a new assignment: refresh the
  candidates and route again before dispatch. If the replacement's provider
  differs from a contributor whose work stays in the candidate, hold the
  correction and report it, because paired review rejects a candidate with
  mixed providers.
- **Reviewers.** Independent contexts under the existing provider rules.
- **Planner and researcher.** A dispatched session or the coordinator session
  may fill these roles. The deliverable's owner field records which session and
  model did. A route decides whether the coordinator fills the role: see
  [coordinator-filled planner and researcher stages](assignment-routing.md#coordinator-filled-planner-and-researcher-stages).
- Local, review-only and plan-only routes keep their earlier arrangement: the
  working session records the roles it filled.

## Findings

For each review finding the role that authored the reviewed work gives a
technical response: the planner for design and plan review findings, the
builder for code review findings. The coordinator decides the disposition and
consults the reviewers on ambiguous items before deciding. The authoring role
applies the selected changes and renews the affected checks. Only reviewer
resolution closes or downgrades a Required finding. Push and PR publication
follow the assignment's authority; unless it says otherwise, the coordinator
publishes.

## What the record shows

On tasks that carry the marker, the build gate in the
[state contract](state-contract.md#role-contract-2026-12-13) requires a
coordinator context, a different builder context and a build route that names
this task's completed plan and matches the builder's model and effort. It checks
the record, not which session actually typed the change, and it cannot observe
the model a host really ran. The coordinator's observation of actual settings
and the execution record remain the evidence for those. The route carries no
session identity, so routing again for a replacement builder is the
coordinator's duty rather than a gate check.

## Dispatch

Use [the assignment/return template](../assets/delegation-receipt.json) as a record, not an executable host configuration. Include:

- Coordinator context ID and, for a routed assignment, the hashed route record reference.
- Task and unique assignment IDs, stable stage, current iteration/remaining allowance, objective, AC IDs, authority source and limits, including the endpoint and specified configured accounts.
- Stable finding IDs, unresolved findings, author responses, fixes and remaining checks when replacing a reviewer; do not drop earlier findings.
- Exact upstream artifact revisions/digests, repository/worktree, base/head or pre-commit candidate, local instructions. Child acknowledges actually reading the inputs.
- Allowed files/directories/tools, prohibited actions, output paths, dependency/conflict information, verification method, deadline and bounded assignment scope.

Further delegation, commits, publication and push are excluded unless explicitly assigned within existing authority. An explicit pre-merge contract can assign task code/test/evidence transfer among its specified configured personal/team accounts and independent agents; reuse that authority without repeated routine asks. It never grants credential/secret transfer, new accounts or permission-setting changes. At pre-merge, no assignment may merge, enable auto-merge or enter a merge queue. Never put credentials in receipts.

Parallel lanes must have disjoint file ownership or an explicit serialization/coordination agreement. Intentional concurrent test lanes must also use disjoint temporary directories
and fixture-lock namespaces; separate worktrees alone do not isolate shared locks.
Before a full-suite retry, the coordinator reconciles the prior process identity, status,
result and cleanup; wait or stop only task-owned processes within authority.
Preserve the first failure and classify dependency, permission and contention
failures separately from product regressions before recording isolated retry results.
Separate worktrees still require integration and verification of the combined candidate. Only the coordinator updates shared state; receipt files may be assigned disjoint child-owned paths.

## Accepting results

The return records actual context/provider/model where available; consumed inputs; changed files; outputs/digests; commands and observed outcomes; evidence; findings; assumptions/risks; and a proposed HOTL decision with reason/next action. PR review has an additional mandatory fully verified configuration receipt. Unknown configuration stays unknown.

The coordinator checks output content, allowed scope, evidence references, actual input/candidate freshness, role eligibility and exit criteria. Reject missing, stale, contradictory or unauthorized results; a spawn success or completion sentence does not satisfy a gate. Child PROCEED supplies evidence, never new authority.

Persist receipts under `R/delegations/<assignment-id>.json` and index them. Post-commit records follow the durable PR/task-record rule. Stop affected assignments on cancellation or changed scope; preserve partial work and reject late returns consuming superseded input.

## Recovery and loops

Before re-dispatch, reconcile outstanding assignment IDs, actual host status, outputs, and diffs to avoid duplicate work. An interrupted started attempt counts; resume that same attempt only when its identity and scope are reconciled. A renewed repair/review attempt increments the stable stage counter. Parallel children in one planned assessment share that iteration; children have no private additional allowance.

Agent/provider replacement, a new finding, revised candidate, restart or downstream re-entry cannot reset a stage's recorded attempt limit (as the task state records it at initialization: 5 from the current state helper, 10 in a state that records 10). Retry only for a recorded failure/interruption/invalid return/changed input with a concrete next approach. On a PR implementation task whose state records `retry_check`, the coordinator first obtains an answer to the failed attempt: it routes a [retry decision](assignment-routing.md#retry-decisions) from the helper's facts and a sanitized summary of the authoring role's technical response, or records the maintainer's decision; a `reexamine` answer sends the work back to the planner for a new specification or design revision before the builder corrects anything. Do not repeatedly review unchanged passing inputs without new cause. Exhaustion blocks that stage and its dependents; return attempts, evidence, remaining gap and recommended decision to AK. Unaffected authorized stages may continue.


## 2026-09-08 amendment

Source: AK's pre-merge and reviewer update. Dispatch now includes endpoint/account boundaries; account labels do not identify actual model providers. PR reviewers must observe the latest GA model of an actual different provider, medium effort and effective auto/full mode under the host contract. Publish only essential concise PR findings/blockers/final readiness; retain full evidence in reports. Children cannot promote merge readiness into merge authority.

## 2026-10-01 review amendment

Use reviewer 1, then reviewer 2 from actual providers different from the builder; if both are unavailable (including inability to run required checks), use an independent same-provider context. Preserve latest GA/medium/auto-or-full configuration and existing permissions. Carry unresolved finding IDs and their evidence, author responses and fixes across assignments. Publish concise Required/Recommended findings. Unselected recommendations end in review records with no follow-up work or tracking. Remove the separate independent-verification duty from PR implementation.

## 2026-10-03 reviewer effort authority amendment

Use [effort authority](state-contract.md#reviewer-effort-authority) and [shared-review records](state-contract.md#shared-review-records) for current selection and receipt requirements. Preserve historical execution settings; do not relabel observations or infer new launch authority.

## 2026-10-15 permission-mode update

Permission-mode settings are optional. A mode-setting/observation failure alone must not stop review: continue under existing permissions with isolation observations/limitations recorded. Record model/effort/independence normally and preserve observed mode values without relabeling them. Optional isolation setup/verification must not trigger fallback or skip. An explicitly required isolation boundary or unavailable required checks still can. See [host execution contract](host-adapters.md#read-only-review-with-optional-mode-settings); this supersedes earlier literal auto/full requirements.

## 2026-10-20 optional isolation update

Enforced read-only isolation is optional for all reviewer roles, including requested models. Prefer restrictions when available; otherwise continue with a review-only assignment and honest unverified status. `read_only_required: true` is an explicit opt-in gate. No source edits, external writes or further delegation are authorized by the review assignment. See the [host contract](host-adapters.md#read-only-review-with-optional-mode-settings).
