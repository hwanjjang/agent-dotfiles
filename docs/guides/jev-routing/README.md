# Replay and audit the Jev routing pilot

Run these examples from a checkout with Python 3.11 or later. The records and
costs are synthetic. The commands use local files and require no credentials,
Paseo session or TypeSafe request. See the [illustrated walkthrough](manual.pdf)
and its [editable source](manual.json).

For the separate coordinator study, see [coordinator selection](coordinator-selection.md).

See the [Claude 5.6 node evaluation](../../evidence/claude-5-6-node-evaluation-2026-12-23.md) for the measured evidence and rating decision.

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
python3 -B -m skills.sdlc.scripts.route_assignment docs/guides/jev-routing/coordinator-plan.json --replay --coordinator claude/claude-opus-5-6 high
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

## Try six-tier routing

To prepare a fresh task on an approved host, pass `--six-tier` with a
candidate-free brief. For example, a host that verified an unresolved execution
at tier 4 and cleared the existing retry gates can prepare one exact tier-5
route:

```sh
python3 -B -m scripts.assignment_pool "$CONFIG" plan --six-tier --unresolved-tier 4 --task "$BRIEF" > "$TASK"
python3 -B -m skills.sdlc.scripts.route_assignment "$TASK" --catalog "$CONFIG" --check
```

Both commands refresh the host catalog. For ordinary work omit the modifier.
At the requested upper tier, the pool puts eligible Astra pairs first and
keeps eligible Fable pairs at the same tier. A build retry also needs the
verified provider of all retained authored changes. For example, keep an
Anthropic build on Anthropic at tier 6:

```sh
python3 -B -m scripts.assignment_pool "$CONFIG" build --six-tier --unresolved-tier 5 --builder-provider anthropic --task "$BRIEF" > "$TASK"
```

Use `--builder-provider none` only for a verified clean retry. A mixed or
unknown provider, or insufficient capacity from the declared provider,
puts the build on hold.

For an isolated benchmark, use `--evaluation-tier 5` or `--evaluation-tier 6`.
Add `--evaluation-model astra` or `--evaluation-model fable` to require an
eligible pair for that release. For example, pin Fable at `max`:

```sh
python3 -B -m scripts.assignment_pool "$CONFIG" plan --six-tier --evaluation-tier 6 --evaluation-model fable --task "$BRIEF" > "$TASK"
```

A task file requires a matching brief for its role. Inspect the audit without
`--task` to see each excluded pair and its reason. Check a prepared task
against fresh inventory before dispatch. Hold if the pin or retained
provider has lost capacity.

See the [six-tier contract](../../../skills/sdlc/references/assignment-routing.md#opt-in-to-six-tier-routing)
for the eligible pairs and escalation stops. Omit `--six-tier` to use the
default four-tier pool.

Try the synthetic retry offline with its recorded typed response:

```sh
RECORD=docs/guides/jev-routing/six-tier-retry.json
python3 -B -m skills.sdlc.scripts.route_assignment "$RECORD" --replay --coordinator codex/gpt-6.2-sol high
python3 -B -m skills.sdlc.scripts.route_assignment "$RECORD" --replay --coordinator codex/gpt-6.2-sol xhigh
```

Both routes use effective floor `5` and recommend Astra 6.3 at `xhigh`.
The tier-4 coordinator delegates. The tier-5 coordinator fills the plan
directly. Replay the pinned synthetic evaluation with a coordinator that has
the same pair:

```sh
RECORD=docs/guides/jev-routing/six-tier-evaluation.json
python3 -B -m skills.sdlc.scripts.route_assignment "$RECORD" --replay --coordinator antigravity/claude-fable-5-2 max
```

This prints `"action": "delegate"` with floor `6` and the pinned Fable pair.
The separate benchmark always delegates. Keep the producing revision with
records that use either new control.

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

The captures show actual local commands and their synthetic results. The
six-tier captures render CLI output in a browser. The upper-tier build example
uses a local substitute for Paseo inventory, including a Codex Astra and an
Antigravity Fable. Use the
[screenshot manual tools](../../../skills/screenshot-manual/SKILL.md#build-and-verify)
to rebuild from `manual.json` and inspect each rendered page after changes.
