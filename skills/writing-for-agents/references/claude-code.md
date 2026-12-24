# Verify instructions and skills in Claude Code

## Find the instruction source

Check the starting directory, the effective Project instructions setting, and
the memory file list in `/context all`. Claude Code supports user and project
`CLAUDE.md` files and `@path` imports resolved relative to the importing file.
A project `CLAUDE.md` can import `@AGENTS.md` to keep shared rules in one place.
On versions with default direct `AGENTS.md` discovery, a local or project
`CLAUDE.md` in the startup path can suppress that discovery. An explicit
import provides a separate route. For a missing rule, verify the import target,
any approval required for external imports, exclusions, and when nested or
path-scoped instructions load.
[Claude Code memory guide](https://code.claude.com/docs/en/memory)

## Verify skill selection

Inspect `/skills` and the package behind `/skill-name`. For ordinary
same-named skills, enterprise scope wins over personal, then project.
Plugin skills use `/plugin:skill-name`. Check nested and added-directory
skills in the actual workspace before relying on a short name. The model's
skill listing has a size budget and can drop descriptions. Check its size in
`/context` and keep the trigger near the start of the description.

For an ordinary skill, the user can invoke it and Claude can select it.
`disable-model-invocation: true` keeps the user's slash command and stops
automatic selection. `user-invocable: false` hides the command and disables
direct slash invocation while allowing Claude to select it.
[Claude Code skills guide](https://code.claude.com/docs/en/skills)

In a disposable project, import a shared file from `CLAUDE.md` and make its
harmless rule observable in a fresh read-only prompt. Check what changes when
the import is absent under the same settings. Pair a slash invocation with a
fresh natural request to check the invocation control and verify that the
linked reference affects the result.

## Check installed directory aliases

In a December 24, 2026 synthetic probe, Claude Code 2.1.354 returned the decoy
result in all five runs without a layout hint, including slash and natural
requests. A `Read` trace confirmed access to the decoy at the lexically
resolved path.

In a disposable project, link `.claude/skills/inventory` to
`bundle/skills/inventory`. Add a `../../policies/inventory.md` link to the
skill and give `bundle/policies/inventory.md` and
`.claude/policies/inventory.md` different rules with observable results.
Try `/inventory` and a natural inventory request in separate fresh read-only
sessions. Leave both the layout and the expected result out of the prompts.
Check the actual `Read` paths and the result. A read from the `.claude` policy
identifies the decoy. If that happens, resolve the installed `SKILL.md` to its
physical path before following the relative link and repeat the check.
