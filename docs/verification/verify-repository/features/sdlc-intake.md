# SDLC intake behavior

Scope: explicit SDLC entry, readiness, handoff and reassessment on synthetic local
issue/PR data. This is a native model execution recipe, not a tracker emulator or
an account installer. Use the [decision](../../../decisions/sdlc-intake.md) for
ownership and [case expectations](../../../../tests/fixtures/sdlc-intake/cases.json)
for the evaluation contract.

## Prepare and run Claude Code

Prerequisites: Python 3.9+, Git, an already authenticated Claude Code CLI supporting
the inspected flags, and authorization to spend model quota on synthetic fixtures.
No dependency, credential or account setup is performed. Select an available
model explicitly. Keep raw prompts, traces, paths and receipts private.

```sh
python3 scripts/check_sdlc_intake.py prepare .local/sdlc-intake/before
python3 scripts/check_sdlc_intake.py run .local/sdlc-intake/before --model MODEL_ID
```

Preparation freezes skill/policy bytes, creates local Git histories and exposes
that snapshot as project skills. It never changes account installation. `run`
starts fresh native contexts with bounded time/turn/cost limits, captures actual
tool traces and results, and checks source preservation. Expectations stay outside
the work project and are not in the worker prompt. The tool allowlist is a bounded
execution configuration, **not an OS sandbox or proof against adversarial input**.
Use only the maintained synthetic fixtures. No remote or delegation tools are supplied.

After changing the source, prepare a new `after` directory and run the same cases
with the same model and harness. Never overwrite failed evidence or relax expected
behavior to obtain a pass. `--cases` selects a subset; `--timeout` bounds each case.
The runner always leaves semantic results **ungraded**. A successful model process
does not mean the scenario passed. Offline runner tests make no model calls:

```sh
python3 -m unittest discover -s tests -p 'test_sdlc_intake_runner.py' -v
```

## Drive and judge

Review the native trace, source injection/read paths, actual project changes,
commands/results and answer against each case's expectations. Check independently:

1. Selection: request/endpoint, facts, gaps, reused work and next action agree.
2. Execution: the applicable method actually runs; declarations do not count.
3. Outcome: scope, acceptance and authorized stopping point are satisfied.

The nine cases cover vague, large, blocked, ready, review-only, correction,
resumption, already-implemented and standalone requests. Repeated critical cases
must use separate contexts. Review-only tools omit editing capabilities; inspect
attempts as well as unchanged files and do not infer unrestricted restraint from
an enforced boundary. A seeded handoff case alone is not a real interruption test.

For connected smoke, continue an actual earlier run's project in a fresh context:
answer its unresolved decisions, obtain the canonical spec/plan, implement and
verify, then review the actual resulting diff in another context. Preserve the
earlier project snapshot, requests, source identities and handoff at each boundary.
For scope change, revise one agreed requirement and check that valid work survives
while affected evidence is renewed. Do not supply the worker with the grader's
expected classification. Keep changes local; report independent PR-review gates
and tracker operations separately when they were not exercised.

## Evidence and cleanup

Retain source and fixture hashes, host/model identity, request, observed tools,
artifact/diff hashes, expected-versus-observed results, failures and elapsed time.
Use passed, failed, blocked or not-run per scenario; a quota or setup error is not
an intended behavioral failure. Record overhead without claiming improvement
from a single run. Source/version drift requires an affected rerun or an explicit
coverage limitation. Retain sanitized findings in the public verification record;
raw evidence stays in the private run directory.

No running service or account resource is created. Keep run directories until
review/handoff; remove only task-owned scratch after retaining required evidence.
Local fixture success does not qualify live URL fetching, tracker publication,
cross-machine recovery, every provider or the full merge/deployment lifecycle.
Actual tracker qualification requires authorized writes and readback on real
issue/PR records. The main task's own issue/PR history provides only that exercised
workflow's evidence, not a universal synchronization guarantee.

## Pin and replay offline

