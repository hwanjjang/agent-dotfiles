---
name: issue-writing
description: "Write concise, implementation-ready issues (Jira, GitHub, or any tracker): problem/goal, required changes, and agent-verifiable completion criteria. Use whenever creating, drafting, or rewriting an issue, ticket, or bug report."
user-invocable: true
---

# Issue writing

Write for the person who will implement the issue.

Use this skill for body composition. Follow the shared
[issue workflow policy](../../policies/issue-workflow.md) for creation, updates,
comments, handoff, closure, publication authority and conflict handling.
Keep the linked policy resources available when distributing this skill.

## Structure

```markdown
## Problem / Goal
<What is wrong or what must be achieved, and why it matters. 1–3 sentences.>

## Required changes
- <Concrete change: component, behavior, or file affected>
- ...

## Completion criteria
- [ ] <Objectively checkable condition>
- [ ] ...
```

Add a section such as "Context" or "Reproduction" only when the implementer cannot start
without it (for example, steps to reproduce a bug, error output, or a link to the source
decision).

## Writing rules

- Name the affected behavior and intended outcome in the title.
- State the problem/goal, required changes and completion criteria explicitly.
- Ground each required change in the request or current agreement. Describe
  the required behavior and include implementation details only when agreed.
- If an unresolved decision affects scope or acceptance, ask the owner or label
  it as open in a separate note. Keep it open in later drafts until resolved.
- When needed to reproduce a bug, include the trigger, observed behavior and
  expected behavior.
- Include background or side information only when implementation directly depends on it.
- Avoid both extremes: sentences so compressed that meaning is lost, and explanations so
  long that the core point is hard to find.
- Use jargon, abbreviations, and internal names only when needed. If the context does not
  make a term clear, add a short explanation.

## Checklist rules

- Include only checks needed to establish the agreed outcomes. Suggest optional
  checks separately when useful.
- Prefer items an agent can verify directly (a command passes, a file or setting exists,
  an API returns a given response, a link resolves).
- Exclude subjective items or items that need human judgment (e.g. "code is clean",
  "UX feels good").
- Exclude duplicate items and obvious process steps (e.g. "open a PR", "write code").
- Word each item so it is unambiguously done or not done.

## Outcome selection

Use a few observable outcomes, enough to cover the requested behavior, rather than
turning every implementation step or evidence item into a criterion. Group checks
under the outcome they establish; no fixed criterion count is required. Reuse
adequate existing evidence and retain essential authority, transaction-safety and
critical-capability checks. Unsupported capability must be constrained or reported
blocked, not compensated for with unrelated verification.

| Criterion kind | Decision | Meaning |
| --- | --- | --- |
| `outcome` | `KEEP` | A distinct observable user or system result. |
| `process` | `OMIT` | An implementation step; place it in the plan when needed. |
| `duplicate` | `CONSOLIDATE` | Attach its useful evidence to the existing outcome. |

## Final review

Before creating or updating an issue, reread the body from the implementer's
perspective. Check that they can answer these questions from the body or its
link to the designated specification.

1. What outcome is agreed and why does it matter?
2. What should change and which limits or exceptions apply?
3. Which observable results are required to establish the agreed outcome?

Revise unclear answers. Return the draft or publish according to the shared
policy's authority and publication rules.
