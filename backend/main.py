"""FastAPI entrypoint and HTTP API for Resort Reels Factory."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict

from backend.brand_loader import list_brands
from backend.cache_store import CacheStore, validate_safe_id, validate_sha256
from backend.config import ACTIVE_PROVIDERS, Settings, get_settings
from backend.jobs import JobManager
from backend.media_utils import MediaValidationError
from backend.providers import ProviderError, get_provider
from backend.renderer import check_renderer_capabilities
from backend.schemas import (
    AudioUploadResponse,
    ClipManifest,
    ClipUploadItem,
    EditDecisionList,
    GeminiUsageReport,
    GenerateEDLRequest,
    ManualTagRequest,
    ProviderId,
    RenderJobRecord,
    SaveTemplateRequest,
    VIBE_PRESETS,
)
from backend.services.asset_service import AssetService
from backend.services.edl_service import validate_edl_against_clips
from backend.services.usage_service import GeminiUsageService

logger = logging.getLogger(__name__)


class ProviderSwitchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: ProviderId


class UploadClipsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[ClipUploadItem]


class AppState:
    """Holds shared backend services bound to Settings."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.settings.ensure_data_dirs()
        self.cache_store = CacheStore(self.settings)
        self.usage_service = GeminiUsageService(self.settings)
        self.asset_service = AssetService(settings=self.settings, cache_store=self.cache_store)
        self.job_manager = JobManager(settings=self.settings, cache_store=self.cache_store)


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    state = AppState(cfg)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        caps = check_renderer_capabilities(state.settings)
        if caps.warnings:
            for warn in caps.warnings:
                logger.warning("Startup capability warning: %s", warn)
        yield

    app = FastAPI(
        title="Resort Reels Factory API",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.state.factory = state

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ------------------------------------------------------------------
    # Health & Settings
    # ------------------------------------------------------------------

    @app.get("/api/health")
    async def health():
        caps = check_renderer_capabilities(state.settings)
        gemini_health = await get_provider("gemini", settings=state.settings, cache_store=state.cache_store).health_check()
        ollama_health = await get_provider("ollama", settings=state.settings, cache_store=state.cache_store).health_check()
        offline_health = await get_provider(
            "offline_template", settings=state.settings, cache_store=state.cache_store
        ).health_check()
        usage_report = state.usage_service.get_usage_report()

        providers = {
            "gemini": {
                "available": gemini_health.available and not usage_report.today.stop_reached,
                "configured": gemini_health.configured,
                "message": (
                    f"Daily local budget stop (${state.settings.gemini_budget_stop_usd:.2f}) reached"
                    if usage_report.today.stop_reached
                    else gemini_health.message
                ),
                "models": gemini_health.models,
            },
            "ollama": {
                "available": ollama_health.available,
                "configured": ollama_health.configured,
                "message": ollama_health.message,
                "models": ollama_health.models,
                "details": ollama_health.details,
            },
            "offline_template": {
                "available": offline_health.available,
                "configured": offline_health.configured,
                "message": offline_health.message,
                "models": offline_health.models,
            },
        }

        return {
            "status": "ok" if caps.rendering_enabled else "degraded",
            "active_provider": state.settings.ai_provider,
            "active_providers": list(ACTIVE_PROVIDERS),
            "ffmpeg_available": caps.ffmpeg_available,
            "ffprobe_available": caps.ffprobe_available,
            "drawtext_available": caps.drawtext_available,
            "font_resolved": bool(caps.font_path),
            "rendering_available": caps.rendering_enabled,
            "warnings": caps.warnings,
            "cache_dir_ready": state.settings.cache_clips_dir.exists() and state.settings.cache_audio_dir.exists(),
            "providers": providers,
            "stats": state.cache_store.summary_counts(),
            "gemini_usage_today": usage_report.today.model_dump(mode="json"),
            "available_brands": list_brands(state.settings),
            "available_vibes": list(VIBE_PRESETS),
        }

    @app.get("/api/settings")
    async def get_app_settings():
        s = state.settings
        return {
            "active_provider": s.ai_provider,
            "active_providers": list(ACTIVE_PROVIDERS),
            "gemini_configured": bool(s.gemini_api_key.strip()),
            "gemini_model": s.gemini_model,
            "gemini_daily_budget_usd": s.gemini_daily_budget_usd,
            "gemini_budget_warning_usd": s.gemini_budget_warning_usd,
            "gemini_budget_stop_usd": s.gemini_budget_stop_usd,
            "gemini_pricing_configured": state.usage_service.pricing_configured(),
            "app_timezone": s.app_timezone,
            "output_width": s.output_width,
            "output_height": s.output_height,
            "output_fps": s.output_fps,
            "max_upload_size_mb": s.max_upload_size_mb,
            "cache_schema_version": s.cache_schema_version,
            "analysis_version": s.analysis_version,
            "available_vibes": list(VIBE_PRESETS),
            "available_brands": list_brands(state.settings),
        }

    @app.get("/api/usage", response_model=GeminiUsageReport)
    async def get_gemini_usage():
        return state.usage_service.get_usage_report()

    @app.patch("/api/settings/provider")
    async def switch_provider(payload: ProviderSwitchRequest):
        if payload.provider not in ACTIVE_PROVIDERS:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Provider '{payload.provider}' is deferred until a future development phase. "
                    f"Active providers: {', '.join(ACTIVE_PROVIDERS)}."
                ),
            )
        state.settings.ai_provider = payload.provider
        provider = get_provider(payload.provider, settings=state.settings, cache_store=state.cache_store)
        health = await provider.health_check()
        return {
            "active_provider": state.settings.ai_provider,
            "health": {
                "available": health.available,
                "configured": health.configured,
                "message": health.message,
                "models": health.models,
                "details": health.details,
            },
        }

    # ------------------------------------------------------------------
    # Upload & Clip Analysis / Manual Tagging
    # ------------------------------------------------------------------

    @app.post("/api/upload/clips", response_model=UploadClipsResponse)
    async def upload_clips(
        files: list[UploadFile] = File(...),
        provider: ProviderId | None = Form(default=None),
        force_reanalyze: bool = Form(default=False),
    ):
        if not files:
            raise HTTPException(status_code=400, detail="No video files provided")

        items: list[ClipUploadItem] = []
        for upload in files:
            try:
                item = await state.asset_service.process_clip_upload(
                    upload,
                    provider_override=provider,
                    force_reanalyze=force_reanalyze,
                )
                items.append(item)
            except MediaValidationError as exc:
                raise HTTPException(status_code=400, detail=f"{upload.filename or 'clip'}: {exc}") from exc
            except ProviderError as exc:
                raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
            finally:
                await upload.close()

        return UploadClipsResponse(items=items)

    @app.post("/api/clips/{clip_hash}/analyze", response_model=ClipUploadItem)
    async def reanalyze_clip(
        clip_hash: str,
        provider: ProviderId | None = Query(default=None),
    ):
        try:
            validate_sha256(clip_hash)
            return await state.asset_service.reanalyze_clip(clip_hash, provider_override=provider)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ProviderError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    @app.patch("/api/clips/{clip_hash}/tags", response_model=ClipManifest)
    async def tag_clip_manually(clip_hash: str, payload: ManualTagRequest):
        try:
            validate_sha256(clip_hash)
            return state.asset_service.apply_manual_tags(clip_hash, payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/upload/audio", response_model=AudioUploadResponse)
    async def upload_audio(
        file: UploadFile = File(...),
        provider: ProviderId | None = Form(default=None),
        force_reanalyze: bool = Form(default=False),
    ):
        try:
            return await state.asset_service.process_audio_upload(
                file,
                provider_override=provider,
                force_reanalyze=force_reanalyze,
            )
        except MediaValidationError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except ProviderError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
        finally:
            await file.close()

    # ------------------------------------------------------------------
    # EDL Generation & Templates
    # ------------------------------------------------------------------

    @app.post("/api/generate-edl", response_model=EditDecisionList)
    async def generate_edl(payload: GenerateEDLRequest):
        clips: list[ClipManifest] = []
        for clip_hash in payload.clip_hashes:
            try:
                validate_sha256(clip_hash)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

            manifest = state.cache_store.get_cached_clip(clip_hash)
            if manifest is None:
                raise HTTPException(
                    status_code=404,
                    detail=f"Clip manifest not found for hash {clip_hash}. Upload or analyze the clip first.",
                )
            if state.cache_store.resolve_clip_file(clip_hash) is None:
                raise HTTPException(status_code=404, detail=f"Clip media file missing for hash {clip_hash}")
            clips.append(manifest)

        audio = state.cache_store.get_cached_audio(payload.audio_hash)
        if audio is None or state.cache_store.resolve_audio_file(payload.audio_hash) is None:
            raise HTTPException(
                status_code=404,
                detail=f"Audio beat map not found for hash {payload.audio_hash}. Upload audio first.",
            )

        selected_provider = payload.provider or state.settings.ai_provider
        provider = get_provider(selected_provider, settings=state.settings, cache_store=state.cache_store)
        try:
            edl = await provider.direct_reel(
                clips=clips,
                audio=audio,
                vibe=payload.vibe,
                target_duration=payload.target_duration,
                template_id=payload.template_id,
                brand_id=payload.brand_id,
            )
        except ProviderError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

        state.cache_store.save_template(edl)
        return edl

    @app.post("/api/templates/save", response_model=EditDecisionList)
    async def save_template(payload: SaveTemplateRequest):
        edl = payload.edl
        clips_by_hash: dict[str, ClipManifest] = {}
        for seg in edl.segments:
            manifest = state.cache_store.get_cached_clip(seg.clip_hash)
            if manifest is None:
                raise HTTPException(status_code=404, detail=f"Clip manifest missing for {seg.clip_hash}")
            clips_by_hash[seg.clip_hash] = manifest
        try:
            validate_edl_against_clips(edl, clips_by_hash)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        saved = edl.model_copy(
            update={
                "is_saved_template": True,
                "template_name": payload.template_name.strip() if payload.template_name else edl.template_name,
            }
        )
        state.cache_store.save_template(saved)
        return saved

    # ------------------------------------------------------------------
    # Library Reconstruction
    # ------------------------------------------------------------------

    @app.get("/api/library")
    async def get_library(
        vibe: str | None = Query(default=None),
        scene_tag: str | None = Query(default=None),
    ):
        clips = state.cache_store.list_cached_clips(scene_tag=scene_tag)
        audio_tracks = state.cache_store.list_cached_audio()
        templates = state.cache_store.list_templates(vibe=vibe)
        jobs = state.job_manager.list_jobs()

        outputs = []
        for mp4 in sorted(state.settings.outputs_dir.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True):
            edl_id = mp4.stem
            outputs.append(
                {
                    "edl_id": edl_id,
                    "filename": mp4.name,
                    "url": f"/api/media/outputs/{edl_id}",
                    "size_bytes": mp4.stat().st_size,
                }
            )

        return {
            "clips": [
                {
                    "manifest": c.model_dump(mode="json"),
                    "asset_url": f"/api/media/clips/{c.clip_hash}",
                    "thumbnail_url": f"/api/media/thumbnails/{c.clip_hash}",
                }
                for c in clips
            ],
            "audio_tracks": [
                {
                    "beat_map": a.model_dump(mode="json"),
                    "asset_url": f"/api/media/audio/{a.audio_hash}",
                }
                for a in audio_tracks
            ],
            "templates": [t.model_dump(mode="json") for t in templates],
            "outputs": outputs,
            "jobs": [j.model_dump(mode="json") for j in jobs[:20]],
            "stats": state.cache_store.summary_counts(),
        }

    # ------------------------------------------------------------------
    # Rendering & Jobs
    # ------------------------------------------------------------------

    @app.post("/api/render", response_model=RenderJobRecord, status_code=202)
    async def start_render(edl: EditDecisionList):
        caps = check_renderer_capabilities(state.settings)
        if not caps.rendering_enabled:
            raise HTTPException(
                status_code=503,
                detail="; ".join(caps.warnings) or "FFmpeg rendering is unavailable on this host",
            )

        clips_by_hash: dict[str, ClipManifest] = {}
        for seg in edl.segments:
            manifest = state.cache_store.get_cached_clip(seg.clip_hash)
            clip_path = state.cache_store.resolve_clip_file(seg.clip_hash)
            if manifest is None or clip_path is None:
                raise HTTPException(status_code=404, detail=f"Clip {seg.clip_hash} not found in library")
            clips_by_hash[seg.clip_hash] = manifest

        if state.cache_store.resolve_audio_file(edl.audio_hash) is None:
            raise HTTPException(status_code=404, detail=f"Audio track {edl.audio_hash} not found in library")

        try:
            validate_edl_against_clips(edl, clips_by_hash)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        return state.job_manager.enqueue_render(edl)

    @app.get("/api/jobs/{job_id}", response_model=RenderJobRecord)
    async def get_render_job(job_id: str):
        try:
            validate_safe_id(job_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        job = state.job_manager.get_job(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail=f"Render job {job_id} not found")
        return job

    # ------------------------------------------------------------------
    # Safe Media Serving
    # ------------------------------------------------------------------

    @app.get("/api/media/clips/{clip_hash}")
    async def serve_clip(clip_hash: str):
        try:
            validate_sha256(clip_hash)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        path = state.cache_store.resolve_clip_file(clip_hash)
        if path is None:
            raise HTTPException(status_code=404, detail="Clip not found")
        return FileResponse(path)

    @app.get("/api/media/audio/{audio_hash}")
    async def serve_audio(audio_hash: str):
        try:
            validate_sha256(audio_hash)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        path = state.cache_store.resolve_audio_file(audio_hash)
        if path is None:
            raise HTTPException(status_code=404, detail="Audio track not found")
        return FileResponse(path)

    @app.get("/api/media/thumbnails/{clip_hash}")
    async def serve_thumbnail(clip_hash: str):
        try:
            validate_sha256(clip_hash)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        path = state.cache_store.resolve_thumbnail_file(clip_hash)
        if path is None:
            raise HTTPException(status_code=404, detail="Thumbnail not found")
        return FileResponse(path, media_type="image/jpeg")

    @app.get("/api/media/outputs/{edl_id}")
    async def serve_output(edl_id: str, download: int = Query(default=0, ge=0, le=1)):
        try:
            validate_safe_id(edl_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        path = state.cache_store.resolve_output_file(edl_id)
        if path is None:
            raise HTTPException(status_code=404, detail="Rendered video not found")
        headers = {}
        if download == 1:
            headers["Content-Disposition"] = f'attachment; filename="{path.name}"'
        return FileResponse(path, media_type="video/mp4", headers=headers)

    return app


app = create_app()
