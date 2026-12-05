# Media library architecture

Local-first index over approved folders. Files stay on disk; the library stores SHA-256 references, metadata, editorial tags, and optional collections. AI analysis remains in `data/cache/` and is never triggered by a scan.

## Sources

Registered directories live in `data/library/sources.json`.

- Default bootstrap (when present): `data/library/resources/videos`, `images`, `music`
- Roots must resolve under `MEDIA_ALLOWED_ROOTS` (defaults to the project root, plus comma-separated absolute paths from `.env`)
- Blocked as sources / walk prune: `.git`, `.venv`, `node_modules`, `data/cache`, `data/outputs`, `data/jobs`, `data/thumbnails`, uploads
- **Audio sources** (`source_type=audio`, e.g. Treebones Music): `.mp3`/`.wav`/… plus video containers (`.mp4`, `.mov`, `.m4v`, `.webm`) with an audio stream are indexed as `media_type=audio` for use as music. The same containers under `videos` / `mixed` stay video.

## Assets

One JSON record per content hash: `data/library/assets/{sha256}.json`.

- Identity is SHA-256 (`asset_id` == `sha256`)
- Duplicate paths for identical bytes → one asset, many `locations[]`
- Missing files after scan → `available: false` (record kept)
- Fields: media type, probe metadata, thumbnail relative path, `user_tags`, `notes`, `is_favorite`, `analysis_status`

Thumbnails: `data/thumbnails/{videos|images}/`.

## Scan

`POST /api/library/sources/{id}/scan` or `POST /api/library/scan` starts a background thread job (`data/library/scan_jobs/`).

- Incremental: size + mtime short-circuit (skip re-hash)
- `full_verify=true`: always re-hash and re-probe
- No LLM / Gemini / Ollama calls during scan

## Resolve (no copy)

`CacheStore.resolve_clip_file` / `resolve_audio_file` still prefer uploads, then fall back to allowlisted library locations by hash. Renderer and `/api/media/*` use these helpers so indexed resources render without copying into `data/uploads/`.

Studio materialize (`POST /api/library/assets/{id}/add-to-studio`) writes a stub `ClipManifest` / offline `AudioBeatMap` into cache when missing so EDL generation works; originals stay in place.

## Analysis vs editorial tags

| Kind | Storage | Set by |
|------|---------|--------|
| AI `scene_tag` / `mood` / motion | `data/cache/clips/{hash}.json` | Explicit Analyze |
| Editorial `user_tags` | asset JSON | Media Library UI / batch-tags |

Editorial facet vocabulary (Treebones-oriented): `day_visit`, `coffee`, `dining`, `food`, `nature`, `mountain_view`, `accommodation`, `glamping`, `room_view`, `relaxation`, `social_gathering`, `hospitality`, `event`, `breakfast`, `sunset`, `architecture`, `outdoor_experience`.

## Collections

`data/library/collections.json` — named lists of asset IDs. Deleting a collection never deletes media or cache.

## API surface (additive)

Keeps legacy `GET /api/library` (cached uploads + templates).

- Sources CRUD + scan + scan-job status
- Assets list/get/patch, batch-tags, analyze, add-to-studio, thumbnail/preview
- `GET /api/library/stats`
- Collections CRUD

## Non-goals

No cloud DAM, no SQLite for this feature, no auto-LLM on scan, no moving/mutating originals, no weakening path allowlists.
