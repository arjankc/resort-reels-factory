---
name: resort-footage-curator
description: Inventory and shortlist resort/hospitality footage for Reels using ClipManifest cache, thumbnails, and FFmpeg inspection. Use when selecting clips, finding hooks, spotting duplicates, or building a diverse shot list — never invent amenities or re-analyze without ask.
---

# Resort footage curator

## Goal

Organize real media for Resort Reels Factory without inventing amenities or re-running paid/local LLM analysis unless explicitly requested.

## Sources of truth

| Resource | Path / API |
|----------|------------|
| Library index | `data/library/index.json` |
| Clip manifests | `data/cache/clips/<sha256>.json` |
| Uploads | `data/uploads/clips/` |
| Thumbnails | `data/uploads/thumbnails/` (via `/api/media/thumbnails/{hash}`) |
| Health / stats | `GET /api/health`, `GET /api/library` |
| Schemas | `backend/schemas.py` (`ClipManifest`) |
| Brand packs (optional) | `data/brands/<slug>/profile.json` — pillars/campaigns guide shortlists; never invent missing scenes |

SHA-256 identity is authoritative. Prefer cached manifests over guessing.

When a brand campaign is active (e.g. Treebones day-visit), prefer clips whose `scene_tag` / `visual_summary` fit that pillar. Do not invent amenities to fill a pillar.

## Workflow

1. List clips from the library index / API.
2. For each clip, read the cached `ClipManifest` when present.
3. Distinguish **unanalyzed** (`analyzed=false`) from **low hook_score**.
4. Optionally `probe` media (skill `ffmpeg-quality-check`) — read-only.
5. Inspect thumbnails for similarity / redundancy.
6. Shortlist for the requested vibe without forcing missing scene types.

## Selection principles

Prioritize visual quality, scene diversity, motion, composition, lighting, subjects, vertical crop potential, and vibe fit.

Avoid several near-identical shots just because hook scores are high.

Do **not** invent scene categories. Use `scene_tag` only when present on the manifest.

Prefer clips **without** burned-in titles/logos/captions for primary overlay beats (`clip_has_on_frame_text`); flag on-frame-text clips as filler / atmosphere only.

For multi-reel batches: unique `clip_hash` across the set — see `docs/reel-batch-decisions.md` and `data/tool_sandbox/clean_build_reels.py`.

Never re-analyze (`POST /api/clips/{hash}/analyze`) unless the user explicitly requires it.

For music beds: a file in `data/uploads/audio/` is not studio-ready until it has an `AudioBeatMap` **and** resolves via `CacheStore.resolve_audio_file` (typically `uploads/audio/<sha256>.<ext>`). See `docs/reel-production-playbook.md`.

## Output format

Return a shortlist table/list with:

- filename
- clip_hash
- scene_tag (or `unanalyzed`)
- reason for selection
- best_segment_start / best_segment_end
- hook_score
- suggested role (hook / proof / feeling / cta / filler)
- limitations (e.g. short duration, static, similar to another hash)
