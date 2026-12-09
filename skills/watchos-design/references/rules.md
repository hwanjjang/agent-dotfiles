# watchOS design rules

Checked against the linked Apple pages on 2026-12-07. Apple revises these pages, so open a rule's source when a
decision depends on it. Each rule is one list item with a stable ID. HIG is Apple's Human Interface Guidelines.

Apple redesigned the watchOS interface in watchOS 10: the Digital Crown became the primary input for navigation,
and vertical pagination was added. These rules assume watchOS 10 or later. Some guidance needs a later version or
particular hardware, such as the double tap in N8 and the Always On display. Apply it only where the versions and
devices the app supports have it.

Each rule summarizes the linked Apple guidance as this checklist reads it; open the source when a decision depends
on exact wording. Judge a rule sentence by sentence. A sentence worded as a recommendation, with a word such as
prefer, consider, try, aim, strive, ideally, usually, as a general rule, when possible, whenever possible, if
possible or as much as possible, is guidance: follow it by default, and when a design departs from it, give a
brief reason and report it as a note, not as unmet. Any other instruction, prohibition or stated limit is a
requirement: report a design that does not follow it as unmet. A sentence that gives background, a reason or an
option, such as one worded with you can, adds no requirement of its own. Report a rule as not applicable when the
task has nothing it governs, such as a notification rule for a screen that sends no notification.

## Focus

