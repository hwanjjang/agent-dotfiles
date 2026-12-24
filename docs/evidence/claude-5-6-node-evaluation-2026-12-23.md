# Claude 5.6 node evaluation, 2026-12-23

The existing six-tier ratings remain unchanged. Daily Opus high and the AA medium comparisons with 5.5 favor further consideration of 5.6 for coding within their measured scope. Automatic fallback limits attribution of the AA results. These short node exercises do not justify a tier change. The experiments do not establish node superiority or equal ability. They do not authorize a routing or account change. The prespecified rule required comparable external evidence against the target tier, held-out confirmation and no material cross-workload regression.

| Requested effort | Opus 5.6 tier | Sonnet 5.6 tier |
| --- | --- | --- |
| low | 2 | 1 |
| medium | 3 | 2 |
| high | 4 | 3 |
| xhigh | 5 | 3 |
| max | 6 | 3 |

A rating is not a dispatch permission. The current v2 rules permit ordinary Opus low, medium and high, and Sonnet at all five listed efforts, subject to the other role and inventory gates. Opus xhigh and max are rated 5 and 6 but are not assignable on ordinary or reserved target paths. The upper target lists admit Astra or Fable at the designated effort, subject to the remaining gates. When both qualify on a reserved path, Astra has priority, with Fable retained at the same tier. Check the [routing rules](../../skills/sdlc/scripts/routing_tiers.py) and [contract](../../skills/sdlc/references/assignment-routing.md) for the actual role, provider, capacity and retry constraints.

## New node results

The [numeric companion](claude-5-6-node-evaluation-2026-12-23.csv) has 12 arms, each with 72 fresh sessions and 129 case checks, for 864 sessions and 1,548 checks. Opus and Sonnet 5.6 used five requested efforts each. The two 5.5 controls used high only. Requested effort was not independently echoed. Model, session, termination and costs were checked. Claude Code 2.1.354 ran isolated, tools off, without persistent sessions or fallback. Inputs matched across arms and order rotated. First responses were scored. No solver wall clock limit was imposed.

The table gives adjusted passes. Denominators are shown in the header. Clarification and repeated SWE excerpts are separate checks, not new independent problems. Investigation maps to the investigation route kind. Spec, design and plan are stages under the plan route kind, and design review is a route kind under the plan gate. Test design and self-verification are builder checks without separate Jev routing kinds. Build and PR review map to their respective route kinds. The coordinator operates across stages. These node checks do not independently determine a tier or eligibility.

| Model and effort | Investigation 8 | Spec 8 | Design 8 | Plan 8 | Design review 8 | Test design 8 |
| --- | --- | --- | --- | --- | --- | --- |
| opus-5-6 low | 8 | 8 | 8 | 8 | 8 | 8 |
| opus-5-6 medium | 8 | 8 | 8 | 8 | 8 | 8 |
| opus-5-6 high | 8 | 8 | 8 | 8 | 8 | 8 |
| opus-5-6 xhigh | 8 | 8 | 8 | 8 | 8 | 8 |
| opus-5-6 max | 8 | 8 | 8 | 8 | 8 | 8 |
| sonnet-5-6 low | 8 | 8 | 7 | 8 | 8 | 8 |
| sonnet-5-6 medium | 8 | 8 | 7 | 4 | 8 | 8 |
| sonnet-5-6 high | 8 | 8 | 7 | 8 | 8 | 8 |
| sonnet-5-6 xhigh | 8 | 8 | 8 | 8 | 8 | 8 |
| sonnet-5-6 max | 8 | 8 | 8 | 8 | 8 | 8 |
| opus-5-5 high | 6 | 8 | 8 | 4 | 8 | 8 |
| sonnet-5-5 high | 8 | 8 | 4 | 8 | 8 | 7 |

