# Replay and audit the Jev routing pilot

Run these examples from a checkout with Python 3.11 or later. The records and
costs are synthetic. The commands use local files and require no credentials,
Paseo session or TypeSafe request. See the [illustrated walkthrough](manual.pdf)
and its [editable source](manual.json).

For the separate coordinator study, see [coordinator selection](coordinator-selection.md).

## Replay a decision

```sh
python3 -B -m skills.sdlc.scripts.route_assignment docs/guides/jev-routing/replay-pass.json --replay
python3 -B -m skills.sdlc.scripts.route_assignment docs/guides/jev-routing/replay-hold.json --replay
```

The first command exits `0` and prints the model and effort from the replayed
decision. The second prints `null` and exits `1` because the fixed pool has no
pair that meets the risk and depth floors. Keep a hold on the assignment until
the requirements and eligible pool can support it. Replay checks the record's
binding and decision against its saved task and typed response. It does not
establish current eligibility. See the [pilot skill](../../../skills/jev-routing/SKILL.md#resolve-eligible-pairs)
for the fresh catalog requirement on grouped preflight and approved live sends.

## Decide who fills a planning stage

```sh
python3 -B -m skills.sdlc.scripts.route_assignment docs/guides/jev-routing/coordinator-plan.json --replay --coordinator claude/claude-opus-5-5 high
python3 -B -m skills.sdlc.scripts.route_assignment docs/guides/jev-routing/coordinator-plan.json --replay --coordinator codex/gpt-6.3-astra low
python3 -B -m skills.sdlc.scripts.route_assignment docs/guides/jev-routing/coordinator-plan.json --replay --coordinator antigravity/gemini-4-neon low
```

The synthetic plan record needs group 3 and holds a recommendation. All three
commands exit `0` and print one JSON object with the same `floor` of `3` and the
same recommendation, `codex/gpt-6.2-sol` at `high`. The first prints
`"action": "direct"` with `"coordinator_tier": 4`: this coordinator fills the
role. The other two print `"action": "delegate"` with `"coordinator_tier": 2`:
dispatch the recommended pair. The
[coordinator rule](../../../skills/sdlc/references/assignment-routing.md#coordinator-filled-planner-and-researcher-stages)
defines the decision order, `hold`, the refusals, the exception for a routing
failure and the live `run_node` entry, which reads the coordinator's model and
effort from its running session.

## Audit a synthetic cohort

```sh
python3 -B -m skills.sdlc.scripts.task_outcomes skills/sdlc/references/execution-report-example/snapshot
```

Under `synthetic`, look for two tasks and five attempts, including a failed
attempt and its retry. There is one accepted task and one rejected task.
`missing_cost` is `2` and `recorded_per_accepted_usd` is `null`. The missing
costs keep this cohort from supporting a cost-per-accepted-task comparison.

For other snapshots, follow the [whole-task accounting contract](../../../skills/sdlc/references/execution-records.md#audit-whole-tasks).
Use the original tasks, retries, reviews and evaluations. Keep real records
private and compare only matched cohorts with complete cost coverage.

## Rebuild the walkthrough

The captures show actual local commands and their synthetic results. Use the
[screenshot manual tools](../../../skills/screenshot-manual/SKILL.md#build-and-verify)
to rebuild from `manual.json` and inspect each rendered page after changes.
