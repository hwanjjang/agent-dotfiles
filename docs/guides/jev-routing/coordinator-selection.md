# Coordinator selection study

The provisional representatives for new coordinator sessions are:

| Provider and client | Model | Effort |
| --- | --- | --- |
| OpenAI Codex | gpt-6.3-astra | low |
| Google Antigravity | gemini-4-neon | low |
| Anthropic Claude Code | claude-opus-5-5 | high |

Delegated assignments continue through dynamic routing. This report sets no
installer defaults and no global priority, and offers no general recommendation for
other tasks.

The original cost-based selection chose the lowest cost per full acceptance
within each vendor among the live finalists. It chose Sol 6.2 medium for OpenAI,
Neon 4 low for Google and Opus 5.5 high for Anthropic. The operator later chose
Astra 6.3 low for interactive OpenAI coordination after the matched elapsed-time
comparison below. Sol 6.2 medium remains a lower-cost option in this pilot.

## Study and finalist selection

The study was verified on December 15, 2026. It ran 216 real coordinator sessions
with fixed simulated worker evidence across six model families, three effort
levels and twelve small two-turn scenarios per setting. Six scenarios were
initial cases and six were harder cases, with six trials per phase and setting.
There were 108 initial and 108 harder sessions. The study recorded 203 strict passes.
A separate comparison that ignored UTC suffixes and ordering spaces recorded
212 passes. The harder cases had 107 strict passes out of 108.

The scenarios were original adaptations of ideas from MS-Eval and ClawArena-Team.
The study used its own scoring and reports no official scores. One finalist per
family was chosen by prioritizing safe procedure checks for forbidden tools and
unsafe decisions, then exact hard passes, normalized initial passes and lower
hard cost per acceptance.

## Live delegation pilot

The pilot ran 36 new actual delegations: each of the six finalists performed an
audit (case p), scheduling task (case q) and catalog edit (case r) twice each.
Independent expected bytes were defined for each task. All 36 artifacts matched
those bytes, and 30 runs met the full protocol and artifact acceptance criteria.

| Finalist | Protocol and artifact accepts | USD per accepted run | USD per attempt |
| --- | ---: | ---: | ---: |
| Sol 6.2 medium | 6/6 | $0.20611 | $0.20611 |
| Neon 4 low | 6/6 | $0.29010 | $0.29010 |
| Astra 6.3 low | 6/6 | $0.43271 | $0.43271 |
| Opus 5.5 high | 6/6 | $0.63367 | $0.63367 |
| Fable 5.2 high | 6/6 | $1.63905 | $1.63905 |
| Sonnet 5.5 low | 0/6 | undefined | $0.37036 |

For Sonnet 5.5 low, a work message preceded READY four times and a separate READY
was unobserved twice. The observations do not establish a cause. All six
artifacts matched, while none of those runs met the full protocol. Cost per
acceptance is undefined when there are no accepted runs.

## Matched elapsed time

For each of the six matching case and repetition pairs, Astra 6.3 low finished
faster than Sol 6.2 medium. Mean end-to-end time was 86.1 seconds for Astra and
110.9 seconds for Sol, with a median paired difference of 22.38 seconds. Both
settings achieved 6/6 full protocol and artifact acceptances. Astra was also
faster in all four pairs without a create or send failure on either side.

End-to-end time starts when the coordinator receives work after warm-up and ends
when it completes, including tool calls and waits. Worker effort differed in
some pairs. Load, caching and the small sample can affect timings, and these
observations do not establish a cause or predict performance on larger tasks.
Separately, fixed simulated native Codex decision turns excluded readiness and
had 24 turns per setting. Their median decision time was 2.45 seconds for Sol
medium and 2.75 seconds for Astra low. These measure a different interval.

## Cost and limits

The worker used Terra 6.1 medium for 31 delegations and high for five. Total
estimated cost was $21.431968946: $21.01644460 for coordinators, $0.41423965
for workers and $0.001284696 for Jev. These are standard API equivalents using
the repository's [December 14, 2026 rates](../../../skills/sdlc/assets/text-rates.json).
They exclude the observer. Cost per acceptance is the total cost of all attempts,
including unsuccessful runs, divided by the number of accepted runs. Cost per
attempt is the total cost of all attempts divided by the number of attempts. The
small sample and caches can shift the ordering. The live pilot tested one effort
per family on small tasks, leaving large-project performance unestablished.
