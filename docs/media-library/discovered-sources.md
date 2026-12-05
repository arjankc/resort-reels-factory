# Discovered media sources

Inventory date: 2026-12-06  
Workspace: `C:\repos\resort-reels-factory`

No media was moved or uploaded to AI during discovery.

## Candidate user media (register as sources)

| Directory | Videos | Audio | Images | Approx size |
|-----------|--------|-------|--------|-------------|
| `data/library/resources/videos` | 99 | 0 | 0 | 771.4 MB |
| `data/library/resources/images` | 0 | 0 | 154 | 254.9 MB |
| `data/library/resources/music` | 0 | 1 | 0 | 1.6 MB |

**Suggested registrations:** the three folders above as enabled MediaSources (`videos`, `images`, `music`).

Notes:
- Many video filenames contain spaces (e.g. `202606131354 (1).mp4`, WhatsApp exports).
- Content is Treebones / hospitality B-roll mixed with some social downloads; editorial tagging is required for campaign use.
- **Music folder MP4s:** place soundtrack exports (often `.mp4` from social apps) in `data/library/resources/music`. After adding files, re-scan **Treebones Music** in Media Library (or `POST /api/library/sources/treebones-music/scan?full_verify=true`) so they index as audio, not video.

## Application-managed media (not source folders)

| Directory | Role | Counts / size |
|-----------|------|----------------|
| `data/uploads/clips` | Content-addressed upload copies | 37 video + 28 image ≈ 175 MB |
| `data/uploads/audio` | Content-addressed audio | 1 ≈ 1.6 MB |
| `data/outputs` | Rendered Reels | 7 ≈ 112 MB |
| `data/thumbnails` | Generated thumbs | 65 ≈ 5.6 MB |
| `data/cache/*` | AI / beat analysis JSON | — |

Uploads remain a **secondary** ingest path. Outputs/thumbnails/cache are generated artifacts — never registered as media sources.

## Exclusions

Do not scan as source media: `.git`, `.venv`, `node_modules`, `__pycache__`, `frontend/dist`, `data/cache`, `data/outputs`, `data/jobs`, `data/thumbnails`, `data/tool_sandbox`, test fixtures.

## Current resolver constraint

`CacheStore.resolve_clip_file` / `resolve_audio_file` only accept paths under `data/uploads/clips|audio`. Phase 11 must allowlist-resolve library-indexed paths so the renderer can use original files under `data/library/resources/*` without copying into uploads.

## Ambiguous / not auto-registered

- Entire repo root (too broad).
- `data/uploads/*` (already indexed via upload pipeline).
- Any folder outside `MEDIA_ALLOWED_ROOTS` (defaults to project root).
