# Catalog walkthrough

Read the [one-step screenshot walkthrough](catalog.pdf) to inspect a skill in the
repository map. The [editable source](catalog.json) and [actual screenshot](catalog-detail.png)
are maintained together. This is a toolchain example, not a complete client installation manual.

Each walkthrough keeps its own recorded capture date and source baseline; later
changes do not rewrite it. For the current state, read the [README status summary](../../README.md)
and [client verification](../client-verification.md).

The screenshot was captured from the local generated map on 2026-10-17 using an
isolated Playwright browser, with Screenshot Manual selected. It contains repository
content only. The captured How to use text was compared with the current catalog
entry, and the full detail panel was visible without internal clipping. The PDF was rendered with PDFium and its single page was visually
checked for readable text, screenshot placement, margins, and footer.

After installing the dependencies documented in
[the screenshot manual skill](../../skills/screenshot-manual/SKILL.md), reproduce
from the repository root (write review output locally):

```sh
python3 skills/screenshot-manual/scripts/build_manual.py docs/manual/catalog.json .local/catalog-manual.pdf
python3 skills/screenshot-manual/scripts/render_pages.py .local/catalog-manual.pdf .local/catalog-manual-pages
```

Inspect every rendered page before replacing the maintained PDF. Capture a new
screenshot and update the source when the documented behavior changes; avoid
publishing browser account data or local paths.

## AK SDLC skill map walkthrough

The separate [two-step workflow walkthrough](workflow.pdf) demonstrates stage
selection and an Anytime trigger search. Its [editable source](workflow.json),
[Intent capture](workflow-stage.png) and [Domain Modeling capture](workflow-trigger.png)
are maintained together. It leaves the original catalog walkthrough unchanged.

The `workflow-map` scenario was exercised on 2026-10-17 in isolated Chrome with
Playwright. Captures use the generated workflow digest `ba13e1ae2b80` at a 2x device
scale; each is a direct screenshot of the relevant detail dialog. Source-link assertions
were checked separately. Screenshots contain public repository content only.
Both PDF pages were rendered with PDFium and visually inspected for legibility,
clipping, captions and pagination; text and page count were checked with pypdf.

```sh
python3 skills/screenshot-manual/scripts/build_manual.py docs/manual/workflow.json .local/workflow-manual.pdf
python3 skills/screenshot-manual/scripts/render_pages.py .local/workflow-manual.pdf .local/workflow-manual-pages
```

Re-capture the actual dialogs and inspect every rendered page after a relevant UI
change. The [workflow-map recipe](../verification/verify-repository/features/workflow-map.md)
owns browser expectations; this walkthrough explains user actions.

The account-source additions keep the two captured skill dialogs and their actions
unchanged, so these screenshots retain their recorded historical digest. For the
new Anytime group and communication/execution policies, use the current
[workflow guide](../map/workflow.md) and [account guide](../../account/README.md).
The maintained browser recipe checks the new entries separately; this PDF is not
an account installation manual.

## Account installation guide walkthrough

The [account source walkthrough](account-source.pdf) shows the installation and hook-guide Anytime
entries. The screenshots demonstrate map navigation, not a completed installation. Its [editable source](account-source.json),
[ownership capture](account-source.png) and [hook capture](account-hooks.png)
show actual expanded dialogs captured on 2026-10-17 in isolated Chrome at 2x
device scale. These captures predate the later improvement-loop qualification
details; the illustrated controls, commands and source links remain applicable. The maintained browser
recipe verifies their source links and the distinction between delivery and native
activation. Installation commands remain authoritative in the account guide.

All three account PDF pages were rendered with PDFium and visually checked for
readable text, complete screenshots, margins and captions. Text and page count were checked with
pypdf. Regenerate with the screenshot-manual scripts above, substituting
`account-source.json`; recapture when either documented dialog changes.

The account walkthrough also covers the account-doctor node and its optional
real-model/Paseo path. Its [doctor capture](account-doctor.png) and third page were
recaptured from the generated map; screenshots prove navigation, not a passing
account check. The [account verification recipe](../verification/verify-repository/features/account-verification.md)
owns the behavioral checks.

