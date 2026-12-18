# Route a verified assignment

The coordinator defines the work and eligible providers and controls dispatch,
permissions and retries. For a [retry decision](#retry-decisions), Jev answers
whether the correction of a failed attempt continues.
Use the installed SDLC scripts or the matching source revision.

## Routing principle

**Decide in code whenever the rules and facts determine the answer. Ask Jev
only for judgments that require interpreting meaning or context.**

Before calling Jev, use code to exclude model and effort pairs that fail
quota, host support, permission or reviewer independence checks. Keep quota
figures out of Jev requests. Apply acceptance thresholds and calculate cost per
accepted task locally from comparable measurements.

For the opt-in [grouped pilot](../../jev-routing/SKILL.md), Jev assesses the
work. Code selects an eligible pair. Without a strategy field the existing
candidate comparison below remains in effect.

## Prepare one unit

For implementation, follow the [planning check](../../planning-and-task-breakdown/SKILL.md#check-builder-readiness).
Keep one task ID for unsplit work. For a split, verify each native child after
publication and route just the child whose dependencies have passed. Reassess
after changes to inputs, boundaries, checks or dependencies. Do not assign a
parent alongside its children. A readiness failure returns to planning before
any model call, including when the user pinned the builder.

For each review, use [provider selection](optional-reviewers.md#one-assignment-per-reviewer)
first. Supply the review objective, relevant risks and checks for the frozen
candidate. Use only review evidence for review comparisons. Keep builder
outcomes separate. The design reviewer tests whether each handoff is actionable
and challenges missing scenarios, ambiguous ownership and integration gaps.

## Input

Prepare a private JSON file. This fictional build uses one supported combination.

```json
{
  "kind": "build",
  "task_id": "T1",
  "revision": "upload-retry@plan-1",
  "scope": "task",
  "summary": "Retry an interrupted upload after reconnecting.",
  "checks": ["Exactly one file exists after reconnecting.", "An offline retry stays queued."],
  "readiness": {
    "outcome": "PASS",
    "inputs": "Upload protocol v2",
    "ownership": "Client queue and its tests",
    "verification": "Run the reconnect and offline regression tests",
    "failure_check": "The offline retry leaves the queue intact",
    "dependencies": [],
    "unresolved": [],
    "split": false
  },
  "candidates": [
    {"model": "codex/gpt-6.2-sol", "effort": "medium", "capabilities": "Can exercise the reconnect fixture and inspect the queue."}
  ]
}
```

- For a build on a PR implementation task, set `revision` to
  `<SDLC task ID>@plan-<n>`: the local task ID and the iteration number of the
  task's latest completed plan attempt, read from task state before the live
  call. Keep the unit or child tracker reference in `task_id`. The build gate
  compares this `revision` with task state. A correction on an unchanged plan
  reuses the record; re-entering the plan needs a new route.
- Set `split` to true for a child and supply `parent`, `child` (distinct
  tracker references) and `linked: true` in readiness. Set `scope` to `task` and `task_id` to the exact child reference. For each prerequisite
  give `task`, `verified: true` and `evidence` identifying the check and result.
  The coordinator must inspect the actual tracker and checks. The CLI validates
  the supplied structure only.
- For `review` replace readiness with top-level `author` and `provider` using
  actual vendor IDs. Use the build candidate as `task_id` and the complete
  change-record SHA-256 as `revision`. For `design-review` use the SDLC task ID
  and frozen plan candidate respectively. For eligible arena judge reuse,
  bind the original route to the design candidate. The plan receipt still
  pins the plan candidate and verifies the judged inputs and scope. Never send reviewer conclusions.
- Compare complete launcher/model and effort pairs. Keep different efforts in
  contention across model families. For latest-only hosts, resolve the newest
  stable release per launcher and family before checking effort and quota.
  If blocked, refresh other eligible pairs without reverting to older releases.
  Recheck on each new assignment and preserve historical decisions on replay.
- Enumerate live supported launcher/model and effort pairs in preference order.
  Exclude unauthorized, exhausted, unavailable or ineligible options. Honor
  explicit choices and manual-only profile rules. A quota probe informs eligibility.
  A profile default is not an observed effort. Use concrete, verified capability
  evidence. Never invent past results to force a recommendation.
- With comparable measurements, include the [evidence fields](../../../docs/guides/model-effort-router/README.md#prepare-one-comparable-group)
  on every row and optional top-level `gap_pp`. The router evaluates suitability
  then minimizes cost per acceptance within the success margin. Without measured
  outcomes, supply just model, effort and capabilities. Jev compares them in one
  Choice question. This provisional choice makes no cost or success claim.
  Mixed or partial measurements are invalid.

### Calibrate depth by role

For a grouped pilot, set the optional top-level `rubric` to `role-v1` for
`investigation`, `plan`, `design-review` or `review`. For `build`, use `build-v1` to test
implementation depth separately. Omit the field for default and legacy requests.
Each rubric selects five depth anchors in
[grouped_routing.py](../scripts/grouped_routing.py). Keep the same sanitized
state, domain and risk questions. Preserve the original request on replay.
Compare a new rubric separately before using it for dispatch.

Evaluate the assigned work with independent checks.

- Builder. State the input, output, invariants, remaining decisions and resource
  bounds. A direct transformation with no design choice can qualify for the
  lowest tier. Compare against a higher-effort control on fresh cases. Require
  correct outputs and preserved inputs where specified. Keep quota, uncertainty
  and risk floors intact. Report which pairs ran and which were only simulated.
- Researcher. Reproduce the relevant observation, check source coverage and
  flag unsupported claims or unresolved uncertainty.
- Planner. Verify prerequisites, compatibility, executable acceptance checks
  and handoff completeness. Track rework caused by missing requirements.
- Design reviewer. Challenge assumptions with counterexamples such as
  equivalent inputs in a different order. Check unresolved blockers.
- Code reviewer. Measure missed defects and false alarms separately. Keep
  classification of supplied findings separate from independent defect
  discovery. Recheck the corrected candidate against the original checks.

Compare like tasks within a role and launcher. Include retries and downstream
rework in cost per accepted task. Record the first result before correction.
A depth score estimates required reasoning. Validate quality with held-out
cases before lowering the effort or changing defaults.

### Compare reviewed evidence in the grouped pilot

For an ordinary full-pool route (v1 or v2), attach an optional `evidence` object to the
candidate-free brief. Keep the reviewed snapshot local. The binding covers
it, while Jev receives only the work description and checks. Set an expiry
at review time. Recheck on model, harness, pricing or quota changes.
The live command rejects expired data. Replay uses the original snapshot.

```json
{
  "version": 2,
  "role": "build",
  "domain": "logic",
  "as_of": "2026-12-01",
  "expires": "2026-12-31",
  "external": [{
    "source": "https://example.org/evaluation",
    "revision": "example-release",
    "unit": "task",
    "results": [
      {"model":"codex/gpt-6.1-terra","effort":"medium","score":80,"usd":0.08,"fallback":"off"},
      {"model":"claude/claude-sonnet-5-5","effort":"medium","score":82,"usd":0.12,"fallback":"off"}
    ]
  }]
}
```

These numbers are synthetic. Review the actual release, launcher, effort,
task set, permissions, cost basis and fallback policy first. Order sources
by relevance before observing candidate outcomes. Store source revisions,
dates and known limitations with the private study. Use hands-on reports
to identify failure modes and design checks. Exclude duplicates and
reposts. Never count an external score or anecdote as a local pass.

The pilot compares only the matching role and Jev domain. Within the first
eligible tier it compares low effort at tier one, through medium at tier two
and through high above that. The first source covering the default and a
peer supplies a provisional comparison. Require a score at least as high
as the default and cost no higher in the same unit (`task` or `prompt`).
Prefer lower cost, then higher score, then the default. Version 1 ranked
by score first and is retained only for replay. Exclude known automatic
fallbacks. Unspecified fallback remains provisional. Do not mix units or
scores across sources. Without a comparison retain the original order.

Optionally add a separate `local` object with `tier` (the required floor),
`revision` (the frozen protocol) and `results`. Each result supplies
`model`, `effort`, a positive all-in USD `total` and `outcomes` mapping
the same opaque case IDs to Boolean final outcomes. Include every failure,
retry, review and routing charge exactly once. Omit incomplete comparisons.
For example, one row could contain `"outcomes":{"case-a":true,"case-b":false}`.
Two or more eligible matched results take priority, comparing pass counts
first and cost per pass second. Hold when every matched result failed.
Never combine this input with the legacy measured candidate fields.
Validate sample independence and coverage before use. A pilot win alone
does not justify an operational change.


### Validate a group on repeated tasks

Use this procedure before promoting a grouped pilot. The coordinator owns
the comparison. The router checks input structure and replays the decision.

1. Freeze each workload, role, acceptance tests, harness, retry budget and
   comparison pairs before dispatch. Check that the starting revision fails
   the relevant test and the reference passes. Reserve independent tasks for
   validation. Keep answers and repository history out of the worker input.
2. Run the same inputs in fresh sessions. Rotate task order and record
   launcher, model, effective effort, mode, parent and child IDs privately.
   After sending work, wait for the response to that request and a terminal
   status. An idle snapshot can precede delivery. Before archiving, verify
   the result and capture usage. Preserve interrupted attempts and link
   replacements. Keep infrastructure failures distinct from model errors.
3. Report passes, failure cases, mean cost and sample standard deviation for
   each workload and pair. Repetitions estimate variability on a single task.
   Count independent tasks separately. Check for regressions per workload
   before pooling. A passing implementation alone measures one stage.
4. Apply the eligibility and risk floors first. Use external comparisons
   within their measured scope until matched local completion data exist.
   Require quality on the held-out tasks. Among equally successful pairs,
   minimize total cost per accepted task including failures, rework, routing
   and independent reviews. Leave this metric unknown when any required cost
   is missing or no task passed. Keep incomplete or mixed cohorts out of
   the local evidence panel.
5. For an autonomous trial, verify each child belongs to the tested coordinator
   and the observed assignment matches the saved route. Bind both independent
   code reviews to the same tested candidate. Record manual interventions
   separately. Preserve the current policy if the evidence cannot support a
   change.

## Opt in to six-tier routing

Default full-pool preparation uses `all-pairs-v1`. Use `--six-tier` on
`scripts.assignment_pool` to write an `all-pairs-v2` grouped task, or use
`audit(..., six_tier=True)` in Python. Add a tier modifier only when the case
below applies. Pass the modifier and any associated controls to the pool
builder. Leave their fields out of the candidate-free brief.

| Case | CLI modifier | Python and saved task field | Automatic selection |
| --- | --- | --- | --- |
| First assignment or ordinary retry | Omit | Omit both fields | Existing domain, depth and risk floor 1–4. Only Sol 6.2, Opus 5.5 or Neon 4 at `high` qualify for tier 4. |
| Unresolved after executing tier 4 | `--unresolved-tier 4` | `unresolved_tier=4` | Exact tier 5, Astra 6.3 or Fable 5.2 at `xhigh`. |
| Unresolved after executing tier 5 | `--unresolved-tier 5` | `unresolved_tier=5` | Exact tier 6, Astra 6.3 or Fable 5.2 at `max`. |
| Unresolved after executing tier 6 | `--unresolved-tier 6` | `unresolved_tier=6` | Stop and reassess the specification with a human before routing. |
| Separate benchmark | `--evaluation-tier 5` or `--evaluation-tier 6` | `evaluation_tier=5` or `evaluation_tier=6` | Exact reserved pairs for the specified tier. |

Supply exactly one modifier as an integer in v2. Use `--unresolved-tier` only
after the trusted host verifies that the prior execution of the same work
failed acceptance at the attested **executed** tier and the existing
[retry decision](#retry-decisions) and SDLC gates allow another attempt.
The exact next tier holds even if Jev judges the depth differently.
Keep outages, capacity shortfalls and ordinary retries on their existing
paths. After an interruption, recheck eligibility at the already approved
tier and keep the route's controls. Reassess missing or changed requirements
before approving further work. At unresolved tier 6 stop for reassessment.

The [shared rating table](../scripts/routing_tiers.py) rates the supported
releases of Sol, Opus, Neon, Astra, Fable and Carbon as tier 4 at `high`,
tier 5 at `xhigh`, and tier 6 at `max`, `ultra` and `persistent`.
Other bands retain their ratings. Admission applies the table above to all
roles, including both reviews and evaluations. Keep the existing provider,
author independence, manual-only, mode, quota reserve and supported-effort
checks. During an exact upper-tier route, the two named pairs may use
`reviewOnly` entries. Empty eligible capacity stops preparation or preflight.
Simulation cannot carry an upper-tier modifier or produce a dispatch task.

For new exact upper-tier routes, rank eligible Astra pairs ahead of eligible
Fable pairs. Keep the existing order within each release. If Astra cannot
qualify, Fable can fill the same tier when the role and controls admit it.
A capacity shortfall can leave the route on hold. Both reviews keep their
routed vendor and author independence.

- **Build retry at tier 5 or 6.** Supply `--builder-provider openai|anthropic|google|none`
  (`builder_provider`). The trusted host verifies the actual model vendor of
  all retained authored changes, including changes made through a launcher alias
  such as Antigravity hosting Claude. Use `none` only after verifying a clean
  attempt with no retained changes. Hold for mixed or uncertain authorship, a
  missing declaration or no capacity from the declared provider. Google has
  no reserved pair at either tier. The router preserves retained work.
- **Separate evaluation.** Optionally supply `--evaluation-model astra|fable`
  (`evaluation_model`) with `--evaluation-tier`. A pin limits the pool to the
  named release at the exact tier, subject to the same eligibility checks.
  Hold if the pinned release has no eligible pair. Without a pin, use the
  preferred eligible pair. The host isolates the benchmark from any active
  candidate and dispatches the recorded pair even when the coordinator could
  fill the role. Record actual launcher, model and effort for comparison.

The controls and candidate pool stay in the private task and record. The same
grouped Jev request returns domain, depth and risk judgments. Live preflight
refreshes the complete ordered pool under those controls. Prior evidence panels
are for ordinary routes. Upper-tier measured candidate rows are replay only.
The replay record remains version 1 and uses the frozen candidate order,
including older Fable-first decisions and older build retries without a
provider declaration. Keep the producing revision with the evidence so new
controls are validated when replaying a new record.

For trial comparisons, distinguish quality failures from interruptions,
capacity failures and incomplete requirements. Measure recovery rates and
include elapsed time and cost across all attempts and reviews through
independent acceptance. Follow [whole-task accounting](execution-records.md#audit-whole-tasks).

## Check and execute

From the SDLC skill directory, with private absolute paths in TASK and RECORD,
run the first command before dispatch. The second is a billable external call.
Run it only with approved sanitized inputs and TypeSafe credentials. A local
credential wrapper may invoke this script. Use a fresh record path each time.

```sh
python3 scripts/route_assignment.py "$TASK" --check
python3 scripts/route_assignment.py "$TASK" --send-to-jev --record "$RECORD"
python3 scripts/route_assignment.py "$RECORD" --replay
```

For an explicit `grouped-v1` task, use the repository module from the root.
Build the full ordered pool with `python3 -m scripts.assignment_pool` from an
approved catalog. Both `--check` and `--send-to-jev` require
`python3 -m skills.sdlc.scripts.route_assignment "$TASK" --catalog "$CONFIG"`
with the corresponding switch and a fresh `--record` path for live routing.
The module refreshes Paseo inventory before each preflight or send. Prepared
and fresh members need finite percentages above zero and at least the declared
reserve. A positive percentage exactly at reserve qualifies. Hold or rebuild
if eligibility or the ordered pairs, tiers or supported efforts change.
Percentage drift within those bounds preserves the frozen task and request.
Replay uses only the saved record. See the [offline CLI guide](../../../docs/guides/jev-routing/README.md).

The default projection sends the work kind, scope, summary, checks, anonymous candidate
capabilities and effort, and measured cohort and counts when present. Review
all free text for leaks. Keep the task and record private. Bind a review's
`route` to the record using its repository-relative path and file SHA-256.
Bind the build receipt's `author.route` to the build record the same way.
The replay checks the request binding and decision offline. It cannot prove
who generated the record or what the host ran.

On success pass the exact returned pair to the host and verify both actual
values. On null, low confidence, invalid output or failure, record the gap.
Repair missing evidence or refresh eligibility on a real outage and reroute.
Keep unresolved work pending. Never substitute a fixed reviewer, treat a
routing abstention as provider failure, or silently bypass a readiness check.
Retain findings and the current diff across changes. Use the
[execution attribution policy](../../../policies/pr-workflow.md#record-actual-execution).

Record gaps in the coordinator's private notes. A valid but uncertain
cold-start Choice can replay to null. Measured comparisons validate every
candidate before ranking, so an uncertain candidate stops the comparison
before a record is written. Never infer the call count from replay files.

## Coordinator-filled planner and researcher stages

**Scope.** On a task whose coordinator routes assignments through the grouped
pilot, obtain a route before a planner or researcher stage attempt starts: kind
`investigation` for the investigation stage and kind `plan` for spec, design
and plan. An ordinary retry of the same stage on unchanged inputs reuses its route.
Route again after changed inputs or an attested six-tier transition. Intent (dialogue with the
maintainer) and the coordinator's gate records (triage, correction, merge,
completion) are not routed. Build, design review and code review keep the
rules above and are never filled by the coordinator.

**Decide in code.** From the repository root, with the coordinator's own
launcher-qualified model and effort:

```sh
python3 -m skills.sdlc.scripts.route_assignment "$RECORD" --replay --coordinator MODEL EFFORT
```

The command replays the record, takes the required group (`floor`) that
the typed response sets for an ordinary route or the exact host-attested
target for a reserved route, and evaluates in this order:

| Order | Condition | `action` | Exit |
| --- | --- | --- | --- |
| 1 | The coordinator's actual group meets or exceeds the floor and this is ordinary work or an attested retry | `direct`: the coordinator fills the role | 0 |
| 2 | Otherwise, the record has a recommendation | `delegate`: dispatch the recommended pair | 0 |
| 3 | Otherwise (recommendation `null`) | `hold`: keep the work pending | 1 |

The [routing guide](../../../docs/guides/jev-routing/README.md#decide-who-fills-a-planning-stage)
runs this command on a synthetic plan record.

- The coordinator's release and effort use the record's rating policy.
  Legacy records use the high band for efforts above `high`. V2 uses the
  six-tier ratings. An unrated release or effort has `coordinator_tier: null`.
- Compare with the effective floor even when the recommended pair is higher.
  A qualified coordinator may fill a planner or researcher role after an
  attested retry. An explicit evaluation requires dispatch to the recorded
  recommendation, even when the coordinator has the same pair.
- Quota applies to candidate assignments. The offline command trusts the
  supplied coordinator model and effort. The live entry reads the actual
  pair from the running session and may use the source-fact guard below.

- `MODEL` must pass the pilot's launcher and release check, such as
  `claude/claude-opus-5-5`; `codex/claude-opus-5-5` is refused. `EFFORT` is a
  nonempty word without surrounding whitespace.

**Output.** One JSON object on stdout with exactly `action`, `floor` (integer),
`coordinator_tier` (integer or `null`) and `recommendation`. The last is always
the replayed recommendation unchanged, an object or `null`, including for
`direct`. Exit `0` for `direct` and `delegate`, `1` for `hold`.

**Refusals.** The one-line reason goes to stderr, `null` to stdout, and the exit
is `1`, for: a record whose kind is not `investigation` or `plan` (build, review,
design-review and retry-decision records); a record without `strategy:
grouped-v1`; a record that does not replay (stale binding or changed decision);
an invalid model or effort; and use outside the module
`skills.sdlc.scripts.route_assignment`, such as running the script file. Full
pool and historical fixed-pool records are both accepted. `--coordinator`
without `--replay`, with `--check` or `--send-to-jev`, is a usage error: exit
`2`, empty stdout, before the file is read. Replay without `--coordinator` is
unchanged.

**Run a node live.** A trusted host in the repository context, with the
repository root on `sys.path`, calls one Python function per node attempt,
including each retry. There is no command line or shell callback.

```python
from skills.sdlc.scripts.coordinator_node import Guard, NotDispatched, run_node

result = run_node(route_path, stage, agent_id, direct, delegate, guard=None)
```

- `stage` is `investigation` for an `investigation` route, or `spec`, `design`
  or `plan` for a `plan` route. `agent_id` is the coordinator's full session
  UUID. Every call runs `paseo inspect UUID --json` once, as an argument vector
  with a 30-second limit, on the daemon the host environment selects, without
  `TYPESAFE_API_KEY`. The reply must have the same `Id`, `Status` `running` or
  `idle`, `Provider` and `Model` that form an accepted `launcher/model`, and a
  `Thinking` effort the pool knows. The decision above then uses that live
  pair. A valid but unrated model delegates or holds as above.
- `direct()` returns the coordinator's answer text. `delegate(recommendation)`
  dispatches the unchanged recommended pair and returns the worker's answer
  text. Both run synchronously. A host that cannot dispatch passes `delegate`
  as `None` or raises `NotDispatched` before a worker starts.
- The result has `action`, `output`, a fixed `reason` and the ordered
  `attempts`. The `action` is the final outcome `direct`, `delegate` or `hold`.
  The `output` is the answer text, or `None` on `hold`. Each entry in `attempts`
  is `direct` or `delegate`.
- A missing or blank answer, or a callback error, holds the node. The only
  exception is a rejected guarded handoff, which gets one direct recovery as
  described below. The node never retries on its own otherwise.
- Before any callback, an invalid stage, UUID, callback, route, guard or session
  raises `ValueError` (including `Abstain`). A route whose kind differs from the
  stage, or that does not replay, is refused.

**Guarded investigation handoff.** For an investigation at floor 1 with a
coordinator at tier 4 or above, the host may pass `guard=Guard(route_sha256, pairs)`. Freeze it
from the original request and sources before dispatch. The `route_sha256` is
the lowercase SHA-256 of the exact route file bytes, which `run_node` reads
once. The `pairs` value is a nonempty tuple of `(value, source_label)` tuples of
nonblank strings, in order. Never invent a pair or take one from a worker. Pass
`None` when the host cannot build a complete check, and the node stays direct.
A guard of another type, shape or route digest is refused. Only the stated
investigation condition enables the guarded handoff.

1. Delegate the replayed recommendation once. Without one, hold.
2. Accept only text that parses as JSON to exactly the pairs, in order, as an
   array of two-string arrays. Reject any coercion, omission, extra row or
   field, and commentary.
3. On a rejected answer or a callback error after dispatch, run `direct()` once
   and check its answer the same way. Return it as `direct`, or hold with
   attempts `delegate` and `direct`. Invalid output is never returned.

The check is deterministic and costs no model call. The host owns the sources'
integrity, may extract the facts with cheaper deterministic code, and reuses
the existing brief, sources and requirements for the handoff.

For example, a floor-1 investigation must report two source facts. The host
freezes `Guard(sha256_of_route_bytes, (("42", "brief.md line 3"), ("retry-v1", "spec.md heading 2")))`.
The worker answer `[["42", "brief.md line 3"], ["retry-v1", "spec.md heading 2"]]`
returns `delegate`. The flat answer `["42", "brief.md line 3", "retry-v1", "spec.md heading 2"]`
triggers one direct recovery.

**Routing failure.** When no valid route record can be obtained (service
unreachable, authentication failure, invalid response, or no routing on the
host), the coordinator may fill only the planner or researcher role and records
the reason. A `--check` refusal is an input defect: correct the brief.
`hold` is not a routing failure. On a host that cannot dispatch, a `delegate`
decision stays held; the [no-delegation allowance](host-adapters.md) applies
only when routing is unavailable or fails.

**Record.** The stage deliverable's owner field names the route record by its
repository-relative or private path and the route file's SHA-256, the digest of
the file bytes (the record's internal `sha256` binds the task, not the
response), with the action and its reason, or with the routing-failure reason.
A delegated attempt's execution record carries that file digest as
`route_digest`. A `direct` stage stays inside the coordinator's own execution
record: no separate attempt and no double counting. Record the live result's
`reason` and `attempts` with the stage. A guarded worker attempt is metered as
its own delegated attempt, including a rejected answer. Its direct recovery
stays in the coordinator's usage without a second session charge. The ledger
schema is unchanged.

## Retry decisions

On a task with the [retry check](state-contract.md#retry-check-2026-12-13), a
failed attempt needs an answer before any further attempt. For a `BLOCKED`
failure the coordinator asks Jev; a `NEEDS_HUMAN` failure always goes to a
human. Run `sdlc_state.py retry-facts` and write a private decision file with
exactly three keys:

```json
{"kind": "retry-decision", "summary": "Narrow the reference sentence; no code change.", "facts": {}}
```

- `facts` is the unchanged `result` of `retry-facts`.
- `summary` is the coordinator's sanitized summary of the planned correction,
  based on the authoring role's technical response: nonempty, at most 600
  characters, without names, paths, hosts or finding text.

Run `--check`, then `--send-to-jev --record` with a fresh record path, then
`--replay`, with the three default commands above. A retry decision is not a
grouped role: it has no `strategy`, candidates or catalog, and `--catalog` is
refused. `--check` refuses a file with other keys or facts that
are not exactly the helper's output structure: `decision: "BLOCKED"`, a known
stage name, consistent counts and rounds. `--check` and `--send-to-jev` also
refuse facts that break a condition every output of the helper meets. With
`carried = findings - new_findings` in each round:

- the limit is 5 or 10;
- only `plan` and `pr-review` rounds list findings;
- `carried` is at most the `new_findings` of earlier rounds, so the first round
  has only new findings;
- `reopened <= carried`: a reopened finding is a carried one, never a new one;
- `open_required <= new_required + carried`: an open required finding is new
  and required, or carried;
- `new_in_changed_files` is 0 and `spec_amended` is false except on a
  `pr-review` round after the first.

These conditions use only the counts in the file; they do not rebuild the
history. They cannot show that the counts are the task's actual ones or which
findings were carried. `begin --retry-decision` makes that check: it refuses a
record whose facts differ from the facts the helper computes from the state.
Validation happens before anything is sent or written. `--replay` checks the
structure and the binding but not these conditions, so an earlier record
replays unchanged. The live catalog callback is not called, because the file
has no candidates. Like grouped records, a retry record keeps
`jev_input_tokens` when the response reports a positive integer input count.

The request holds the work kind, the stage name, `iterations_used`,
`iteration_limit`, the rounds and the summary. The task ID and the receipt
digest stay local. Jev answers one Choice question with `continue`,
`reexamine`, `human` or `unknown`. A choice with confidence of at least 0.7 and
a strict maximum becomes the recommendation; `unknown` or any answer below the
threshold, including `continue`, gives none.

| Replayed result | Coordinator action |
| --- | --- |
| `continue` | `begin` the next attempt of any stage with `--retry-decision RECORD` |
| `reexamine` | `begin spec` or `begin design` with the record. Plan, build and the other stages stay refused until `spec` or `design` finishes with a new authoritative revision or a human decides |
| `human` or no recommendation | Report the failure, the facts and concrete options to the maintainer and record the actual decision with `--resolution` |
| Service unavailable or no routing on the host | Same as `human`: a human decides; no path skips the check |

Bind the record by its repository-relative path; the helper replays it at
`begin` and compares its facts with the facts computed then. Facts that changed
since the record was made fail as stale; compute them again and route again.
