# Reviewable PR workflow

Use when planning, preparing or updating pull requests. This policy adds no
lifecycle stage and requires no issue, stack tool, or parallel agents for local
work. The destination's review requirements and existing task authority apply.

## Record actual execution

For new AI-authored changes, put one line per task and actual execution in the
PR body or its review record. For commit-only work use the same format as a
[Git trailer](https://git-scm.com/docs/git-interpret-trailers) after a blank line.
Use the destination template and existing publication authority.

```text
AI-Execution: task=T1 role=builder model=codex/gpt-6.2-sol effort=medium
AI-Execution: task=T1 role=design-reviewer model=claude/claude-sonnet-5-5 effort=high
AI-Execution: task=T1 role=reviewer model=antigravity/gemini-4-neon effort=high
```

`role=builder` is the routed builder, `role=design-reviewer` the pre-build
design and plan reviewer and `role=reviewer` a code reviewer.

Record the observed launcher/model ID and effective effort, including changes
during fixes. Distinguish each reviewer and design reviewer. Append the reviewed
`head=<sha>` or round where available. Retain prior attempts and deduplicate
repeated publication of the same record. If a value cannot be verified, write
`unknown` and flag the evidence gap. Never infer it from a preset, recommendation,
failed launch or reviewer identity. Unknown settings cannot satisfy mandatory
verification. Omit private identifiers and input text. Read back the PR or
parse the new commit with `git interpret-trailers --parse`. Do not rewrite
existing history to add metadata.

## Choose the merge units before implementation

Give each PR one coherent purpose and a verifiable result on its intended base.
Keep the related tests, documentation, configuration and map changes with the
behavior they describe. Separate unrelated work and substantial mechanical
refactors; do not split by a fixed line, file or time limit. A large generated
diff may need a short explanation rather than artificial fragmentation.

For multi-part work, use [planning-and-task-breakdown](../skills/planning-and-task-breakdown/SKILL.md)
to produce the task graph and PR map. Tasks describe assignable work; PRs describe review and merge units.
Several tasks can share a PR, and a task can span several PRs when acceptance and
remaining work are explicit. Do not assume one ticket means one PR.

Independent PRs start from the destination's integration branch. A dependent PR
targets its parent branch while that parent is unmerged, with the relationship
visible to reviewers. After a parent lands, reconcile the child's base and rerun
affected checks. A single PR needs no separate stack plan.

Every main-merge unit must pass its applicable checks. Test-first failing evidence
is development evidence, not permission to merge a broken intermediate PR.
The planning skill owns wide-refactor decomposition; incomplete internal tasks
must not be presented as independently merge-ready PRs.

## Prepare, update and integrate

Use [make-pr-easy-to-review](../skills/make-pr-easy-to-review/SKILL.md) for author-side
preparation and description writing. If explanation
cannot make the scope coherent, propose a split. Unrelated new work belongs in a
separate PR rather than being appended to an existing reviewed candidate.

One coordinator owns branch/base changes and other shared stack mutations.
Parallel workers own bounded changes, not competing rebases or pushes. Record
the actual head and base behind review and verification evidence. Changed code,
contracts or base invalidate affected evidence; matching patch IDs alone do not
prove compatibility. Preserve review findings and recheck the combined candidate.
Land dependencies before dependents, only within existing merge authority.

Local preparation, external publication, history rewriting and merge are distinct
actions. Reuse authority already supplied, but do not infer a rewrite or force-push
from a generic request to improve reviewability. Preserve unrelated work, human
edits and repository protections. A stale remote head requires reconciliation,
not an overwrite. Draft/ready status follows the actual candidate and destination
conventions; this policy mandates neither all-draft nor all-ready PRs.

[Evidence](evidence.md) owns truthful verification claims;
[issue workflow](issue-workflow.md) owns tracker writes, issue completion and
closing references; [security](security.md) owns disclosure boundaries. A PR
preparation result is not an independent review or a merge authorization.

## Post-merge cleanup

After verifying that a PR is merged on the remote target branch and required
durable records (PR comments, issue updates, or selected tracked evidence) are
in place, clean up **task-owned** disposable files and runtime resources rather
than leaving them behind on the host:

- **Build and generated outputs:** task-created build directories, compiled test
  binaries, intermediate bundles, derived build data, and temporary coverage or
  package outputs that are not maintained deliverables or shared toolchain
  caches.
- **One-off temporary and scratch files:** `/tmp` scratch files, throwaway
  verification or reproduction scripts, temporary test databases/fixtures,
  one-off dumps, debug logs, and unreferenced local captures created solely for
  the task.
- **Emulators, simulators, services, and temporary workspaces:** Android
  emulators, iOS simulators, ephemeral Docker containers/volumes/networks,
  local dev/test servers, headless browser sessions, temporary review checkouts
  or permission profiles, and task-created linked Git worktrees (`git worktree
  remove` followed by `git worktree prune`) plus the merged local feature branch
  (`git branch -d`; use forced branch deletion only after confirming remote
  squash/merge integration).

Apply strict ownership and safety limits before deleting or stopping anything:

1. **Verify task ownership first.** Record created paths, PIDs, container IDs,
   worktree paths, and booted emulator/simulator IDs during the task; stop or
   remove only resources confirmed to belong to the merged task.
2. **Never delete pre-existing, shared, or durable state.** Preserve user-owned
   or previously running emulators/simulators, servers, containers, unrelated
   worktrees, uncommitted user work, shared SDK/package caches, credentials,
   tracked files, durable evidence, and rollback backups.
3. **Avoid blanket destructive commands.** Never run `git clean -fdx`, broad
   `rm -rf` on shared parent directories, unscoped `killall`/`pkill`, blanket
   shutdown/deletion of all simulators/emulators, or unscoped container/volume
   prunes to clean a single task.
4. **Report cleanup honestly.** Summarize what was removed/stopped, what was
   intentionally preserved (and why), and any cleanup failure or skipped item.
   A cleanup failure does not undo a verified merge, but never claim the
   workspace is clean without observing it.

## Sources and adaptations

Selected 2026-10-17. The [decision record](../docs/decisions/pr-workflow.md) pins
sources and distinguishes community reports from effectiveness claims. This
policy synthesizes pstack's PR planning and verified sequencing, Matt's outcome
slicing, and Addy's focused changes. It omits their full runtimes, numeric size
gates, fixed labels and automatic publication. GitHub stack tooling remains
optional and uninstalled.

### Upstream license notices

MIT License

Copyright (c) 2026 Lauren Tan

Copyright (c) 2026 Matt Pocock

Copyright (c) 2025 Addy Osmani

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
