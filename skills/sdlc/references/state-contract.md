# Local state and receipt contract

Run the helper using `python3 <resolved-skill>/scripts/sdlc_state.py`. It uses only the Python standard library and POSIX file locking (macOS/Linux). It never runs commands from receipts, launches a provider, accesses GitHub, or authorizes external operations. Return code 0 means the requested local operation passed; 2 means a structured error. The CLI prints JSON. Its observations are local checks of records; it cannot prove a model's claims, actual remote state, or host enforcement.

## Paired review evidence

New PR implementation tasks use `reviewer_policy: "paired-v2"` in state
and the initialization event. The [policy](../assets/reviewer-policy.json)
selects only the other providers. Follow [assignment routing](assignment-routing.md)
for each code and design review. This supersedes fixed models, the compatibility
effort default, same-provider fallback and latest-GA checks below. An explicit
effort authority still constrains eligible pairs. Preserve existing markers.
Old `paired-v1` histories retain the [original roster](../assets/reviewer-policy-v1.json)
and effort requirements. Use `check --historical-v1` only to audit old direct snapshots.

- The build receipt includes `author` with the actual `provider`, launcher-qualified `model`, effective `effort`, `account` and
  `context_id` and, for additional contributors, `contributing_contexts` and `contributing_providers` arrays of equal length (one provider per context), plus one complete `change-record` diff among its outputs.
  Freeze the full change including binary and generated files or verifiable
  regeneration evidence. The coordinator reconciles the diff with the exact
  PR and the reviewer's received scope. Record any additional contributors.
- Use [paired-review.json](../assets/paired-review.json) as the aggregate
  `review` template. Copy the author and candidate from build. Pin the head
  and base commit SHAs as 40 lowercase hex characters, the base branch, and
  `diff_sha256` from the change record. Each attempt repeats those commit
  pins, candidate and digest. Direct snapshots also pin both commits.
- Enter both primary attempts in either order. Record a unique ID and distinct
  hashed `review-observation` file for each. Keep the reviewed scope and findings
  even on failure. No third reviewer from the author provider is eligible.
- For paired-v2 enter the final attempt per provider. Include earlier failures,
  routes and context IDs in that provider's hashed observation. Carry every
  partial finding ID in the provider's `finding_ids` and the aggregate findings,
  preserving its original source and disposition through any reroute.
- Replace the template's null route when launching. Each launched review includes a hashed `route` reference of kind `jev-route`
  to its private router record. Replay must match the provider, author, task,
  revision, model and requested effort. A completed review requires verified
  model and actual matching effort, full coverage and an independent context.
  For an operational failure before launch omit model, effort, context and route.
  Use an observed reason with evidence. Omit the verdict for unavailable attempts.
- Follow the [paired decision rule](optional-reviewers.md). Every available
  reviewer must approve. The aggregate findings must reconcile all
  `finding_ids`, including earlier unresolved work and partial returns.
  Follow the existing stable-ID, response and resolution checks below.
  Record incomplete rounds as blocked with consolidated findings.
  When fixes change the candidate, re-enter `build` with the updated full diff,
  renew self-verification and request both reviews on the new head. Keep prior
  IDs in aggregate findings even when no current reviewer reports them again.
  Do not attribute them to a new reviewer just to preserve history. Finish
  `correction` after renewed approval to record dispositions. That stage cannot
  produce a different candidate.
- The pre-merge readiness authority covers the author and every selected
  reviewer. Compare remote head and base pins again before integration.
  The checker validates structure, references and digests. It cannot prove
  the completeness of the coordinator's diff, reviewer honesty, live model
  availability, or the authenticity of local files.

## Commands

```sh
python3 <skill>/scripts/sdlc_state.py init --root <repo> --task issue-123 \
  --mode implementation --change-kind behavior --endpoint main --criteria AC1 AC2
python3 <skill>/scripts/sdlc_state.py inspect --root <repo> --task issue-123
python3 <skill>/scripts/sdlc_state.py begin --root <repo> --task issue-123 \
  --stage triage --objective 'Identify issue scope and current repository state'
python3 <skill>/scripts/sdlc_state.py retry-facts --root <repo> --task issue-123
python3 <skill>/scripts/sdlc_state.py begin --root <repo> --task issue-123 \
  --stage build --objective 'Correct the reviewed finding' --retry-decision <record.json>
python3 <skill>/scripts/sdlc_state.py begin --root <repo> --task issue-123 \
  --stage build --objective 'Correct the reviewed finding' --resolution '<human decision and its source>'
python3 <skill>/scripts/sdlc_state.py finish --root <repo> --task issue-123 \
  --stage triage --receipt <filled-receipt.json>
python3 <skill>/scripts/sdlc_state.py validate --root <repo> --task issue-123 --stage triage
python3 <skill>/scripts/sdlc_state.py skip --root <repo> --task issue-123 \
  --stage design --reason 'No architecture or flow change; verified against spec'
python3 <skill>/scripts/sdlc_state.py validate --root <repo> --task issue-123 --checkpoint pre-commit
python3 <skill>/scripts/sdlc_state.py validate --root <repo> --task issue-123 \
  --checkpoint pre-merge --gate <current-merge-gate.json>
python3 <skill>/scripts/sdlc_state.py validate --root <repo> --task issue-123 --checkpoint completion
```

Replace angle-bracket paths; these examples are syntax, not commands to run literally. `init` rejects an existing task. Resume via `inspect`, not reinitialization. Choose mode `review-only`, `plan-only`, or `implementation`; non-implementation modes require local endpoint. Change kinds are `behavior`, `refactor`, `non-executable`, `configuration`. Endpoint is an intent constraint, not proof of authority.