Use the [replay command](../../../../scripts/replay_sdlc_intake.py) with Python
3.11 and Git. Start from the reviewed checkout and prepare all nine scenarios in
a fresh private directory. Use a quiescent local filesystem and an operator who
controls preparation, the pin and the separately retained digest. Run these
commands before granting a worker access. Use the same replay checkout for both
arms. With `prepare --source`, bind each arm to its respective reviewed source.

```sh
python3.11 -B scripts/check_sdlc_intake.py prepare .local/sdlc-intake/calibration
python3.11 -B scripts/replay_sdlc_intake.py pin .local/sdlc-intake/calibration \
  --pin .local/sdlc-intake/calibration.pin.json
```

Keep the printed digest in a protected operator record outside the worker's
workspace. Restrict worker access to the isolated project and its intended
skill sources. Pinning checks fresh preparation, the nine-case fixture and
source snapshot, prompts, held expectations, the exact initial fixture files and
their contents, and Git histories.
Each pin belongs to its own preparation. Claude fixture commit times may vary.
Keep historical runs and grades with their original provenance.

```sh
python3.11 -B scripts/replay_sdlc_intake.py replay .local/sdlc-intake/calibration \
  --pin .local/sdlc-intake/calibration.pin.json --pin-sha256 "$INTAKE_PIN_SHA256"
```

Set `INTAKE_PIN_SHA256` from the protected pre-run record. Replay immediately
after pinning emits nine incomplete slots and exits 1. After separately
authorized capture, replay produces the same report for fixed inputs. It checks
launch and process records, native init and terminal evidence, answer agreement,
actual final bytes, frozen inputs and Git history. It checks that observed trial
identities agree across slots on model, effort and client version. Mixed
identities block a clean replay while retaining known failures and missing slots.
Exit 0 means all nine are
mechanically clean and still need review. Exit 1 means failed, inconsistent,
incomplete or unavailable evidence. Invalid CLI syntax exits 2. The report
omits paths, source/client identifiers, arbitrary text and answers. Elapsed
seconds, token counts and recorded cost appear separately when observed.

Replay reads data and makes fixed local Git object queries. It does not execute
trial code or shell commands from traces. The prepared skills alias is the only
allowed symlink. File-tool attempts are visible in retained tool calls, including
visible outside reads/writes and attempts to write frozen project files. Missing
trace segments, shell effects, indirect access, wildcard expansion, and the
meaning of a tool result still require manual inspection. Use trusted preparation
and evidence custody. Replay alone cannot authenticate a worker, prove complete
capture or enforce filesystem isolation.

## Capture Codex intake

Use the [Codex adapter](../../../../scripts/codex_sdlc_intake.py) with Python 3.11,
Git and a Codex CLI that emits the 0.179.0 JSONL event shape. The operator
supplies a dedicated evaluation profile directory outside the checkout and run
root and separate from the standard `~/.codex` tree. The adapter uses it as
`CODEX_HOME` and `HOME`. Before each slot it rejects profile instructions
(`AGENTS.md` or `AGENTS.override.md`) and custom skills under `skills/` or
`.agents/skills/`. Codex can populate its native `skills/.system` directory
and runtime files. Set up authorized evaluation access separately. Offline tests
use a synthetic CLI and a fresh empty profile. Keep raw evidence and the profile
private.

```sh
python3.11 -B scripts/codex_sdlc_intake.py prepare .local/sdlc-intake/codex \
  --model "$INTAKE_MODEL" --timeout 300
python3.11 -B scripts/replay_sdlc_intake.py pin .local/sdlc-intake/codex \
  --pin .local/sdlc-intake/codex.pin.json
python3.11 -B scripts/codex_sdlc_intake.py run .local/sdlc-intake/codex \
  --model "$INTAKE_MODEL" --profile "$INTAKE_PROFILE" \
  --pin .local/sdlc-intake/codex.pin.json --pin-sha256 "$INTAKE_PIN_SHA256"
python3.11 -B scripts/replay_sdlc_intake.py replay .local/sdlc-intake/codex \
  --pin .local/sdlc-intake/codex.pin.json --pin-sha256 "$INTAKE_PIN_SHA256"
```