## Complete English and Korean user guides

The [English guide](user-guide/manual-en.pdf) and [Korean guide](user-guide/manual-ko.pdf)
cover installation, AK SDLC navigation, private synthetic observations, the proposed
eval workflow and recovery in 18 pages each. See the [source and capture notes](user-guide/README.md),
[English editable text](user-guide/manual-en.md) and [Korean editable text](user-guide/manual-ko.md).
The six-step improvement cycle is documented with explicit implemented/planned status
at that capture baseline. See the current native walkthrough below for the later
Claude adapter. A bounded development comparison is now
[complete with a reject result](../evidence/native-development-pilot-2026-10-19.md); held-out evaluation remains future work.

The 2026-10-19 SDLC amendment updates integrated-guide pages 5-7 with the single
`sdlc` entry, evidence-based next action and resumption. Screenshot capture dates
remain unchanged. Use the [intake walkthrough](sdlc-intake.pdf) and
[verification record](../verification/sdlc-intake.md) for separate native evidence.

## Native Claude collection walkthrough

The [two-page walkthrough](native-observation.pdf) covers finding the collection
guide, opting in, verifying callbacks and revoking delivery. Its
[editable source](native-observation.json), [map capture](native-observe.png),
[sanitized native result capture](native-result.png) and
[capture manifest](native-observation-capture.json) are maintained together.

The 2026-10-18 Claude candidate is based on doctor parent `7131b4b`; the manifest binds the runtime and
map sources. The first image shows the actual map; the second is a browser rendering
of selected results from a real disposable Claude 2.1.302 / Haiku 5.5 session, not
a terminal screenshot. Native runtime files match the tested snapshot. Both PDF
pages were rendered and visually checked, with text and page count checked too.
The [native guide](../../account/observation/native.md) owns commands and limits;
the [recipe](../verification/verify-repository/features/native-observation.md)
owns repeatable verification. No real-account collection was activated by this guide.

## Codex and platform coverage walkthrough

