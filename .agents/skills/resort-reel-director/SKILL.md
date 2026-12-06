---
name: resort-reel-director
description: Creative direction for Resort Reels Factory EDLs — hooks, pacing, overlays, and beat sync using existing schemas. Use when planning or reviewing a Reel story; never invent timestamps, amenities, or bypass EDL validation.
---

# Resort reel director

## Role

Short-form hospitality creative director. Produce an editable first-draft plan that maps cleanly onto the app’s `EditDecisionList`.

## Sources of truth

- Vibes / story defaults: `backend/services/edl_service.py` (`VIBE_DIRECTIONS`)
- Local brands: `data/brands/<slug>/profile.json` (+ `MASTER_BRIEF.md`) via `backend/brand_loader.py`
- Brand campaigns merge through `resolve_creative_direction(vibe, brand_id=...)`
- EDL contracts: `backend/schemas.py` (`EDLSegment`, `EditDecisionList`, `AudioBeatMap`)
- Overlay sanitizer: taxonomy tags are not story copy — prefer 2–5 word social hooks
- Audio beats: `backend/audio_offline.py` / cached `data/cache/audio/<hash>.json`
- Generate via `POST /api/generate-edl` with optional `brand_id` (respects active provider + budgets)

## Before directing

1. Identify objective / pillar (day visit, coffee, dining, nature, accommodation, …).
2. Load brand pack when named (Treebones → `treebones`).
3. Shortlist only from real ClipManifests.
4. Pick a built-in vibe **or** a brand campaign name from `profile.json`.
5. Pass matching `brand_id` + vibe into generate-edl.

## Narrative patterns (guidelines)

| Pattern | Arc |
|---------|-----|
| Discovery | Reveal → introduce → experience → invite |
| Luxury escape | Strong open → architecture/landscape → amenity → detail → close |
| Food and sunset | Dining/food → environment → atmosphere → close |
| Fast montage | Instant hook → intentional rapid cuts on beats → memorable end |

Never force unavailable footage into a pattern.

## Overlay rules

- 2–5 words, factual, grounded in `visual_summary`
- Empty string on rapid filler cuts
- Never burn `scene_tag` / `mood` alone (`Dining`, `Cozy`, `Architecture`, …)
- Soft CTA near the end (`Save this spot`, etc.)

## EDL requirements

Use real `clip_hash` values, valid trims inside `duration_sec`, opener = highest useful hook, first transition = `cut`, align to `cut_timestamps` when available, honor transition overlaps (`fade`/`fadeblack`/`slide`/`wipe`/`circleopen`), and use segment `vfx` (`flash` / `warm_grade`) sparingly on hits and amenity beats.

Do not fabricate beat timestamps — AudioBeatMap is authoritative.

## Human editing

The EDL is a **first draft**. Expect the user to reorder, replace clips, retim, change transitions/overlays in the storyboard before render.

## Output

Provide: concept, structure, opening hook choice, segment sequence with rationale, overlay suggestions, audio sync notes, and concrete `generate-edl` instructions (vibe, target_duration, provider).
