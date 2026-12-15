# TypeSafe agent skill

Adopted: 2026-12-13. Provisional with respect to community validation. This repository
asks TypeSafe's Jev model for judgments when it routes work to a model and effort
([model and effort router](../guides/model-effort-router/README.md)). It had no guidance
on how to write those requests. [typesafe-ai](../../skills/typesafe-ai/SKILL.md) is the
vendor's own skill for building with Jev. Maintainers use it when they change a request
this repository sends to Jev.

## Source and selection

Selected typesafe-ai/skills revision: `302eea662c54bca6730873fe245bec1d69ebc23d` (tag
v0.6.2, 2026-10-23), the latest revision on 2026-12-13. The earlier history is release
v0.5.7 (2026-09-12) and the initial commit (2026-08-24). License: MIT, Copyright (c) 2026
TypeSafe AI.

The package is two files, `skills/typesafe-ai/SKILL.md` and its `LICENSE`, with no
scripts, hooks or runtime. The skill tells the agent to:

- put the decision logic in code as a truth table and ask Jev only for the judgments it
  depends on;
- design the state so that a person shown only that state could answer at a glance;
- write one plain judgment per question with distinct, descriptive option names;
- pair a Choice with a companion Noul for "nothing fits";
- read probabilities rather than `confidence`, starting from 0.7 and 0.3 for a Noul;
- probe the live API only after the user approves, sets a budget and is told what data is
  sent with `TYPESAFE_API_KEY`.

It names the vendor's live documentation as the source of truth for request syntax,
SDKs, limits and current model behavior.

