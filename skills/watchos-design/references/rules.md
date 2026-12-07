# watchOS design rules

Checked against the linked Apple pages on 2026-12-07. Apple revises these pages, so open a rule's source when a
decision depends on it. Each rule is one list item with a stable ID. HIG is Apple's Human Interface Guidelines.

Rules keep the strength of Apple's wording. A rule that says prefer, consider, aim, strive, ideally, as a general
rule, if possible, or you can is a recommendation or an option: a design may depart from it for a stated reason,
which you report as a note and not as unmet. Report a rule as not applicable when the task has nothing it governs,
such as a notification rule for a screen that sends no notification.

## Focus

- **F1** Try to narrow the experience to what is relevant at the moment the wearer raises their wrist. Ask which information you would surface with ten seconds of someone's attention. ([WWDC23, Design and build apps for watchOS 10](https://developer.apple.com/videos/play/wwdc2023/10138/))
- **F2** Support quick, glanceable, single-screen interactions in which a targeted action takes a gesture or two. ([HIG, Designing for watchOS](https://developer.apple.com/design/human-interface-guidelines/designing-for-watchos))
- **F3** Aim to show content immediately and, as much as possible, avoid a loading indicator. When content needs a second or two to load, an indicator is better than a blank screen. ([HIG, Loading](https://developer.apple.com/design/human-interface-guidelines/loading))
- **F4** Present a text field only when necessary; prefer a list of options to text entry. ([HIG, Text fields](https://developer.apple.com/design/human-interface-guidelines/text-fields))
- **F5** When the task covers the app as a whole, consider its complications and notifications as well: people often use these related experiences more than the app itself. Not applicable to a task limited to one screen. ([HIG, Designing for watchOS](https://developer.apple.com/design/human-interface-guidelines/designing-for-watchos))

## Navigation

- **N1** Anchor navigation to the Digital Crown with vertically oriented list, tab and scroll views, and back each Crown interaction with a touch equivalent. ([HIG, Digital Crown](https://developer.apple.com/design/human-interface-guidelines/digital-crown))
- **N2** Prefer vertical pagination, with a clear purpose for each page, to horizontal pagination or many levels of hierarchical navigation. ([HIG, Page controls](https://developer.apple.com/design/human-interface-guidelines/page-controls))
- **N3** Consider limiting a page to one screen height. Use variable-height pages sparingly and, if possible, place them only after fixed-height pages. ([HIG, Page controls](https://developer.apple.com/design/human-interface-guidelines/page-controls))
- **N4** For a source list with detail views, open on the most relevant detail, chosen by location, recency, frequency or another sign of intent. The source list needs no title, and the detail needs no cancel button or navigation controls. Consider making each detail unmistakable at a glance, so that it needs no title either. ([Creating an intuitive and effective UI in watchOS 10](https://developer.apple.com/documentation/watchos-apps/creating-an-intuitive-and-effective-ui-in-watchos-10))
- **N5** Consider a stack when the app cannot do what it needs by pivoting between a source list and a detail, or in a few vertically paginated tabs. Use a large title on the first view, and not on a subview that shows a back button. ([WWDC23, Design and build apps for watchOS 10](https://developer.apple.com/videos/play/wwdc2023/10138/))
- **N6** A title names the content. Do not use the app name as a title. ([HIG, Toolbars](https://developer.apple.com/design/human-interface-guidelines/toolbars))
- **N7** Keep sheet interactions brief and occasional. Use a sheet only when a modal task needs a custom title or custom content, and avoid using one to navigate the app's content. ([HIG, Sheets](https://developer.apple.com/design/human-interface-guidelines/sheets))
- **N8** For double tap, avoid setting a primary action in a view with a list, a scroll view or vertical tabs. Where a view has a primary action, choose the button people use most; double tap helps most in a nonscrolling view. ([HIG, Gestures](https://developer.apple.com/design/human-interface-guidelines/gestures))

## Layout and controls

- **L1** Consider the three foundational layouts Apple designed for watchOS 10: a dial for dense information at a glance, which can hold up to four corner controls; an infographic for a chart paired with text and metrics; and a list for scrolling to find an item. ([WWDC23, Design and build apps for watchOS 10](https://developer.apple.com/videos/play/wwdc2023/10138/))
- **L2** As a general rule, place no more than three glyph buttons or two text buttons in a row. A text button usually works better at full width; two side by side with short labels can work when the screen does not scroll. ([HIG, Layout](https://developer.apple.com/design/human-interface-guidelines/layout))
- **L3** Prefer buttons that span the width of the screen for primary actions. If two buttons must share a row, give them the same height and an image or a short title each. ([HIG, Buttons](https://developer.apple.com/design/human-interface-guidelines/buttons))
- **L4** A toolbar button placed above scrolling content stays visible. You can place toolbar buttons in the top corners and up to three along the bottom; with three at the bottom, you can make the center one larger for prominence. Use a scrolling toolbar button for an important action that is not a primary app function. ([HIG, Toolbars](https://developer.apple.com/design/human-interface-guidelines/toolbars); [Creating an intuitive and effective UI in watchOS 10](https://developer.apple.com/documentation/watchos-apps/creating-an-intuitive-and-effective-ui-in-watchos-10))
- **L5** Size controls at 44x44 pt, the default, and strive to keep them at or above the 28x28 pt minimum. ([HIG, Accessibility](https://developer.apple.com/design/human-interface-guidelines/accessibility))
- **L6** Keep lists short where possible: show the most relevant items and offer a way to view more. ([HIG, Lists and tables](https://developer.apple.com/design/human-interface-guidelines/lists-and-tables))

## Type and color

- **T1** Follow the recommended text sizes, for custom and system fonts: 16 pt by default and 12 pt at minimum. ([HIG, Typography](https://developer.apple.com/design/human-interface-guidelines/typography))
- **T2** Ideally, let people enlarge text by at least 140 percent, and keep truncation to a minimum as the size grows. ([HIG, Accessibility](https://developer.apple.com/design/human-interface-guidelines/accessibility); [HIG, Typography](https://developer.apple.com/design/human-interface-guidelines/typography))
- **T3** Give text at least a 4.5:1 contrast ratio up to 17 pt, and 3:1 at 18 pt or in bold. If the default appearance does not reach these values, provide a higher-contrast color scheme when the Increase Contrast setting is on. ([HIG, Accessibility](https://developer.apple.com/design/human-interface-guidelines/accessibility))
- **C1** Use background color when it communicates something, such as a sense of place or key content, and not as decoration. ([HIG, Color](https://developer.apple.com/design/human-interface-guidelines/color))
- **C2** Use system materials to show hierarchy and a sense of place, and avoid removing or replacing the material background a modal sheet has by default. ([HIG, Designing for watchOS](https://developer.apple.com/design/human-interface-guidelines/designing-for-watchos); [HIG, Materials](https://developer.apple.com/design/human-interface-guidelines/materials))
- **C3** Apps built for watchOS 10 and later receive the watchOS 26 toolbar and control styles automatically. Run the app, and audit any custom style for legibility. ([WWDC25, What's new in watchOS 26](https://developer.apple.com/videos/play/wwdc2025/334/))
- **C4** Avoid a black background for the app icon; lighten it so the icon does not blend into the display. ([HIG, App icons](https://developer.apple.com/design/human-interface-guidelines/app-icons))

## Always On

- **A1** Hide sensitive information such as bank balances and health data. ([HIG, Always On](https://developer.apple.com/design/human-interface-guidelines/always-on))
- **A2** Keep important content legible and dim nonessential content. Consider removing rich images and dimming large areas of color. ([HIG, Always On](https://developer.apple.com/design/human-interface-guidelines/always-on))
- **A3** Keep the layout consistent when Always On begins and ends. Prefer showing an interactive component as unavailable to removing it. ([HIG, Always On](https://developer.apple.com/design/human-interface-guidelines/always-on))
- **A4** Let motion finish at a resting state instead of stopping instantly, and aim for infrequent, subtle updates. When an app with a background session leaves the foreground, pause animation, show its final state and remove subsecond updates. ([HIG, Always On](https://developer.apple.com/design/human-interface-guidelines/always-on); [Designing your app for the Always On state](https://developer.apple.com/documentation/watchos-apps/designing-your-app-for-the-always-on-state))

## Feedback

- **H1** Give visual feedback for Digital Crown input, and match the interface's rate of change to the speed of the turn. ([HIG, Digital Crown](https://developer.apple.com/design/human-interface-guidelines/digital-crown))
- **H2** Use each system haptic for the meaning watchOS defines for it. Overusing the click haptic diminishes its usefulness. ([HIG, Playing haptics](https://developer.apple.com/design/human-interface-guidelines/playing-haptics))

## Notifications

- **R1** Avoid using a short look as the only way to convey important information, and avoid potentially sensitive information in its title. ([HIG, Notifications](https://developer.apple.com/design/human-interface-guidelines/notifications))
- **R2** Offer up to four custom actions on a long look, and consider putting the most used action first, because a double tap runs the first nondestructive action. ([HIG, Notifications](https://developer.apple.com/design/human-interface-guidelines/notifications))
