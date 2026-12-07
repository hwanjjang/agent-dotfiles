# watchOS design rules

Checked against the linked Apple pages on 2026-12-07. Apple revises these pages, so open a rule's source when a
decision depends on it. Each rule is one list item with a stable ID. HIG is Apple's Human Interface Guidelines.

## Focus

- **F1** Narrow each screen to what is relevant at the moment the wearer raises their wrist. Ask which information you would surface with ten seconds of someone's attention. ([WWDC23, Design and build apps for watchOS 10](https://developer.apple.com/videos/play/wwdc2023/10138/))
- **F2** Support quick, glanceable, single-screen interactions in which a targeted action takes a gesture or two. ([HIG, Designing for watchOS](https://developer.apple.com/design/human-interface-guidelines/designing-for-watchos))
- **F3** Show content immediately. Avoid a loading indicator where you can; when content needs a second or two, an indicator is better than a blank screen. ([HIG, Loading](https://developer.apple.com/design/human-interface-guidelines/loading))
- **F4** Present a text field only when necessary; prefer a list of options to text entry. ([HIG, Text fields](https://developer.apple.com/design/human-interface-guidelines/text-fields))
- **F5** Plan complications and notifications together with the app, because people often use these related experiences more than the app itself. ([HIG, Designing for watchOS](https://developer.apple.com/design/human-interface-guidelines/designing-for-watchos))

## Navigation

- **N1** Anchor navigation to the Digital Crown with vertically oriented list, tab and scroll views, and back each Crown interaction with a touch equivalent. ([HIG, Digital Crown](https://developer.apple.com/design/human-interface-guidelines/digital-crown))
- **N2** Prefer vertical pagination, with a clear purpose for each page, to horizontal pagination or many levels of hierarchical navigation. ([HIG, Page controls](https://developer.apple.com/design/human-interface-guidelines/page-controls))
- **N3** Limit a page to one screen height where you can, and place variable-height pages after fixed-height pages. ([HIG, Page controls](https://developer.apple.com/design/human-interface-guidelines/page-controls))
- **N4** For a source list with detail views, open on the most relevant detail, chosen by location, recency, frequency or another sign of intent. Leave the source list untitled, add no cancel button or navigation controls to the detail, and aim for a detail so unmistakable that it needs no title. ([Creating an intuitive and effective UI in watchOS 10](https://developer.apple.com/documentation/watchos-apps/creating-an-intuitive-and-effective-ui-in-watchos-10))
- **N5** Use a stack when the app cannot work by pivoting between a source list and a detail, or in a few vertically paginated tabs. Give the first view a large title and omit the title on any view that shows a back button. ([WWDC23, Design and build apps for watchOS 10](https://developer.apple.com/videos/play/wwdc2023/10138/))
- **N6** A title names the content. Do not use the app name as a title. ([HIG, Toolbars](https://developer.apple.com/design/human-interface-guidelines/toolbars))
- **N7** Keep sheets brief and occasional. Use one only for a modal task that needs a custom title or custom content, and never to navigate the app's content. ([HIG, Sheets](https://developer.apple.com/design/human-interface-guidelines/sheets))
- **N8** For double tap, make the most used button the primary action in a nonscrolling view. Do not set a primary action in a view with a list, a scroll view or vertical tabs. ([HIG, Gestures](https://developer.apple.com/design/human-interface-guidelines/gestures))

## Layout and controls

- **L1** Choose a foundational layout for each screen: a dial for dense information at a glance, with up to four corner controls; an infographic for a chart paired with text and metrics; or a list for scrolling to find an item. ([WWDC23, Design and build apps for watchOS 10](https://developer.apple.com/videos/play/wwdc2023/10138/))
- **L2** Place no more than three glyph buttons or two text buttons side by side, and use two side-by-side text buttons only when the screen does not scroll. ([HIG, Layout](https://developer.apple.com/design/human-interface-guidelines/layout))
- **L3** Make primary-action buttons span the width of the screen. When two buttons share a row, give them the same height and an image or a short title each. ([HIG, Buttons](https://developer.apple.com/design/human-interface-guidelines/buttons))
- **L4** Put buttons that must stay visible in the toolbar: the top corners, and up to three along the bottom, where a larger center button marks the main action. Use a scrolling toolbar button for an important action that is not the view's primary function. ([HIG, Toolbars](https://developer.apple.com/design/human-interface-guidelines/toolbars); [Creating an intuitive and effective UI in watchOS 10](https://developer.apple.com/documentation/watchos-apps/creating-an-intuitive-and-effective-ui-in-watchos-10))
- **L5** Size controls at 44x44 pt by default and never below 28x28 pt. ([HIG, Accessibility](https://developer.apple.com/design/human-interface-guidelines/accessibility))
- **L6** Keep lists short where possible: show the most relevant items and offer a way to view more. ([HIG, Lists and tables](https://developer.apple.com/design/human-interface-guidelines/lists-and-tables))

## Type and color

- **T1** For custom text, use 16 pt by default and never less than 12 pt. ([HIG, Typography](https://developer.apple.com/design/human-interface-guidelines/typography))
- **T2** Let people enlarge text by at least 140 percent, and keep truncation to a minimum as the size grows. ([HIG, Accessibility](https://developer.apple.com/design/human-interface-guidelines/accessibility); [HIG, Typography](https://developer.apple.com/design/human-interface-guidelines/typography))
- **T3** Meet a contrast ratio of 4.5:1 for text up to 17 pt, and 3:1 for text of 18 pt or for bold text. ([HIG, Accessibility](https://developer.apple.com/design/human-interface-guidelines/accessibility))
- **C1** Use background color when it communicates something, such as a sense of place or key content, and not as decoration. ([HIG, Color](https://developer.apple.com/design/human-interface-guidelines/color))
- **C2** Use system materials to show hierarchy and a sense of place, and keep the default material background on modal sheets. ([HIG, Designing for watchOS](https://developer.apple.com/design/human-interface-guidelines/designing-for-watchos); [HIG, Materials](https://developer.apple.com/design/human-interface-guidelines/materials))
- **C3** Apps built for watchOS 10 and later receive the watchOS 26 toolbar and control styles automatically. Run the app, and audit any custom style for legibility. ([WWDC25, What's new in watchOS 26](https://developer.apple.com/videos/play/wwdc2025/334/))
- **C4** Do not give the app icon a black background; lighten it so the icon does not blend into the display. ([HIG, App icons](https://developer.apple.com/design/human-interface-guidelines/app-icons))

## Always On

- **A1** Hide sensitive information such as bank balances and health data. ([HIG, Always On](https://developer.apple.com/design/human-interface-guidelines/always-on))
- **A2** Keep important content legible and dim nonessential content. Consider removing rich images and dimming large areas of color. ([HIG, Always On](https://developer.apple.com/design/human-interface-guidelines/always-on))
- **A3** Keep the layout consistent when Always On begins and ends. Show an interactive component as unavailable instead of removing it. ([HIG, Always On](https://developer.apple.com/design/human-interface-guidelines/always-on))
- **A4** Let motion finish at a resting state instead of stopping instantly, make updates infrequent and subtle, and remove subsecond updates. ([HIG, Always On](https://developer.apple.com/design/human-interface-guidelines/always-on); [Designing your app for the Always On state](https://developer.apple.com/documentation/watchos-apps/designing-your-app-for-the-always-on-state))

## Feedback

- **H1** Give visual feedback for Digital Crown input, and match the interface's rate of change to the speed of the turn. ([HIG, Digital Crown](https://developer.apple.com/design/human-interface-guidelines/digital-crown))
- **H2** Use each system haptic for its defined meaning, and do not overuse the click haptic. ([HIG, Playing haptics](https://developer.apple.com/design/human-interface-guidelines/playing-haptics))

## Notifications

- **R1** Do not rely on a short look as the only way to convey important information, and keep sensitive information out of its title. ([HIG, Notifications](https://developer.apple.com/design/human-interface-guidelines/notifications))
- **R2** Offer up to four custom actions on a long look, and put the most used action first, because a double tap runs the first nondestructive action. ([HIG, Notifications](https://developer.apple.com/design/human-interface-guidelines/notifications))
