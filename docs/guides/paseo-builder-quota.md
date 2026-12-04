# Set up quota-aware builders on another Paseo host

Choose a Fable or Astra coordinator when starting a new Paseo agent. For an
implementation request, it selects a high-effort worker using the destination
host's remaining account quotas and keeps that worker for follow-up fixes.

## 1. Prepare the destination host

Run the following on the machine running the target daemon, as the user whose
agents will run the selector. For Docker, use the daemon container and persistent
storage visible to its agents. In a multi-host Paseo installation check the
selected host under **Settings → Host** against the local daemon status. The
coordinator, builders and usage query must target that same host and accounts.
Clear any CLI host override pointing elsewhere.

From a checkout containing this guide, check the prerequisites and install the
selector in a stable location (macOS/Linux shell):

```sh
paseo --version
paseo daemon status --json
paseo usage ls --help
python3 --version
mkdir -p "$HOME/.paseo/builder-routing"
install -m 600 scripts/paseo_builder_quota.py "$HOME/.paseo/builder-routing/paseo_builder_quota.py"
python3 "$HOME/.paseo/builder-routing/paseo_builder_quota.py"
```

For a nondefault daemon, pass the same target to both commands, and include it
in the coordinator prompt and every retry. For example, use
`paseo daemon status --home /path/to/daemon` and
`python3 "$HOME/.paseo/builder-routing/paseo_builder_quota.py" --home /path/to/daemon`.
For a specific endpoint use `--host localhost:6768` instead of `--home` in both.
Use an endpoint accessible from the agent's environment.

Use Python 3.7+ and a Paseo CLI supporting `usage ls --refresh --json`.
The install command replaces the file at this dedicated path on an update.
Keep local quota output private. A successful probe returns a builder key,
reason and remaining percentages. For example, a synthetic result with Opus
at 30%, Sol at 60% and Neon unknown selects `sol`. A failed command means the
probe could not obtain a report. Check the daemon target, CLI path and provider
sign-in from the coordinator's execution environment.

## 2. Save the profiles on that host

Enable **Settings → Host → Tools & prompts → Enable tools**. Under **Agent
profiles → New profile**, save these six named profiles with **High** thinking.
Verify each model, mode and effort exists on the destination before using it.
Use the regular Gemini Neon model. Keep accounts and provider settings local.

| Profile name | Provider / model ID | Mode ID | When to use |
| --- | --- | --- | --- |
| Coordinator · Fable | `claude/claude-fable-5-2` | `default` | Coordinate an implementation task |
| Coordinator · Astra | `codex/gpt-6.2-astra` | `auto` | Coordinate an implementation task |
| Builder · Opus | `claude/claude-opus-5-5` | `acceptEdits` | Implement when selected as opus |
| Builder · Sol | `codex/gpt-6.2-sol` | `auto` | Implement when selected as sol |
| Builder · Neon | `antigravity/gemini-4-neon` | `default` | Implement when selected as neon |
| Builder · Sonnet | `claude/claude-sonnet-5-5` | `acceptEdits` | Implement on explicit request |

Set the following **System prompt** on both coordinators. Substitute the installed
selector path if the host uses another location.

```text
Keep this coordinator session for the task. Stop at the plan for plan-only work.
For authorized implementation honor an explicit builder choice, including Sonnet.
Otherwise run python3 "$HOME/.paseo/builder-routing/paseo_builder_quota.py"
on the builder host before dispatch. Disclose an unknown-quota fallback. If the
probe fails or returns no builder, report the blocker. Read list_profiles, match
the returned key to Builder · Opus, Sol or Neon, and pass its provider/model,
mode and high effort to create_agent. Verify that the selected profile is
available. Give it the plan, decisions, revision, scope and acceptance checks.
Record the workspace and agent IDs. Send review fixes to that child using
send_agent_prompt. Only after a real quota block select a replacement with
--exclude for each blocked automatic candidate. Stop the old writer and hand
off the revision, working tree, open decisions and tests. Replan here if
assumptions change. Follow the host's independent review policy for the actual
implementation authors and verify the result before completion.
```

## 3. Verify a new session

1. Start a **new** agent with either coordinator profile. Ask it to list the six
   profiles, run the selector, and explain its choice without launching a worker.
   Confirm the reported model IDs and High effort against the host catalog.
2. For an end-to-end check, give the coordinator a small authorized change in
   a disposable workspace. Inspect its child in Paseo and confirm the selected
   model and High effort. Request a correction and check that the same child ID
   receives it. This step uses provider quota.
3. Repeat the probe with `--exclude sol` to exercise reassignment without forcing
   a real rate limit. The returned scores omit Sol. Repeat the flag to exclude
   more than one previously blocked candidate.

For each candidate the selector takes the lowest matching remaining percentage.
The largest positive score wins, with ties resolved in Opus, Sol, Neon order.
A missing or ambiguous account or an unavailable report produces an unknown
score. When no measured candidate has headroom and Neon's quota is unknown, the
selector returns Neon with that reason. If every eligible candidate is exhausted
or excluded and there is no such fallback, it returns a null builder and exits 1.
Usage percentages compare relative headroom across subscriptions.

To roll back, remove only these profiles in the destination host's settings and
remove the dedicated selector copy when no coordinator references it. Profile
changes apply when starting a new session.

[Paseo agent profiles](https://paseo.sh/docs/agent-profiles.md) ·
[Paseo orchestration tools](https://paseo.sh/docs/orchestration.md)
