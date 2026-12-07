# watchOS design skill

Adopted: 2026-12-07 ([issue #117](https://github.com/hwanjjang/agent-dotfiles/issues/117)). Provisional with
respect to community validation. The collection had no guidance for the design of Apple Watch screens.
[frontend-design](../../skills/frontend-design/SKILL.md) plans a palette, typefaces and layout for UI built in
code; a watchOS screen is shaped by other constraints: glanceable single-screen interactions, Digital Crown
navigation, Always On and system materials. [watchos-design](../../skills/watchos-design/SKILL.md) gives an agent
a short design procedure and a rule checklist for those screens.

## Latest Apple baseline (checked 2026-12-07)

- The HIG page [Designing for watchOS](https://developer.apple.com/design/human-interface-guidelines/designing-for-watchos)
  has one change-log entry, 2023-06-05. Related pages changed later: Color, Toolbars and Typography on 2025-12-16,
  Sheets on 2026-03-24, Layout on 2026-09-09, Gestures and App icons on 2026-10-28.
- [What's new in watchOS 26](https://developer.apple.com/videos/play/wwdc2025/334/) (WWDC25): "All apps built for
  watchOS 10 and later automatically use the new styles"; custom styles need a legibility audit.
- The [watchOS Group Lab](https://developer.apple.com/videos/play/wwdc2026/8014/) (WWDC26) describes Liquid Glass
  refinements in watchOS 27 and answers "for the most part, no" when asked whether apps need additional work.

The current baseline is therefore the watchOS 10 design language
([Design and build apps for watchOS 10](https://developer.apple.com/videos/play/wwdc2023/10138/), WWDC23) with the
Liquid Glass styles applied by the system.

## Selection

No existing package fits unchanged, so the skill has two parts.

- **Local:** `SKILL.md` and `references/rules.md`, written for this collection. Each of the 34 rules links the
  Apple page it paraphrases: HIG pages, the documentation articles
  [Creating an intuitive and effective UI in watchOS 10](https://developer.apple.com/documentation/watchos-apps/creating-an-intuitive-and-effective-ui-in-watchos-10)
  and [Designing your app for the Always On state](https://developer.apple.com/documentation/watchos-apps/designing-your-app-for-the-always-on-state),
  and two WWDC sessions.
- **Vendored unchanged:** `design-for-watchos.md` and `watchos-a11y.md` from
  [CharlesWiltgen/Axiom](https://github.com/CharlesWiltgen/Axiom) at
  `ba78722ffff1394f71e52d54a00477b5638d0ef5` (2026-12-05, plugin 27.9.2), with its MIT license text, as SwiftUI
  implementation references. [Provenance](../../skills/watchos-design/provenance.json) records the upstream paths
  and per-file digests.

The Axiom files show how to write the SwiftUI; a design is judged by the rule checklist alone, and the
checklist takes precedence where the two differ. Four differences were found, the last two by the independent
review of this change:

- The design file limits vertical tabs to five; the Apple sources read say only "a few vertically paginated tabs".
- The accessibility file calls 44x44 pt the minimum tappable region; the HIG gives watchOS a 44x44 pt default and
  a 28x28 pt minimum.
- The accessibility file tests Dynamic Type at `accessibility5`; the watchOS tables in HIG Typography end at AX3.
- The design file says to design for two seconds of attention and that anything needing a third tap probably
  belongs on iPhone; these are Axiom's heuristics, and the Apple session asks only which information you would
  surface with ten seconds of attention.

`SKILL.md` names each of these and tells the reader to treat an Axiom-only threshold as a heuristic. Both files
also name Axiom files and suites that are not vendored; `SKILL.md` tells the reader to treat those pointers as
outside the skill.

The checklist is this collection's reading of Apple's guidance, not a transcription. Each rule summarizes the
page it links, and the introduction tells the agent to open the source when a decision depends on exact wording.
The introduction also says how to judge a rule, sentence by sentence: a sentence worded as a recommendation is
guidance to follow by default, and a departure is reported as a note with its reason; any other instruction,
prohibition or stated limit is a requirement; a sentence that gives background, a reason or an option adds none;
and a rule with nothing to govern is not applicable. Two earlier wordings were withdrawn. A draft that stated
every rule as an obligation led its trial run to report a one-screen design as failing the rule about
complications and notifications. A later draft said the rules keep the strength of Apple's wording; the
independent review showed that this cannot hold for F5 and L1, whose advice is the checklist's own where the
linked passage only describes.
The checklist assumes watchOS 10 or later, the version in which Apple redesigned navigation around the Digital
Crown. Its introduction says that guidance needing a later version or particular hardware applies only where the
app's supported versions and devices have it; N8 names the version and the devices for the double-tap primary
action.

The preference order decided nothing: pstack, Matt Pocock's skills and Addy Osmani's agent skills contain no
watchOS or Apple-platform skill (repository trees searched 2026-12-07).

## Boundary

- watchos-design: the design or review of a watchOS screen or flow, in SwiftUI or as a mockup.
- [frontend-design](../../skills/frontend-design/SKILL.md): web pages and other UI whose palette and typefaces
  the author chooses.
- Not covered by either: Watch Connectivity, background refresh, and the implementation of complications and
  widgets. Axiom's development suite covers them and is not vendored.

## Candidates (primary sources read 2026-12-07)

| Candidate | Primary-source facts | Decision |
| --- | --- | --- |
| [Axiom](https://github.com/CharlesWiltgen/Axiom) `axiom-watchos` (`ba78722`, MIT) | A development suite: a router SKILL.md and eight sub-files, 153 KB with the separate `watchos-a11y.md`. The router says to use it for any watchOS development and sends general HIG, typography, SF Symbols and Liquid Glass to other suites. `design-for-watchos.md` (319 lines) covers navigation structure, toolbar placement, backgrounds, materials and Always On in SwiftUI. The plugin around it ships 27 router skills, 44 agents and hooks on six events. | Two files vendored as references. The suite and the plugin are not adopted: broad trigger, absent cross-suite routes, and the author states that partial installs are unsupported ([#42](https://github.com/CharlesWiltgen/Axiom/issues/42)). |
| [rshankras/claude-code-apple-skills](https://github.com/rshankras/claude-code-apple-skills) `watchos` (`b0ae414`, MIT) | A 458-line development skill with four references. Its design section (added 2026-07-13) lists the three foundational layouts and the ten-second question. No Liquid Glass content in the watch files. Frontmatter uses `name: watchOS` and `allowed-tools`. | Not adopted. It confirmed which WWDC23 rules to include; the rules here were written from Apple's text. |
| [ehmo/platform-design-skills](https://github.com/ehmo/platform-design-skills) `watchos` (`38dad6e`, MIT) | One 367-line design file with a checklist, last changed 2026-03-19. It tells readers to swipe horizontally between tabs and sets a 16 pt minimum for body text. The HIG prefers vertical navigation with the Digital Crown and gives a 12 pt minimum. No Liquid Glass content. | Not adopted. |
| [justinwetch/HIGAgentSkills](https://github.com/justinwetch/HIGAgentSkills) (`2206ff9`, MIT for original material) | One skill with 156 distilled HIG topics; the watchOS topic is 49 lines. Its NOTICE says the license does not extend to Apple's material. | Not adopted: a HIG index, not a design procedure. |
| [raintree-technology/hig-doctor](https://github.com/raintree-technology/hig-doctor) (`59cfd01`, MIT) | Fourteen HIG skills labelled `hig-snapshot: 2025-02-02`, before Liquid Glass; an open issue reports 140 changed topics ([#196](https://github.com/raintree-technology/hig-doctor/issues/196)). | Not adopted. |
| [existential-birds/beagle](https://github.com/existential-birds/beagle) `watchos-code-review` (`cd36e37`, Apache-2.0) | Reviews lifecycle, complications, connectivity and performance code. | Out of scope: no design content. |

AvdLee/SwiftUI-Agent-Skill, twostraws/SwiftUI-Agent-Skill and Dimillian/Skills contain no watchOS file. A
secondary report that Xcode 27 exports Apple-authored skills was not confirmed on a local Xcode 27.2.

## Community evidence and limits

Searches on 2026-12-07 covered Reddit (through third-party archives), Hacker News, Swift Forums, GitHub issues
and developer blogs. No independent, firsthand report of any candidate used for watchOS design or development
was found. Star counts are not treated as evidence.

| Source and date | Context and finding | Limit |
| --- | --- | --- |
| [r/axiomdev](https://www.reddit.com/r/axiomdev/comments/1qfs85u/), 2026-01-17 | An independent developer on Axiom v2 with Claude Code, iOS and macOS: with Axiom disabled, "quality of code decreased"; a Claude Code upgrade "caused a bunch of hook issues". | One user; not watchOS; read through an archive. The subreddit is run by the Axiom author. |
| [r/iOSProgramming](https://www.reddit.com/r/iOSProgramming/comments/1rkc3qd/), 2026-03-04 | An independent developer on Claude Code, iOS and macOS: Axiom "caught a specific BGTask race". | One user; not watchOS; read through an archive. |
| Axiom [#19](https://github.com/CharlesWiltgen/Axiom/issues/19), [#20](https://github.com/CharlesWiltgen/Axiom/issues/20), 2026-02 to 2026-04 | A user measured the v2 plugin at about 10 percent of a 200K context; the author confirmed. | v2; no independent measurement of the current version. Concerns the plugin, which is not adopted. |
| Axiom [#45](https://github.com/CharlesWiltgen/Axiom/issues/45), [#59](https://github.com/CharlesWiltgen/Axiom/issues/59), 2026-06 and 2026-09 | A hook ran in every session, including non-Apple projects, and stated an out-of-date current OS version. Both fixed. | Concerns the plugin's hooks. |
| Axiom [#13](https://github.com/CharlesWiltgen/Axiom/issues/13), [#39](https://github.com/CharlesWiltgen/Axiom/issues/39), [#69](https://github.com/CharlesWiltgen/Axiom/issues/69), 2026-02 to 2026-12 | Readers found contradictions and statements that did not match Apple's documentation; the author fixed them. | Other suites' text. It is the reason the vendored files were spot-checked and the rules were written from Apple's pages. |
| rshankras [#63](https://github.com/rshankras/claude-code-apple-skills/issues/63), 2026-10-16 | The owner confirmed 29 stale App Review items. | Not the watch skill. |

Consequence: the selection rests on primary-source reading, not a community ranking. The reports support leaving
the Axiom plugin out and checking vendored text against Apple.

## Verification and limits

- On 2026-12-07 a script fetched Apple's text for the linked pages and found, for every rule, the passages
  recorded as its support; every link answered. This shows that Apple says what a rule summarizes. It does not
  show that the checklist is complete, and how strongly a rule is worded is the checklist's reading. L1 was
  reworded on 2026-12-08 from the same passage.
- The vendored files were spot-checked, not audited. In `design-for-watchos.md` seven statements were compared
  with Apple's pages: six match (large title on the root view only, toolbar placements, up to three bottom-bar
  buttons with an optional larger centre, an untitled source list with an unmistakable detail, background color
  that communicates, and the audit of custom styles for watchOS 26) and one differs (the tab limit). In
  `watchos-a11y.md` eleven statements were compared with WWDC21-10223 and the HIG: ten match (text size taken
  from iPhone at setup, eleven text styles, not capping `lineLimit` at 1, a navigation link that combines its
  children, the adjustable action, AssistiveTouch gestures, `accessibilityRespondsToUserInteraction`,
  `contentShape`, the first-letter action icon and spoken complication labels) and one differs (the 44x44 pt
  minimum). The independent review found the other two differences listed above. Other statements in the two
  files were not compared.
- [tests/test_watchos_design_skill.py](../../tests/test_watchos_design_skill.py) compares the vendored bytes with
  the upstream git blob IDs, checks the six package files other than `provenance.json` against the digests
  recorded there, checks that each place a record displays the pin shows that revision and no other, and accepts
  a rule only as one line that ends in visible links to developer.apple.com. The checklist is kept in a plain
  form for this: the test allows only letters, digits, spaces and a few punctuation marks in the introduction
  and in rule text, so a code fence, a code span, raw HTML or a comment cannot hide a rule or its links. It
  cannot tell whether a sentence of plain words in the checklist's introduction is meant as a rule, and a
  revision written in fewer than six characters outside the "pinned to" form is not recognized.
- [Provenance](../../skills/watchos-design/provenance.json) records the client runs that exercised discovery.
  Output quality is not scored. Codex and Hermes model runs, a simulator and a device were not exercised.
- Apple revises the linked pages. The rule file records its check date; refresh it when the HIG change logs move.
