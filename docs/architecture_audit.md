# Architecture Audit and Targeting Hardening Report

**Date**: 2026-12-05
**Phase**: 9A

This document summarizes the findings and actions taken during the architecture verification and targeted hardening phase. The codebase was thoroughly reviewed against four recent architecture recommendations.

## 1. System Dependency Management for FFmpeg
**Recommendation**: The previous review suggested packaging FFmpeg (e.g., via Docker or `static-ffmpeg`) to simplify deployment.
**Findings**: The application relies on system-installed FFmpeg binaries (`ffmpeg`, `ffprobe`), which are configurable via `.env` (`FFMPEG_BINARY`, `FFPROBE_BINARY`). The application checks for these binaries cleanly during startup (`check_renderer_capabilities` in `backend/renderer.py`) and gracefully downgrades functionality by exposing clear health warnings rather than crashing. 
**Action**: **Deferred**. Introducing Docker or auto-download mechanisms adds unnecessary complexity for a local-first application where users (typically creators/developers) can easily manage their system paths. The current detection and degradation behavior is correct and sufficient.

## 2. File-Based Persistence vs. SQLite (Concurrent Updates)
**Recommendation**: The previous review suggested migrating `data/library/index.json` to SQLite to avoid race conditions.
**Findings**: The backend uses atomic file swaps (`os.replace`) to prevent file corruption. However, for read-modify-write safety, the application uses a strict thread-safe `threading.RLock()` in `CacheStore` (`backend/cache_store.py`), effectively protecting mutations within the single-process `uvicorn` setup.
**Action**: **Verified and Retained**. An explicit regression test (`backend/tests/test_concurrency.py`) was introduced to simulate 100 concurrent clip and audio uploads. The lock mechanism effectively guarded all library index updates, correctly recording 100 insertions without race conditions. Given the single-user, single-process design, SQLite is unnecessary and would only complicate caching mechanics.

## 3. Render-Job Persistence
**Recommendation**: The previous review suggested persisting in-memory job states so they survive application restarts.
**Findings**: The application already stored individual job manifests at `data/jobs/<job_id>.json` and reconstructed them at runtime (`list_jobs` in `backend/jobs.py`). However, a critical flaw existed: if the FastAPI server crashed or restarted while a job was marked as `rendering` or `queued`, the job would remain perpetually stuck in that state upon restart without a corresponding asyncio task.
**Action**: **Implemented**. Added `_recover_stale_jobs()` to the `JobManager` initialization sequence. It parses existing job files on startup and safely transitions any orphaned `queued`, `preparing`, `rendering`, or `validating` jobs to the `failed` state with the message `"Job interrupted by server restart"`.

## 4. Vite API Proxy Configuration
**Recommendation**: The previous review noted absolute URLs (e.g., `http://127.0.0.1:8000/api/...`) in the frontend and suggested migrating to a Vite proxy.
**Findings**: The previous architecture review was incorrect. The frontend `vite.config.ts` **already implemented** a proxy for `/api` pointing to `http://127.0.0.1:8000`. Furthermore, `frontend/src/api/client.ts` uses strictly relative paths (e.g., `await fetch('/api/health')`), completely avoiding CORS complexity and URL scattering. 
**Action**: **Verified**. No changes required. The current frontend architecture seamlessly routes API and media calls securely.

## 5. Gemini API Usage Controls
**Findings**: The application enforces rigorous budget limits locally via `GeminiUsageService`. It accurately logs timestamps (Asia/Kathmandu), calculates token counts, avoids charging for offline templates or cache hits, and strictly drops incoming requests (raising `PermissionError`) before making network calls when daily expenditure thresholds (`GEMINI_BUDGET_STOP_USD`) are exceeded.
**Action**: **Verified**. The budget guard mechanics operate exactly as intended.