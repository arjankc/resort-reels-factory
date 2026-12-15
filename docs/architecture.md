# Resort Reels Factory — Architecture Specification

## Overview

Resort Reels Factory is a local-first, model-agnostic AI short-form video studio that turns raw hospitality B-roll and a music track into beat-synchronized 9:16 vertical MP4 reels via an editable Edit Decision List (EDL).

## System Architecture

```mermaid
flowchart LR
    UI["React + Vite Studio UI"] -->|"REST / TanStack Query"| API["FastAPI Backend"]
    API --> AssetSvc["Asset & Cache Service"]
    API --> EDLSvc["EDL & Template Service"]
    API --> RenderSvc["Job Manager & FFmpeg Renderer"]

    AssetSvc -->|"SHA-256"| Cache[("data/cache & library")]
    AssetSvc --> Audio["audio_offline.py (librosa/soundfile)"]
    AssetSvc --> Providers["AIProvider Abstraction"]
    EDLSvc --> Providers
    EDLSvc --> Cache

    Providers --> Gemini["GeminiProvider (google-genai)"]
    Providers --> Ollama["OllamaProvider (httpx local)"]
    Providers --> Template["TemplateProvider (offline_template)"]

    RenderSvc --> FFmpeg["FFmpeg / FFprobe Subprocess"]
    FFmpeg --> Outputs[("data/outputs/<edl_id>.mp4")]
```

## Core Architecture Decisions

### 1. Content-Addressed Caching & Atomic Persistence
- **Identity**: Every uploaded clip and audio track is hashed incrementally (`64 KiB` chunks) with SHA-256. File content determines identity; display filenames live in `data/library/index.json` so re-uploading identical bytes under a new filename triggers a cache hit while displaying the current filename.
- **Versioning**: Every cached JSON carries `schema_version`, `analysis_version`, `created_at`, `provider`, and `model`. If a version mismatch occurs, older cache files are preserved in `data/cache/archive/` before storing the new manifest.
- **Atomicity**: All JSON writes write to a temporary file in the destination directory, flush + `os.fsync`, and swap via `os.replace`.

### 2. Strict Pydantic v2 Contracts
- All schemas use `ConfigDict(extra="forbid")`.
- AI providers populate internal draft schemas (`ClipAnalysisDraft`, `EDLDraft`) that contain only semantic/creative decisions.
- The backend assembles and validates the public contracts (`ClipManifest`, `AudioBeatMap`, `EditDecisionList`), enforcing server-owned hashes, filenames, durations, timestamps, and recalculated `total_duration_sec`.

### 3. Provider Independence
- `AIProvider` in `backend/providers/base.py` defines `analyze_clip`, `analyze_audio`, `direct_reel`, and `health_check`.
- `gemini`: Uses `google-genai` Files API + `generate_content` with `response_mime_type="application/json"` and `response_schema`, deleting temporary remote files after use.
- `ollama`: Extracts 3 keyframes (`10%`, `50%`, `90%`) via FFmpeg and sends them to `/api/chat` on `OLLAMA_BASE_URL` (localhost or Colab Cloudflare tunnel) with JSON schema `format`. Verifies server and model availability upfront without silent fallback. Colab setup: `notebooks/colab_ollama_tunnel.ipynb`.
- `offline_template`: Zero network or LLM calls. Uses cached manifests, local audio beat maps, 5 built-in deterministic recipes, and saved EDL templates with smart scene remapping. Supports manual tagging for unanalyzed footage.

### 3b. Programmatic overlay craft
- Every generate-edl path runs `sanitize_story_copy` then `overlay_craft` so taxonomy labels, literal scene nouns, and **burned-in / signage collisions** (`clip_has_on_frame_text`) are fixed in code — not by hand-edited EDLs.
- Coffee/food/nature claim tokens are grounded against `scene_tag` + `visual_summary` (e.g. no `Fresh air` on buffet).
- Cross-reel unique clips/phrases for full music-bed batches still use `data/tool_sandbox/clean_build_reels.py` (see `docs/reel-batch-decisions.md`).
- `auto_select_clips` / `auto_select_audio` let clients omit hashes; music uses usage-aware `pick_audio_bed`; shortlist demotes on-frame-text clips.
- See `docs/overlay-craft.md`, `docs/reel-production-playbook.md`, and `scripts/produce_reel.py` (single reel; multi-bed → clean build).

### 3c. Reference Reel Mode
- Analysis and EDL generation go through the active `AIProvider` (`analyze_reference_reel` / `direct_reference_reel`).
- Offline + Ollama EDL generation share `backend/services/reference_edl_builder.py` (shot sequence + assignments → validated EDL). Gemini still LLM-drafts then reconciles.
- `ReferenceEDLService` falls back to `offline_template` when the primary provider cannot produce a reference EDL. See `docs/reference_reel_mode.md`.

### 4. Local Beat Synchronization
- `backend/audio_offline.py` runs locally regardless of provider using `librosa` and `soundfile`.
- Separates raw `beat_timestamps` from musically spaced `cut_timestamps` and detects `drop_timestamp` from onset/RMS energy peaks.

### 5. Automated FFmpeg Renderer & Background Jobs
- Uses `subprocess` argument arrays (`shell=False`) exclusively.
- Normalizes clips to `1080x1920` (center-cropped 9:16), `30 fps`, `yuv420p`, H.264 (`libx264`), strips source audio, wraps UTF-8 text in Python into temp `textfile`s for `drawtext`, applies transitions (`cut`; `fade`/`fadeblack` ~0.25s `xfade`; `slide`/`wipe`/`circleopen` ~0.35s `xfade`; `zoom_in`/`zoom_out` via `zoompan` + concat), optional per-segment VFX (`flash` white hit, `warm_grade` hospitality look), loops/trims user audio with a 1s fade-out, encodes AAC, and validates the output with `ffprobe` before marking jobs `completed`.

### 6. Concurrency and Resilience
- **Thread Safety**: Process-local locks (	hreading.RLock()) protect read-modify-write cycles to library/index.json. Due to the single-user, single-process design of the backend server (uvicorn with default workers), SQLite migration is deferred.
- **Job Recovery**: Render jobs are flushed to data/jobs/<job_id>.json. The JobManager recovers interrupted jobs during startup, preventing zombie states if the server abruptly restarts mid-render.