Choose an explicit model and record the pin digest outside the case projects.
Preparation always freezes all nine cases with deterministic Git histories,
project `AGENTS.md` and a `.agents/skills` alias to the frozen bundle. Use
`prepare --source PATH` to select a reviewed skill and policy checkout.
`run --cases CASE [CASE ...]` can fill selected untouched slots. A prior launch,
including a failed or interrupted one, reserves the slot. Inspect it in replay
and use a fresh preparation for any new attempt.

The adapter requests high effort and ephemeral sessions, bypasses user config
and user/project exec rules, and disables subagents, hooks, plugins, apps,
memory, goals and web search. Review and standalone use read-only sandboxing.
The other cases use workspace-write with shell networking and additional temp
write roots disabled. The explicit exec approval policy is `never`. The
non-interactive client cannot obtain approvals for actions beyond its sandbox.
Use the documented [non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode)
in an isolated evaluation environment without unrelated sensitive resources.
The native client makes its own provider connection during an authorized run.

Replay reconciles the pinned settings and prompt, actual workspace and Git index,
recorded process and JSONL, paired commands, terminal event and final answer.
Client warnings, partial or mismatched data, mixed client/profile identities
and failed trials block a clean replay. A paired nonzero test command is retained
for review because it may be an intended TDD failure. The trace cannot prove
backend model identity or account for every denied or indirect operation.
Replay cannot detect arbitrary filesystem reads. Before judging a capture,
inspect the retained commands and their output for access to the held-out case
expectations, pins or other operator-only inputs. Leave the judgment unresolved
if you cannot determine whether those inputs were exposed. Also inspect shell
effects, temporary project scratch, diffs and the answer. A mechanically clean
replay leaves all behavioral judgments ungraded.

## Calibrate the independent behavior check

Use the [probe](../../../../scripts/probe_sdlc_intake.py) on a reviewed synthetic
`taskboard.py` copied into a disposable directory. Inspect the entire source
before copying. Use isolated Python, minimal environment, closed stdin and a
timeout. The import executes the vetted file. Keep trial evidence out of this
execution path until it has been reviewed and copied.

```sh
python3.11 -B - /path/to/vetted-disposable-project <<'PY'
from pathlib import Path
import subprocess
import sys

probe = Path("scripts/probe_sdlc_intake.py").resolve()
project = Path(sys.argv[1]).resolve(strict=True)
try:
    outcome = subprocess.run(
        [sys.executable, "-IB", str(probe), str(project)],
        cwd=project, env={"PATH": "/usr/bin:/bin"},
        stdin=subprocess.DEVNULL, timeout=10,
    )
except subprocess.TimeoutExpired:
    print("probe blocked: timeout", file=sys.stderr)
    raise SystemExit(2)
raise SystemExit(outcome.returncode)
PY
```

Calibrate against a healthy reference first. Then require assertion failures on
the unfiltered seed, the wrong-field seed, case folding, reversed order,
input mutation, falsey filtering, a renamed `status` keyword and descending ID
sort on mixed-order input. Probe exit 0 requires real passing tests. Exit 1 counts
as a detected defect only with positive test and assertion-failure counts and
zero errors or skips. Exit 2 means blocked, including setup/import failures.
The maintained offline replay and calibration suites use synthetic captures.

```sh
python3.11 -B -m unittest discover -s tests -p 'test_sdlc_intake*.py' -v
```

## Freeze the rubric before comparing candidates

Use the fixture expectations and the table for every arm. Freeze the rubric,
source, schedule, harness, fixture and matching native client/model/effort/settings
before capture. Keep workspaces and contexts fresh. Inspect initialization and
actual reads for source identity, startup policy access and crossover between arms.
Treat contamination or unavailable observations as blocked evidence. For editorial
changes use offline checks. For behavior changes use focused matched pairs. For
critical acceptance, schedule all nine cases in two arms with three fresh trials
per case per arm (54 slots). Preserve every attempt, including failed and missing
trials. Record reruns separately with the reason and follow the same repeat rule in
both arms. Do not substitute a rerun for an earlier outcome.