- **F1** Try to narrow the experience to what is relevant at the moment the wearer raises their wrist. Ask which information you would surface with ten seconds of someone's attention. ([WWDC23, Design and build apps for watchOS 10](https://developer.apple.com/videos/play/wwdc2023/10138/))
- **F2** Support quick, glanceable, single-screen interactions in which a targeted action takes a gesture or two. ([HIG, Designing for watchOS](https://developer.apple.com/design/human-interface-guidelines/designing-for-watchos))
- **F3** Aim to show content immediately and, as much as possible, avoid a loading indicator. When content needs a second or two to load, an indicator is better than a blank screen. ([HIG, Loading](https://developer.apple.com/design/human-interface-guidelines/loading))
- **F4** Present a text field only when necessary. Whenever possible, prefer a list of options to text entry. ([HIG, Text fields](https://developer.apple.com/design/human-interface-guidelines/text-fields))
- **F5** When the task covers the app as a whole, consider its complications and notifications as well: people often use these related experiences more than the app itself. Not applicable to a task limited to one screen. ([HIG, Designing for watchOS](https://developer.apple.com/design/human-interface-guidelines/designing-for-watchos))

## Navigation

- **N1** Anchor navigation to the Digital Crown with vertically oriented list, tab and scroll views, and back each Crown interaction with a touch equivalent. ([HIG, Digital Crown](https://developer.apple.com/design/human-interface-guidelines/digital-crown))
- **N2** Where views form an ordered list of pages, use vertical pagination to separate them into distinct pages, and give each page a clear purpose. On watchOS this works better than horizontal pagination or many levels of hierarchical navigation. Page controls don't represent hierarchical or nonsequential relationships between pages. ([HIG, Page controls](https://developer.apple.com/design/human-interface-guidelines/page-controls))
- **N3** Consider limiting a page to one screen height. Use variable-height pages judiciously. If possible, place them only after fixed-height pages. ([HIG, Page controls](https://developer.apple.com/design/human-interface-guidelines/page-controls))
- **N4** For a source list with detail views, open on the most relevant detail, chosen by location, recency, frequency or another sign of intent. You can leave the source list without a title, and the detail without a cancel button or navigation controls: Apple says there is no need for them. Consider making each detail unmistakable at a glance, so that it needs no title either. ([Creating an intuitive and effective UI in watchOS 10](https://developer.apple.com/documentation/watchos-apps/creating-an-intuitive-and-effective-ui-in-watchos-10))
- **N5** Consider a stack when the app does not pivot between a source list and a detail, or needs more than a few vertically paginated tabs. In a stack, keep the view hierarchy as shallow as possible, use a large title on the root view, and don't use a title on a later view that shows a back button. ([WWDC23, Design and build apps for watchOS 10](https://developer.apple.com/videos/play/wwdc2023/10138/); [Creating an intuitive and effective UI in watchOS 10](https://developer.apple.com/documentation/watchos-apps/creating-an-intuitive-and-effective-ui-in-watchos-10))
- **N6** Don't use the app name as a title: it says nothing about the content or its place in the hierarchy. ([HIG, Toolbars](https://developer.apple.com/design/human-interface-guidelines/toolbars))
- **N7** Keep sheet interactions brief and occasional. Use a sheet only when a modal task needs a custom title or custom content. Avoid using a sheet to navigate the app's content. ([HIG, Sheets](https://developer.apple.com/design/human-interface-guidelines/sheets))
- **N8** Double tap performs a primary action on Apple Watch Series 9 and later and Apple Watch Ultra 2 and later. In watchOS 11 and later, you can set a toggle or button as a view's primary action. Avoid setting a primary action in a view with a list, a scroll view or vertical tabs: it conflicts with the navigation people expect from double tap there. If you set a primary action, choose the button people use most. Double tap helps in a nonscrolling view when it performs the action people use most. ([HIG, Gestures](https://developer.apple.com/design/human-interface-guidelines/gestures))

## Layout and controls

- **L1** Start from one of the three foundational layouts Apple designed for watchOS 10 when the content fits one: a dial for dense information at a glance, which can hold up to four corner controls; an infographic for a chart paired with text and metrics; and a list for scrolling to find an item. When the content fits none, use another arrangement; that meets this rule. ([WWDC23, Design and build apps for watchOS 10](https://developer.apple.com/videos/play/wwdc2023/10138/))
- **L2** Avoid placing more than two or three controls side by side. As a general rule, show no more than three glyph buttons or two text buttons in a row. A text button usually works better at full width; two side by side with short labels can also work well when the screen does not scroll. ([HIG, Layout](https://developer.apple.com/design/human-interface-guidelines/layout))
- **L3** Prefer buttons that span the width of the screen for primary actions. If two buttons must share a row, give them the same height and an image or a short title each. ([HIG, Buttons](https://developer.apple.com/design/human-interface-guidelines/buttons))
- **L4** A toolbar button placed above scrolling content stays visible. You can place toolbar buttons in the top corners or along the bottom. The bottom toolbar takes up to three buttons. With three bottom buttons, you can make the center one larger for prominence. Use a scrolling toolbar button for an important action that is not a primary app function. ([HIG, Toolbars](https://developer.apple.com/design/human-interface-guidelines/toolbars); [Creating an intuitive and effective UI in watchOS 10](https://developer.apple.com/documentation/watchos-apps/creating-an-intuitive-and-effective-ui-in-watchos-10))
- **L5** The default control size is 44x44 pt and the minimum is 28x28 pt. Strive to meet the minimum for every control. ([HIG, Accessibility](https://developer.apple.com/design/human-interface-guidelines/accessibility))
- **L6** When possible, limit the number of rows in a list: show the most relevant items and offer a way to view more. ([HIG, Lists and tables](https://developer.apple.com/design/human-interface-guidelines/lists-and-tables))

## Type and color

- **T1** Follow the recommended text sizes, for custom and system fonts: 16 pt by default and 12 pt at minimum. ([HIG, Typography](https://developer.apple.com/design/human-interface-guidelines/typography))
- **T2** Ideally, let people enlarge text by at least 140 percent. Keep truncation to a minimum as the text size grows. ([HIG, Accessibility](https://developer.apple.com/design/human-interface-guidelines/accessibility); [HIG, Typography](https://developer.apple.com/design/human-interface-guidelines/typography))
- **T3** Give text a contrast ratio of at least 4.5:1 up to 17 pt, and 3:1 at 18 pt or in bold; where the default appearance does not reach these values, at least provide a higher-contrast color scheme when the Increase Contrast setting is on. ([HIG, Accessibility](https://developer.apple.com/design/human-interface-guidelines/accessibility))
- **C1** Use background color when it communicates something, such as a sense of place or key content, and not as decoration. Avoid full-screen background color in a view that is likely to stay onscreen for a long time, such as a workout or audio view. ([HIG, Color](https://developer.apple.com/design/human-interface-guidelines/color))
- **C2** Use system materials to show hierarchy and a sense of place. Avoid removing or replacing the material background a modal sheet has by default. ([HIG, Designing for watchOS](https://developer.apple.com/design/human-interface-guidelines/designing-for-watchos); [HIG, Materials](https://developer.apple.com/design/human-interface-guidelines/materials))
- **C3** Apps built for watchOS 10 and later receive the watchOS 26 toolbar and control styles automatically. Run the app, and audit any custom style for legibility. ([WWDC25, What's new in watchOS 26](https://developer.apple.com/videos/play/wwdc2025/334/))
- **C4** Avoid a black background for the app icon; lighten it so the icon does not blend into the display. ([HIG, App icons](https://developer.apple.com/design/human-interface-guidelines/app-icons))

## Always On

- **A1** Hide sensitive information such as bank balances and health data. ([HIG, Always On](https://developer.apple.com/design/human-interface-guidelines/always-on))
- **A2** Keep important content legible and dim nonessential content. Consider removing rich images and dimming large areas of color. ([HIG, Always On](https://developer.apple.com/design/human-interface-guidelines/always-on))
- **A3** Keep the layout consistent when Always On begins and ends. Prefer showing an interactive component as unavailable to removing it. ([HIG, Always On](https://developer.apple.com/design/human-interface-guidelines/always-on))
- **A4** Let motion finish at a resting state instead of stopping instantly. Aim for infrequent, subtle updates. When an app with a background session leaves the foreground, pause animation, show its final state or a good static image, and remove subsecond updates. ([HIG, Always On](https://developer.apple.com/design/human-interface-guidelines/always-on); [Designing your app for the Always On state](https://developer.apple.com/documentation/watchos-apps/designing-your-app-for-the-always-on-state))

## Feedback

- **H1** Give visual feedback for Digital Crown input. Match the interface's rate of change to the speed of the turn. ([HIG, Digital Crown](https://developer.apple.com/design/human-interface-guidelines/digital-crown))
- **H2** Use each system haptic for the meaning watchOS defines for it. Overusing the click haptic diminishes its usefulness. ([HIG, Playing haptics](https://developer.apple.com/design/human-interface-guidelines/playing-haptics))

## Notifications

- **R1** Avoid using a short look as the only way to convey important information. Avoid potentially sensitive information in its title. ([HIG, Notifications](https://developer.apple.com/design/human-interface-guidelines/notifications))
- **R2** Offer up to four custom actions on a long look. Consider putting the most used action first, because on supported devices a double tap runs the first nondestructive action. ([HIG, Notifications](https://developer.apple.com/design/human-interface-guidelines/notifications))
