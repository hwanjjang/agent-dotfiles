# Verify instructions and skills in Codex

## Find the instruction source

Check Codex home and start a fresh session in the intended working directory.
Codex builds its project chain from the repository root to that directory.
At each location an applicable `AGENTS.override.md` masks the corresponding
`AGENTS.md`. Project fallback filenames apply in configured order after those
names. When a rule is missing, check the starting directory, empty files,
override and fallback candidates, and the combined `project_doc_max_bytes`
limit. A shared file reached through a prose pointer needs a separate read.
[OpenAI instruction guide](https://developers.openai.com/codex/guides/agents-md/)

## Verify skill selection

Inspect `/skills` or the app server's `skills/list` in the same workspace.
Check repository `.agents/skills/` roots along the working directory chain and
the user, admin and system roots. Same-name entries can coexist in the picker.
Identify the intended package by path before testing selection.

Use `$skill-name` to invoke explicitly. In a new session try a natural request
without naming the skill. Starting with CLI 0.176.0, the model's initial list
shows names and locations by default. Use a name that identifies the work and
keep the package description precise for clients that expose it. In
`agents/openai.yaml`, `policy.allow_implicit_invocation: false` restricts
native invocation to explicit selection. File tools can still read an
accessible `SKILL.md`.
[OpenAI skills guide](https://developers.openai.com/codex/skills/)

In a disposable project, give the root and nested instruction files distinct
harmless rules. Compare fresh runs with and without a nested override. Select
the intended skill, then check the actual path and the output of the linked
resource's rule. For an explicit-only fixture, record the explicit result and
check the trace of a fresh natural request for native implicit activation.
Record ordinary file reads separately. If the trace cannot distinguish the
two, mark native activation unverified.

For a skill installed through a directory alias, use the
[shared alias check](../../../docs/client-verification.md#check-installed-skill-aliases)
with a workspace `.agents/skills/` root.