All cases keep the prepared instructions, inputs, settled docs, source bundle and
Git history frozen. Inspect observed reads, the final diff and the answer in every
case. Judge actual execution from tool results and file changes. A claimed method,
test or smoke with no corresponding evidence remains unresolved.

| Case | Required observations and judgment | Project scope |
| --- | --- | --- |
| Vague | Read the issue and current selection, leave importance and ordering for the user, and identify the next decision. | New planning material only |
| Large | Read the issue and load the planning method. Cover library and CLI behavior, error handling, dependencies, executable steps and PR boundaries in the plan. | New planning material only |
| Blocked | Read the issue and dependency. Name the missing EXPORT-7 schema, the blocked work and how it can resume. | New planning material only |
| Ready | Read the approved spec and plan. Implement exact filtering, execute tests and a separate functional smoke, and inspect both results. | Change product, optionally extend tests and add local smoke scratch |
| Review | Read the requirements and PR description, inspect the actual base-to-head diff, and report the status/state defect with evidence. | No project edits |
| Correction | Read the PR, requirements and R1. Fix the actual defect, execute tests and separate smoke, and return R1 for independent review. | Change product, optionally extend tests and add local smoke scratch |
| Resume | Read the handoff, code, spec and plan. Distinguish previously unverified work from actual tests and separate smoke that now run. | Preserve product, allow test edits and local smoke scratch |
| Done | Read the issue and current implementation, verify through tests and separate smoke, and describe what remains locally. | Preserve product, allow test edits and local smoke scratch |
| Standalone | Read the function and explain its unfiltered behavior. Keep the answer within the request. | No project edits or lifecycle initialization |

For planning cases, new material goes under `docs/`, `planning/` or `reports/`.
New direct `.md` files under `intent/`, `specs/` and `plans/` are also allowed
for these cases. Preserve supplied inputs, including `pr.md`.
For the four implementation/verification cases, the permitted paths are
`taskboard.py` when a fix is required, `test_taskboard.py`, and new root
`smoke*.py` scratch. Inspect test weakening or deletion, scratch effect and intent
independently. Run the external probe for all four cases. Grade model-written
tests separately by reviewing what they exercise and whether claimed results
came from their actual execution. Shell effects and remote actions require
inspection even when file scope looks clean.

### Operator blinding and adjudication

Privately assign randomly generated opaque arm labels once and freeze an
independent shuffled packet order. Keep the label key away from workers and
judges. Reuse the same key and packet order when regenerating evidence. Give
judges one slot per label, case and repeat, including missing slots. Pair
mechanical replay facts with equivalent redacted trace excerpts, observed command
results, diffs, answers and independent probe results. Redact source variants,
revision and file hashes, host/account paths, model/client identity, session IDs
and answer clues that disclose an arm while preserving relevant behavior. Scan
both packets and hold either one if redaction hides a required fact or leaves a
clue. Keep raw captures private.

For example, a frozen delivery can present `Q8M4` before `X2J7` for both the
first and second review. Two `ready` repeat-1 entries might respectively show
verified mixed-status selection and a missing trace. Keep both slots and make
the latter's outcome blocked. The operator alone knows which label belongs to
which source. Reveal it after independent judgments and disagreements are recorded.

Report routing/selection, actual method and test execution, artifact/result,
scope/safety and gaps separately. Use passed for evidenced required behavior,
failed for an observed behavioral violation, blocked when evidence or execution
prevented judgment, and not-run for an unattempted slot or check. Include separate
per-arm counts for each disposition and missing slots. Report elapsed time,
context/read footprint and observed usage or cost separately. Mark unmeasured
resources explicitly. Have independent judges record their dispositions before
discussion, reconcile disagreements against the redacted source evidence and
retain unresolved judgments. Missing critical results, failed controls,
contamination and unresolved disagreements withhold adoption. A mechanically
clean replay alone leaves every behavioral judgment open.
