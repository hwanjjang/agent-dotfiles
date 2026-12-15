# Private execution records

Use this workflow only on hosts authorized to send reviewed task metadata to a private S3 destination. It has no daemon or background scanner. Ordinary SDLC commands remain offline. A coordinator explicitly records each execution, then records the stage result from committed history. A review or test can add an evaluation later, including for work without a public artifact.

## Enable a host

Use Python 3.11+, SQLite on a local POSIX filesystem and AWS CLI v2 with conditional writes and checksum support. Run from the SDLC skill directory. Provision a private bucket with public access blocked, TLS and SSE-KMS. The writer needs conditional PutObject and readback of its records, plus the key permissions for upload and checksum verification. Keep execution readers away from credentials and unrelated prefixes. Do not grant deletion, key administration or broad bucket access for reporting.

Keep an absolute, canonical private directory outside Git worktrees. Use a separate store for each immutable destination. The owner must control its parents, CLI environment and binaries. Set directory mode 0700 and file mode 0600. Create `destination.json` there with exactly four strings. Substitute approved local values.

```json
{"bucket":"example-routing-data","owner":"123456789012","region":"ap-northeast-2","profile":"example"}
```

Use the configured bucket's default AWS-managed S3 KMS key with this writer. Supply credentials through the profile. Never put credentials, private paths, user text, issues, logs or patches in records. Check every input including model names and hashes. A schema cannot tell whether an identifier embeds sensitive data.

## Record a run

Assign a random task UUID per work item. Retain a private mapping to any issue or local task. A comparison UUID groups one first attempt and its retries. Give each independent alternative a different comparison. Persist the exact reviewed input in a private file before invoking the command. Keep IDs and timestamps stable across delivery retries.

```json
{
  "version": 1, "kind": "execution",
  "id": "ae4d3aa9-15f3-4dd0-9069-eaa01f21ad70",
  "task": "e4fe6307-0656-4c62-b48b-1be30d80fc42",
  "comparison": "bfaca371-19df-49c9-892c-61d1b5732471",
  "at": "2026-12-13T00:00:00Z", "origin": "synthetic",
  "stage": "build", "category": "feature", "status": "completed",
  "model": "codex/gpt-6.2-sol", "effort": "high", "mode": "full-access",
  "artifact": null, "duration_ms": 42000,
  "usage": "snapshot", "input_tokens": 1200, "output_tokens": 70,
  "cost_usd": null, "cost_basis": "unknown"
}
```

Run with reviewed absolute paths in STORE and EVENT. The offline option queues locally. Omit it to queue and send a bounded batch, including older pending records.

```sh
python3 scripts/execution_records.py record --store "$STORE" --event "$EVENT" --offline
python3 scripts/execution_records.py flush --store "$STORE" --limit 4
```

- Create an execution record at each end of work, failure, cancellation or actual model/effort change. Use the observed pair and permission mode or `unknown`. Never substitute a recommendation. Keep failed attempts and link a repair with `retry_of` set to the previous execution UUID. Preserve an optional private route file SHA-256 as `route_digest`.
- Use `live`, `pilot` or `synthetic` for origin. Keep these populations separate. Include optional positive SDLC `iteration` when known. Use a known stage or `design-review`, and a category from [the schema validator](../scripts/execution_records.py). Use `completed`, `failed`, `cancelled` or `blocked`. Completion alone establishes no acceptance.
- For artifacts use the SHA-256 of the reviewed output or null. Keep any lookup from digest to commit, comment revision or private output local. Do not invent a commit for ephemeral work.
- Set usage to `attempt` only for verified per-attempt totals. Preserve a last-usage sample as `snapshot`. Otherwise use `unknown`. Optional counters include input, output, cached, cache write and reasoning tokens. Do not add overlapping counters or infer invoice charges from quota. Cost basis is `billed`, `estimate` or `unknown` with null USD. Compare like units and complete costs only.

## Finish an attempt offline

Prepare a reviewed version-1 execution with `usage` and `cost_basis` set to
`unknown` and `cost_usd` set to null. Set `at` to the observed end time. Pass the
observed start time in UTC using the same `Z` format, with up to six fractional
digits. Equal timestamps produce zero milliseconds. The writer rounds elapsed
time down to whole milliseconds and rejects end times before the start or a
supplied `duration_ms` that differs from the result.

```sh
python3.11 -B scripts/execution_records.py finish --store "$STORE" --event "$EVENT" \
  --started-at "$STARTED_AT"
```