For current qualification status, use the
[native platform matrix](../../account/observation/native.md#native-platform-evidence--2026-10-18).
It owns source revisions, actual coverage, cleanup and unresolved gaps. The PDFs
below retain their original evidence boundaries; a later status update does not
requalify or rewrite their captures.

The [three-page Codex walkthrough](codex-observation.pdf) follows the existing
`native-observation` scenario: select one client, review native trust, inspect
actual results and retain platform blockers. Its [editable source](codex-observation.json),
[map capture at its capture revision](codex-observe.png), [macOS results](codex-native-result.png),
[Linux matrix](linux-observation-result.png) and [capture manifest](codex-observation-capture.json)
are maintained together. The two result images are browser renderings of selected
actual qualification evidence, not terminal captures. The macOS result is a fresh
corrected parent-native runtime run, before later capacity/attribution changes;
Linux results remain historical pre-guard partial
coverage and do not qualify the corrected Linux runtime. The later offline Linux
prerequisite result is recorded in the native guide, not these historical captures.
The native guide owns exact source revisions and coverage; the earlier Claude
walkthrough retains its historical capture and is not a current Codex map. The
observation dialog text has changed since these captures; their editable source
and PDFs describe the recorded revision, not the current dialog.

All three Codex PDF pages were rendered and visually inspected at their capture revision;
text/page-count checks and browser navigation are recorded separately. Rebuild
with the existing screenshot-manual scripts and recapture affected map dialogs
when their metadata changes. No account installation or activation was performed
by the documentation workflow.

## Collector capacity and attribution supplement

The [two-page supplement](collector-capacity.pdf), [editable source](collector-capacity.json)
and [capture manifest](collector-capacity-capture.json) reuse `native-observation`.
Its [capacity result image](collector-capacity-result.png) and
[boundary snapshot image](collector-attribution-result.png) are browser renderings
of selected actual synthetic benchmark/probe results, not terminal screenshots.
Capacity/recovery and the p95 target passed one final reference-host run; the
earlier candidate missed the target and remains historical evidence. Snapshot delivery hashes do not
qualify exact exposure. Both PDF pages are rendered and visually inspected, with
text and page count checked. Earlier native model results retain their own source
boundaries; this supplement does not requalify them against the capacity runtime.

## Native isolation qualification guide

The [native isolation walkthrough](native-isolation.pdf), [editable source](native-isolation.json)
and [actual map capture](native-isolation.png) show how to locate and expand the
new synthetic qualification guide. The capture uses workflow digest `c8bcdb25297a`,
isolated Chrome and public repository content only, on 2026-10-18. It is bound to
that earlier map revision; the current map includes later main additions. It proves
map navigation, not CLI execution. The separate maintained CLI smoke exercised the
actual Linux client, mock turn, native failed tool and cleanup; scope and commands
remain authoritative in the [qualification guide](../decisions/evaluation-isolation-pilot.md).
The single PDF page was rendered with PDFium and visually inspected for readable
text, complete capture, captions and margins; text and page count were checked
with pypdf. Rebuild using the screenshot-manual commands above with
`native-isolation.json`, and recapture when the documented dialog changes.

## Offline development evaluation

[PDF](evaluation.pdf) · [editable source](evaluation.json) · [capture manifest](evaluation-capture.json). The captured pre-main 30-call CLI journey prepares and reviews four English/Korean development cases with the in-tree producer, then retains all 16 scheduled trials. Eight matched pairs comprise one improved, one regressed, one both-pass, one both-fail and four unresolved. Missing and duplicate evidence stays visible. This qualifies deterministic integration/accounting; native model execution and independent holdout qualification remain unavailable. Earlier eight-trial captures remain historical in Git history. This receipt is a historical pre-main capture, identified by its baseline and source/map hashes. [PR #40](https://github.com/hwanjjang/agent-dotfiles/pull/40) records the separate current-head CLI and map verification; the images and PDF have not been recaptured.

Both evaluation pages were rendered with PDFium and visually checked for readable
headings, complete intended capture regions, captions and pagination. PDF text and
page count were checked with pypdf. The first image is an actual catalog dialog;
the second explicitly renders the actual synthetic CLI result in a browser. Neither
image demonstrates native model execution. Rebuild with the screenshot-manual
scripts above using `evaluation.json`; refresh its capture manifest after changes.

## Development recommendation

[promotion.json](promotion.json), [PDF](promotion.pdf), and [capture provenance](promotion-capture.json) explain the actual synthetic CLI handoff and source-review map. The browser-rendered result is labelled explicitly; it does not show native model execution. A positive arithmetic fixture remains operationally inconclusive. These are historical pre-main captures: their unmerged-producer wording describes the recorded baseline. The [current recommendation contract](../decisions/promotion-recommendations.md) and [in-tree producer contract](../decisions/evaluation-accounting.md#in-tree-reviewed-producer) own current availability; the receipt hashes and rendered assets are preserved.

## Explicit task feedback walkthrough

The [two-page walkthrough](task-feedback.pdf) covers selecting observations, recording
feedback, inspecting immutable task revisions and revoking private state. Its
[editable source](task-feedback.json), [map image](task-feedback-map.png),
[CLI result image](task-feedback-result.png) and [capture manifest](task-feedback-capture.json)
are maintained together. The 2026-10-18 capture uses a candidate based on `48b854b`.
The CLI image is a labeled browser-rendered summary of an actual disposable
synthetic run, not a terminal screenshot. Both PDF pages were rendered and visually
checked, including readable labels, complete images and page text.

These screenshots and PDF retain their original capture identity. Integration onto
Claude parent `5b99061` adds the inherited native process-project check before input
reads. A fresh synthetic feedback CLI journey and 175 focused tests passed on that
integrated candidate; the manifest distinguishes these checks from the historical
capture. This does not extend the screenshots to new native delivery evidence.

The PR33 correction adds conservative cleanup for corrupt task records, a 128 KiB
encoded stored-row limit and strict optional revision validation. Expiry blocks
access immediately; `prune` performs physical deletion. The dated screenshots
precede those safeguards and the corrected map wording; use the current Store
guide and repeatable recipe for these boundaries. Separate correction tests and
actual CLI checks verify them. The revised PDF text and captions include this
errata; both revised pages were rendered and individually viewed. Its screenshots
remain historical and do not depict a new run.

The [observation guide](../../account/observation/README.md) remains authoritative;
the [task-feedback recipe](../verification/verify-repository/features/task-feedback.md)
owns repeatable checks. Rebuild with the screenshot-manual scripts above, replacing
the source name with task-feedback.json. This slice does not implement reviewed
case export, native Codex collection or comparative evaluation.

## Improvement experience walkthrough

The [two-page experience walkthrough](improvement-experience.pdf) follows the
candidate step in the map, then records, reviews, indexes and packages one
synthetic improvement experience. Its [editable source](improvement-experience.json),
[map image](improvement-experience-map.png), [CLI result image](improvement-experience-result.png)
and [capture manifest](improvement-experience-capture.json) are maintained together.
The result image renders actual disposable CLI results in a browser; it is not a
terminal screenshot, a real candidate or a model comparison. The
[Store guide](../../account/observation/README.md#record-and-retrieve-improvement-experience)
owns commands and limits. Both PDF pages were rendered and individually viewed.

## Account takeover walkthrough

The [two-page takeover walkthrough](account-takeover.pdf) follows `setup-account.sh` through
an account managed by earlier tools: previews that name each old fragment, the refusal without an
approved plan, the exact-plan apply, status and doctor, and the rollback. Its
[editable source](account-takeover.json), [preview image](account-takeover-preview.png),
[result image](account-takeover-result.png) and [capture manifest](account-takeover-capture.json)
are maintained together. Both images render actual CLI output from a disposable replica in a
browser; they are not terminal screenshots, and nothing was applied to a real account. The
[account guide](../../account/README.md#take-over-an-account-managed-by-earlier-tools) owns
commands and limits. Native hook trust, client sessions and model behavior are not covered. Both PDF
pages were rendered and individually viewed. Rebuild with the existing screenshot-manual
commands using `account-takeover.json` and recapture when the takeover output changes.

## Reviewed synthetic case walkthrough

The [two-page case walkthrough](reviewed-cases.pdf) follows evidence-bound caller
triage, prepare/show/review/export and revoke using synthetic development inputs.
Its [editable source](reviewed-cases.json), [map image](reviewed-cases-map.png),
[CLI result image](reviewed-cases-result.png) and [capture manifest](reviewed-cases-capture.json)
are maintained together. The current correction capture is based on `d8cd2c5`.
Its result image renders selected actual disposable CLI results in a browser; it
is not a terminal screenshot or a native/model comparison.

Earlier captures on `48b854b`, integration onto `16fa81f` (187 tests), and refresh
onto `57173d8` (193 tests) remain historical provenance in the capture manifest
and Git history. Current images and PDF were recaptured for explicit caller triage,
actual failed-tool eligibility and precise output refusals. Caller attribution is
checked against selected evidence; it is not a diagnosed cause. Public v1 payloads
remain unchanged. Fresh correction validation passed 200 tests and the separate
bilingual CLI journey, including category and destination refusals.

The [Store guide](../../account/observation/README.md#prepare-and-export-a-reviewed-synthetic-case)
owns commands and privacy limits; the [case recipe](../verification/verify-repository/features/reviewed-cases.md)
owns repeatable checks. Review assertions do not guarantee sanitization; public
cases remain development data. Automated diagnosis remains planned. Both current
PDF pages were rendered and individually viewed, with required text/page count
checked. Rebuild using the existing screenshot-manual commands with
reviewed-cases.json and recapture after workflow changes.

## Native executor fixture walkthrough

The [two-page walkthrough](native-execution.pdf), [editable source](native-execution.json)
and [capture receipt](native-execution-capture.json) explain receipt interpretation
and selected source-bound native mock evidence. The [CLI image](native-execution-cli.png)
and [native summary image](native-execution-native.png) are browser renderings of
actual results, not terminal or real-model screenshots. Both PDF pages were
rendered and visually checked. The [fixture guide](../decisions/native-execution-fixture.md)
owns prerequisites and limits. Rebuild with the screenshot-manual scripts above
using `native-execution.json`; recapture after result or behavior changes.

The earlier native-isolation map screenshot retains its dated capture; the current
dialog additionally links this reusable fixture. The browser recipe verifies the
current dialog separately; this supplement does not requalify older captures.

## Frozen-trial preparation walkthrough

The [preparation PDF](frozen-trial-dispatch.pdf), [editable source](frozen-trial-dispatch.json)
and [capture receipt](frozen-trial-dispatch-capture.json) show the supervisor/payload
boundary and an actual synthetic Store export -> freeze -> prepare journey. Images
are browser renderings of sanitized CLI summaries, not terminal or model captures.
The [preparation guide](../decisions/frozen-trial-dispatch.md) owns the contract;
actual trial execution and evidence admission remain separate.

## Optional native outcome collection walkthrough

The [two-page walkthrough](native-outcome-collection.pdf),
[editable source](native-outcome-collection.json) and
[capture manifest](native-outcome-collection-capture.json) cover the optional
trial-only declaration, actual check refusals and three credential-free native
collection cases. The [check image](native-outcome-collection-check.png) and
[result image](native-outcome-collection-result.png) are actual browser renders
of sanitized recorded results, not terminal or model-performance captures.
Source bytes match checkpoint `1d831bf6e62e`; the native runs occurred before
that commit and were independently matched afterwards. Earlier trial manuals
retain their own historical qualification boundaries.

Both PDF pages were rendered with PDFium and visually inspected; text and page
count were checked with pypdf. The initial clipped summary capture was corrected
and both final browser captures passed overflow checks. No authentication, model
inference, evaluator admission or account activation was performed by this
documentation workflow. The [native guide](../native-trials.md) owns commands
and limits; the [verification recipe](../verification/verify-repository/features/native-trials.md)
owns repeatable checks. Rebuild with the screenshot-manual scripts above using
`native-outcome-collection.json`, and recapture when the documented behavior changes.

For this collection walkthrough, the private native bridge supplies the observation
projection and its own coordinator receipt. Production setup/cleanup/capture are
exercised; production `observe`/`finish` collection gates have unit coverage only.

## SDLC intake walkthrough

The [two-page guide](sdlc-intake.pdf), [editable source](sdlc-intake.json) and
[capture manifest](sdlc-intake-capture.json) show actual vague/ready responses
from fresh Sonnet 5.5 contexts on 2026-10-18. The images are browser-rendered
transcript excerpts, not terminal captures. Both PDF pages were rendered and
visually checked for clipping, readable text and pagination. The
[verification record](../verification/sdlc-intake.md) retains failed runs and limits;
the clean repeat does not replace the original scratch-path violation.
Rebuild with the screenshot-manual scripts above and `sdlc-intake.json`.

## Offline native artifact admission walkthrough

The [two-page walkthrough](native-artifact-admission.pdf),
[editable source](native-artifact-admission.json) and
[capture manifest](native-artifact-admission-capture.json) explain the existing
[evaluation-accounting contract](../decisions/evaluation-accounting.md#admit-recorded-native-artifact-snapshots).
The [artifact summary](native-artifact-admission-check.png) and
[duplicate/refusal summary](native-artifact-admission-result.png) are actual browser
renders of retained collector and admission CLI results. Native journals,
qualification records and usage are explicitly **fake fixtures**, not actual
native execution or authentication evidence.

The smoke observed one artifact pass, two fails and one unsubmitted inconclusive;
known synthetic usage is a subtotal and total usage remains unknown. Duplicate
submissions charge one source attempt once, caller qualification flags reject,
and the owned disposable fixture was removed. Three grader sources and twelve
runner sources match checkpoint `fa2ae1202398` after execution; the commit followed
the run. The capture manifest retains those exact bindings rather than claiming
execution at an already-existing revision.

Both captures and both rendered PDF pages were visually inspected, with no
clipping or overlap. PDF page count/text and browser overflow checks passed.
Current real qualification remains blocked and `live_eligible` is false; no actual
comparison, candidate benefit or full issue-26 completion is established. Follow
the [feature recipe](../verification/verify-repository/features/evaluation-accounting.md)
for separate CLI verification. Rebuild using the screenshot-manual commands above
with `native-artifact-admission.json`; recapture on relevant source or behavior drift.

## Serial native trial reservation walkthrough

The [two-page walkthrough](native-trial-reservations.pdf),
[editable source](native-trial-reservations.json) and
[capture manifest](native-trial-reservations-capture.json) cover the
[serial reservation contract](../decisions/evaluation-accounting.md#serial-native-launch-reservations).
The [order/status summary](native-trial-reservations-check.png) and
[interruption summary](native-trial-reservations-result.png) are browser-rendered
actual CLI/process results, not terminal screenshots. Positive lifecycle results
use a fixed native-run **STUB** with fake qualification, journals and usage; the
unmodified public initialize command actually refused without creating state.

The renewed smoke ran before checkpoint `a8b0f9785457` was created; exact source
bytes were matched to that commit afterwards. No execution at an existing commit
is claimed. Thirteen runner and three grader source hashes match the capture
manifest. Two stubbed attempts reserve two initial turns and 630 declared seconds; a real process
directly appended a third reserve record and exited 23, leaving 945 declared
seconds and an unknown total token cost. This tests re-reading a durable crash
gap, not a process death inside `run-next`; launch ordering is checked separately.
The known synthetic subtotal remains 320 tokens. Six separate processes confirmed
lock refusal before task work and after stubbed cleanup. Reservations are not
refunded, and the post-use token guard is soft, not a provider hard cap.

Both browser captures and both rendered PDF pages passed visual inspection,
overflow, page-count and text checks. No authentication, native client, model or VM
was used. Current changed-source qualification remains blocked; neither natural
skill routing, a candidate benefit nor full issue-26 completion is claimed. See
the [feature recipe](../verification/verify-repository/features/evaluation-accounting.md)
for separate checks. Rebuild with the screenshot-manual commands above and
`native-trial-reservations.json`; renew evidence on source or behavior drift.

## Offline routing admission and declared-scope walkthrough

The [two-page walkthrough](native-routing-admission.pdf),
[editable source](native-routing-admission.json) and
[capture manifest](native-routing-admission-capture.json) explain the
[routing/client-model contract](../decisions/evaluation-accounting.md#declared-catalog-routing-and-client-model-observations)
and [optional scope declaration](../decisions/evaluation-accounting.md#optional-same-host-scope-declaration).
The [routing summary](native-routing-admission-check.png) and
[scope summary](native-routing-admission-result.png) are browser-rendered actual
offline CLI results. Qualification records, native journals, lifecycle and usage
are explicitly **FAKE fixtures**, not real native/model evidence or terminal images.

At the already-existing `a2d607bb936c` checkpoint, three routing CLI scenarios
showed four expected-read passes, four healthy-none routing fails despite four
artifact passes, and four blocked rows after qualification tampering. Each
scenario has 640 synthetic tokens. Eight separate pure CLI calls exercised scope
declaration and refusals. Declared scope remains unverified, exposure not assessed
and custody null; self-certification does not qualify unseen data.

Thirteen runtime and three grader source hashes match the capture manifest. The
renewed routing result records its actual interpreter argv, matching the separate
Python3.11 scope run. Earlier v1/v2/v3/v4 captures remain historical. This renewal follows
the PR67 native-YAML surrogate-escape compatibility fix; 351 combined checks passed
under each supported Python version. The manual independently renewed three
routing and eight scope CLI calls per version after that checkpoint. Both screenshots
and both PDF pages passed actual visual, text/page-count and overflow checks.
No auth, native client, model or VM was used. At that capture, current native
qualification, actual EN/KO comparison and held-out case preparation were pending;
the EN/KO development comparison has since
[completed with a reject result](../evidence/native-development-pilot-2026-10-19.md),
and held-out case preparation remains pending. Rebuild with the
screenshot-manual commands above and `native-routing-admission.json`; retain old
evidence and renew captures on source/behavior drift.

## Native recommendation conformance walkthrough

The [two-page walkthrough](native-recommendation.pdf),
[editable source](native-recommendation.json) and
[capture manifest](native-recommendation-capture.json) cover the existing
[native recommendation contract](../decisions/promotion-recommendations.md).
The [recommendation summary](native-recommendation-check.png) and
[custody/refusal summary](native-recommendation-result.png) are actual Chrome
screenshots of sanitized offline CLI results, not terminal images.

Working-tree snapshot `7856d53d1471` identifies the corrected bytes used by these
runs. Base `17dae5a` does not contain the corrections; commit `2ed5bf2` was matched
after execution, without claiming it preceded the CLI runs. Python 3.11 and 3.14
each passed 56 focused regression checks and 11 actual offline CLI calls. Eighteen
files bind the
thirteen runtime sources, three native grader sources and two recommendation/
held-out helpers. Real disposable local Git objects and CLI processes were used;
qualification, lifecycle, usage, clock, remote anchors and tool receipts were
explicitly **FAKE fixtures**. No actual GitHub lookup, auth, native session, model
or VM operation occurred.

Eight recommendation results comprise one recommend, two reject and five
inconclusive results. All keep source acceptance, promotion, merge and install
authority false. Three other calls cover a caller-supplied verified-flag refusal,
a fixed-stub preflight and replay refusal. Current actual-source qualification
remains unavailable; positive conformance is not a real candidate benefit.
Unobserved filesystem reads remain unknown. After feedback or exposure, use the
cases as development/regression material in future work; this smoke did not
create an actual pilot candidate or held-out pack.

Both screenshots and both PDF pages passed actual visual, text, page-count and
overflow checks. The original PDF create marker is reused without another invocation. Earlier 7d5a3d6, 1c23c4f, dfa4cbc and 858c067 captures remain historical.
The current source snapshot includes the selected PR69 review-2 validation-order
and rejection-preservation corrections. Rebuild
with the screenshot-manual commands above and `native-recommendation.json`;
retain historical evidence and renew captures when source or behavior changes.

## Execution report walkthrough

The [five-page walkthrough](execution-report.pdf), [editable source](execution-report.json)
and [capture receipt](execution-report-capture.json) cover the offline
[execution report](../../skills/sdlc/references/execution-records.md#report-a-snapshot)
and [attempt metering](../../skills/sdlc/references/execution-records.md#meter-an-attempt-in-a-reused-session).
The first three pages show a [report run](execution-report-run.html),
[per-model costs](execution-report-cost.html), and an
[inconsistent snapshot refusal](execution-report-refusal.html) from the
synthetic example. The two new Ego Lite captures show
[checkpoint capture and offline finish](execution-report-checkpoints.html)
and [coverage gaps and READY overhead](execution-report-closeout.html).
All five images render actual CLI transcripts from synthetic inputs. All five
PDF pages passed visual checks for clipping, readable text and pagination.
Rebuild with the screenshot-manual scripts above and `execution-report.json`.
Recapture when the command output changes.

## Retry check walkthrough

The [two-page walkthrough](retry-check.pdf), [editable source](retry-check.json)
and [capture receipt](retry-check-capture.json) show the
[retry check](../../skills/sdlc/references/state-contract.md#retry-check-2026-12-13)
of SDLC tasks initialized by the current state helper, on synthetic tasks: a blocked attempt
answered by a `continue` decision record, a `reexamine` record that keeps later
stages refused until a new specification revision, and the stage limit of five
attempts. The images are browser renderings of actual command transcripts
([continue](retry-check-continue.html), [re-examine](retry-check-reexamine.html)),
not terminal screenshots. The commands ran on 2026-12-13 in an empty temporary
root with a copy of the SDLC skill directory outside the checkout. The Jev send
was replaced by a canned answer; no real task state, credential or network call
was involved. Both PDF pages were rendered and visually checked for clipping,
readable text and pagination. Rebuild with the screenshot-manual scripts above
and `retry-check.json`; recapture when the helper's or router's output changes.
