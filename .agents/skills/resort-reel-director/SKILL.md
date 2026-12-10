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

- 2–5 words, factual, grounded in `visual_summary` **and** `scene_tag`
- Match phrase banks to the frame: never `Fresh air` / nature lines on `food`/`dining`; never food lines on pure landscape without food evidence
- Empty string on rapid filler cuts / clip reprises
- **Empty overlay when the frame already has burned-in text** (Snaptik/vlog titles, property logos, welcome boards) — `clip_has_on_frame_text` / `docs/overlay-craft.md`
- Never burn `scene_tag` / `mood` alone (`Dining`, `Cozy`, `Architecture`, `Modern courtyard`, …)
- Soft CTA near the end (`Come for the day`, `Save this spot`, etc.)
- Reject meh drafts before render — see `docs/overlay-craft.md` and `docs/reel-production-playbook.md`

## Multi-reel batches

When shipping **one reel per music bed**:

- Unique `clip_hash` across the batch (no cross-reel reuse; no within-reel dups)
- Unique overlay phrases across the batch
- Prefer `offline_template` for the batch generate step (Cloudflare tunnels often HTTP 524 on long Ollama EDL prompts)
- Canonical runner: `data/tool_sandbox/clean_build_reels.py` — success criteria in `clean_build/summary.json`
- Decision log: `docs/reel-batch-decisions.md`

## EDL requirements

Use real `clip_hash` values, valid trims inside `duration_sec`, opener = highest useful hook, first transition = `cut`, align to `cut_timestamps` when available, honor transition overlaps (`fade`/`fadeblack`/`slide`/`wipe`/`circleopen`), and use segment `vfx` (`flash` / `warm_grade`) sparingly on hits and amenity beats.

Do not fabricate beat timestamps — AudioBeatMap is authoritative.

Confirm `resolve_audio_file(audio_hash)` works (hash-named file under `uploads/audio` or resolvable library audio) before calling generate-edl.

## Provider ops (Ollama / Colab)

- **Single creative draft:** Ollama is fine; keep clip lists to **~6–8** on Cloudflare quick tunnels (524 risk).
- **Full music-bed batch:** prefer `offline_template` (see batch section above).
- Prefer a brand campaign vibe (`Treebones: Day at Your Pace`) over generic montage vibes when brand voice matters.
- Energetic beds (~130–145 BPM) pair well with 15s day-visit cuts.

## Human editing

The EDL is a **first draft**. Expect reorder, replace, retime, and **overlay polish** in the storyboard before render. Do not treat API success as publishable copy.

## Output

Provide: concept, structure, opening hook choice, segment sequence with rationale, overlay suggestions (good vs reject examples when relevant), audio sync notes, and concrete `generate-edl` instructions (vibe, target_duration, provider).

## Related

- `docs/reel-production-playbook.md`
- `docs/reel-batch-decisions.md`
- `docs/overlay-craft.md`
