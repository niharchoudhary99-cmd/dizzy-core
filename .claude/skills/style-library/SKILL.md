---
name: style-library
description: Select, customize, or extend the project's reusable motion-graphics card library and style templates. Use for choosing a visual style, adding a card, building a new style pack, or reusing a template in a HyperFrames video.
---

> **Herk Edit Kit** (installed 2026-11-30, vetted commit in `~/Documents/herk-edit-kit/.vetted-commit`).
> - **Kit root:** run every `node scripts/…`, `node .claude/skills/…`, `docs/…`, `style-library/…` and `style-templates/…` path from `cd ~/Documents/herk-edit-kit`. In Dizzy cloud runs, run `bash cloud/skill_setup.sh herk` first (same path).
> - **Transcripts:** use the free local whisper, not ElevenLabs (unless Nihar asks). From distribution-engine run `python3 editor.py words <video> w.json`, then `python3 tools/cuts/herk_words.py w.json <video> t.json`. Times stay on that video's own timeline.
> - **Project folder:** `~/Documents/Claude Outputs/<YYYY-MM-DD job>/work/` (cloud: the run's work folder), never `video-projects/`.
> - **Brand:** Nihar's AW look (`~/Documents/herk-edit-kit/DESIGN.md` → vault `Content Engine/Reel Motion Style.md`). Never the kit's AIS/Nate brand. Paid Kie.ai generation only with Nihar's OK.

# Reuse the style library

Read `style-library/GUIDE.md`, then `style-library/registry.json`. Filter by
style, tier, and purpose before opening individual cards. Read the selected
style's `DESIGN.md`, `tokens.css`, and manifest slot limits.

For an overlay, preserve transparency outside the card and the speaker's face.
For a takeover, use an opaque background. Copy the chosen card into the video's
`compositions/`, localize its CSS, fonts, and GSAP dependency, fill its named
`data-slot` values, and wire its timing using the HyperFrames skill. Copying a
card without its relative dependencies does not produce a complete asset.

Use `style-templates/` for a whole-scene starting point. A media template may
require the student's own `assets/source.mp4`; check its README before rendering.

The catalog contains draft resources, not a promise that every card has passed
rendered QA. Lint and render the selected card at actual project resolution,
inspect its hero frame and transition, and check slot text at its maximum length.

When adding a style, use `node scripts/style-library/new-style.mjs 03 my-style "My Style"`, then
complete its design tokens, manifest, and cards. Run
`node scripts/style-library/build-registry.mjs` after manifest changes. Keep
project-specific copy in the project, leaving reusable library cards generic.
