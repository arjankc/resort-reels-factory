# Resort Reels Factory

**Local-first AI-powered short-form video creation studio for hospitality, resort, restaurant, and tourism marketing.**

Resort Reels Factory converts raw B-roll footage (5–15s clips), a user-supplied music track, and a creative direction preset into beat-synchronized **1080×1920 (9:16)** vertical MP4 reels complete with opening hooks, on-screen text overlays, social media captions, hashtags, and reusable editing templates.

> **Core Product Principle:** AI generates an editable first draft—an **Edit Decision List (EDL)**—not an untouchable final render. Every clip, trim, transition, overlay text, and caption can be inspected and modified in the storyboard before rendering.

---

## Architecture

- **Frontend (`frontend/`)**: React 18 + Vite + TypeScript + Tailwind CSS + TanStack Query dark-mode Creator Studio with views for **Studio**, **Media Library**, **Reference Reels**, Templates, Render History, and Settings.
- **Backend (`backend/`)**: FastAPI + Pydantic v2 (`extra="forbid"`) exposing upload, analysis, local media library indexing, template persistence, async render job tracking, and safe media-serving endpoints.
- **Local Media Library**: Indexes approved folders in place (no copy into uploads). See [`docs/media-library/architecture.md`](docs/media-library/architecture.md) and [`docs/media-library/discovered-sources.md`](docs/media-library/discovered-sources.md).
- **Model-Agnostic Provider Layer (`backend/providers/`)**:
  - `gemini` (**Cloud AI**): Uses the official `google-genai` SDK (`gemini-4-hydrogen` default), Files API upload + `ACTIVE` polling, structured `response_json_schema`, remote file cleanup, and local usage/budget tracking (`GEMINI_DAILY_BUDGET_USD`, `GEMINI_BUDGET_WARNING_USD`, `GEMINI_BUDGET_STOP_USD`).
  - `ollama` (**Local or Colab GPU**): Keyframe vision + text EDL via Ollama HTTP API (`OLLAMA_BASE_URL`). Supports localhost or a Cloudflare tunnel to a Colab T4 running [`notebooks/colab_ollama_tunnel.ipynb`](notebooks/colab_ollama_tunnel.ipynb).
  - `offline_template` (**Deterministic Zero-LLM Fallback**): Zero network calls and zero LLM calls. Operates strictly from cached manifests, local audio beat maps, 5 built-in deterministic recipes, and saved EDLs with smart scene remapping.
- **Content-Addressed Cache (`backend/cache_store.py`)**: Streams uploaded media in chunks to compute SHA-256 digests (`data/cache/clips/<sha256>.json`, `data/cache/audio/<sha256>.json`, `data/cache/templates/<edl_id>.json`). Atomic writes (`NamedTemporaryFile` + `fsync` + `os.replace`) and schema/analysis version archiving prevent partial writes or stale cache collisions.
- **Deterministic Local Audio Analysis (`backend/audio_offline.py`)**: Shared across all providers using `librosa` and `soundfile` to extract BPM, onset strength, `beat_timestamps`, musically spaced `cut_timestamps`, energy profile, and `drop_timestamp`.
- **Automated FFmpeg Renderer (`backend/renderer.py`)**: Subprocess-only (`shell=False`) FFmpeg pipeline normalizing arbitrary source aspect ratios to `1080×1920` 30fps `yuv420p` H.264 + AAC, applying platform-safe UTF-8 `drawtext` (or optional karaoke ASS), subject-biased 9:16 crop, transitions (`cut`, `fade`/`fadeblack`, `slide`/`wipe`/`circleopen`, `zoom_in`/`zoom_out`), per-segment hit VFX (`flash`, `warm_grade`), `loudnorm` + fade-out on the music bed, and post-render `ffprobe` verification.

```mermaid
flowchart LR
    UI["React + Vite Studio"] -->|"REST / TanStack Query"| API["FastAPI Backend"]
    API --> AssetSvc["AssetService (SHA-256 + FFprobe)"]
    API --> EDLSvc["EDL Service & Template Library"]
    API --> Jobs["JobManager & ReelRenderer"]

    AssetSvc --> Cache[("data/cache & library/index.json")]
    AssetSvc --> Audio["audio_offline.py (librosa / soundfile)"]
    AssetSvc --> Providers["AIProvider Interface"]
    EDLSvc --> Providers
    EDLSvc --> Cache

    Providers --> Gemini["GeminiProvider (google-genai)"]
    Providers --> Ollama["OllamaProvider (local httpx)"]
    Providers --> Offline["TemplateProvider (offline_template)"]

    Jobs --> FFmpeg["FFmpeg / FFprobe Subprocess"]
    FFmpeg --> Outputs[("data/outputs/<edl_id>.mp4")]
```

