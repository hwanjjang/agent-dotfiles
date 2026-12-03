# Frontend design skill

Adopted: 2026-12-03. Provisional with respect to community validation. The collection
had no skill for the visual design of a product UI. [Archify](../../skills/archify/SKILL.md)
draws diagrams and one-page explainers, and charts belong to the host's dataviz skill
where one is installed. [frontend-design](../../skills/frontend-design/SKILL.md) gives an
agent a design process for pages and interfaces it builds or reshapes as code.

## Source and selection

Selected anthropics/skills revision: `41bbe19d1a1a7eaab5e7bb9050a417e5c6cffc8f`, the latest
change to `skills/frontend-design` on 2026-12-03 ([#1713](https://github.com/anthropics/skills/pull/1713),
2026-09-03, "avoid generic design defaults"). Earlier rewrites landed on 2026-06-09 and
2025-12-04. The same SKILL.md ships as the claude-plugins-official `frontend-design` plugin
1.1.1, which moved there from anthropics/claude-code on 2026-10-26.

The package is two files, SKILL.md and its Apache-2.0 LICENSE.txt, with no scripts or
references. The skill asks the agent to identify the subject, audience and job; avoid five
named clusters of generated-looking design; write a short plan (four to six named hex
colors, typefaces and roles, a layout sketch, principles); check that plan against the brief
before coding; keep a quality floor (responsive layout, visible focus, reduced motion,
accessible color); critique the result with screenshots where possible; and write interface
copy from the user's side.

Both files are vendored unchanged with per-file digests in
[provenance](../../skills/frontend-design/provenance.json). LICENSE.txt keeps its upstream name
because SKILL.md cites it. The skill names no tool, browser or memory location, so host
instructions decide how to take screenshots or keep notes.

The preference order decided nothing. pstack has no comparable skill (`make-bot-ui` builds
Grok webhook pages); Matt Pocock's skills have none; Addy Osmani's `frontend-ui-engineering`
covers component structure, state and WCAG work rather than visual direction.

## Boundary

- frontend-design: a page, screen or component whose visual design is built or reshaped in code.
- [Archify](../../skills/archify/SKILL.md): architecture, flow, data and lifecycle diagrams and
  one-page explainers, including the HTML they produce.
- Host dataviz skill, where installed: charts, dashboards' chart marks and chart palettes.

A request to explain a system as a page stays with Archify even though the output is HTML.

## Alternatives (checked 2026-12-01 and 2026-12-03)

| Candidate | Primary-source facts | Reason not adopted now |
| --- | --- | --- |
| [Impeccable](https://github.com/pbakaus/impeccable) (`e133001`, Apache-2.0, 4.12.1) | One skill with 69 files: about 20 commands (critique, audit, polish, typeset and others), 50 references, persistent PRODUCT.md and DESIGN.md. Its launcher downloads an engine binary on first run and checks it against recorded sha256 digests. | Heavy payload and a downloaded binary. Revisit as a separate installation when existing UI needs critique and polish work. |
| [Taste Skill](https://github.com/Leonxlnx/taste-skill) (`952435f`, MIT, 2.5.1) | Now one skill (`design-taste-frontend`, 381 lines, about 1,600 files with component assets) for company and marketing websites. Needs Node.js 22+ and Chrome; registers a Claude Code Stop hook (600 s) that runs a browser gate. An open issue reports the gate can fetch a page's external subresources beyond the network use the README lists. | Narrow scope, runtime and hook side effects. |
| [UI/UX Pro Max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) (`8dcc92c`, MIT) | Seven skills; the core runs a Python search over CSV data (styles, palettes, font pairs, UX rules, 23 stacks). Open issue: a dense admin dashboard query returns a landing-page pattern and glassmorphism. npm releases stalled after 2.15.0 in August 2026. | Comparisons below found its pages closest to the no-skill baseline. |
| [Vercel web-design-guidelines](https://github.com/vercel-labs/agent-skills/tree/main/skills/web-design-guidelines) (MIT) | A 51-line review skill with a bundled, SHA-256-pinned rule file from web-interface-guidelines `434b7f9`; reports `file:line` findings and fetches nothing. | A reviewer, not a design process. No comparison tested it. Candidate if UI reviews keep missing accessibility or form issues. |
| OpenAI `frontend-skill` | Added to openai/skills on 2026-03-20 (`82d2c5b`) and removed on 2026-04-23 (`11c6438`, "Remove curated frontend and web game skills") without a stated reason. | Withdrawn upstream. |
| [Addy frontend-ui-engineering](https://github.com/addyosmani/agent-skills/tree/main/skills/frontend-ui-engineering) (MIT) | Component architecture, state, design-system adherence, WCAG 2.1 AA, responsive work. | Engineering scope rather than visual direction; one test below reports a failed render. |

Hallmark, huashu-design, emil-design-eng and make-interfaces-feel-better appear in the
comparisons but were not inspected at the source.

## Community evidence and limits

Searches on 2026-12-01 covered the web, Reddit, Hacker News, GitHub issues and the
comparison pages below. No original Reddit or Hacker News thread with firsthand use of
these skills was found; Reddit opinions appear only as summaries in other pages. Star and
install counts disagree across pages and are not treated as evidence.

| Source and date | Context and finding | Limit |
| --- | --- | --- |
| [AgentCraft](https://agentcraft.dev/en/blog/claude-design-skills-tested/), 2026-10-30 | Claude Haiku via `claude -p`, two briefs, one run each, file tools only. frontend-design gave "the steadiest change"; it and Taste Skill were the only pages that moved away from the no-skill version every time. UI/UX Pro Max stayed close to the control; frontend-ui-engineering rendered a hero chart "as black blobs". | One run per cell, a small model, no shell (UI/UX Pro Max's search could not run). Publisher sells a course. |
| [Paralect](https://www.paralect.com/skills/top-design-skills), undated (stars as of October 2026) | One brief, eight packs. frontend-design "reliably moves Claude off its default look" but "still invents copy, clients and prices"; Impeccable "found real bugs and fixed them without changing the look"; UI/UX Pro Max "the most generic page". | Model and run count not stated; qualitative. Publisher sells development services. |
| [Kite](https://kite.new/alternatives/design-skills), updated 2026-11-29 | Ran only frontend-design: it "barely moved Codex's page" while Claude Code produced a distinct concept. Notes that Impeccable downloads an engine and that many pages describe frontend-design before its 2026-09-03 rewrite. | One try per condition; the page says one try cannot separate agent, skill and chance. Publisher sells a competing design tool. |
| [Superdesign](https://superdesign.dev/blog/design-skills-reviewed), 2026-07-02 | frontend-design is "a better floor for free"; Taste Skill "the most tasteful rulebook result"; UI/UX Pro Max returned a mismatched palette. frontend-design was read, not rendered. | Informal; the author says one test "proves nothing" and sells a competing tool. Predates the current revision. |
| [wmedia.es](https://wmedia.es/en/tips/claude-code-frontend-design-skill), [avoid-ai-design](https://github.com/funboy322/avoid-ai-design) | Typography improves but pages can still look generated; avoiding one default can move output to another cluster, which the current SKILL.md now names. | Opinion and a competing project's README. |
| [lilting.ch](https://lilting.ch/en/articles/ui-ux-pro-max-skill-comparison), [kite.new UI/UX Pro Max run](https://kite.new/compare/ui-ux-pro-max) | UI/UX Pro Max produced industry-typical, template-like pages; a README sample did not match the generator's output and automatic activation sometimes failed. | Individual tests. |

Consequence: the selection rests on repository reasons, not a community ranking. The package
is the smallest candidate, needs no runtime or hook and uses only the common `name`,
`description` and `license` frontmatter fields. The comparisons that rendered it on Claude (AgentCraft and Paralect,
one or two briefs each) observed pages that moved away from the no-skill default; Kite
observed little change on Codex. The reported weaknesses, invented copy and a recognizable
house style, remain for the agent and the user to check. Selection stays provisional until
firsthand reports or local use across real tasks support it.

## Verification and limits

[tests/test_frontend_design_vendored.py](../../tests/test_frontend_design_vendored.py) compares the
vendored bytes with the upstream git blob IDs recorded in the test itself, and checks the
provenance digests, the file set and the recorded pin. On 2026-12-03 a headless Claude Code
run invoked the skill for a landing-page brief and Archify, not this skill, for an
architecture-diagram brief. In the landing-page run a summarized reasoning block before the
first file write stated the plan (subject, layout centre, typefaces, restrained palette,
excluded defaults); the visible reply did not present it, which the skill does not ask for.
[Provenance](../../skills/frontend-design/provenance.json) records the client and model. Output
quality is not scored, and a pass does not show that pages avoid generated-looking design.
Codex and Hermes model runs were not exercised.
