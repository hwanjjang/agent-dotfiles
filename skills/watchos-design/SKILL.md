---
name: watchos-design
description: "Design or review Apple Watch (watchOS) app screens: choose the wrist moment, navigation structure and layout, then check the result against rules sourced from Apple's guidance on glanceability, Digital Crown navigation, type, color and materials, Always On and accessibility. Use when a task creates, restyles or critiques a watchOS screen or flow, in SwiftUI or as a mockup. Not for Watch Connectivity, background refresh, complication implementation or other watchOS engineering."
---

# Design watchOS screens

Use for the design of an Apple Watch app's screens and flows: a new screen, a restyle, or a review of an
existing one. Input: what the app is for and, where they exist, the current screen or the iPhone app.
Output: a stated design plan, the screen built or revised to it, and a rule check that lists what is unmet
or unchecked.

A watch screen is read in seconds on a small, mostly dark display, and people move through it with the
Digital Crown. The system typeface, materials and control styles already carry the look, so the work is
choosing what to show and how to reach it. For web pages and other UI whose palette and typefaces are yours
to choose, use a general interface design skill such as frontend-design. This skill does not cover Watch
Connectivity, background refresh, or how to implement complications and widgets.

## Steps

1. **Name the wrist moment.** In one sentence, say who raises their wrist, when, and what they need in about
   ten seconds. If the brief holds several jobs, choose the one the first screen serves, and say which stay
   on iPhone or move to a complication or notification. State an assumption when the brief does not settle
   this; ask only when the answer would change the structure.
2. **Choose the structure and the layout.** Pick the navigation that reaches the moment in the fewest
   interactions: a few vertically paged tabs, a source list with detail views, or a stack for a real
   hierarchy. Then pick a layout for each screen: dial, infographic or list. Rules N1 to N5 and L1 in
   [the rule checklist](references/rules.md) give the conditions.
3. **State the plan before building.** List the moment, the structure, each screen's layout and primary
   content, where the primary action sits, what any background color communicates, and what changes in
   Always On. Keep it to a few lines and write it in the reply itself: a plan that stays in your reasoning
   is invisible to the person who has to compare the result against it.
4. **Build with system components.** Use system text styles, toolbar placements, materials and control
   styles before custom ones; an app built for watchOS 10 or later picks up the current Liquid Glass styles
   from them. Read [the SwiftUI design reference](references/axiom/design-for-watchos.md) when you write
   navigation, toolbar, background or Always On code, and
   [the accessibility reference](references/axiom/watchos-a11y.md) when the screen has custom controls,
   icon-only buttons or dense rows.
5. **Check every rule.** Go through [the rule checklist](references/rules.md) and fix what fails. Where a
   simulator or device is available, view the smallest and largest watch sizes, the largest text size and
   the Always On state; otherwise say that these were not run.

For a review of an existing screen, infer the moment and structure it implies in place of steps 1 to 3,
then apply step 5 and report findings by rule ID without rebuilding the screen.

## Done when

- The reply contains the plan from step 3, placed before the description of what was built.
- The reply reports the rule check: each unmet rule ID with its reason or fix, and each rule that could not
  be checked.
- The reply says which watch sizes, text sizes and Always On state were viewed on a simulator or device, or
  that none were.

## References

[The rule checklist](references/rules.md) was written for this skill from Apple's Human Interface
Guidelines, developer documentation and WWDC sessions. Every rule links its source, and the file records the
date it was checked.

The two files under `references/axiom/` are unchanged copies from the Axiom project
([license](references/axiom/LICENSE)). They name other Axiom files and suites, such as `platform-basics.md`,
`modernization.md` and `axiom-swiftui`, that this package does not include; treat those pointers as outside
this skill. Where they differ from the rule checklist, follow the checklist: the Apple sources behind it give
no numeric limit on tabs, and they set the minimum control size at 28x28 pt, with 44x44 pt as the default.

Source and adaptations: [provenance](provenance.json). License: [MIT](LICENSE).