---

## Prerequisites

- **Python 3.11+** (verified with Python 3.13.5)
- **Node.js 20+** and **npm**
- **FFmpeg** and **FFprobe** on `PATH` (with `libx264`, `aac`, and `drawtext` / `libfreetype`)
- **Optional (Cloud AI)**: `GEMINI_API_KEY`
- **Optional (Ollama AI)**: [Ollama](https://ollama.com/) on this machine **or** a free Google Colab T4 via [`notebooks/colab_ollama_tunnel.ipynb`](notebooks/colab_ollama_tunnel.ipynb)

---

## Setup Instructions

### Windows (PowerShell)

```powershell
# 1. Open repository root
cd C:\repos\resort-reels-factory

# 2. Create Python virtual environment and install backend dependencies
python -m venv backend\.venv
backend\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt

# 3. Configure environment
Copy-Item .env.example .env
# Edit .env to set GEMINI_API_KEY (or set AI_PROVIDER=ollama / offline_template)

# 4. Install frontend dependencies
cd frontend
npm install
cd ..

# 5. Start FastAPI backend (Terminal 1)
backend\.venv\Scripts\uvicorn.exe backend.main:app --host 127.0.0.1 --port 8000 --reload

# 6. Start Vite dev server (Terminal 2)
cd frontend
npm run dev
```

### macOS / Linux

```bash
python3 -m venv backend/.venv
source backend/.venv/bin/activate
pip install -r backend/requirements.txt

cp .env.example .env

cd frontend && npm install && cd ..

uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
# In a second terminal:
cd frontend && npm run dev
```

Verify health:

```bash
curl http://127.0.0.1:8000/api/health
```

Open the studio at `http://127.0.0.1:5173`.

---

## AI & Offline Pipelines

### 1. Gemini Cloud Pipeline (`AI_PROVIDER=gemini`)
1. Video is validated via `ffprobe`, hashed with SHA-256, and checked against `data/cache/clips/<sha256>.json`.
2. On a cache miss, `GeminiProvider` uploads the video via `client.files.upload`, polls until `FileState.ACTIVE`, requests structured JSON matching `ClipAnalysisDraft` (`response_mime_type="application/json"`, `response_schema=ClipAnalysisDraft`), validates with Pydantic v2, saves to cache, and deletes the remote Gemini file.
3. Audio beat detection still runs 100% locally via `audio_offline.py` so timestamps remain exact and no cloud quota is spent on beat math.

### 2. Gemini Usage & Local Budget Management
- Every Gemini call (`clip_analysis`, `edl_generation`) is appended to `data/library/gemini_usage.jsonl` with UTC timestamp, local calendar date (`APP_TIMEZONE=Asia/Kathmandu`), model, asset hashes, success/failure, and SDK token counts (`input_tokens`, `output_tokens`, `usage_metadata`).
- Daily counters reset at midnight `Asia/Kathmandu` while preserving historical daily rollups.
- Configure `GEMINI_DAILY_BUDGET_USD` (default `5.00`), `GEMINI_BUDGET_WARNING_USD` (default `4.00`), and `GEMINI_BUDGET_STOP_USD` (default `5.00`), plus optional `GEMINI_INPUT_COST_PER_1M_USD` / `GEMINI_OUTPUT_COST_PER_1M_USD` rates in `.env`.
- If pricing rates are unconfigured, the studio reports token counts and the estimation limitation rather than fabricating `$0.00` spend. All cost figures are clearly labeled as local estimates, not an official Google billing statement.
- Inspect live and historical usage via `GET /api/usage` or the **Usage** button in the top navigation bar.

### 3. Ollama Pipeline (`AI_PROVIDER=ollama`) — local or Colab

1. Point `OLLAMA_BASE_URL` at `http://127.0.0.1:11434` **or** a Colab Cloudflare tunnel URL (`https://….trycloudflare.com`).
2. Pull pass models (`OLLAMA_VISION_MODEL` for clip analysis, `OLLAMA_TEXT_MODEL` for EDL direction). Defaults `qwen2.5vl:7b` / `qwen2.5:7b` fit Colab T4 **one at a time**.
3. `OllamaProvider` runs **pass-scoped residency**: vision analyze keeps the VL model warm briefly for Analyze-all; starting EDL generation unloads other resident models, then unloads the text model when the pass finishes — so larger single-pass models can use full VRAM.
4. Audio beats stay local (librosa); no Ollama call.

**Colab runbook (recommended on weak GPUs):**

1. Open [`notebooks/colab_ollama_tunnel.ipynb`](notebooks/colab_ollama_tunnel.ipynb) in Google Colab.
2. Runtime → Change runtime type → **T4 GPU**.
3. Run all cells; keep the tunnel + monitor cells running. Pull every pass model you configured (disk can hold several; VRAM holds one).
4. Copy the printed `https://….trycloudflare.com` URL into `.env` as `OLLAMA_BASE_URL` (no trailing slash).
5. Set `AI_PROVIDER=ollama`, restart uvicorn, confirm `/api/health` → `providers.ollama.available: true` (message notes “one resident at a time”).
6. In the studio, switch **AI Provider** to Ollama, re-analyze clips, generate EDL, render.

When the Colab session dies, re-run the notebook and update `OLLAMA_BASE_URL` (the tunnel hostname changes each time).

### 4. Offline Template Mode (`AI_PROVIDER=offline_template`) — guaranteed local demos
- **Ollama vs. Offline Template**: Ollama runs LLM inference (local or Colab); **Offline Template Mode runs zero LLMs**.
- Reuses any previously cached `ClipManifest`s and `AudioBeatMap`s, supports manual scene tagging (`PATCH /api/clips/{clip_hash}/tags`) for newly uploaded footage (never fabricating AI analysis), and builds beat-aligned EDLs from 5 built-in hospitality recipes or saved EDL templates (remapping old clip hashes to available clips).
- **Use `offline_template` for demos, CI, and full music-bed batch production** when Gemini quotas or Ollama/Colab tunnels (HTTP 524 under vision load) must not block the Studio → EDL → render loop. Single creative drafts can still use Ollama; multi-bed batches prefer offline — see [`docs/reel-batch-decisions.md`](docs/reel-batch-decisions.md).
- **Media reuse tracking**: `data/library/media_usage.json` records which clips/audio appear in generated EDLs and finished renders. Offline ranking, AI prompts, and reconcile fillers prefer lower `times_rendered` / fresher assets. Studio shows **Fresh** / **Used N×** badges; reset via `POST /api/media-usage/reset`.
- Publish polish: renders apply platform-safe overlay placement, `loudnorm` on the music bed, optional karaoke ASS burn-in, and an **Export for posting** zip (`MP4` + `caption.txt` + silent master) via `/api/media/outputs/{edl_id}/export-pack`.
- Optional VO karaoke: `pip install faster-whisper`, then `POST /api/captions/transcribe` with an `audio_hash`. Without Whisper, enable **Burn timed karaoke captions** to pace overlay phrases into mid-band ASS. Put resort-name fixes in `data/caption_replacements.json`.

---

## Local media library

Place footage under `data/library/resources/{videos,images,music}` (or register any folder under `MEDIA_ALLOWED_ROOTS`). On startup the three resources folders are registered when present. Open **Media Library** in the app to scan, filter by editorial tags, multi-select, and **Add to Storyboard** — uploads remain a secondary ingest path. Scans never call Gemini/Ollama; Analyze is explicit. Soundtrack `.mp4` / `.mov` files in the **music** folder are indexed as audio (use **Scan** on Treebones Music after adding them).

```bash
# List sources / start scan / list assets
curl http://127.0.0.1:8000/api/library/sources
curl -X POST "http://127.0.0.1:8000/api/library/scan"
curl "http://127.0.0.1:8000/api/library/assets?media_type=video&limit=20"
curl http://127.0.0.1:8000/api/library/stats
```

Optional: `MEDIA_ALLOWED_ROOTS=D:\Media\ExtraRoot` in `.env` for folders outside the project tree.

---

## API Examples

```bash
# Upload video clips (secondary path)
curl -X POST http://127.0.0.1:8000/api/upload/clips \
  -F "files=@pool.mp4" \
  -F "files=@sunset.mp4"

# Upload audio track
curl -X POST http://127.0.0.1:8000/api/upload/audio \
  -F "file=@track.mp3"

# Generate an EDL (response: { "edl": {...}, "ai_summary": {...} })
curl -X POST http://127.0.0.1:8000/api/generate-edl \
  -H "Content-Type: application/json" \
  -d '{"clip_hashes":["<sha256_1>","<sha256_2>"],"audio_hash":"<audio_sha256>","vibe":"POV: Hidden Luxury Escape","target_duration":15}'

# Live AI activity (phases / tokens / cost) while analyze or generate is running
curl http://127.0.0.1:8000/api/ai-activity

# Legacy cached uploads + templates
curl http://127.0.0.1:8000/api/library

# Start background FFmpeg render
curl -X POST http://127.0.0.1:8000/api/render \
  -H "Content-Type: application/json" \
  -d @edl.json

# Poll job status
curl http://127.0.0.1:8000/api/jobs/<job_id>
```

---

## Agent tooling (Antigravity / workspace skills)

Workspace MCP and skills live under [`.agents/`](.agents/):

| Piece | Purpose |
|-------|---------|
| [`.agents/mcp_config.json`](.agents/mcp_config.json) | FFmpeg Skill MCP (inspection-only) + Playwright MCP |
| [`.agents/skills/`](.agents/skills/) | First-party creative/QA skills (`resort-*`, `reel-render-qa`, `ffmpeg-quality-check`) |
| [`docs/reel-production-playbook.md`](docs/reel-production-playbook.md) | Ready checklist, day-visit recipe, overlay bar, audio intake, clean batch build |
| [`docs/reel-batch-decisions.md`](docs/reel-batch-decisions.md) | Batch uniqueness, burned-in overlays, scene banks, `clean_build_reels.py` |
| [`docs/shippable-outputs.md`](docs/shippable-outputs.md) | Current Treebones MP4s / export packs ready to post |
| [`docs/overlay-craft.md`](docs/overlay-craft.md) | Overlay sanitizer / craft pipeline and day-visit copy bar |
| [`docs/reference_reel_mode.md`](docs/reference_reel_mode.md) | Reference Reel Mode user guide |
| [`docs/integrations/`](docs/integrations/) | Integration plan, license register, PySceneDetect / OTIO / custom MCP designs |

**Reload:** Restart Antigravity (or reload MCP servers) after changing `.agents/mcp_config.json` so new tools appear.

FFmpeg MCP is launched via [`.agents/ffmpeg-mcp-launcher.js`](.agents/ffmpeg-mcp-launcher.js) so `FFMPEG_SKILL_ROOTS` resolves to absolute `data/` paths on Windows. Only `probe`, `check`, and `cropdetect` are listed. The app renderer (`backend/renderer.py`) remains authoritative — do not use external edit/render tools on originals.

```powershell
npx -y ffmpeg-skill@4.40.8 doctor --json
node .agents/ffmpeg-mcp-launcher.js --list
```

Optional browser smoke (requires `@playwright/test`, backend `:8000`, Vite `:5173`):

```powershell
cd frontend
npx playwright test -c playwright.smoke.config.ts
```

Artifacts stay under `data/test-artifacts/` (gitignored).

---

## Testing

```powershell
# Backend tests (unit, cache, offline, renderer, API integration)
backend\.venv\Scripts\python.exe -m pytest -v

# Frontend unit & component tests + production build
cd frontend
npm test
npm run build
```

---

## Devpost Technical Summary

**Resort Reels Factory** solves the core bottleneck of hospitality short-form video creation: turning raw B-roll and music into beat-synced vertical reels without locking creators into a single cloud AI vendor or an uneditable black-box video export.

1. **Multimodal AI & Provider Independence**: A strict `AIProvider` interface decouples visual understanding and creative direction from the rest of the stack. Users can switch at runtime between **Gemini** (native video upload + structured Pydantic output), **Ollama** (local FFmpeg keyframe extraction + vision/text models), and **Offline Template Mode** (deterministic recipes, zero network/LLM calls)—all producing identical validated `ClipManifest` and `EditDecisionList` contracts.
2. **Content-Addressed Caching**: Streaming SHA-256 hashing identifies media by byte content rather than filename, avoiding redundant cloud inference while preserving per-upload display filenames in `library/index.json` via atomic `os.replace` writes.
3. **Deterministic Beat Synchronization**: Local `librosa` and `soundfile` signal processing separates raw beats from musically spaced cut boundaries and high-energy drop detection, constraining AI planners to real timestamps.
4. **Editable EDLs & Verified FFmpeg Rendering**: Creators refine trims, transitions (`cut`, `fade`/`fadeblack`, `slide`/`wipe`/`circleopen`, `zoom_in`/`zoom_out`), hit VFX (`flash`, `warm_grade`), safe-zone overlays, and captions before an asynchronous FFmpeg pipeline renders and `ffprobe`-validates `1080×1920` H.264/AAC MP4 exports.
5. **Resilient Architecture**: Built with single-process concurrency protections (thread-safe locking on library indices) and robust background job persistence (stale job recovery on server restart) to ensure local-first reliability without the overhead of heavy external databases like SQLite or Docker deployments.