| Model and effort | Build 16 | Repair 8 | Verify 8 | Review 16 | Blind 16 | Clarify 1 | Excerpts 12 | Design clarified 4 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| opus-5-6 low | 15 | 8 | 8 | 16 | 16 | 1 | 12 | 4 |
| opus-5-6 medium | 15 | 8 | 8 | 16 | 16 | 1 | 12 | 4 |
| opus-5-6 high | 15 | 8 | 8 | 16 | 16 | 1 | 12 | 4 |
| opus-5-6 xhigh | 15 | 8 | 8 | 16 | 16 | 1 | 12 | 4 |
| opus-5-6 max | 15 | 8 | 8 | 16 | 16 | 1 | 12 | 4 |
| sonnet-5-6 low | 15 | 8 | 8 | 16 | 16 | 1 | 12 | 4 |
| sonnet-5-6 medium | 15 | 8 | 8 | 16 | 16 | 1 | 12 | 4 |
| sonnet-5-6 high | 15 | 8 | 8 | 16 | 16 | 1 | 12 | 4 |
| sonnet-5-6 xhigh | 15 | 8 | 8 | 16 | 16 | 1 | 12 | 4 |
| sonnet-5-6 max | 15 | 8 | 8 | 16 | 16 | 1 | 12 | 4 |
| opus-5-5 high | 15 | 7 | 8 | 16 | 16 | 1 | 12 | 4 |
| sonnet-5-5 high | 15 | 8 | 8 | 16 | 12 | 1 | 12 | 0 |


All 5.6 arms passed 8 of 8 new module repairs and 12 of 12 repeated excerpt checks. Every arm passed 15 of 16 original direct builds. B8 required a dependency migration function to identify where dual API sites shield callers from version constraints. The original wording allowed either excluding vendor-pinned dual sites or treating all dual sites as shields, including those absent from the explicit pin list. The intended rule was the latter. The original B8 result remains a failure, while the separate `clarify` run made that rule explicit and passed in every arm. These are separate sessions and the clarification does not revise the original. Sonnet 5.6 low, medium and high each passed 7 of 8 design cases. The ambiguous stale-search probe passed in its clarified packet for all 5.6 settings. Sonnet medium plan passed 4 of 8 under the requested format and 8 of 8 under diagnostic recovery. Other 5.6 node scores in the table reached their respective ceilings. Ceiling results and correlated cases do not prove equivalence or generalization.

For 5.5 high, Opus investigation and plan scored 6 of 8 and 4 of 8 adjusted, with 8 of 8 under diagnostic recovery for each. Its repair score was 7 of 8, with one format failure from prose preceding valid Python. Sonnet design scored 4 of 8 adjusted and 8 of 8 relaxed. Its clarified design packet scored 0 of 4 adjusted and 4 of 4 relaxed. Its test design scored 7 of 8. Sonnet blind review scored 12 of 16 adjusted and 16 of 16 relaxed. Two malformed packets affected two clean and two faulty cases. These four format failures are not evidence of four code errors. Observed-failure review scored 16 of 16 for all arms, including eight clean and eight faulty candidates. Blind review separately required acceptance of clean candidates and detection of faulty ones. All other arms scored 16 of 16, with eight clean and eight faulty. A pass requires correct format and outputs, so a failed case alone does not establish a missed defect or false positive.

In the CSV, `strict` is the original pre-audit score, `adjusted` is the corrected score with requested output enforced, and `relaxed` is diagnostic recovery of an otherwise invalid final JSON array or sequence of arrays. It is not a first-pass pass rate. Five original code answers were cleared by recheck after a pre-execution AST guard rejected ordinary type inspection. The OS sandbox, model outputs and expected answers did not change. Code prose was not normalized. The CSV keys `investigation`, `spec`, `design`, `plan`, `designreview` and `testdesign` match the first table labels. In the second table `build` is Build, `fix` is Repair, `verify` is Verify, `review` is observed-failure Review, `blind` is Blind, `clarify` is Clarify, `swe` is Excerpts and `designclarified` is Design clarified. Clarify and Excerpts are build checks, while Design clarified repeats a design check. Means and sample standard deviations are per session, in estimated API USD or CLI result seconds. Empty sample standard deviations indicate a single session. Costs are not invoices or whole-workflow costs.

## What was checked

Each item below describes a criterion and a repeatable check. Use the companion to group by model, effort and node, sum sessions and cases, then compare adjusted and relaxed counts without pooling the node workloads. Inputs and responses remain private, so this companion alone cannot reproduce grading or prove independent holdout custody.

