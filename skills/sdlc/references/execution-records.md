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

## Link a committed stage

After each accepted `sdlc_state.py finish`, use a separate manifest with exactly `version`, `task` and `origin` copied from the execution. Supply the SDLC task slug locally. For example, after the first plan iteration run

```sh
python3 scripts/execution_records.py stage --store "$STORE" --event "$MANIFEST" \
  --root "$ROOT" --task "$TASK" --stage plan --iteration 1
```

The command derives an opaque ID from the private task UUID, original state identity, stage and iteration. Only the decision and completion time come from the finished receipt. A blocked gate or a human decision is separate from an execution failure. Never count stage summaries as extra runs. On resume reconcile finished iterations against local acknowledgments. Repeat missing submissions with the same manifest before archiving state. A reporting failure does not change a gate.

## Evaluate and hand off

Send evaluations using the same `record` command. Assign a fresh ID and reference the exact execution. A correction adds `supersedes` with the previous evaluation ID. Do not overwrite an earlier assessment.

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
