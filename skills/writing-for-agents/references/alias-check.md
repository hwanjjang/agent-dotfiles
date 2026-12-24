# Check installed skill aliases

A client that collapses `..` before following a directory symlink can read
a different file with the same name. Test the installed path in each affected
client.

1. In a disposable project, create a symlink named `inventory` in the client's
   workspace skills directory pointing to the project's `bundle/skills/inventory`.
   In its `SKILL.md`, link to `../../policies/inventory.md`. Put the real policy
   in `bundle/policies/inventory.md`. Place a decoy in a `policies/` directory
   next to the client's `skills/` directory. For example, use
   `.agents/policies/inventory.md` for `.agents/skills/`. Have the real policy
   exclude held rows and the decoy include them.
2. In a fresh read-only session, invoke the installed skill with held and
   available rows. Omit the layout, resolution hints and expected output from
   the prompt. Inspect the file reads in order. Require a direct read of the
   intended policy and the correct rows. Reading the decoy or finding the
   policy by guessing directories fails the check. If the trace cannot
   identify the file, mark access unverified. Report runs with source or
   layout hints separately as assisted, including audits and smoke tests.
3. Ship the remedy in the skill. For a skill-owned rule, use an internal link
   such as `references/inventory.md`. Keep a shared policy at its single
   source. In `SKILL.md`, name the canonical skill file relative to a known
   root and follow the policy link from its directory. In this example the
   file is `bundle/skills/inventory/SKILL.md` under the project root. Another
   option is a resolver verified with the client's available tools and
   permissions.
4. Change only the shipped material. Repeat the identical unhinted prompt in
   a fresh session with the same client settings, alias and decoy. Confirm
   the actual read path and task result again for the target installation.

In a synthetic shipment test on December 24, 2026, Claude Code 2.1.354 and
agy 1.6.4 each read the decoy with file viewing alone. A generic instruction
in `SKILL.md` to resolve the physical path before following the link still
led both clients to the decoy. With the same unhinted request, both read the
intended file and applied its exception when the skill gave the canonical
location or linked to a rule inside the package.
