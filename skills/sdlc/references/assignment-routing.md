# Route a verified assignment

The coordinator determines the work and eligible providers. Jev chooses only
a model and effort, and, for a [retry decision](#retry-decisions), whether a
correction continues. The coordinator controls dispatch, permissions and retries.
Use the installed SDLC scripts or the matching source revision.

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

The projection sends the work kind, scope, summary, checks, anonymous candidate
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
`--replay`, as above. `--check` refuses a file with other keys or facts that
are not exactly the helper's output structure: `decision: "BLOCKED"`, a known
stage name, consistent counts and rounds. Validation happens before anything
is sent or written. The live catalog callback is not called, because the file
has no candidates.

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