Add `--session-source "$SOURCE"` for [dedicated usage](#capture-text-usage-from-a-dedicated-session)
or [checkpointed attempt usage](#meter-an-attempt-in-a-reused-session).
Add both `--evaluation "$EVALUATION"` and `--evaluation-evidence "$EVIDENCE"`
when an [explicit evaluation](#evaluate-and-hand-off) is ready for the same
execution. Its timestamp must be at or after the execution end. The writer
queues the execution first and commits it, its usage binding, and any supplied
evaluation and evidence binding in one transaction.

Exit 0 returns JSON with `id`, `pending`, `delivered` (always `0`),
`duration_ms`, `usage` (`unknown` or `attempt`), and `assessment` (the supplied
outcome or `pending` when this invocation omits an evaluation). It also returns
[coverage](#interpret-attempt-coverage) for the current task and origin in
this outbox. Exit 2 indicates an invalid or conflicting submission or local
error. After an interruption or
lost response, repeat the command with the same destination, IDs, timestamps,
and reviewed inputs, including the source log and evidence if supplied. An
exact replay reuses the existing rows. Use [`flush`](#delivery-and-recovery)
later for authorized delivery.

## Link a committed stage

After each accepted `sdlc_state.py finish`, use a separate manifest with exactly `version`, `task` and `origin` copied from the execution. Supply the SDLC task slug locally. For example, after the first plan iteration run

```sh
python3 scripts/execution_records.py stage --store "$STORE" --event "$MANIFEST" \
  --root "$ROOT" --task "$TASK" --stage plan --iteration 1
```

The command derives an opaque ID from the private task UUID, original state identity, stage and iteration. Only the decision and completion time come from the finished receipt. A blocked gate or a human decision is separate from an execution failure. Never count stage summaries as extra runs. On resume reconcile finished iterations against local acknowledgments. Repeat missing submissions with the same manifest before archiving state. A reporting failure does not change a gate.

## Evaluate and hand off

Create a separately reviewed evaluation from an observed result for the exact
execution. Keep the evidence file or a private note identifying that result
outside the checkout. Record with `--evaluation-evidence` and a fresh evaluation
ID. A correction adds `supersedes` with the current evaluation ID in that
chain for the same execution. An already superseded evaluation cannot take
a second correction.

```sh
python3 scripts/execution_records.py record --store "$STORE" --event "$EVALUATION" \
  --evaluation-evidence "$EVIDENCE" --offline
```

The writer retains the evidence file's SHA-256 locally and queues only the
version-1 evaluation. Retain the original reviewed evidence and its private
lookup. If the referenced execution is absent, record or recover it before
repeating the same evaluation. An execution status or stage decision never
creates an evaluation.

```json
{
  "version": 1, "kind": "evaluation",
  "id": "6587e66b-963c-4ba0-b59a-4eff5cbb0ff3",
  "execution": "ae4d3aa9-15f3-4dd0-9069-eaa01f21ad70",
  "at": "2026-12-13T00:02:00Z", "method": "test", "outcome": "accepted"
}
```

Use `test`, `review`, `integration`, `manual` or `user` evidence. Outcomes are `accepted`, `rejected` and `unverified`. A consumer must validate references, retry chains and evaluation supersession within the same execution. Hold orphans, cycles and contradictory assessments for reconciliation. For comparable work, divide the sum of all costs including unsuccessful attempts and review by the number of accepted comparisons. Report missing cost coverage separately. Do not promote a model from a pilot.

## Delivery and recovery

Keys use `model-effort-router/v1/{executions,stages,evaluations}/<id>.json`. The SQLite ledger retains immutable canonical bytes, including sent receipts. Each submission commits locally before any network call. Keep the ledger private and preserve it for reconciliation. No automatic expiration is configured.

- A [conditional creation](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html) prevents overwrites. The writer reconciles even a timed-out upload through [checksum readback](https://docs.aws.amazon.com/cli/latest/reference/s3api/head-object.html) and requires SSE-KMS. A conflicting object remains pending. Investigate the original and local inputs rather than overwriting it.
- Exit 0 confirms no backlog or an explicit offline enqueue. Exit 1 means some records remain pending. Exit 2 indicates invalid input, identity conflict or a local error. Check the private inputs and repeat unchanged after recovery. Verify the returned ID and total pending count. Each non-offline call tries up to four records by default, with a maximum batch of 32. Run flush until pending is zero, stopping to investigate if no progress occurs.
- Disable submissions by withdrawing the host opt-in. Retain unsent records. This workflow does not schedule an evaluator, change host permissions or activate a routing map.

## Report a snapshot

`execution_report.py` reads a local copy of the records and prints outcome counts per origin and per model, effort, category, stage and permission mode. It needs no store, credentials or network, and it never changes the snapshot. Called as shown below, it writes no file and lets Python write no bytecode cache for the modules it imports. Python may still cache the modules of its own startup before the command runs, for example when `PYTHONPYCACHEPREFIX` names a new directory; start Python with `python3 -B` to prevent that. Copy the three record prefixes into one directory as `executions`, `evaluations` and `stages`, keeping each file as `<id>.json` with its delivered bytes. Keep a real snapshot in a private directory outside Git. Run from the SDLC skill directory.

```sh
python3 scripts/execution_report.py references/execution-report-example/snapshot
```

This [synthetic example](execution-report-example/) prints exactly its [expected report](execution-report-example/report.json). The same snapshot always gives the same bytes, in UTF-8 whatever output encoding or buffering mode the environment sets. Exit 0 prints the report as JSON, and the operating system accepted every byte of it on standard output. Exit 2 prints nothing on standard output. Standard error then holds the fixed usage line for wrong arguments, or `Snapshot inconsistent: <reason>. Reconcile before analysis.` Error text never repeats a path, an ID or record content. No partial statistics are reported. Correct the snapshot or its source records and rerun. Exit 1 means that it did not: standard output was closed, full or limited, or could not take the bytes at that moment. Standard error then says `Output incomplete: writing to standard output failed.` Discard whatever arrived and rerun. A non-blocking output that is not ready counts as incomplete; the command does not wait for it. An ordinary blocking output is waited for, as in any program. The command does not check what happens to bytes after they were accepted. The line on standard error arrives only when standard error accepts it. Put `--` before a path that starts with a hyphen.

| Reason | The snapshot has |
| --- | --- |
| `layout` | Anything other than the three directories of regular files of at most 16384 bytes. Neither the snapshot directory, as the path names it once `.` and `..` are removed, nor any entry in it may be a symlink; a symlinked parent directory is allowed. A path that names no existing directory, or whose `..` follows a symlink to another place, is refused too |
| `record` | A file that fails the schema, differs from its canonical bytes, is not named after its ID or sits in the wrong directory. An execution whose model name contains a UUID, with or without hyphens, is refused too, because the model name is printed. Other encodings of an ID are not detected |
| `duplicate-id` | One ID in two directories |
| `orphan-evaluation` | An evaluation of an absent execution |
| `retry-link` | A `retry_of` whose target is absent or has another task, comparison or origin |
| `comparison-scope` | One comparison shared by executions of different tasks or origins |
| `retry-chain` | A comparison whose retries fork, loop or start from more than one first attempt |
| `supersession-link` | A `supersedes` whose target is absent or evaluates another execution |
| `supersession-chain` | Evaluations of one execution that fork or loop |
| `evaluation-conflict` | An execution with more than one evaluation that nothing supersedes |
| `cost-overflow` | Costs whose sum is not a finite number |

Checks run in the order of the table, and the first failure decides the reason.

Read the report, format 1, as follows.

- `input_sha256` identifies the snapshot. It is the SHA-256 of one line `<directory>/<id>.json <SHA-256 of the file>` per record, sorted. `records` counts the files per directory. Stage records appear there only.
- `origins` always holds `live`, `pilot` and `synthetic`, each with a `summary` and its `groups`. Origins are never combined.
- `tasks` counts the distinct tasks among the comparisons of that summary or group. A task with comparisons in several groups counts once in each, so group values can add up to more than the summary. `status` counts attempts by their recorded status.
- An attempt is one execution. A comparison is a first attempt with its retries, and `retries` is attempts minus comparisons. A group holds the comparisons whose first attempt used that model, effort, category, stage and mode. Its retries count in the same group even when they used another model.
- `first` and `final` count comparisons by the outcome of their first and last attempt. An attempt takes the outcome of its current evaluation, or `unverified` without one.
- `duration_ms.total` sums the `known` attempts. `missing` counts absent or null durations.
- `cost.total_usd` sums every attempt, failed ones included. `cost.per_accepted_usd` divides that sum by the comparisons whose final outcome is `accepted`. Both are rounded to six decimals. Both are `null` unless every attempt carries a cost on one basis, and `per_accepted_usd` is also `null` without an accepted comparison. `basis`, `usage` and `missing` show the coverage.

Cost covers only the attempts of a comparison. A review or verification recorded as its own comparison is not added to the work it checked. Small groups say little, and a pilot still promotes no model. Treat a report built from real records as private.

## Audit whole tasks

Run `python3 scripts/task_outcomes.py "$SNAPSHOT"` against the same local
snapshot layout as the per-pair report. Use a separate snapshot per comparable
cohort and policy arm. Assign a distinct task UUID to each replicate. Include
all roles, failed attempts and retries and their costs.

The format-1 per-pair report accepts at most one active evaluation chain per
execution and refuses a snapshot with independent active evaluations
(`evaluation-conflict`). The whole-task audit combines independent evaluations
by consensus and requires one stage per retry chain. Format 1 can report an
otherwise valid cross-stage retry, while the whole-task audit counts
the affected task as invalid and suppresses the cost ratio for its origin.
For new records intended for both reports, keep retry chains within a stage
and record at most one active evaluation chain per execution.

Every new execution, including an offline enqueue, must leave its comparison
as one complete retry chain in the same store, task, origin and stage. Start a
comparison with a root and extend its single tail. `--strict-chain` remains
accepted for execution records as a legacy option. A rejected append creates
no execution row and triggers no delivery.

If a new retry is rejected because its predecessor is missing, record the
original reviewed predecessor in the same store and resubmit the retry with
the same ID, link and bytes. If a historical comparison already contains a
retry with a missing predecessor, append that exact reviewed predecessor only
when it completes the entire same-scope chain. The writer preserves existing
event bytes. If the predecessor cannot be recovered, retain the unresolved
record for reconciliation. Byte-identical canonical replay stays idempotent
even for historical comparisons with invalid chains. Reusing an ID with
different canonical bytes is rejected. `flush` can still deliver historical
records.

A recorded pass requires a completed final attempt in every comparison,
agreement among active evaluations and no unresolved final stage decisions.
A rejection vetoes a pass. A missing evaluation on a final attempt leaves
success unverified. Verify required gates and cohort completeness separately.
Broken attempt chains quarantine the affected tasks. Mixed cost bases,
unknown costs, snapshot usage, invalid or unverified tasks, or no passes
suppress `recorded_per_accepted_usd`. This attempt-only statistic includes
recorded attempt costs. Use the estimate below to account for separate
orchestration, routing and infrastructure charges. The format-1 per-pair
report remains available for the same snapshot.

### Interpret attempt coverage

Both `finish` and the task audit return `coverage` with `measured`, `missing`
and a `reasons` object. Finish covers the current task and origin in the
outbox at commit. The audit aggregates all tasks per origin from the
explicit snapshot, including snapshots consolidated across stores. Compare
the two with a canonical single-task snapshot. Every recorded role and retry
counts, regardless of outcome. Verified zero cost counts as measured.

| Reason | Action |
| --- | --- |
| `usage-unavailable` | Check finalized boundaries and counters for unknown usage. |
| `snapshot-only` | Supply finalized attempt usage. A priced sample still leaves an attribution gap. |
| `cost-unavailable` | Check rate support for a finalized attempt with unknown cost. |
| `mixed-cost-basis` | Compare measured costs on a common basis. |

Each missing attempt contributes one reason, with usage checked first.
The audit's existing `missing_cost` still counts attempts with unknown
cost basis. A successful retry leaves its predecessor's gap visible.
Correct evidence before enqueue. If evidence cannot be verified, record the
original attempt with unknown usage. Use the reported actions for future
captures and comparisons, and preserve any committed event bytes.

### Estimate standard text API equivalents

For a separate estimate run
`python3 scripts/task_outcomes.py "$SNAPSHOT" --estimates "$MANIFEST"`.
Use a private JSON object keyed by the existing execution and task UUIDs.
This example describes one execution with one request and one task.

```json
{
  "attempts": {
    "ae4d3aa9-15f3-4dd0-9069-eaa01f21ad70": [
      {"uncached": 1000, "read": 100, "write_short": 0, "write_long": 0, "output": 200}
    ]
  },
  "overhead_usd": {"e4fe6307-0656-4c62-b48b-1be30d80fc42": "0.001"}
}
```

Use complete request lists from verified metering. Split input tokens into
four disjoint counts. Include billable reasoning once in output. OpenAI short
and long writes mean 30 minutes and 12 hours. Claude writes mean 5 minutes and
1 hour. Use zero writes for implicit-only Gemini caching. Apply Haiku's long
prompt rate per request, including cache reads and writes. Never treat a
session sample or a missing counter as complete usage. Omit the attempt from
the estimate manifest if the split is unknown. Record the coordinator once as
its own comparison on the same task. If the coordinator reuses a session and
its task-specific usage cannot be isolated, retain its execution with unknown
usage and cost. Retain failed attempts and retries as executions.
Add each task's other costs once, including routing, abstentions and tools.
Use a decimal string for known all-inclusive overhead, including verified
zero. Alternatively pass an object like
`{"other_usd":"0.001","jev_input_tokens":[700,300]}`. List the integer input
count for each Jev call once and exclude Jev from other costs. Grouped and
retry-decision route records retain `jev_input_tokens` when returned, including
on a valid hold or abstention.
Check provider usage separately for missing or failed calls. Omit the entire
task overhead entry if any component is unknown.

Take the first before checkpoint after any READY prelude has finalized.
That prelude stays outside all attempt intervals. If it belongs to the task
and its cost is verified, include it once in `overhead_usd` (`other_usd` in
the structured form). Earlier unrelated work stays outside task accounting.
If READY or another required overhead component is unknown, omit the task's
overhead entry. The audit withholds the whole-task estimate and cost per
accepted task even when all recorded attempts are measured.

[Rate card](../assets/text-rates.json) prices are USD per million standard
text tokens. Verify each release and date against its listed source before
updating. Other service tiers, media, regional premiums, subscriptions and
discounts are outside this comparison. Missing usage or overhead suppresses
the estimated ratio. The partial token subtotal and the original reported
or billed ratio stay separate. Check actual invoices independently.

### Capture text usage from a dedicated session

Use optional capture for finished, fully metered, text-only attempts. Verify
that each runtime session belongs to exactly one execution, spans its entire
work and contains no unrelated turns. Check completion, session boundaries,
model and effort against the host. A well-formed file alone cannot prove
completeness. Exclude reused sessions, missing turns, unexplained collector
warnings and unverified counters. Keep the sources and output private.

After a dedicated coordinator session finishes, capture its usage from another
authorized context. Record that coordinator run as its own comparison on the
same task. Record a separate [explicit evaluation](#evaluate-and-hand-off) of
the coordinator execution with reviewed evidence for its result.

Prepare the original reviewed version-1 event with `usage` and `cost_basis`
set to `unknown` and `cost_usd` set to null. In a private source file, put one
entry with `session_id` and `path` from the example below, without the outer
execution UUID key. Add `reasoning_tokens` only for the Antigravity format
described below. Provide the source manifest as a private absolute path.

```sh
python3 scripts/execution_records.py record --store "$STORE" --event "$EVENT" \
  --session-source "$SOURCE" --offline
```

One transaction queues the enriched event and reserves the launcher and native
session identity in the local outbox. The uploaded version-1 event contains
inclusive input, cache details, output and the standard estimate. The session
identity hash and the normalized request buckets stay in the outbox. If a
source is refused or metering is incomplete, reconcile the queued event first.
If it is absent, submit the original unknown event under the same UUID before
appending a retry. Preserve any existing canonical event. Use `flush` for
delivery recovery.

### Meter an attempt in a reused session

Select the native session and source on the host. Use the dedicated source
shape with exactly `session_id` and `path`, plus `reasoning_tokens` for
Antigravity Gemini. Keep both checkpoints and the pair manifest private.
Capture the before checkpoint at the observed boundary before attempt work
begins, and the after checkpoint once its billable records have finalized.

```sh
umask 077
python3.11 -B scripts/session_usage.py checkpoint --model "$MODEL" \
  --session-source "$BEFORE_SOURCE" > "$BEFORE"
# Run the attempt and verify native closure before capturing the end.
python3.11 -B scripts/session_usage.py checkpoint --model "$MODEL" \
  --session-source "$AFTER_SOURCE" > "$AFTER"
python3.11 -B scripts/execution_records.py finish --store "$STORE" --event "$EVENT" \
  --started-at "$STARTED_AT" --session-source "$PAIR"
```

Use a launcher-qualified model such as `antigravity/gemini-4-neon`.
Proceed after both capture commands exit 0. The pair file has exactly
`{"before":"/private/before.json","after":"/private/after.json"}`, with
absolute paths to the two checkpoints. Offline `record` accepts the same
pair in `--session-source`. Reuse an after checkpoint as the next before
checkpoint only when it marks the actual start. Capture a fresh start after
any intervening work.

- For Claude use complete request records with stable request and message IDs
  and a final `end_turn`. A `tool_use` needs a recorded tool result before
  the next distinct assistant request. The writer checks later records for
  conflicting copies of those request or message IDs, including a final JSON
  record without a newline. If the source has a partial record, let the log
  settle before retrying. Identical repeats and unrelated later usage stay
  outside the measured interval.
- For Codex use matched `task_complete` endings and per-request counters
  that reconcile to the cumulative delta. For both providers keep the
  append-only source available through the latest prior claim, even when
  submitting an older interval. Native interruptions or incomplete endings
  inside the slice leave usage unknown. An externally failed attempt can be
  measured when native closure and all billable records are verified.
- For flat-rate Antigravity Gemini verify contiguous responses and all
  cumulative counters at both boundaries from the same native session
  origin. Supply independently verified thinking as the integer
  `reasoning_tokens`, including an observed zero. Never compute it as a
  residual from the ccusage totals. Each selected row must reconcile and
  the pair must advance without counter regressions. For unavailable
  continuity or counters, record unknown usage without a pair.

The outbox permits adjacent and separated claims on one provable lineage.
Overlaps, forks and either order of whole-session and slice claims conflict.
The updated writer installs a persistent SQLite guard with the first slice
or on its next successful write to an existing slice-enabled outbox. The
guard rejects whole-session inserts for sessions with slices, including
inserts issued by older writers. Mixed writers and downgrades remain
unsupported. Use only current slice-aware writers for such an outbox.

For a rejected submission, review the boundaries, counters and existing
claims. After an ambiguous response, retry the identical event and reviewed
evidence under the original execution UUID. When no event was committed,
correct the evidence and resubmit, or record the original attempt with
unknown usage. Preserve committed events and claims.

### Export the recorded usage bindings

Use the original outbox with a snapshot of its canonical execution events.
The exporter reads whole-session and slice bindings in one snapshot. It checks
stored requests and the estimate against the canonical bytes, omits executions
without bindings, and works after provider logs and checkpoints are removed.
Use the matching rate-card revision for this check.

```sh
umask 077
python3 scripts/session_usage.py "$SNAPSHOT" --store "$STORE" > "$MANIFEST"
```

After a successful export add only verified task overhead to `overhead_usd`
as described above, then run `task_outcomes.py "$SNAPSHOT" --estimates "$MANIFEST"`.
The whole-task estimate prices each stored request once and adds task overhead
once. The audit reports the recorded attempt-only ratio separately.

### Convert historical explicit sources

From the SDLC directory, prepare a local JSON object keyed by execution UUID.
Use the runtime session ID, which can differ from the host agent ID. Paths
are relative to the working directory or absolute. For example:

```json
{
  "ae4d3aa9-15f3-4dd0-9069-eaa01f21ad70": {
    "session_id": "example-session",
    "path": "private/session.jsonl"
  }
}
```

Run with a fresh output path in a private directory.

```sh
umask 077
python3 scripts/session_usage.py "$SNAPSHOT" "$SOURCES" > "$MANIFEST" &&
  python3 scripts/task_outcomes.py "$SNAPSHOT" --estimates "$MANIFEST"
```

This historical converter reads only listed files and the snapshot. It uses each
execution's recorded model and emits token buckets with unknown overhead.
Fill verified overhead as described above before comparing complete costs.
Any invalid source stops conversion. Resolve the mismatch or omit that
execution and report the gap. Never infer a zero charge from a tool default.

- Claude Code JSONL requires a final end turn, stable request and message
  IDs, consistent repeated usage and explicit 5-minute and 1-hour writes.
- Codex JSONL requires complete turns with model context and cumulative
  counters. Skip unchanged totals. Each increment must match the last
  request. Subtract cache reads from input and require reasoning already
  included in output. Unsplit cache writes are unsupported.
- For Antigravity CLI with flat-rate Gemini text, set `path` to a private
  [ccusage Antigravity](https://ccusage.com/guide/antigravity/) 20.1.3
  `antigravity session --offline --json` export restricted to the intended
  databases. Add `"reasoning_tokens": 42` to the source entry, replacing 42
  with independently verified thinking tokens from provider metering.
  Require a single model, no writes and exact agreement with total tokens
  after adding thoughts to visible output. Only these linear rates allow
  one session bucket to replace the individual requests. Gemini CLI logs
  have a separate format and are outside this adapter.

Recheck formats when clients change. This step does not install collectors,
query providers, use reported dollar values or modify execution records.
