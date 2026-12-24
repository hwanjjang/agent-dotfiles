# Finding information architecture guidance

This [two-step walkthrough](manual.pdf) shows how to find the skill in the
[agent map](../../map/index.html) and the [AK SDLC skill map](../../map/workflow.html).
The [editable source](manual.json) and captures are maintained alongside it.
Open the maps from a local checkout. The [skill source](../../../skills/information-architecture/SKILL.md)
owns the method and the [routing source](../../../skills/sdlc/references/skill-routing.md)
owns its SDLC handoff. The walkthrough does not establish account installation
or automatic client selection.

The coordinator captured [catalog](catalog.png) and [workflow](workflow.png)
views in Ego Lite on 2026-12-24 from the candidate maps. The workflow capture
shows a dialog opened from Specification. Its Investigation chip is the displayed
family label. The captures contain public repository content. The screenshots
show map states and do not independently verify the skill's behavior.

To rebuild from the repository root with the dependencies in
[the screenshot manual skill](../../../skills/screenshot-manual/SKILL.md), use
new local output paths and inspect every rendered page.

```sh
python3 skills/screenshot-manual/scripts/build_manual.py docs/guides/information-architecture/manual.json .local/ia-manual.pdf
python3 skills/screenshot-manual/scripts/render_pages.py .local/ia-manual.pdf .local/ia-manual-pages
```

The [workflow map verification recipe](../../verification/verify-repository/features/workflow-map.md)
describes the separate browser checks. Re-capture and review the guide when its
shown behavior changes.
