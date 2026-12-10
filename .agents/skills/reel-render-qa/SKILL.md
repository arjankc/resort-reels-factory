---
name: reel-render-qa
description: Independent QA for finished Resort Reels MP4s — technical probe, sampled frames, audio metadata, and storytelling review. Use after render completes; never mark publishable from API success alone.
---

# Reel render QA

## Goal

Inspect finished files under `data/outputs/` (and job records under `data/jobs/`). API `status=completed` is necessary but not sufficient.

## Technical checklist (expected)

| Field | Expect |
|-------|--------|
| Container | MP4 |
| Video | H.264 |
| Audio | AAC present |
| Resolution | 1080×1920 |
| Aspect | 9:16 |
| FPS | ~30 |
| Pix fmt | yuv420p |
| Duration | ≈ EDL `target_duration_sec` |

Use MCP tools `probe` / `check` via skill `ffmpeg-quality-check`.

## Visual sampling

Extract or view frames near: start, hook (~0–2.5s), major transitions, mid, overlays, ending.

Look for: cropped faces/subjects, black frames, bars, clipped text, poor contrast, bad text position, awkward zoom/xfade, repeated scenes, weak composition.

Prefer reviewing the whole video when practical; say so if only samples were inspected.

## Audio

Confirm stream presence, duration alignment, start/end behavior, silence/peaks/loudness **from metadata or meters**.

Do **not** claim you “listened” if only probe/waveform stats were used.

## Marketing / story

Evaluate hook strength, coherence, pacing vs vibe, ending, publishing suitability.

When a brand pack was used (`data/brands/<slug>/`), also check brand fit: banned fluff phrases, unsupported amenity/price claims, day-visit clarity if that was the objective, overlays that are taxonomy-only.

Also check:

- Studio drawtext **not stacked** on burned-in source titles / logos / captions
- Overlay matches the frame (`Fresh air` never on buffet; food lines only on food/dining evidence)
- For multi-reel batches: no repeated `clip_hash` or overlay phrase across the set (`docs/reel-batch-decisions.md`)

Separate **critical technical defects** from subjective creative notes.

## Output report

1. Technical checks (pass/fail)
2. Visual findings
3. Audio findings
4. Storytelling findings
5. Critical defects
6. Recommended corrections (storyboard / re-render / re-analyze — be specific)
7. Publish recommendation: **ready** / **fix then publish** / **do not publish**
