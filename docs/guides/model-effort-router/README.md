# Model & Effort Router

Use the [router](../../../scripts/model_effort_router.py) for a shadow comparison before assigning a task or a whole issue. It recommends a supported combination or abstains. It never launches an agent, changes a profile or selects roles, skills or reviewers. Existing [Paseo quota selection](../paseo-builder-quota.md) and SDLC continue independently. Run these commands from the repository root with Python 3.11 and the standard library.

For operational routing use [the SDLC assignment procedure](../../../skills/sdlc/references/assignment-routing.md).
It checks readiness and independent reviewer eligibility before comparing pairs.
Follow the [routing principle](../../../skills/sdlc/references/assignment-routing.md#routing-principle)
and use the [grouped pilot](../../../skills/jev-routing/SKILL.md) for role-specific three-axis trials.
The [pilot CLI guide](../jev-routing/README.md) shows grouped replay, a hold and whole-task auditing.
This guide describes the standalone comparison and historical replay interface.

## Try a synthetic decision offline

```sh
example=docs/guides/model-effort-router
python3 -m scripts.model_effort_router "$example/task.json" --replay "$example/replay.json"
```

The [task](task.json) and [replay](replay.json) contain synthetic evidence and simulated Jev answers. The output is `{"model": "example/beta", "effort": "high"}`. Both candidates fit. Alpha succeeded on 94 of 100 assignments and Beta on 93. At a one percentage point margin, Beta has a lower total cost per success (100/93 versus 140/94 credits). Add `--gap-pp 0` to select Alpha instead. Offline replay never contacts a provider.

A recommendation exits 0. Abstention prints JSON `null` and exits 1. Invalid command syntax exits 2. Continue the existing workflow on abstention. A live comparison defaults to zero margin. Replay defaults to the recorded margin. The example's one-point gap illustrates a sensitivity test. It does not establish statistical equivalence.

## Prepare one comparable group

Supply a short approved `summary`, a nonempty list of observable `checks`, a `scope` of `task` or `issue` and ordered `candidates`. Include relevant constraints in the summary. The caller enforces pins, available tools, host support, authorization and quota before comparison. Skip fixed decisions. Exclude manual-only models unless explicitly requested. Preserve the caller's preferred order for ties.

| Candidate fields | Meaning |
| --- | --- |
| `model`, `effort` | Exact provider/model and supported thinking ID. List each combination once. |
| `capabilities` | Optional approved facts about this combination's relevant abilities and limits. |
| `scope`, `cohort` | Same scope and workload under the same harness, test, timeout and retry conditions. Give the cohort a descriptive, shareable label. |
| `source`, `revision`, `unit` | One evidence snapshot and cost basis across the comparison. |
| `assigned`, `accepted`, `total` | Complete observed counts and aggregate cost, including failed attempts, verification, fixes and transfers. Attribute them once to the starting decision. |

Use matched local outcomes when available. Keep censored observations out of completed cohorts. Never assume a recommendation succeeded. Compare issue-level outcomes on complete issues separately. An API dollar estimate cannot establish subscription consumption. A quota percentage cannot establish cost.

The router ranks only matching combinations with at least one success. It keeps those within the inclusive margin of the highest acceptance rate, then minimizes total cost divided by accepted count. Higher success breaks cost ties, followed by input order. Missing or inconsistent input fails closed. The caller must check comparability behind matching labels, sample size and freshness. Compare against the incumbent on held-out paired tasks before using a new recommendation for dispatch.

## Evaluate a new model from a public benchmark

The [SWE-bench adapter](../../../scripts/swebench_evidence.py) reads a local [leaderboard snapshot](https://github.com/SWE-bench/swe-bench.github.io/blob/193160a463a435d05cf44a1fa9dc5eac832113c3/data/leaderboards.json). It discovers Verified mini-SWE-agent runs without a fixed model list. Download a reviewed snapshot separately. Keep the raw file in ignored local storage.

```sh
python3 -m scripts.swebench_evidence .local/leaderboards.json
python3 -m scripts.swebench_evidence .local/leaderboards.json \
  --mapping .local/mapping.json > .local/comparison.json
```

For the mapping, start with the example task. Replace its candidates with entries like the following, one for each approved provider binding in preference order. Copy the exact folder, display name and reported reasoning effort from discovery. Verify the provider's actual model ID separately.

```json
{"model":"example/new-release","effort":"high","folder":"run-id","model_display":"Example New Release"}
```

The adapter checks matching case IDs and harness version, verifies reported totals against individual results and records the snapshot SHA-256. It rejects missing effort, warnings, duplicate runs and incompatible data. Review run dates and settings before comparing. Use the resulting task JSON with the router. Compare an incumbent and a new release on the same external workload even if only the incumbent has local history. Keep those results provisional and separate from local data. Other suites may supply the normalized format directly.

## Optional live shadow evaluation

Only send reviewed, sanitized inputs authorized for TypeSafe. Provide `TYPESAFE_API_KEY` through the caller's environment. The following command explicitly sends a potentially billable [Jev Choice](https://docs.typesafe.ai/primitives/choice) request. Use a fresh private record path.

```sh
python3 -m scripts.model_effort_router .local/comparison.json \
  --send-to-jev --gap-pp 1 --record .local/comparison-record.json
```

One request includes scope, summary, checks, cohort label and an opaque candidate ID per combination with effort, assigned and accepted counts and optional capabilities. No automatic text redaction occurs. Model names, prices, raw logs and observations are excluded from the request fields. Do not embed private information in free text. Jev sees one question per candidate. The router abstains on an unknown choice, confidence below the provisional 0.7 threshold, missing or invalid answers, timeout or missing key. [Confidence](https://docs.typesafe.ai/confidence) describes the classifier's decision. Observed success comes from the evidence.

To change the question, its options or the threshold, follow [typesafe-ai](../../../skills/typesafe-ai/SKILL.md) and the live documentation it names; send a live test request only after the maintainer approves a budget and the data sent.

A measured call may incur charges even when its answer is uncertain. Uncertain or malformed responses leave no replay file. Include those calls in private attempt counts when computing abstention rates.

Use `--observed PATH` with `--record` to store a separately measured result such as `{"model":"example/alpha","effort":"medium","accepted":false}`. A pending result uses `null` for acceptance. Without an observation the record stores `null`. Records include classifier results, policy version, source revision, margin, recommendation and an input digest. They are private and created exclusively with mode 0600. Protect them along with the original task. Only replay trusted files. The digest detects input changes, not tampering with the answers.

```sh
python3 -m scripts.model_effort_router .local/comparison.json \
  --replay .local/comparison-record.json
python3 -m unittest discover -s tests -p 'test_model_effort_router.py'
```

Changing the task, evidence, order or question payload requires new answers. Retain the existing dispatcher as the control. This standalone tool does not install a scheduler, synchronize storage or change any execution policy.

## Live Paseo catalog

The optional [catalog adapter](../../../scripts/paseo_pair_catalog.py) uses the
local Paseo CLI. Each approved model ID sets a minimum release for its launcher
and family. For example, a private configuration might contain

```json
{
  "workers": [
    {"model": "codex/gpt-6.2-sol", "modeCeiling": "full-access", "explicitBuilderOnly": true},
    {"model": "codex/gpt-6.1-terra", "modeCeiling": "full-access"},
    {"model": "codex/gpt-6-luna", "modeCeiling": "full-access"},
    {"model": "claude/claude-haiku-5-5", "modeCeiling": "bypassPermissions"},
    {"model": "antigravity/gemini-4-hydrogen", "modeCeiling": "full-access"}
  ],
  "reviewOnly": [{"model": "codex/gpt-6.3-astra", "modeCeiling": "full-access"}]
}
```

Grouped admission requires `modeCeiling` on each entry. Use `bypassPermissions`
for native Claude (`claude/`) and `full-access` for Codex (`codex/`) and
Antigravity (`antigravity/`). The optional boolean `explicitBuilderOnly` defaults
to `false`. Set it to `true` to exclude the entry from automatic build, plan and
investigation pools. Review and design-review can still use the entry when it
meets their provider independence and other eligibility rules. The `reviewOnly`
list reserves its entries for those two review roles in automatic routing.
After catalog admission, verify the actual provider, model, effort and
permission mode on the launched session before it starts work.

```sh
python3 -m scripts.paseo_pair_catalog .local/candidates.json
python3 -m scripts.paseo_pair_catalog .local/candidates.json --review
```

Resolve numerically within each family. Sol 6.2 supersedes Sol 6.1 while Luna
6 remains independent. Only canonical numeric releases and their advertised
efforts qualify. A missing latest effort cannot bring back an older release.
Refresh the configured floors when adopting releases to guard against later
catalog rollbacks. Review new naming schemes and quota windows before use.
A shared pool can appear on several rows. Never add those percentages.

The list includes unavailable rows to explain exclusions. For legacy routing, a
host wrapper can pass `validate_live=lambda task: paseo_pair_catalog.validate(config, task)` to
`route_assignment.main`. This checks the prepared input on both validation and
send. Unknown or exhausted quota blocks a fresh recommendation through that
wrapper. Rebuild the shortlist with other eligible pairs. The standalone
comparison and historical replay do not query Paseo. The host must still
verify authorization, actual provider, model and effective effort at launch.

## Why compare complete pairs

Evidence reviewed 2026-12-13. [Anthropic's Sonnet 5.5 charts](https://www.anthropic.com/claude-sonnet-5-5)
show task-dependent rankings. Entries are score and USD per task, or per
attempt for Terminal-Bench.

| Suite | Opus 5.5 medium | Sonnet 5.5 xhigh |
| --- | ---: | ---: |
| FrontierCode v1.1 main | 54.6% / $0.8021 | 52.1% / $1.5881 |
| Terminal-Bench 4.0 | 57.6% / $2.9365 | 61.5% / $5.298 |
| CursorBench 4.0 | 52.5% / $2.91 | 53.1% / $3.88 |

On Terminal-Bench, Opus high scored 64.2% at $3.8843. Choosing one effort
first would hide that option. These are vendor observations. Preserve suite,
harness, effort and cost unit when using them for provisional suitability.
Do not convert rounded scores to acceptance counts or infer subscription usage.
Measure accepted work including retries and review on comparable local tasks.

[R2-Router](https://arxiv.org/abs/2602.02823) jointly selects models and token
budgets, an analogous but distinct control. [Effort-level research](https://arxiv.org/abs/2610.34491)
reports non-monotonic results for individual tasks. [OpenRouter](https://openrouter.ai/docs/guides/routing/routers/jev-router)
provides a model and effort routing precedent. None establishes the best pair
for a particular repository.

A [Claude Code comparison on 24 PR tasks](https://www.reddit.com/r/ClaudeCode/comments/1ux74x4/i_ran_sonnet_5_vs_opus_48_head_to_head_on_24/)
reported cost reversals across efforts for Sonnet 5 and Opus 4.8. One trial per
combination and automated judging limit transfer. [Other practitioners](https://www.reddit.com/r/ClaudeCode/comments/1xqeclr/has_anyone_measured_which_model_and_effort_level/)
discuss escalation and the difficulty of comparing different tasks. Community
validation remains provisional. No global effort or family ranking follows.
