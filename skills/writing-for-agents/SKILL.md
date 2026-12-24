---
name: writing-for-agents
description: Write, revise or audit agent-consumed skills, policies and instruction entry points with precise triggers, reachable references and observable completion criteria.
---

# Write instructions agents can use

Use when authoring or auditing a skill, policy or instruction entry point. Start
with the intended behavior, target clients and existing authority. Deliver a
focused document with reachable references and checked behavior. Follow the
host's skill-creator contract when creating or changing a skill.

1. **Locate the owner.** Find where the rule already lives. Edit that authority
   and link to it. Preserve the user's task, authorization boundaries and
   existing entry-point conventions.
2. **Make the trigger discriminating.** A description or context pointer should
   say what the document does and when to read it. Cover distinct cases without
   repeating synonyms. Narrow wording that would trigger on unrelated work.
3. **Keep the main path readable.** Put shared steps and short branch decisions
   in the entry point. Put substantial branch details in a supporting file and
   link it at the decision that calls for it. Keep each rule and its exceptions
   together at their source. Resolve links from the document that owns them.
   Keep skill-owned references inside the package. For shared policies, give
   the client a usable canonical location or a verified way to resolve it.
   When checking links through an installed directory alias, use the
   [shared verification example](references/alias-check.md).
4. **Define observable completion.** State the input, expected result and evidence
   needed to recognize completion. Match procedural detail to actual risk and
   use checkpoints where they resolve a decision.
5. **Prune and verify.** Remove duplicate, stale and generic guidance. For
   wording-only edits, check only the text and affected links. When behavior,
   discovery, references or invocation change, check the affected parts
   separately. These can include the active instruction chain, installed
   files, native discovery, reference access and observed task behavior.
   Use the project's maintained commands and a fresh session for each
   behavior check.

When a change or audit concerns instruction discovery, reference paths or
invocation, open the reference for each intended target. Check every intended
client when shared behavior changes. Routine skill use, ordinary prose and
wording-only edits can skip these references.

- [Codex](references/codex.md)
- [Claude Code](references/claude-code.md)
- [Antigravity CLI (agy)](references/antigravity-cli.md)

For other clients, use their current docs and discovery checks.

For this repository, AGENTS.md remains the maintenance authority and CLAUDE.md its
small importing entry point. Other projects retain their own layout. Installation
and account changes require separate authority.

See [provenance](provenance.json) for source and adaptations and [MIT](LICENSE)
for the license.
