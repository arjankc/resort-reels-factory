# Reference Reel Mode - User Guide

## Introduction

Reference Reel Mode lets you import an example video and have Resort Reels Factory analyze its editing style (pacing, shot boundaries, visual progression) to generate a new video from your media library while preserving the structural essence of the reference.

## First-Reel Workflow: "Nature, at your pace"

**Project Target:** 15 seconds · 9:16 (1080×1920) · 30 FPS

**Creative Structure:**

1. **Opening:** Wide landscape or establishing shot.
2. **Detail:** Coffee or food close-up.
3. **Atmosphere:** Resort atmosphere (indoor or outdoor seating).
4. **Experience:** Relaxed experience (people enjoying nature).
5. **Closing:** Closing landscape or suitable visual.
6. **Brand Message:** Short brand overlay (empty if the frame already has burned-in text).

**Steps:**

1. **Import:** Open **Reference Reels** in the Studio nav and upload your 15s reference reel.
2. **Analyze:** Run analysis to extract style metadata and scene boundaries.
3. **Save Profile:** Save the generated analysis as a Style Profile.
4. **Media Match:** Apply the Style Profile and let the system suggest matching footage from your library.
5. **Adjust:** Review suggested clips per reference shot; swap when the library lacks an exact match.
6. **Generate EDL:** Map your clips to the reference rhythm (`POST /api/generate-edl` / Studio Generate).
7. **Preview & Refine:** Use the Preview Panel (storyboard / final / HyperFrames) to check pacing and overlays. Empty overlays on burned-in titles/logos; ground copy to `scene_tag` — see [`overlay-craft.md`](./overlay-craft.md).
8. **Render:** Submit for final MP4 render, then QA with `reel-render-qa`.

## Reference Selection Guidance

**Good references:** clear shot boundaries, consistent 9:16 aspect, strong hook → development → close.

**Avoid:** PIP / split screens, heavy burned-in graphics that obscure the subject, sub-0.5s flash cuts, and using references to copy their text, logos, or copyrighted audio.

## Quality Checks

### Pre-Render

- [ ] Every reference shot has an assigned library clip
- [ ] Assigned clips are long enough for the required duration
- [ ] Transitions align with beat map when using a mapped bed
- [ ] Overlays follow brand style; no invented amenities; no stack on burned-in source text

### Post-Render

- [ ] Output is 1080×1920 (9:16), H.264 + AAC
- [ ] Playback smooth; music fades cleanly
- [ ] Text readable in safe zones

## Related

- [`reel-production-playbook.md`](./reel-production-playbook.md)
- [`overlay-craft.md`](./overlay-craft.md)
- [`reel-batch-decisions.md`](./reel-batch-decisions.md)