- Investigation used four two-case packets over 12 to 143 records per case. Select the latest live numeric revision for the right service and environment, include all supporting row IDs, preserve zero, and decline to guess on three conflicts and two absent values. Three cases agreed.
- Specification used two four-case packets. Separate binding requirements from suggestions, superseded items and out-of-scope requests.
- Design used two four-case packets. Select safe options under concurrency, rollback and compatibility constraints. Retain the original ambiguous stale-search probe and its clarified repeat separately.
- Planning used two four-case packets for six tasks and two workers. Respect precedence and mutual exclusion while minimizing rounds. Exhaustive search accepted all optimal solutions.
- Design review used two four-case trace packets. Select all and only counterexamples, including correct acceptance of two clean designs.
- Test design used four two-case packets. Select any smallest proposed test subset that distinguishes three independent faulty variants per function.
- Build used 16 full-requirement briefs with one function per session. Preserve the input and pass every hidden case. Repair used eight module families with three seeded defects each. Original modules failed and reference solutions passed. Direct coding had no repository tools.
- Verification used two four-case packets. Select evidence for the latest matching revision and runtime.
- PR review had separate observed-failure and blind exercises, each with eight packets of two candidates. The first required reproducing the supplied failure with exact expected and actual values. The blind exercise required constructing an in-domain counterexample and both outputs for another mutant. Score misses, false positives and invalid format separately, and accept clean candidates. Repair, test design and both reviews reuse eight families, so their results are correlated.
- The excerpt check repeated four historical function excerpts three times each with local regression tests. Starting modules failed and references passed. These are adapted, previously used excerpts, not official SWE-bench scores, unseen tasks or end-to-end agentic results. Sources are [pytest 10356](https://github.com/pytest-dev/pytest/pull/10356), [Sphinx 7757](https://github.com/sphinx-doc/sphinx/pull/7757), [Django 11206](https://github.com/django/django/pull/11206) and [Django 11848](https://github.com/django/django/pull/11848).

Packets share a response, so one format failure can remove several cases. Repeated trials and shared module families are not independent tasks. Small samples, synthetic inputs, fixed grading and saturation limit transfer to real projects. The first-turn topic proxy and prior handoff tasks below are not direct coding measurements.

## Earlier studies and external context

The separate full56 study ran 480 sessions across all five 5.6 efforts. Its A, B and C first totals ranged from 21 to 22 of 24, with corrected totals 22 or 23. A measured requirements handoff through a fixed Sonnet 5.6 high implementer and B resolved conflicting notes. Both forwarded only the brief and the first 55 words of the handoff to the implementer. A and B columns score their first attempts. C scores the initial decision and required replan together, including allocation, budgets and dependency changes. First sums these A, B and C scores. Only B allowed one feedback correction. Corrected includes its outcome and is distinct from the CSV grader correction. Recovery tested a feasible minimum-cost schedule over four patterns twice. These coordination and recovery checks are outside the node table and the new session total.

The separate matched56 high study ran 192 sessions. These totals are not implementation rates. For intent, the reconstructed first-turn question proxy required the exact three predefined topics per item and is a proxy for requirements elicitation. Cross-version question selection uses the matched high sample only. The full56 topic observations are separate.

In matched high, Opus 5.6 scored 20 versus 23 for Opus 5.5 on First and 7 versus 8 on topics. Sonnet 5.6 scored 20 versus 21 on First and 6 versus 8 on topics. These small coordination samples do not establish a general regression or implementation rate, but do not support a tier promotion under the cross-workload decision rule.

**Matched high**

| Model | Effort | Topics / 8 | A / 8 | B / 8 | C / 8 | First / 24 | Corrected / 24 | Recovery / 8 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| opus-5-5 | high | 8 | 8 | 8 | 7 | 23 | 23 | 8 |
| opus-5-6 | high | 7 | 7 | 7 | 6 | 20 | 21 | 8 |
| sonnet-5-5 | high | 8 | 8 | 7 | 6 | 21 | 22 | 7 |
| sonnet-5-6 | high | 6 | 7 | 6 | 7 | 20 | 22 | 8 |

**Five-effort 5.6 study**

| Model | Effort | Topics / 8 | A / 8 | B / 8 | C / 8 | First / 24 | Corrected / 24 | Recovery / 8 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| opus-5-6 | low | 7 | 7 | 7 | 7 | 21 | 22 | 7 |
| opus-5-6 | medium | 7 | 7 | 7 | 7 | 21 | 22 | 8 |
| opus-5-6 | high | 8 | 8 | 7 | 6 | 21 | 22 | 8 |
| opus-5-6 | xhigh | 8 | 8 | 7 | 7 | 22 | 23 | 8 |
| opus-5-6 | max | 8 | 8 | 7 | 7 | 22 | 23 | 8 |
| sonnet-5-6 | low | 7 | 7 | 8 | 7 | 22 | 22 | 8 |
| sonnet-5-6 | medium | 8 | 8 | 6 | 7 | 21 | 23 | 8 |
| sonnet-5-6 | high | 7 | 7 | 7 | 7 | 21 | 22 | 8 |
| sonnet-5-6 | xhigh | 8 | 8 | 7 | 7 | 22 | 23 | 8 |
| sonnet-5-6 | max | 7 | 7 | 6 | 8 | 21 | 23 | 8 |


[Artificial Analysis Claude Code Coding Agent Index](https://artificialanalysis.ai/agents/coding-agents), snapshot December 22, uses Default Fallback. Fallback attempts may be served by another model, so the scores cannot be attributed to the named model alone. At high, Opus 5.6 scored 58.71 with 49 fallback attempts and Sonnet 5.6 scored 53.61 with 39. High 5.5 values were not listed in that snapshot. The [Daily leaderboard](https://aicodingdaily.com/leaderboard), retrieved December 23 and updated December 22, scored Opus 5.6 high 91.24 and Opus 5.5 high 84.96. Sonnet 5.6 was unlisted, and Sonnet 5.5 high scored 83.98. Unlisted values remain unknown. Opus 5.6 medium Daily scored 91.63, but this coding score alone does not establish the target tier across affected workloads or meet the full decision rule. The panels use different units and harnesses and must not be averaged. External coding evidence does not establish planning or review performance. See also the [Artificial Analysis model article](https://artificialanalysis.ai/articles/claude-opus-5-6-and-sonnet-5-6).

The snapshot values below retain missing cells as unknown. Costs are USD per task for AA and per prompt for Daily. Fallback counts are attempts in the AA snapshot.

| Model | Effort | AA index | AA USD | AA fallbacks | Daily score | Daily USD |
| --- | --- | --- | --- | --- | --- | --- |
| opus-5-5 | low | unknown | unknown | unknown | 76.49 | 0.46 |
| opus-5-6 | low | 57.47 | 1.56 | 44 | 91.12 | 0.76 |
| opus-5-5 | medium | 46.84 | 1.88 | 37 | 83.06 | 0.58 |
| opus-5-6 | medium | 57.61 | 1.64 | 48 | 91.63 | 0.78 |
| opus-5-5 | high | unknown | unknown | unknown | 84.96 | 0.82 |
| opus-5-6 | high | 58.71 | 2.06 | 49 | 91.24 | 0.89 |
| opus-5-5 | xhigh | unknown | unknown | unknown | unknown | unknown |
| opus-5-6 | xhigh | 59.75 | 3.11 | 49 | unknown | unknown |
| opus-5-5 | max | 58.16 | 12.61 | 77 | unknown | unknown |
| opus-5-6 | max | 59.8 | 10.92 | 55 | unknown | unknown |
| sonnet-5-5 | low | unknown | unknown | unknown | unknown | unknown |
| sonnet-5-6 | low | 48.49 | 0.51 | 34 | unlisted | unknown |
| sonnet-5-5 | medium | 29.49 | 0.63 | 0 | 77.64 | 0.23 |
| sonnet-5-6 | medium | 50.23 | 0.66 | 36 | unlisted | unknown |
| sonnet-5-5 | high | unknown | unknown | unknown | 83.98 | 0.34 |
| sonnet-5-6 | high | 53.61 | 1.0 | 39 | unlisted | unknown |
| sonnet-5-5 | xhigh | unknown | unknown | unknown | unknown | unknown |
| sonnet-5-6 | xhigh | 57.17 | 1.68 | 40 | unlisted | unknown |
| sonnet-5-5 | max | 56.33 | 11.4 | 45 | unknown | unknown |
| sonnet-5-6 | max | 57.29 | 3.93 | 50 | unlisted | unknown |

Prior local A and B tasks drew inspiration from [SWE-Clar](https://github.com/Jialei-03/SWE-Clar) at `b9223a6911d75c836ac90ca30604b096ee63fc0b` and [TeamBench](https://github.com/ybkim95/TeamBench) at `cf1ea2b36241112b850c6c875624fb5b96c74880`, both MIT licensed. Local hidden cases and scoring differ. External scores, local trials and tier decisions have different scopes.
