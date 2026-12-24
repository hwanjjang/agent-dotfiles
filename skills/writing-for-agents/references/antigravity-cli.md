# Verify instructions and skills in Antigravity CLI (agy)

## Find the rule source

Check global `AGENTS.md` and `GEMINI.md` under `~/.gemini/` and
`~/.gemini/config/`. Check workspace rules from the directory where you
start `agy` up to the repository root. Open a nested workspace when testing
rules below the current workspace. Applicable rules can load together. Check
for a missing shared pointer, conflicting rules, and a missing or invalid
`trigger` in modular rules. Verify the trigger's scope for always-on,
model-selected or glob rules. agy lacks the App's manual rule mentions.
Inside a rule, `@[label](path)` includes content and `@filename` supplies a file
reference. Verify the effective content for the form you use.
[Antigravity rules guide](https://antigravity.google/docs/rules/)

## Verify skill selection

Use `/skills` to inspect the source group and selected package path.
Among personal sources, `~/.gemini/config/skills/` takes precedence over
`~/.agents/skills/` on name conflicts. Check workspace skills and manifests
and the higher-priority CLI roots `~/.gemini/antigravity-cli/skills/` and
`~/.gemini/skills/` when the wrong copy wins. The repository's
[opt-in agy installer](../../../account/README.md#antigravity-cli-agy)
delivers its pointer through `~/.gemini/AGENTS.md` and links skills under
`~/.gemini/config/skills/`. Native discovery from `~/.agents/skills/` can
succeed with that pointer absent.
[Antigravity customization discovery](https://antigravity.google/docs/customization-discovery/?tab=cli)

With slash invocation enabled, try `/skill-name` explicitly.
`disable-slash-command: true` hides the slash command and disables direct slash
invocation. The agent can still select the skill automatically. Verify any
required restriction on automatic selection for the installed version
before relying on it.
[Antigravity skills guide](https://antigravity.google/docs/skills/)

In a disposable workspace, compare a fresh session with a shared-rule pointer
to one with only a discovered skill. Use distinct results in same-name skills
to confirm the winning source. With the slash command disabled, use a fresh
natural request to check automatic selection and whether the relevant
reference affected the output. A single implicit miss leaves automatic
selection unverified.

On December 24, 2026, a synthetic slash-command pair on agy 1.6.4 with
`gemini-4-carbon-low` used the same workspace layout. The unhinted run read
the decoy at the lexically resolved path and missed the exception. The run
with a layout hint read the intended policy and applied the exception. Use the
[shared alias check](../../../docs/client-verification.md#check-installed-skill-aliases)
with `.agents/skills/` to inspect file reads and retest the shipped skill.