New PR implementation tasks use `review_workflow: "2026-10-01"`, `design_review_gate: "2026-12-09"`, and `reviewer_effort_default: "high"` (and `main`-endpoint PR implementation tasks also record `merge_stop_gate: "2026-12-12"`; new tasks from 2026-12-13 also record `role_contract: "2026-12-13"` and `retry_check: "2026-12-13"`; see [design and plan review gate](#design-and-plan-review-gate-2026-12-09), [merge Go/No-Go stop rules](#merge-gono-go-stop-rules-2026-12-12), [role contract](#role-contract-2026-12-13), [retry check](#retry-check-2026-12-13), and [reviewer effort authority](#reviewer-effort-authority)); do not add or edit them by hand. The historical 14 stage IDs remain readable, but independent-verification is excluded in this route. Do not initialize or manage non-PR work unless AK asks.

State lives at `reports/sdlc/<task>/artifacts.json` in the ignored local reports tree; paths may not escape the target root. Follow [artifact retention](artifact-retention.md) to retain required evidence and transfer real files with matching digests to other contexts. Ignore status does not waive any file or gate check. This helper does not enforce Git content, outgoing commit history or CI retention; use the repository's separate read-only checker for those concerns. Task IDs use lowercase letters, digits, hyphens and underscores. Do not edit counters by hand. The coordinator is the sole writer; flock and atomic replacement prevent concurrent helper writes from losing updates. Record actual assignment identities in the stage objective/receipts and [delegation records](../assets/delegation-receipt.json).

## Iterations and route changes

Every applicable stage has a separate `iteration_limit`, `iterations_started`, and numbered `history`. Every stage of a task records the same limit, set at `init`: the current helper records 5 on every new task, a state that records 10 (initialized by an earlier helper) keeps 10, and no command changes a recorded limit. `begin` refuses an attempt beyond the recorded limit with `iteration-limit-reached`, and `finish` records that reason when the last allowed attempt ends blocked. `begin` reserves one iteration before work. Ordinary reads/tests within that bounded attempt do not start another iteration; a new corrective assessment does. A started attempt remains counted after interruption. `finish` it with BLOCKED and the interruption/reconciliation result before replacing it. A later `begin` after NEEDS_HUMAN requires `--resolution` containing the actual human decision/source; it is not a request to invent approval. On a task with the [retry check](#retry-check-2026-12-13), every `begin` after a failed attempt also needs an answer to that failure. No command resets an exhausted counter.

Beginning an upstream stage again marks affected completed/blocked downstream stages stale, preserving their histories and counters. Finish/cancel a downstream running attempt before upstream re-entry. Use the same task/stage IDs. Changed scope does not replenish counters. An exhausted stage requires reporting the gap to AK, not silently minting a new task.

Design can be skipped with a rationale. For non-executable changes, test-design can be skipped; self-verification still requires document checks. Legacy/non-implementation routes remain readable. The revised PR route excludes independent-verification at initialization; it is not a missing gate or report. Correction is initially excluded. Any failed PR-review attempt or findings automatically activate it. Perform actual fixes through build and renewed checks/review; after the latest PR review passes, run the correction stage to assess the finding dispositions and corrective evidence, then reach the authorized endpoint. Each build/review re-entry consumes that stage's own allowance. Do not skip correction when required findings remain.

## Filled receipt

Start from [receipt.json](../assets/receipt.json). Required fields:

- `iteration`: the exact running iteration number.
- `decision`: PROCEED, NEEDS_HUMAN, or BLOCKED; plus nonempty `reason`, `authority_source`, `candidate`, `next_action`.
- For PROCEED, `inputs` contains the exact latest output references from **all applicable upstream stages**; use inspect to gather them and actually read them. Extra relevant input refs are allowed.
- `outputs`: references with `kind`, repository-relative `path`, and lowercase SHA-256 of the actual bytes. Empty, missing, escaping or changed files fail. Hash with Python `hashlib.sha256(Path(path).read_bytes()).hexdigest()` after generating the artifact.
- `assessment`: actual assessor identity, content-assessment summary, and known acceptance `criteria` IDs. A summary is required but its truth must be independently assessed. Completion accounts for every criterion, including explicit limitations where relevant.

Required output kinds by stage:

| Stage | Output kinds |
| --- | --- |
| triage, intent, investigation, spec | The stage name |
| plan | plan; plus user-scenarios in revised PR routes, and for tasks with `design_review_gate: "2026-12-09"`, the `design_review` receipt and structured `design-review` JSON deliverable (omitted only for valid `skipped`) per the [design review gate contract](#design-and-plan-review-gate-2026-12-09) |
| design | design-source, design-html, design-validation; plus optional `arena-judge` JSON deliverable when reusing an `arena` judge at `plan` |
| test-design | test-plan |
| build | build, change-record (actual diff/versioned change reference), candidate-source (actual source/test file snapshots); under `role_contract: "2026-12-13"` the receipt also carries `coordinator` and `author.route` per the [role contract](#role-contract-2026-12-13) |
| self-verification | self-verification, test-results, hashed execution-log references; plus documentation in the revised PR route |
| independent-verification (legacy) | independent-verification; excluded in revised PR tasks |
| pr-review | pr-review |
| correction | correction |
| merge | merge |
| completion | completion |

For build, include a `candidate-source` reference for every relevant changed source/test/configuration file; this hashes actual implementation bytes in addition to the retained diff. Empty source files are allowed. For a deleted file use `kind: candidate-source`, its relative path, `absent: true`, and `sha256: null`; its reappearance invalidates the receipt. The verifier checks the snapshot file set against the actual diff, since the helper cannot discover omitted changes itself. Do not use a prose report as a source-file snapshot.

Output content follows [stage deliverables](../assets/stage-deliverables.md), not just the kind label. The CLI validates shape, existence, freshness and required kinds. A verifier must still examine minimum content, acceptance consistency and actual behavior. Receipts with BLOCKED/NEEDS_HUMAN retain limitations without pretending that missing outputs passed.

`candidate` consistently identifies the tested source content. It can be an exact commit or a source-tree digest with an explicit file-set/commit mapping recorded in the build report. Do not include mutable execution ledgers in the source identity. Before a commit exists use a content digest, then verify that the committed source is identical and retain that mapping. Do not rewrite historical test evidence to claim tests were executed on a later commit. All applicable self-verification and PR-review receipts must attest the same candidate (legacy verification receipts retain their original contract); `review.head` separately records the exact current PR SHA.

## Test results and legacy verification

Use [test-results.json](../assets/test-results.json) and the [smoke scenario template](../assets/smoke-scenario.md). Results contain the candidate, scenario definitions, and ordered runs. Each scenario has ID, known requirement ID, required boolean, environment, prerequisites, actions, expected/failure outcomes and cleanup. Each run has unique ID, phase, candidate, command, integer exit code, environment, observed result, retained evidence path, execution kind and status.

For a passing receipt, every listed run has status `passed` meaning its expected assertion was observed. Red must have nonzero exit code and `intended_failure: true`; other runs must exit 0 on the final candidate. Behavior/configuration consumes the [verification mode contract](verification.md#tdd-method-and-alternative-evidence): default `tdd` requires ordered `red`, `green`, applicable `post-refactor`, then `smoke`. Explicit `alternative` requires a complete `tdd_exception`, real scenario-linked alternative runs covering every AC, then separate smoke; it cannot contain TDD phases. Refactor requires `regression` then `smoke`. Non-executable changes require `document` runs and `not_applicable_reason`, without fake smoke. Preserve failed earlier rounds in stage history; do not erase them from evidence.

Required smoke scenarios need real runs (`execution_kind: real`) with observable outcomes. Mocks cannot satisfy integrated smoke. Focused verification and smoke must have different execution IDs and retained evidence files. Every run's evidence file is also a hashed output reference in the self-verification receipt. Use actual context-specific test commands; no universal test framework is installed.

Only legacy independent-verification receipts additionally contain `verifier`: `independent: true`, `context_id`, different `builder_context_id`, and `checks` describing independently executed/inspected work. This is a record of actual execution, not a switch that creates a verifier.

## PR review and merge

Legacy single-review PR receipts include `review` with author_provider, provider, model, context_id, independent, model_selection_source/time, latest_ga_model_verified, requested_effort, effort, effort_verified, requested_mode, mode, mode_verified, candidate, head, base, verdict, findings, record_url and record_id. Reviewer slots 1 and 2 use a provider different from the author; slot 3 may use the author provider after both prior reviewers cannot proceed. In all cases context differs from the builder; requested/effective effort follows intent authority and the [shared-review default](#shared-review-records) (otherwise the task's [recorded default](#reviewer-effort-authority)) and permission-mode configuration is optional; isolation defaults to optional (`read_only_required: false`), with actual verified status and evidence/limitations recorded. Requested/observed mode fields may be omitted, null or default and must reflect actual observations. PASS has no unresolved Must Fix. Findings have severity/category/location/finding/evidence/impact/verification/requirement/confidence/disposition and reviewer_resolution when required. For revised PR tasks, use stable finding `id`, `classification` (required/recommended), `author_action` (applied/rebutted/not-selected) and nonempty `author_response`. PASS additionally requires `author_changes_remaining: []`; applied changes need reviewer confirmation, Required findings need reviewer resolution, and unselected recommendations need no follow-up record. See [review policy](verification.md) for semantics and provider selection. Native tool/profile names are not proof.

Pre-merge additionally requires [merge-gate.json](../assets/merge-gate.json), freshly populated from actual repository/provider observations. Head/base match the reviewed SHAs, candidate matches tested content, authority and protections are satisfied, required CI passed, human requests resolved, production_trigger is `none`, and remote_state_verified is true. For `main` tasks with `merge_stop_gate: "2026-12-12"`, `base_sha` must match `review.base_sha` (exact 40-char lowercase hex commit SHA) and `residual_risk_status` must be `clear` with a nonempty `residual_risk_summary` (see [merge Go/No-Go stop rules](#merge-gono-go-stop-rules-2026-12-12)). Include authority source, timestamp, remote record and hashed retained observation evidence. **Refresh this immediately before mutation**; the helper does not fetch GitHub or detect remote drift by itself. Pass expected head to the actual merge API/tool and honor merge queue protections.

Merge completion receipts retain `merge_gate` and `merge`: delegated, production_trigger, protections_satisfied, required_ci_passed, base, base_sha (required under `merge_stop_gate: "2026-12-12"`), expected_head, residual_risk_status (`clear` under `merge_stop_gate: "2026-12-12"`), main_commit, record_url, and remote_main_verified. Verify actual remote state and required main checks before recording them. Keep authoritative post-commit/post-merge records in authorized PR/task storage; local snapshot files are indexes/evidence, not replacements for posting. Do not commit receipts recursively into the candidate they attest.

## 2026-09-08 — Pre-merge readiness and reviewer amendment

Source: AK authorized the pre-merge contract and reviewer latest GA model / medium / auto-or-full. This supersedes the old maximum-effort, flagship and auto-only receipt requirements. Existing schema-1 tasks, endpoint meanings and 14 stage counters are retained. This dated amendment is historical where superseded by the 2026-10-01 PR workflow below. Existing reviewer records remain readable history but must be renewed to satisfy the current gate; do not relabel unexecuted settings or reset task history.

`init --endpoint pre-merge` selects the implementation route with merge excluded. `local`, `pr`, `main` retain their meanings; review-only/plan-only still require local. The existing completion stage requires exactly one additional output of kind `merge-ready`, referencing a JSON document based on [merge-ready.json](../assets/merge-ready.json). There is no new stage or counter.

Run `validate --checkpoint pre-merge --gate <fresh-merge-ready.json>` on this endpoint to assess readiness without main authority. `finish --stage completion` and `validate --checkpoint completion` recheck the persisted merge-ready JSON and its hashed evidence/authority. Completion candidate must match the tested/reviewed candidate. `begin --stage merge` is rejected. Never enqueue, enable auto-merge, call a direct main integration API or push main from this route. The helper itself executes none of these actions; the host must honor the boundary too.

The readiness JSON records exact head/base/candidate, repository, PR URL, push/PR verification, mergeable, passed required CI, satisfied protections, resolved human requests, observed remote state, checked_at, remote_record and hashed evidence. `merge_ready` must be true; `merge_authorized`, `auto_merge_enabled` and `merge_queue_enqueued` must be false. `production_trigger` must be inspected and known: coupling may be recorded because no integration runs here. A future actual merge still requires separately authorized production handling as applicable.

`authority` is a hashed `pre-merge-authority` reference to the explicitly approved [authority contract](../assets/pre-merge-authority.json), with matching task/repository/endpoint, source, allowed actions/materials, prohibited actions and exact configured account IDs mapped to actual providers. The template is not authorization. Read and verify this contract before dispatch or external publication/transfer. Only code, tests and SDLC evidence within the approved task are covered; no credentials, new account enrollment or permission escalation. Routine stage transitions/retries within that scope do not need another question. Auto-review/sandbox controls remain effective.

For historical single-review PR receipts see [reviewer-configuration.json](../assets/reviewer-configuration.json): actual author_provider/provider, separate author_account/account, different builder_context_id/context_id, latest_ga_model_verified, requested_effort=effort=the intent-derived value (the task's recorded default when intent selects none), effort_verified=true, optional read_only_required=false and honest read_only_verified/evidence, optional honest requested/observed mode and mode_verified fields, actual model-selection source/time, model ID and the existing head/base/candidate/finding/record fields. Account aliases do not establish different providers. Codex/OpenAI account variants normalize to openai and Claude/Anthropic variants to anthropic. The adapter must resolve other aliases to their actual provider identity before writing receipts.

For legacy pre-merge independent verification only, `verifier.configuration` contains the same verified reviewer configuration fields (not a PR verdict); its context and builder IDs must match the verifier envelope. Readiness verifies both verification and PR-review accounts against the initial authority, the same implementation author, and matching candidates. One eligible independent worker may perform both duties with separate outputs. Requested/effective settings and model recency are recorded claims requiring actual adapter evidence, not catalog lookup by this CLI.

Remote freshness is explicitly observational: the helper does not query GitHub, make an old snapshot current, or detect unrecorded remote movement. Re-observe head/base, CI, mergeability, auto-merge/queue and protections immediately before marking ready and again before any later authorized merge. Source or referenced evidence changes fail hash validation; upstream re-entry invalidates downstream status without resetting counters. A successful old readiness receipt is not durable permission to merge.

Concise Required/Recommended findings, blockers and final readiness are posted in PR comments; detailed structured evidence remains in reports. No per-command or per-iteration commentary spam is required. Updating this source does not change already installed account snapshots.

## 2026-10-01 PR workflow and compatibility

New implementation tasks with pr/pre-merge/main endpoints use this revision. Do not introduce new state management for non-PR work unless AK explicitly asks. Historical local/advisory routes remain unchanged for compatibility. To adopt the revision for an existing PR task, reconcile all running attempts first, then run:

```sh
python3 <skill>/scripts/sdlc_state.py upgrade-review-workflow --root <repo> --task <id> --source <actual-AK-instruction-reference>
```

This operation excludes independent-verification and marks affected plan/downstream evidence stale while preserving every historical attempt and counter. It is idempotent for already updated tasks. Do not hand-edit state, reset budgets or call old reports new evidence. Prior findings lacking IDs need an explicit `legacy_finding_mapping` object in the new review record, for example `{"1:2": "LEGACY-2"}` maps the second finding in the first PR-review history entry to stable ID `LEGACY-2` (both positions are one-based). Map every finding without an ID and retain each mapped ID in the current findings. Distinct findings within one historical attempt need distinct IDs; repeated observations across attempts may share an ID. Later reviewers must preserve previously recorded mappings. Legacy `Must Fix` disposition or `BLOCKER`/`HIGH` severity remains Required during handoff: reclassification needs reviewer rationale, and retained Required findings need reviewer-confirmed resolution before PASS.

### Plan scenarios

A revised plan receipt requires exactly one `user-scenarios` output referencing JSON based on [user-scenarios.json](../assets/user-scenarios.json). Each scenario has a unique ID, user, goal, prerequisites, ordered nonempty steps, expected and failure results, and known acceptance criteria IDs. Together scenarios cover the criteria. Inspect their actual content and connect scenario IDs to tests and manual sections; structural validation cannot establish meaningful coverage.

### Documentation and manual

Self-verification requires exactly one `documentation` JSON output based on [documentation.json](../assets/documentation.json): `checked: true`, an actual assessment summary, booleans `new_feature` and `ux_ui_changed`, and an `updates` array of hashed maintained-document references. Assess affected manuals, README/API/operations docs and diagrams.

When either feature/UI flag is true, `manual` contains hashed `source` and `pdf` references, a nonempty `screenshots` reference array, `render_checked: true`, and a summary of actual rendering/visual checks. Deliver maintained source, PDF and actual usage screenshots; API/CLI features use actual calls/usage/results. If neither applies, manual may be null with the assessment explaining applicability. The CLI checks referenced bytes and PDF signature; it does not render the PDF, inspect screenshots or prove that feature classification is correct. Use the actual artifact skill and review the content.

Completion requires `documentation_final_checked: true` and `author_changes_remaining: []`, attesting the same reviewed candidate. Late changes require renewed affected verification and PR review. Keep review/manual records durable per the retention contract.

### Reviewer fallback and finding handoff

The following single-review schema applies to legacy tasks. Record [additional optional
reviews](optional-reviewers.md) separately in the PR-review index, including skipped
outcomes and publication references. Separate optional-only runs do not become
mandatory reviewer receipts; shared roles use the [shared-review record](#shared-review-records)
below. Consolidate actual findings into the required review/correction record. A
Required finding arriving after PASS suspends readiness: renew the required review
with that stable ID and reviewer resolution. The CLI cannot observe late optional
returns; main must reconcile all returned/skipped assignments before readiness.

Reviewer configuration adds `reviewer_slot` (1, 2 or 3) and `unavailable_reviewers`, an ordered array for every earlier slot. Each entry records `slot`, actual `provider`, configured `account`, concrete `reason` and availability/failure `evidence`. Slots 1 and 2 must differ from the author provider. Slot 3 may share it but always requires a separate context. Both earlier slots must have genuine unavailable observations; profile aliases do not create provider independence.

Inability to execute required checks advances to the next reviewer just like rate limits or unavailable tools/configuration. Transfer available evidence and remaining checks; exhausting all reviewers remains incomplete rather than PASS. Existing latest-GA/authorized-effort and authority requirements still apply; enforced read-only isolation is optional unless explicitly required. No new accounts or permission changes are authorized.

Every finding, including findings returned in a blocked review, has a stable ID. Subsequent reviews retain those findings and their author responses/fixes; silent removal or unexplained Required downgrading fails handoff validation. Publish concise Required/Recommended comments and retain full evidence. The builder selects changes, applies/verifies/pushes, and repeats until review PASS and no selected work remains. Unselected recommendations end in the review record without follow-up tracking.

Revised pre-merge readiness validates self-verification plus PR review (and for tasks with `design_review_gate: "2026-12-09"` and `reviewed` or `arena-judge` status, the design reviewer/judge accounts) and the authorized executing accounts; it has no dependency on an independent-verification receipt. Old receipts and counters are preserved, not retroactively relabeled. The CLI remains a local checker: it cannot publish issue comments, run a reviewer, observe remote freshness or authorize external actions. Use the [issue workflow integration](workflow.md#issue-workflow-integration) for stage issue records.

Mode discovery evidence must distinguishunknown metadata from verified execution and concrete unavailability. Preserve the raw host permission mechanism and observation reference alongside the receipt. An empty catalog does not justify fallback by itself, and an unknown effective mode never satisfies `mode_verified`. See [incomplete mode discovery](host-adapters.md#incomplete-mode-discovery).

## Reviewer effort authority

Without an override or a new shared-review selection, the task's recorded default applies: `init` records `reviewer_effort_default: "high"`, and a state without the field (created before 2026-10-30) keeps `medium`, so existing schema-1 histories remain valid under their recorded configuration. Any other recorded value rejects the gate. The coordinator/host adapter first authenticates and interprets an explicit task-scoped AK user instruction. Only then may the latest successful, complete persisted intent receipt include one additional output of kind `reviewer-effort-authority`. No new CLI command, launch setting or permission grant is introduced. Structural checks do not authenticate a user: a JSON flag or source-kind label alone is not authorization.

That hashed, repository-relative JSON has this exact required structure (extra fields grant no authority):

```json
{
  "task_id": "the-current-task",
  "authorized_by": "AK",
  "explicit": true,
  "effort": "high",
  "source": {
    "kind": "user-instruction",
    "path": "tasks/the-current-task/user-instruction.md",
    "sha256": "the-actual-64-lowercase-hex-source-hash"
  }
}
```

Recognized values are `low`, `medium`, `high`, `xhigh`, `max`, and `ultra`; a value's recognition does not establish actual host support. Both authority and source must exist, remain nonempty and match their recorded hashes without escaping the repository. Missing or invalid source, multiple outputs, wrong task, non-AK/nonexplicit authorization, and unknown effort reject the gate. Intent submission itself checks this structure; the latest successful complete intent selects the value, never arbitrary review fields such as `authorized_effort` or `expected_effort`.

For legacy PR review and verifier readiness check, `requested_effort` and the actually observed `effort` must both equal the derived value (with the shared default below when applicable) and `effort_verified` must be true. The optional review field `reviewer_effort_authority` is null/absent by default or repeats the exact consumed output reference; it cannot select another artifact or create an override. Preserve model/provider, independence, fallback, account and authority checks; isolation enforcement is optional unless explicitly required. If the host cannot resolve/observe the authorized value, use the existing unavailable-reviewer path without relabeling it.

Revalidating a current review rechecks the nested instruction source hash. Changing authority requires assessed intent re-entry through existing begin/finish operations, which invalidates downstream stages without rewriting history or resetting counters. Earlier literal-medium amendments are superseded for current authority resolution only; historical receipts remain unchanged.

## Shared-review records

This section documents historical shared runs only. Older tasks set
`review.shared_optional_review` to `grok` or `gemini` in the existing required
receipt. The validator checks its actual provider (`xai` or `google`), using
known provider aliases, and expects high effort unless the consumed explicit
intent authority selects another effort. A launcher such as `antigravity` does
not identify a model provider; resolve it through the host. Unknown/mismatched
roles are rejected. This selection is a policy default, not fabricated user
instruction evidence or a new fallback slot.

Keep the required context, candidate, exact head/base, model, slot, findings and
publication reference. The additional-review index links to that same receipt
and records `shared`; it is not a second independent verdict or comment. Isolation is optional for required and additional roles alike. Explicit
effort overrides, model/independence checks, unavailable-provider records
and fresh PASS evidence remain mandatory.

Absent/null `shared_optional_review` preserves the existing effort behavior. Do
not rewrite old receipts or attach this field to a completed medium run to claim
high execution. Reusing an earlier valid result is recorded in the additional
index with its actual settings and remaining limitations. The validator checks
recorded configuration; the host still owns dispatch deduplication and must verify
that a reused result covers the current candidate and required scope.

## 2026-10-15 optional permission-mode/read-only fallback (historical; superseded 2026-10-20)

The 2026-10-15 policy made permission-mode configuration optional. Its isolation
prerequisite and legacy-mode-only compatibility gate were superseded on
2026-10-20 below. Historical receipts retain their actual recorded observations;
the validator does not rewrite them. See the [current execution evidence contract](host-adapters.md#read-only-review-with-optional-mode-settings).

Read-only evidence must cover tool and network/external-write boundaries as well as input integrity; an immutable source copy alone is insufficient when external mutations remain unrestricted. The local validator checks the evidence claim and shape, not actual host enforcement. Retain launcher/tool observations and executed-operation/source-hash evidence.

## 2026-10-20 optional reviewer isolation

AK made enforced read-only isolation optional. New templates default
`read_only_required: false`; absent/unverified isolation and missing/default mode
settings do not block review. Record actual `read_only_verified` and evidence or
limitations without inventing proof. A true verified claim requires nonempty
evidence; `read_only_required: true` explicitly opts into that gate. Other
provider/model/effort/independence, candidate, findings and authority checks remain.
The validator does not rewrite historical receipts or claim host enforcement.

## Design and plan review gate (2026-12-09)

New PR implementation tasks (`mode: implementation`, `endpoint != local`) record `design_review_gate: "2026-12-09"` (requiring `review_workflow: "2026-10-01"`). Existing task states without `design_review_gate` remain valid and keep their prior `plan` and `pre-merge` contract without retroactive relabeling. Unknown `design_review_gate` values are rejected on `load`.

When `design_review_gate: "2026-12-09"` applies, a `PROCEED` receipt on `plan` (before `test-design` or `build` may begin) must include `design_review` with `status` set to one of:

- `reviewed` (template: [design-review.json](../assets/design-review.json)): independent review verifying the combined specification, applicable design, plan and user scenarios under [host adapters](host-adapters.md#required-pr-reviewer-selection) (paired-v2 requires an eligible independent provider, a bound `route`, `model_verified` and verified effort; earlier policies keep their historical checks). Validates `fresh_context_verified: true`, nonempty `record_id` (optional `record_url`: `null` or nonempty string), matching `candidate`, `verdict: "PASS"`, revised finding resolution (`author_changes_remaining: []`), a deduplicated hashed `reviewed_inputs` array referencing existing non-empty files with 64-hex SHA-256 digests (no `absent` / `sha256: null` markers) covering all current outputs of `spec` (if applicable), `design` (if applicable), `plan` and `user-scenarios`, and exactly one hashed structured JSON deliverable of `kind: "design-review"` in `outputs` whose `status`, `record_id`, `candidate`, `verdict`, `author_provider`, `provider`, `model`, `context_id`, `reviewed_inputs` (exact array order and entry fields), and `findings` match `design_review` verbatim (verbatim string/array match for artifact-to-receipt equality; normalized provider identity is used for provider independence).
- `arena-judge`: reuses a verified cross-provider `arena` judge from the `design` stage (`design` must be applicable). Requires a different-provider judge in slot 1 or 2 (slot-3 same-provider fallback is disallowed), `fresh_context_verified: true`, nonempty `record_id`, `verdict: "PASS"`, `arena_candidates` (at least two distinct nonempty entries), `arena_synthesis_verified: true`, `plan_within_arena_scope: true` with nonempty `plan_scope_assessor` and `plan_scope_evidence`, one matching structured `kind: "design-review"` JSON output (verbatim-matching `author_provider`, `provider`, `reviewed_inputs` array, etc., and additionally matching `arena_candidates` and `arena_synthesis_verified: true`), and `reviewed_inputs` covering current `spec` and non-`arena-judge` `design` outputs. Additionally validates `design`'s own persisted `kind: "arena-judge"` JSON deliverable: it must explicitly record `judge_skipped: false`, `verdict: "PASS"`, nonempty `author_provider` and `provider` with distinct normalized provider identities, and match `design_review` verbatim on `record_id`, `author_provider`, `provider`, `model`, `context_id`, `arena_candidates`, `arena_synthesis_verified: true`, and exact `reviewed_inputs` array (order and entry fields). A skipped-judge, missing-field, or lead-only `arena` selection does not qualify.
- `skipped`: permitted only when `design` is `not-applicable`, `skip_reason` is nonempty, `skip_criteria_checked` contains the exact five boolean keys (`architecture_or_boundary_change`, `public_interface_or_schema_change`, `concurrency_state_or_security_invariant`, `migration_or_irreversible_blast_radius`, `multi_slice_or_parallel_plan`) with every key strictly `false`, no `findings` or `verdict` is recorded, and no earlier `plan` attempt recorded `findings` or any non-`PASS` verdict such as `CHANGES_REQUIRED` or `NEEDS_HUMAN` (preventing skip-after-review evasion).

Extra entries in `reviewed_inputs` (beyond required `spec`/`design`/`plan`/`user-scenarios` deliverables and prior stage inputs to `plan`) are permitted only as existing non-empty frozen immutable snapshots with SHA-256 digests under `reports/sdlc/<task>/` (no `absent` / `sha256: null` markers, never live mutable repository source paths that `build` will modify, and never live task state files such as `reports/sdlc/<task>/artifacts.json`, `.state.lock`, or `.sdlc-*` temporary files, including case-variant paths or symlinks; copy a separate snapshot file under `reports/sdlc/<task>/` if state context is needed). Stable finding IDs (`DR-*` or equivalent), `legacy_finding_mapping`, and Required/Recommended handoff rules persist across `plan` retries and upstream `design` re-entry. Any post-review change to `reviewed_inputs` invalidates SHA-256 digests at `begin test-design`/`build` and `pre-commit`/`pre-merge` validation. At `pre-merge`, `validate_premerge_readiness` verifies that the design reviewer/judge's `author_account`/`author_provider` and `account`/`provider` match the authorized `accounts` in `pre-merge-authority.json` whenever `status` is `reviewed` or `arena-judge`.

## Merge Go/No-Go stop rules (2026-12-12)

New `main`-endpoint PR implementation tasks (`mode: implementation`, `endpoint: main`) record `merge_stop_gate: "2026-12-12"` (requiring `review_workflow: "2026-10-01"`). Historical task states without `merge_stop_gate` and `local`/`pr`/`pre-merge` endpoints remain valid without retroactive relabeling. Unknown `merge_stop_gate` values or attaching `merge_stop_gate` to a non-`main` route are rejected on `load`.

- **`base_sha` commit pinning:** Commit SHAs must be exact 40-character lowercase hex strings (`re.fullmatch(r'[0-9a-f]{40}', value)`), rejecting branch names, uppercase hex, trailing newlines, and non-string values. Under `merge_stop_gate: "2026-12-12"`, `pr-review` (`review.base_sha`), `merge-gate.json` (`gate.base_sha`), and `merge` receipts (`merge.base_sha`) all require matching 40-hex commit SHAs; base drift fails the gate. Even without `merge_stop_gate` (legacy `main` tasks and `pre-merge` readiness), supplying a non-empty `base_sha` on either side enforces symmetric 40-hex matching.
- **Residual / irreversible risk Go/No-Go (`residual_risk_status`):** Allowed values are `clear`, `needs-human`, and `unknown` (the template default). Under `merge_stop_gate: "2026-12-12"`, `validate_merge_gate` requires `residual_risk_status: "clear"` plus nonempty `residual_risk_summary`, and `merge` receipts require `merge.residual_risk_status: "clear"`. Unassessed (`unknown`) or escalated (`needs-human`) risk fails the gate so the coordinator stops with `NEEDS_HUMAN` instead of merging. Even without `merge_stop_gate`, explicitly recording `residual_risk_status` on `merge_gate`, `merge-ready`, or `merge` requires `clear` (and nonempty `residual_risk_summary` on gate/readiness).

## CI evidence gate (2026-12-31)

New `implementation` tasks with endpoint `pre-merge` or `main` record
`ci_evidence_gate: "2026-12-31"` in the state and its first `initialized` event.
Both markers must agree. Historical tasks with both markers absent retain their
original replay contract. An explicit CI reference on any such gate requires the
complete pair. Workflow upgrades do not add the marker. For any actual readiness
or integration decision, collect fresh evidence even when replay accepts an old record.

Fill `repository` as `owner/repo`, `pr_url` as the PR URL with path
`/owner/repo/pull/N`, and `base_sha` as the reviewed target commit in either
[merge-ready](../assets/merge-ready.json) or [merge-gate](../assets/merge-gate.json).
Add one `ci-expectation` and one `ci-observation` reference to `evidence`, with
distinct repository-relative paths and SHA-256 digests. Retain other observed
evidence as needed. The linked [expectation](../assets/ci-expectation.json) and
[observation](../assets/ci-observation.json) show synthetic values for this
repository's one-workflow setup. Keep the flat objects for one required
workflow. For two or more, use `{"workflows": [...]}` in both documents.
Each row has the same fields as the corresponding flat object. Use repository
paths of the form `.github/workflows/NAME.yml` or `.github/workflows/NAME.yaml`.
List exactly the same workflow paths in both files and give each workflow a
distinct run ID. Row order is immaterial. Every row must identify the same
repository, PR, event, base branch, reviewed head, target commit and tested merge.

1. Before reading passing results, pin the required job names and workflow
   identity from the target's policy. Independently read the current PR,
   reviewed head and target commit, proposed merge ref, workflow run ID and
   attempt. Confirm the proposed merge has the intended head and target parents
   for the supported GitHub `pull_request` merge checkout. Save these pins and
   the unique required job names in the expectation.
2. Read the actual run and job results for that exact attempt, including the
   actual commit checked out by the required jobs. Preserve references to the
   attempt and checkout evidence with the observation. GitHub's
   [pull request event and merge-ref behavior](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#pull_request)
   describes the default context. Verify the checkout from the job evidence,
   since run-head metadata can identify another commit and a workflow can
   override checkout. Stop when the host cannot establish a common checkout,
   a current run/attempt or every required job's result.
3. Run `validate --checkpoint pre-merge --gate <gate.json>`. The two documents
   must agree on repository, PR, event, base branch, head, base commit, tested
   merge commit, workflow, run ID and attempt. Commit IDs must be lowercase
   40-hex and numeric IDs must be positive integers. The workflow and each
   required job must report `completed` and `success`. Job names must be unique
   within each workflow. Match each result to its workflow's pinned run and
   attempt. Read [jobs for the specific run attempt](https://docs.github.com/en/rest/actions/workflow-jobs#list-jobs-for-a-workflow-run-attempt)
   and refresh both documents when an attempt changes.
4. Retain the same pair in the accepted `merge-ready` output or `merge_gate`
   field. Finish and completion validation recheck the contents and digests.
   For actual main integration, also record the reviewed target branch in
   `merge.base` and independently confirm the actual 40-hex `merge.main_commit`.
   That commit can differ from the tested merge commit.

The helper checks local consistency by hashing and parsing the same bytes of each
regular file. The coordinator remains responsible for checking authenticity,
freshness, repo policy and authority at decision time. The helper cannot see
later remote changes or infer which workflows and jobs repository policy
requires. Different checkouts and other CI event conventions are outside this
contract.

## Role contract (2026-12-13)

New PR implementation tasks (`mode: implementation`, `endpoint != local`) record
`role_contract: "2026-12-13"` at `init`; it requires the paired PR review route.
`load` rejects any other non-null value; an explicit null reads as absent, as
for the other markers. `upgrade-review-workflow` does not add it. The
[role contract](subagents.md) defines the coordinator and stage roles; this
section defines the record.

On a task with the marker, a `PROCEED` receipt on `build` must also carry:

- `coordinator.context_id`: the coordinator's context, a nonempty string.
- `author.context_id` and every `author.contributing_contexts` entry different
  from it after trimming whitespace.
- `author.route`: a `jev-route` reference (`kind`, repository-relative `path`,
  `sha256`) to a build route record that exists, matches its digest and replays
  offline with `route_assignment.replay`.
- In the replayed record, `task.kind: "build"` and `task.revision` equal to
  `<SDLC task ID>@plan-<n>`, where `n` is the iteration number of the task's
  latest completed `plan` attempt. The validator derives this value from task
  state. The routed `task_id` is not compared, because it can be a tracker
  reference such as a split child; the coordinator checks the tracker
  relationship under [assignment routing](assignment-routing.md).
- A replayed recommendation whose `model` and `effort` equal `author.model` and
  `author.effort`. A record that replays to no recommendation fails.

```json
{
  "coordinator": {"context_id": "COORDINATOR-CONTEXT"},
  "author": {
    "provider": "openai", "model": "codex/gpt-6.2-sol", "effort": "medium",
    "account": "ACCOUNT", "context_id": "BUILDER-CONTEXT",
    "route": {"kind": "jev-route", "path": "reports/sdlc/TASK/routes/build.json", "sha256": "SHA-256"}
  }
}
```

All existing build checks still apply. Failure messages name the missing or
mismatched item without printing route contents. `BLOCKED` and `NEEDS_HUMAN`
build receipts need no route. Each build receipt records one author and one
candidate, so it represents one routed build unit. Because `pr-review` binds to
the latest build receipt and `review.author` must equal the build author, every
corrected candidate passes this gate again and carries the same route
reference. A correction on an unchanged plan reuses the route record;
re-entering `plan` gives a new iteration number, so the build needs a new route.
A router abstention or outage leaves the build pending; there is no override.

Task states without the marker validate exactly as before. After a revert of
this rule the earlier validator ignores the marker: tasks that carry it stay
readable but the gate is no longer enforced.

Limits: the gate checks the record. It does not establish which session typed
the change, cannot observe the model a host actually ran, and cannot tell a
replacement builder with the same model and effort from the original, because
the route carries no session identity. The coordinator's observation of actual
settings and the execution record remain the evidence for those.

## Retry check (2026-12-13)

At `init`, the current helper records `retry_check: "2026-12-13"` on new PR
implementation tasks (`mode: implementation`, `endpoint != local`) only, the same
population that records `role_contract`; it records limit 5 on every new task. `load` rejects any other non-null value, a marker on another
route, and a marker with a limit other than 5; an explicit null reads as
absent. `upgrade-review-workflow` does not add it. A state without the marker
(another route, or a task initialized by an earlier helper) has no retry gate
and keeps the limit it records.

### Open failure

On a marker task, `finish` with `BLOCKED` or `NEEDS_HUMAN` stores
`open_failure`: `stage`, `iteration`, `decision` and `receipt_sha256`, the
SHA-256 of the stored receipt as canonical JSON
(`json.dumps(receipt, sort_keys=True, separators=(',', ':'))`). While it
exists, every `begin` on the task, for any stage, needs an answer. Without one
it fails with `retry-decision-required`, naming the failed stage and iteration.
An accepted `begin` removes `open_failure`, stores `retry` on the new history
entry (`answers` with the failed stage, iteration and digest; `decision`:
`continue`, `reexamine`, `human`, `abstained` or null when only a resolution
was presented; `record`: `kind`, `path`, `sha256` or null) and appends a
`retry-answered` event. `skip`, `validate`, `inspect` and `finish` are not
gated. `load` rejects `open_failure` or `reexamination` on a task without the
marker, an `open_failure` that does not name the last finished attempt of its
stage with that decision and digest, and a malformed `reexamination`.

### Facts

`retry-facts` prints, as the `result` of the usual envelope, the facts for the
open failure, and exits 2 when none is open. The coordinator copies them
unchanged into a [retry decision](assignment-routing.md#retry-decisions).

| Field | Meaning |
| --- | --- |
| `version` | `1` |
| `task`, `stage`, `iteration`, `decision`, `receipt_sha256` | The open failure, as recorded |
| `iterations_used`, `iteration_limit` | Attempts started in that stage and the task's recorded limit |
| `rounds` | One entry per finished attempt of that stage, in order: `iteration`, `decision` and the seven values below |

| Round value | Computation |
| --- | --- |
| `findings` | Findings listed in this round's receipt, including earlier ones carried forward |
| `open_required` | Listed findings with `classification: "required"` that are not `resolved: true` |
| `new_findings` | Listed findings whose `id` appears in no earlier round of this stage |
| `new_required` | New findings with `classification: "required"` |
| `reopened` | Findings `resolved: true` in the latest earlier round that listed them and not `resolved: true` now |
| `new_in_changed_files` | New findings whose `location` names a file that the build reviewed in this round changed against the build reviewed in the previous round |
| `spec_amended` | The build reviewed in this round references a different set of specification artifacts than the previous one |

- Findings come from `review.findings` on `pr-review` receipts and from
  `design_review.findings` on `plan` receipts; other stages count zero. A
  missing list is empty; an entry that is not an object or has no nonempty text
  `id` is ignored; every other field is read on its own.
- The last two values are computed for `pr-review` only. The build reviewed in
  a round is the last `build` attempt that finished with `PROCEED` before the
  round finished, in the order of the `iteration-finished` events, when its
  `candidate` equals the round's. The previous build is the one of the nearest
  earlier round that has one. Without both, or when they are the same attempt,
  the round has 0 and false. The first round always has 0 and false.
- A file is changed when its `candidate-source` reference (`sha256` or
  `absent`) differs between the two builds or exists in only one. When either
  build lists no `candidate-source` reference, `new_in_changed_files` is 0.
- A `location` names a file when one of its tokens equals the file's
  repository-relative path. Tokens: split at whitespace, commas, semicolons,
  parentheses, brackets, backquotes and quotation marks, then cut each piece at
  its first colon. A non-string `location` names no file.
- Specification artifacts are the `inputs` and `outputs` references whose
  `kind` is `spec` or starts with `spec-`, compared by `kind` and `sha256`.
- Zero findings only says that the record lists none: a review without findings
  and an attempt that ended before a review look the same. The round's
  `decision` is the only further information.

### Answers

`begin --retry-decision PATH` presents a repository-relative `retry-decision`
route record; `--resolution TEXT` keeps its meaning: the actual human decision
and its source. A presented record is checked first, also when a resolution is
present: the file exists inside the root, is a regular file (a FIFO, device or
directory is refused before any read), is read once, replays offline with
`route_assignment.replay`, has `task.kind: "retry-decision"` and `task.facts`
equal to the facts computed now. The stored `record.sha256` is the digest of the
bytes that were parsed and replayed. A missing, unreadable, non-replaying or other
record fails with `retry-decision-invalid`; other facts fail with
`retry-decision-stale`. The `retry-decision-` refusals print no path and no record
content. The existing predecessor and artifact diagnostics are unchanged and can
name a local artifact path.

| Open failure | Presented | Result |
| --- | --- | --- |
| `BLOCKED` | Record replaying to `continue` | Accepted for any stage |
| `BLOCKED` | Record replaying to `reexamine`, no resolution | Accepted only for `spec` or `design`, and a re-examination becomes pending; other stages fail with `retry-decision-reexamine` |
| `BLOCKED` | Record replaying to `human` or to no decision, no resolution | Fails with `retry-decision-human` |
| `BLOCKED` | Resolution, with or without a record | Accepted for any stage |
| `NEEDS_HUMAN` | Resolution, no record | Accepted for any stage |
| `NEEDS_HUMAN` | No resolution | Fails with `retry-decision-required` |
| any | Nothing | Fails with `retry-decision-required` |

No record can exist for a `NEEDS_HUMAN` failure, because the router accepts
only `BLOCKED` facts. Hosts without Jev routing, an unreachable service, an
abstention and the decision `human` end the same way: a human decides and the
coordinator records that decision with `--resolution`. The existing rule stays:
a `begin` of a stage whose own last receipt is `NEEDS_HUMAN` needs
`--resolution`, also when the failure was answered at another stage.

### Pending re-examination

A `begin` accepted on a `reexamine` record without a resolution stores
`reexamination`: the failure it answered (`answers`) and `outputs` with keys
`spec` and `design`, each the sorted SHA-256 values of that stage's
authoritative outputs in its latest successful attempt (kind `spec` for `spec`,
kind `design-source` for `design`; empty when none).

- While it is pending, a `begin` of any stage other than `spec` or `design`
  fails with `retry-decision-reexamine` unless a resolution is presented.
- It ends with a `finish` `PROCEED` on `spec` or `design` that has at least one
  authoritative output and none whose SHA-256 is recorded for that stage
  (event `reexamination-ended`, `by: "revision"` and the stage), or with a
  `begin` of another stage that presents a resolution (`by: "human"`).
- Nothing else ends it: not a `begin` or failed attempt of `spec` or `design`,
  not a successful attempt that still lists a recorded digest, whatever other
  outputs changed, not `skip`, and not a later failure and its answer. A second
  `reexamine` decision leaves the recorded values as they are. The helper
  compares digests; it does not judge how much the content changed.
- Re-entering `spec` or `design` marks the later stages stale as usual, so the
  plan, its design review and the following stages complete again before a
  correction is built.

### Order of checks

On a marker task `begin` checks, in order: stage applicability, no running
attempt, the limit, the answer to the open failure, the pending re-examination,
the same-stage `NEEDS_HUMAN` rule, the predecessors. The first failing check
gives the message, so at the limit the message is `iteration-limit-reached`
whatever is presented. All checks run before the state changes; a refused
`begin` leaves the state file byte-identical. Tasks without the marker keep the
earlier order.

### Limits and revert

The gate checks records. It cannot authenticate a human, prove that Jev was
asked before a human decision was recorded, or judge whether the summary is
accurate. The record is verified at `begin`; later validation does not read it
again. Jev sees numbers and one summary, not the findings, and its answer
quality on this question is unmeasured. The facts have file granularity, not
line granularity; a finding that names no path is not counted; a correction
recorded without `candidate-source` references or with an unlabelled
specification amendment yields 0 and false.

The earlier helper refuses every state that records limit 5, finished or not,
and cannot reinitialize an existing task. Before a revert, finish active tasks
with this helper and keep it to inspect them afterwards. Existing route records
and execution records stay valid: execution records accept iterations 1 to 10.