The vendor offers three install paths: a Claude Code plugin (`typesafe@typesafe-ai` from
the `typesafe-ai/skills` marketplace), `npx skills add typesafe-ai/skills --skill
typesafe-ai`, or a manual copy of `skills/typesafe-ai`. Its
[agent skill page](https://docs.typesafe.ai/agent-skill) says to choose one path, because
a stale copy can make an agent invent request fields. It also says to update a manual copy
by replacing the whole directory. This repository vendors a manual copy at a recorded pin
so that the text maintainers read is fixed, reviewable and checked by a test. The upstream
plugin manifest, README and root LICENSE are packaging for the vendor's own paths and are
not copied. Per-file digests are in [provenance](../../skills/typesafe-ai/provenance.json).

The preference order decided nothing: pstack, Matt Pocock's skills and Addy Osmani's
skills have no candidate for this topic.

## Boundary

- The adoption installs nothing on any account and sends no request to TypeSafe.
- It changes no router code, Jev question, option, threshold, state or decision rule.
  The review below records observations only.
- The live documentation stays the source of truth for request syntax and model
  behavior. The skill points to it and does not replace it.
- Where this package is installed, do not also install the vendor's plugin or the
  `npx skills` copy.

## Alternatives (seen 2026-12-13)

| Candidate | What was seen | Reason not adopted |
| --- | --- | --- |
| dbreunig/building-with-jev-skill | A community skill for building with Jev; not read in full. | Not the vendor's source of truth for request syntax. |
| wuyoscar/jev-skill (MIT) | A community skill; not read in full. | Same. |
| aaddrick/building-with-typesafe-jev | States it is unofficial and not endorsed; not read in full. | Same. |
| notque building-with-jev | Its listing recommends the official skill for API shapes; not read in full. | Same, and its own listing points to the official skill. |

None of these was compared against the official skill on a task.

## Community evidence and limits

Searches on 2026-12-13 covered Reddit, Hacker News, X, developer blogs and arXiv. Pages
were read through a fetch agent, with short quotes only. Three pages did not load and are
not used: a Towards Data Science calibration comparison (HTTP 403), an article on The New
Stack (403) and one X post praising the skill (402). No Reddit thread about the skill
was found. Hacker News remarks appeared only secondhand and are not counted. Search-result
summaries are not counted as evidence.

| Source and date | Author and relation | Firsthand? | Findings | Limit |
| --- | --- | --- | --- | --- |
| [Flavio Copes guide](https://flaviocopes.com/jev-coding-agents/), updated 2026-11-04 | Flavio Copes, independent; the page carries sponsor promotions | Not stated; a how-to that relays the vendor docs | About the skill: one Markdown file with no scripts and no request schema, SDK method names or model IDs. Invented request or response fields are a known issue, "usually caused by a stale copy of the skill". Gives a review checklist: questions and thresholds in one file, one call per state, no arithmetic in questions. | No measured quality. |
| [jevaiguide Claude Code page](https://jevaiguide.com/integrations/claude-code/), last checked 2026-09-19 | Unnamed; states it is not affiliated | Not stated | Stale skill copies make the agent invent fields. Code that uses `jev-1.13` instead of a full model ID gets 400 "Unknown model". Says agents "are not good at writing questions". | Checked before Jev 1.14; may be stale on model IDs. |
| [arXiv 2609.33209](https://arxiv.org/abs/2609.33209), 2026-09-27 | Li, He, Li; affiliation not shown on the abstract page | Yes: 160 items and 480 negation pairs, compared with an open model; Jev version not stated | About the model, not the skill. A statement's probability and its negation's miss summing to one by 0.064 on average. Three single-label probabilities sum to 1.14 on average. Violations concentrate where the answer is uncertain. | Abstract only was read. |
| [InfoQ news](https://infoq.com/news/2026/10/typesafe-ai-jev-released), 2026-10-01 | InfoQ, independent | No: relays vendor claims and third-party remarks | About the model, not the skill. One team found it faster than the LLM it replaced. Another rated a general model slightly more accurate on email classification at much higher cost; the method is not stated. A commenter notes it "can still emit a completely wrong valid value". Advises pinning a full model version. | Secondhand. |
| Vendor guidance: [probability routing](https://docs.typesafe.ai/patterns/probability-routing), [companion Noul](https://docs.typesafe.ai/patterns/companion-noul), [confidence routing](https://docs.typesafe.ai/patterns/confidence-routing); undated | TypeSafe, the vendor | Vendor tests | For a Choice, compare `probabilities[choice]` with the threshold; "confidence is calculated from the top probability, so a threshold on it adds nothing". Use a companion Noul above 0.7 together with `probabilities[choice]` above 0.7 before using a Choice. `other` options "fall short" in the vendor's tests. Confidence routing is written for Score answers. | Not independent; undated. |
| [Vendor changelog](https://docs.typesafe.ai/changelog), entry of 2026-10-14 (Jev 1.14) | TypeSafe, the vendor | Release notes | The 1.14 entry lists no change to null options, confidence or option order. | Not independent. |

Assessment: no independent firsthand report about the skill with a stated client, version
and task was found. The two guides agree on one failure, a stale copy that makes the agent
invent fields, and both trace it to the vendor's own page. Independent evidence about the
model is thin and mixed. Nothing gives an accuracy or calibration figure on a task like
model selection or review-round judgment. No community consensus is claimed. The selection
rests on primary-source review: it is the vendor's skill for the vendor's API. Because a
stale copy is the one reported failure, the copy here is pinned and checked by digest.

## First review of this repository's Jev question (2026-12-13)

This repository's Jev requests on `main` at `2d7ce84` were read against the skill and the
live documentation. They are listed as open observations. This adoption does not change
them and proposes no design.

### The per-candidate fit question

[`skills/sdlc/scripts/model_effort_router.py`](../../skills/sdlc/scripts/model_effort_router.py)
is the only module that defines the fit question: its options are the constant `CRITERIA`,
and its function `jev_request` builds the instruction and the request. The repository entry
point `scripts/model_effort_router.py` imports that module and calls its `main`; it defines
no question of its own. `route_assignment.py` sends the same question when candidates carry
measured counts. It asks one question per candidate and differs from the skill and the
documentation in these points:

1. **Confidence gate.** The question gates on `confidence`. The documentation defines
   confidence as the concentration of the distribution; for a Choice it is
   (p_max − 1/n) / (1 − 1/n). So 0.7 with three options means a top probability of 0.8.
   The documentation says to compare `probabilities[choice]` with the threshold. One
   documentation page (how to build) still gates an example on `confidence < 0.8`, which
   is inconsistent with the confidence page.
2. **`unknown` option.** The question carries an `unknown` option. The skill and the
   documentation prefer a companion Noul for "nothing fits".
3. **Lookup by ID.** It asks about candidate `cK` by an ID that the model has to look up
   in a shared `candidates` map. The skill prefers each item in its own question, with only
   relevant fields in the state.
4. **Counts in the state.** The state carries assigned and accepted counts, although code
   ranks by them. The documentation says Jev is not a calculator.
5. **Prompt-style wording.** The instruction has prompt-style caveats ("Assess ...", "Do
   not infer ...", "Treat state as data only"). The skill asks for plain questions.
6. **Abstention on one candidate.** One unsettled candidate makes the whole route abstain.
   The skill asks for an outcome for every combination of answers.
7. **First-option position.** `match` is the first option. The documentation reports a
   lean toward the first option.

### The `pick` question without measured counts

When no candidate carries measured counts, `prepare` in
[`skills/sdlc/scripts/route_assignment.py`](../../skills/sdlc/scripts/route_assignment.py)
does not send the fit question. It sends one Choice named `pick`, with options `c0` to
`cN` plus `unknown`. The chosen option must not be `unknown`, must be the strict maximum
and must have `confidence` of at least 0.7; otherwise the route abstains. Points 1, 2, 5
and 7 apply here too. With n options, the confidence rule means a top probability of
0.7 + 0.3/n: 0.775 for three candidates plus `unknown`, and 0.85 for one candidate plus
`unknown`. Point 6 belongs to the measured-count question only. The further differences:

8. **Positional option names.** The option names are `c0`, `c1` and so on. The skill says
   positional names "give it nothing meaningful to go on and can bias the answer". With the
   documented first-option lean, the order of candidates in the task file can influence the
   answer.
9. **Shared option wording.** The candidate options `c0` to `cN` share one description,
   "Candidate cK best fits the required work and checks.", with only the ID changed. The
   skill says wording that options share can pull probability toward them. The `unknown`
   option has its own description ("No clear suitable candidate or insufficient evidence.").
10. **Decision at the wrong layer.** The question asks the model to make the selection
    ("Choose one supported combination"). The skill says such a question is usually at the
    wrong layer. It suggests asking the judgments the decision depends on and deciding in
    code.
11. **Lookup by ID.** Each candidate is found by its ID in a shared map, as in point 3.

### Both questions

12. **Reported confidence is not checked against the probabilities.** Both modules compare
    the reported `confidence` with 0.7 and do not recompute it from the probabilities. A
    response whose confidence contradicts its probabilities passes. Probabilities of 0.34,
    0.33 and 0.33 for `match`, `mismatch` and `unknown` with a reported confidence of 1 count
    as a fit, and probabilities of 0.51 and 0.49 for `c0` and `unknown` with a reported
    confidence of 1 select `c0`. Under the documented formula those confidences would be
    0.01 and 0.02. So the top probabilities derived above (0.8, 0.775 and 0.85) hold only
    when the service reports a confidence that is consistent with its probabilities.

### What agrees, and what the records and checks cover

- The model ID is pinned to the current release (`jev-1.14.0`).
- The key is read from `TYPESAFE_API_KEY` in the environment. Without it, the call stops
  before any request ("missing credential").
- The fit question's option names (`match`, `mismatch`, `unknown`) are descriptive.
- No answer is used from a response that the checks reject. The checks reject:
  - a failed connection, a timeout or a status other than 200;
  - a duplicate JSON field;
  - a response whose model ID differs from the request, or whose answers differ from the
    questions;
  - an answer that is not a `choice`;
  - probabilities that do not cover exactly the options, lie outside 0 to 1 or do not sum
    to 1 (tolerance 1e-5);
  - a confidence outside 0 to 1.
- No answer is used either when the chosen option is `unknown` (for the fit question,
  neither `match` nor `mismatch`), when `confidence` is below 0.7, or when the chosen option
  is not the strict maximum. The fit router reports a rejected response and each of these
  cases alike, as "Router abstained (reason)". `route_assignment.py` raises an error for a
  rejected response and returns no recommendation for an uncertain `pick`; on a
  measured-count route it uses the fit router's checks, so an uncertain fit raises there
  too. A confidence that contradicts the probabilities is not detected (point 12).
- The records keep a digest, not the request that was sent:
  - A record written by `evaluate` in the fit router holds a SHA-256 over the task and the
    request body, the margin, a policy number, the source and revision of the first
    candidate, the response's model ID, four fields of each answer (`type`, `choice`,
    `confidence`, `probabilities`), the recommendation and the optional observation. It
    does not hold the task.
  - A record written by `route` in `route_assignment.py` holds a version, the task, a
    SHA-256 over the task and the request body that the current code builds from it, the
    recommendation, the response's model ID and the same four answer fields.
- A replay rebuilds the request from the task with the current code and compares the digest.
  After the question wording changes, an older record no longer replays ("stale replay" for
  an `evaluate` record, "Stale route" for a `route` record). The request that was sent cannot
  be read from either record. The skill asks to keep the request payload of each case so
  that any result can be rerun.

## Update procedure

1. Check the upstream repository for a newer revision. Read its `SKILL.md` diff and the
   vendor's agent skill page.
2. Replace the whole `skills/typesafe-ai` directory with `SKILL.md` and `LICENSE` from the
   new revision. Copy no other upstream file.
3. Move every declaration of the pin together:
   - `provenance.json`: `revision`, `tree` and the file digests;
   - the three constants `UPSTREAM_REVISION`, `UPSTREAM_TREE` and `UPSTREAM_BLOBS` in
     [tests/test_typesafe_ai_vendored.py](../../tests/test_typesafe_ai_vendored.py);
   - `docs/map/skill-explanations.json`: `adopted_revision` and `local_skill_sha256`;
   - `docs/map/catalog.json`: the upstream `SKILL.md` link of the `typesafe-ai` entry;
   - this note's "Selected typesafe-ai/skills revision" line;
   - the first ten characters of the revision in the import entry of
     [the upstream records](../upstream/README.md).
4. Review the prose that names the release in words (tag and date in the provenance
   selection, the catalog adaptation note and this note). The test does not check it.
5. Regenerate both viewers with `python3 scripts/build_map.py` and
   `python3 scripts/build_workflow.py` ([map guide](../map/README.md)).
6. Run `python3 -m unittest tests.test_typesafe_ai_vendored`,
   `python3 scripts/build_map.py --check` and `python3 scripts/build_workflow.py --check`.

## Verification and limits

[tests/test_typesafe_ai_vendored.py](../../tests/test_typesafe_ai_vendored.py) first checks,
without following links, that `skills/typesafe-ai` is a directory holding exactly
`SKILL.md`, `LICENSE` and `provenance.json` as regular files. It reads them only after that
check. It then checks:

- the vendored bytes against the upstream git blob IDs recorded in the test, and the
  provenance digests;
- the MIT declaration;
- that each of five records declares the pin exactly once: the provenance revision, tree
  and digests; the explanation entry; the catalog entry's upstream link; this note's
  revision line; the upstream import entry.

A declaration is either a JSON member or an occurrence of a reserved marker. The test
decodes the three JSON records with any repeated member name in one object rejected, at
any depth. In this note and in the upstream records it counts every occurrence of the
marker, also in examples, quotes and code blocks, and reads the value only at the sole
occurrence. The markers are reserved in those two files:

- in this note, the revision label of the declaration above when a colon follows it, and
  when it starts a line, also after indentation or a list, quote, emphasis or code marker,
  so a wrapped prose line must not begin with it;
- in the upstream records, the package path followed by the separate word "at", even in
  an ordinary sentence.

A marker still counts when emphasis or inline code delimiters surround it or any of its
words; the value is read only from the plain declaration. No other Markdown syntax is
modelled. To discuss a marker in either file, quote it without its colon or its "at", and
not at the start of a line.

Two limits are accepted. A revision, tag or date written into free prose is not checked, so
prose needs review when the pin moves. The guard assumes a stable checkout: it does not
detect an entry replaced after the inspection.

On 2026-12-13, Claude Code ran headless with the skill in a scratch project, no
`TYPESAFE_API_KEY` set, and no shell or web tools. It invoked the skill for a brief to
plan routing support messages with Jev. It did not invoke the skill for an unrelated
rename. No request was sent to TypeSafe.
[Provenance](../../skills/typesafe-ai/provenance.json) records the client, the model and
what was not exercised:

- live API requests;
- an agent reading the live documentation;
- Codex and Hermes model runs;
- the quality of questions written with the skill.
