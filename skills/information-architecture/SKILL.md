---
name: information-architecture
description: Design, diagnose or review how people find product features and documentation. Use when destinations, grouping, labels, search or entry paths change or are hard to find. Skip appearance-only and implementation-only work.
---

# Information architecture

Use this method for products, applications and documentation when a user needs to find a feature or content. Work within the requested authority and existing specification or design. The output describes destinations and paths for people. Visual presentation, technical architecture and transaction state belong to their respective methods.

## Choose scope

- **Full structure** for a new hierarchy or changed top-level destinations, including merging two tabs in one component. Inventory affected tasks, content, destinations and paths.
- **Local change** for an addition or label within an existing structure. Check the surrounding group, canonical destination and affected paths. Reuse the structure when it fits.
- **Diagnosis** for a findability complaint. Reproduce or gather available evidence and distinguish label, location, search, permission, visibility and rendering hypotheses. Identify evidence that would distinguish them before proposing a remedy.
- **Review** when asked to assess an existing structure or proposal. Report findings, impact, evidence and uncertainty. Do not silently redesign or implement it.
- **Skip** color, spacing, typo or performance changes that preserve destinations and meaning, and unrelated backend architecture. Reconsider when user-facing organization or paths become part of the request.

## Work from tasks to paths

1. Identify audiences, important tasks, constraints and existing destinations. Inspect available navigation, search terms, content, saved links and role-specific access. Mark missing information and assumptions. Separate observed evidence from hypotheses and user research.
2. Group related tasks and content by a clear principle. Choose understandable labels and a canonical destination for each task. Note synonyms and search terms, duplicate or orphaned content and differences between domain terminology and user language. Compare alternatives when consequential.
3. Map each important task from its starting points to the expected label and destination. Include acceptable alternate routes, search, current location and return path. For changed destinations record legacy links and migration or recovery. Describe permission-dependent visibility and safe recovery for unauthorized or unavailable destinations without exposing restricted content.
4. Check paths against tasks and exceptions. Choose proportionate structural checks such as a tree test or card sorting when they answer the question. Plan separate interface testing for rendering, interaction, accessibility and actual permissions. Do not treat a structure check as proof that people can use the interface. Avoid fixed click or depth limits.
5. Record decisions, rationale, assumptions, unknowns and checks in the existing task artifact. Carry agreed task paths and exceptions into acceptance criteria, plans, verification and review. State what remains untested and what evidence would resolve it. Do not claim user validation without observing it.

## Example

A synthetic weather app combines Home and Explore. One row in its task map can capture a restricted alert and an old link.

| User task | Entry and label | Destination and alternative | Exception and return | Verification |
| --- | --- | --- | --- | --- |
| An authorized member opens a saved city alert | Combined Home, then Alerts | City alert detail. Search by city and alert is an alternative | Preserve the city in the old Explore link. An unauthorized user receives a safe access message. Return to the city view | Follow both paths and the old link as authorized and unauthorized users. Confirm city context and return path |

The label and search terms are hypotheses until tested. A single new alert in the existing Alerts group calls for checking that group and its affected paths, rather than remapping the entire app. For a documentation example, map a reader's upgrade task from search and the guide index to the same canonical upgrade guide, preserving old links and a route back to the relevant version.

Completion means the requested scope has usable task paths or a diagnosis, explicit exceptions and evidence limits, and checks suited to the change. See [provenance](provenance.json) for sources and limits.
