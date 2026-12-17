"""FastAPI entrypoint and HTTP API for Resort Reels Factory."""

from __future__ import annotations

import asyncio
import logging
import uuid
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
    BatchDeleteAssetsRequest,
    BatchTagsRequest,
    ClipManifest,
    ClipUploadItem,
    EditDecisionList,
    GeminiUsageReport,
    GenerateEDLRequest,
    GenerateReferenceEDLRequest,
    GenerateEDLResponse,
    HyperframesExportResponse,
    KaraokeWord,
    LibraryScanJob,
    LibraryStats,
    ManualTagRequest,
    MediaAsset,
    MediaAssetUpdateRequest,
    MediaCollection,
    MediaCollectionCreateRequest,
    MediaCollectionUpdateRequest,
    MediaSource,
    MediaSourceCreateRequest,
    MediaSourceUpdateRequest,
    MediaUsageEntry,
    ProviderId,
    ReferenceAsset,
    ReferenceStyleProfile,
    ReferenceAssignmentProject,
    RenderJobRecord,
    SaveTemplateRequest,
    VIBE_PRESETS,
)
from backend.services.asset_service import AssetService
from backend.services.edl_service import validate_edl_against_clips
from backend.services.media_library_service import MediaLibraryService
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
        self.media_library = MediaLibraryService(settings=self.settings, cache_store=self.cache_store)


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    state = AppState(cfg)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        caps = check_renderer_capabilities(state.settings)
        if caps.warnings:
            for warn in caps.warnings:
                logger.warning("Startup capability warning: %s", warn)
        try:
            created = state.media_library.ensure_default_sources()
            if created:
                logger.info("Registered default media sources: %s", [s.source_id for s in created])
        except Exception as exc:  # noqa: BLE001
            logger.warning("Default media source bootstrap failed: %s", exc)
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
            item = await state.asset_service.reanalyze_clip(clip_hash, provider_override=provider)
            # Keep Media Library badge aligned with the ClipManifest cache.
            try:
                state.media_library.sync_analysis_status_for_hash(clip_hash)
            except Exception:
                logger.warning("Failed to sync library analysis_status for %s", clip_hash, exc_info=True)
            return item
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

    @app.get("/api/ai-activity")
    async def get_ai_activity():
        """Live + recent AI operation feedback (phases, tokens, duration)."""
        from backend.ai_activity import get_ai_activity_tracker

        return get_ai_activity_tracker().snapshot()

    @app.post("/api/generate-edl", response_model=GenerateEDLResponse)
    async def generate_edl(payload: GenerateEDLRequest):
        import time as _time

        from backend.ai_activity import get_ai_activity_tracker
        from backend.schemas import AiCallSummary
        from backend.services.clip_curator import shortlist_clips_for_vibe
        from backend.services.edl_service import resolve_creative_direction

        clips: list[ClipManifest] = []
        if payload.auto_select_clips and not payload.clip_hashes:
            available = [
                m
                for m in state.cache_store.list_cached_clips()
                if state.cache_store.resolve_clip_file(m.clip_hash) is not None
            ]
            if not available:
                raise HTTPException(
                    status_code=404,
                    detail="No analyzed clips available to auto-select. Upload or analyze clips first.",
                )
            _vibe_name, vibe_cfg, _brand = resolve_creative_direction(
                payload.vibe,
                brand_id=payload.brand_id,
                settings=state.settings,
                viral_cut=bool(payload.viral_cut),
            )
            avoid_set = {h for h in payload.avoid_clip_hashes if h}
            clips = shortlist_clips_for_vibe(
                available,
                state.cache_store.get_media_usage(),
                vibe_cfg,
                target_duration=payload.target_duration,
                avoid_hashes=avoid_set,
            )
            if not clips:
                raise HTTPException(status_code=404, detail="Auto-select produced an empty clip pool")
        else:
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

        selected_clip_hashes = [c.clip_hash for c in clips]

        from backend.services.audio_curator import pick_audio_bed, resolve_audio_start_sec

        if payload.auto_select_audio and not payload.audio_hash:
            tracks = [
                a
                for a in state.cache_store.list_cached_audio()
                if state.cache_store.resolve_audio_file(a.audio_hash) is not None
            ]
            audio = pick_audio_bed(
                tracks,
                state.cache_store.get_media_usage(),
                target_duration=payload.target_duration,
            )
            if audio is None:
                raise HTTPException(
                    status_code=404,
                    detail="No analyzed audio beds available to auto-select. Upload audio first.",
                )
        else:
            audio = state.cache_store.get_cached_audio(payload.audio_hash or "")
            if audio is None or state.cache_store.resolve_audio_file(payload.audio_hash or "") is None:
                raise HTTPException(
                    status_code=404,
                    detail=f"Audio beat map not found for hash {payload.audio_hash}. Upload audio first.",
                )

        audio_start = resolve_audio_start_sec(
            audio,
            payload.target_duration,
            explicit_start=payload.audio_start_sec,
        )

        selected_provider = payload.provider or state.settings.ai_provider
        provider = get_provider(selected_provider, settings=state.settings, cache_store=state.cache_store)
        tracker = get_ai_activity_tracker()
        model_hint = None
        if selected_provider == "gemini":
            model_hint = state.settings.gemini_model
        elif selected_provider == "ollama":
            model_hint = state.settings.ollama_text_model
        op_id = tracker.start(
            kind="edl_generation",
            provider=selected_provider,  # type: ignore[arg-type]
            model=model_hint,
            message=f"Generating {payload.target_duration}s edit plan ({payload.vibe})…",
            asset_label=payload.vibe,
            asset_hashes=list(selected_clip_hashes),
        )
        t0 = _time.monotonic()
        try:
            edl = await provider.direct_reel(
                clips=clips,
                audio=audio,
                vibe=payload.vibe,
                target_duration=payload.target_duration,
                template_id=payload.template_id,
                brand_id=payload.brand_id,
                avoid_clip_hashes=payload.avoid_clip_hashes,
                audio_start_sec=audio_start,
                viral_cut=bool(payload.viral_cut),
            )
        except ProviderError as exc:
            tracker.complete(operation_id=op_id, success=False, message=str(exc), error=str(exc))
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
        except Exception as exc:
            tracker.complete(operation_id=op_id, success=False, message=str(exc), error=str(exc))
            raise

        state.cache_store.save_template(edl)
        try:
            state.cache_store.record_edl_media_usage(edl, event="generate")
        except Exception:
            logger.warning("Failed to record planned media usage for %s", edl.edl_id, exc_info=True)

        duration_ms = int((_time.monotonic() - t0) * 1000)
        live = tracker.peek_current()
        done_msg = f"Edit plan ready ({edl.edl_id})"
        if live is not None:
            tok = live.total_tokens
            if tok is None and (live.input_tokens is not None or live.output_tokens is not None):
                tok = (live.input_tokens or 0) + (live.output_tokens or 0)
            if tok is not None:
                done_msg += f" · {tok} tokens"
            if live.estimated_cost_usd is not None:
                done_msg += f" · ~${live.estimated_cost_usd:.4f}"
        summary = AiCallSummary(
            provider=selected_provider,  # type: ignore[arg-type]
            model=(live.model if live else None) or model_hint,
            kind="edl_generation",
            input_tokens=live.input_tokens if live else None,
            output_tokens=live.output_tokens if live else None,
            total_tokens=live.total_tokens if live else None,
            estimated_cost_usd=live.estimated_cost_usd if live else None,
            duration_ms=duration_ms,
            message=done_msg,
        )
        tracker.complete(operation_id=op_id, success=True, message=summary.message, summary=summary)
        return GenerateEDLResponse(
            edl=edl,
            ai_summary=summary,
            selected_clip_hashes=selected_clip_hashes,
        )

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
    # Local media library (Phase 11)
    # ------------------------------------------------------------------

    @app.get("/api/library/sources", response_model=list[MediaSource])
    async def list_media_sources():
        return state.media_library.list_sources()

    @app.post("/api/library/sources", response_model=MediaSource)
    async def create_media_source(payload: MediaSourceCreateRequest):
        try:
            return state.media_library.register_source(payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.patch("/api/library/sources/{source_id}", response_model=MediaSource)
    async def patch_media_source(source_id: str, payload: MediaSourceUpdateRequest):
        try:
            return state.media_library.update_source(source_id, payload)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/library/sources/{source_id}/scan", response_model=LibraryScanJob)
    async def scan_media_source(source_id: str, full_verify: bool = Query(default=False)):
        try:
            return state.media_library.start_scan(source_id=source_id, full_verify=full_verify)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.post("/api/library/scan", response_model=LibraryScanJob)
    async def scan_all_media_sources(full_verify: bool = Query(default=False)):
        try:
            return state.media_library.start_scan(source_id=None, full_verify=full_verify)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.get("/api/library/scan-jobs/{job_id}", response_model=LibraryScanJob)
    async def get_library_scan_job(job_id: str):
        job = state.media_library.get_scan_job(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Scan job not found")
        return job

    @app.get("/api/library/assets")
    async def list_library_assets(
        media_type: str | None = Query(default=None),
        source_id: str | None = Query(default=None),
        scene_tag: str | None = Query(default=None),
        editorial_tag: str | None = Query(default=None),
        analysis_status: str | None = Query(default=None),
        favorite: bool | None = Query(default=None),
        q: str | None = Query(default=None),
        available: bool | None = Query(default=True),
        offset: int = Query(default=0, ge=0),
        limit: int = Query(default=100, ge=1, le=500),
        sort: str = Query(default="filename"),
    ):
        items, total = state.media_library.list_assets(
            media_type=media_type,  # type: ignore[arg-type]
            source_id=source_id,
            scene_tag=scene_tag,
            editorial_tag=editorial_tag,
            analysis_status=analysis_status,  # type: ignore[arg-type]
            favorite=favorite,
            q=q,
            available=available,
            offset=offset,
            limit=limit,
            sort=sort,
        )
        return {
            "total": total,
            "offset": offset,
            "limit": limit,
            "items": [
                {
                    **a.model_dump(mode="json"),
                    "thumbnail_url": f"/api/library/assets/{a.asset_id}/thumbnail",
                    "preview_url": f"/api/library/assets/{a.asset_id}/preview",
                    "clip_manifest": (
                        state.cache_store.get_cached_clip(a.sha256, current_filename=a.filename).model_dump(
                            mode="json"
                        )
                        if a.media_type in {"video", "image"}
                        and state.cache_store.get_cached_clip(a.sha256, current_filename=a.filename)
                        else None
                    ),
                }
                for a in items
            ],
        }

    @app.post("/api/library/assets/batch-tags", response_model=list[MediaAsset])
    async def batch_tag_library_assets(payload: BatchTagsRequest):
        try:
            return state.media_library.batch_tags(payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/library/assets/{asset_id}", response_model=MediaAsset)
    async def get_library_asset(asset_id: str):
        try:
            validate_sha256(asset_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        asset = state.media_library.get_asset(asset_id)
        if asset is None:
            raise HTTPException(status_code=404, detail="Asset not found")
        return state.media_library.refresh_analysis_status(asset)

    @app.patch("/api/library/assets/{asset_id}", response_model=MediaAsset)
    async def patch_library_asset(asset_id: str, payload: MediaAssetUpdateRequest):
        try:
            validate_sha256(asset_id)
            return state.media_library.update_asset(asset_id, payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.delete("/api/library/assets/{asset_id}")
    async def delete_library_asset(
        asset_id: str,
        delete_files: int = Query(default=0, ge=0, le=1),
    ):
        """Remove asset from the library index; optionally delete source files on disk."""
        try:
            validate_sha256(asset_id)
            return state.media_library.delete_asset(asset_id, delete_files=bool(delete_files))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/library/assets/batch-delete")
    async def batch_delete_library_assets(payload: BatchDeleteAssetsRequest):
        results = []
        errors = []
        for asset_id in payload.asset_ids:
            try:
                validate_sha256(asset_id)
                results.append(
                    state.media_library.delete_asset(asset_id, delete_files=payload.delete_files)
                )
            except ValueError as exc:
                errors.append({"asset_id": asset_id, "error": str(exc)})
            except FileNotFoundError as exc:
                errors.append({"asset_id": asset_id, "error": str(exc)})
        return {"deleted": results, "errors": errors}

    @app.post("/api/library/assets/{asset_id}/analyze", response_model=ClipUploadItem)
    async def analyze_library_asset(asset_id: str, provider: ProviderId | None = Query(default=None)):
        try:
            validate_sha256(asset_id)
            item = state.media_library.materialize_clip_for_studio(asset_id)
            result = await state.asset_service.reanalyze_clip(
                item.manifest.clip_hash, provider_override=provider
            )
            try:
                state.media_library.sync_analysis_status_for_hash(asset_id)
            except Exception:
                logger.warning("Failed to sync library analysis_status for %s", asset_id, exc_info=True)
            return result
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ProviderError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    @app.post("/api/library/assets/{asset_id}/add-to-studio")
    async def add_library_asset_to_studio(asset_id: str):
        try:
            validate_sha256(asset_id)
            asset = state.media_library.get_asset(asset_id)
            if asset is None:
                raise FileNotFoundError("Asset not found")
            if asset.media_type == "audio":
                beat = state.media_library.materialize_audio_for_studio(asset_id)
                return {
                    "kind": "audio",
                    "beat_map": beat.model_dump(mode="json"),
                    "asset_url": f"/api/media/audio/{beat.audio_hash}",
                }
            item = state.media_library.materialize_clip_for_studio(asset_id)
            return {"kind": "clip", "item": item.model_dump(mode="json")}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/library/assets/{asset_id}/thumbnail")
    async def library_asset_thumbnail(asset_id: str):
        try:
            validate_sha256(asset_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        path = state.cache_store.resolve_thumbnail_file(asset_id)
        if path is None:
            raise HTTPException(status_code=404, detail="Thumbnail not found")
        return FileResponse(path, media_type="image/jpeg")

    @app.get("/api/library/assets/{asset_id}/preview")
    async def library_asset_preview(asset_id: str):
        try:
            validate_sha256(asset_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        asset = state.media_library.get_asset(asset_id)
        if asset is None:
            raise HTTPException(status_code=404, detail="Asset not found")
        path = state.media_library.resolve_media_path(asset_id)
        if path is None:
            raise HTTPException(status_code=404, detail="Media file unavailable")
        media_type = None
        if asset.media_type == "audio":
            media_type = "audio/mpeg"
        elif asset.media_type == "image":
            media_type = "image/jpeg"
        else:
            media_type = "video/mp4"
        return FileResponse(path, media_type=media_type)

    @app.get("/api/library/stats", response_model=LibraryStats)
    async def library_stats():
        return state.media_library.stats()

    @app.get("/api/library/collections", response_model=list[MediaCollection])
    async def list_collections():
        return state.media_library.list_collections()

    @app.post("/api/library/collections", response_model=MediaCollection)
    async def create_collection(payload: MediaCollectionCreateRequest):
        return state.media_library.create_collection(payload)

    @app.patch("/api/library/collections/{collection_id}", response_model=MediaCollection)
    async def patch_collection(collection_id: str, payload: MediaCollectionUpdateRequest):
        try:
            return state.media_library.update_collection(collection_id, payload)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.delete("/api/library/collections/{collection_id}", status_code=204)
    async def delete_collection(collection_id: str):
        try:
            state.media_library.delete_collection(collection_id)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    # ------------------------------------------------------------------
    # Library Reconstruction (legacy cached uploads + templates)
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

        media_usage = state.cache_store.get_media_usage()
        return {
            "clips": [
                {
                    "manifest": c.model_dump(mode="json"),
                    "asset_url": f"/api/media/clips/{c.clip_hash}",
                    "thumbnail_url": f"/api/media/thumbnails/{c.clip_hash}",
                    "usage": media_usage.clips.get(c.clip_hash, MediaUsageEntry()).model_dump(mode="json"),
                }
                for c in clips
            ],
            "audio_tracks": [
                {
                    "beat_map": a.model_dump(mode="json"),
                    "asset_url": f"/api/media/audio/{a.audio_hash}",
                    "usage": media_usage.audio.get(a.audio_hash, MediaUsageEntry()).model_dump(mode="json"),
                }
                for a in audio_tracks
            ],
            "templates": [t.model_dump(mode="json") for t in templates],
            "outputs": outputs,
            "jobs": [j.model_dump(mode="json") for j in jobs[:20]],
            "stats": state.cache_store.summary_counts(),
            "media_usage": media_usage.model_dump(mode="json"),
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

    @app.post("/api/edl/hyperframes", response_model=HyperframesExportResponse)
    async def export_hyperframes_composition(edl: EditDecisionList):
        """Derive a HyperFrames HTML project from an EDL for seekable Studio preview."""
        from backend.services.hyperframes_export import export_edl_to_hyperframes

        try:
            validate_safe_id(edl.edl_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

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

        result = export_edl_to_hyperframes(edl, clips_by_hash, settings=state.settings)
        return HyperframesExportResponse(
            edl_id=result.edl_id,
            project_url=result.project_url,
            entry=result.entry,
            duration_sec=result.duration_sec,
            segment_count=result.segment_count,
        )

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

    @app.get("/api/media/hyperframes/{edl_id}/{file_name}")
    async def serve_hyperframes_file(edl_id: str, file_name: str):
        """Serve a derived HyperFrames project file (Phase 1: index.html only)."""
        try:
            validate_safe_id(edl_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if file_name != "index.html":
            raise HTTPException(status_code=404, detail="HyperFrames file not found")
        root = state.settings.hyperframes_dir.resolve()
        candidate = (root / edl_id / file_name).resolve()
        try:
            candidate.relative_to(root)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail="HyperFrames project not found") from exc
        if not candidate.is_file():
            raise HTTPException(status_code=404, detail="HyperFrames project not found")
        return FileResponse(candidate, media_type="text/html; charset=utf-8")

    @app.get("/api/media/outputs/{edl_id}/caption.txt")
    async def serve_caption_txt(edl_id: str):
        try:
            validate_safe_id(edl_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        from backend.export_pack import caption_txt_path, write_caption_sidecar

        path = caption_txt_path(state.settings, edl_id)
        if not path.is_file():
            edl = state.cache_store.get_template(edl_id)
            if edl is None:
                raise HTTPException(status_code=404, detail="Caption file not found")
            path = write_caption_sidecar(edl, state.settings)
        return FileResponse(
            path,
            media_type="text/plain; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{path.name}"'},
        )

    @app.get("/api/media/outputs/{edl_id}/export-pack")
    async def download_export_pack(
        edl_id: str,
        silent: int = Query(default=1, ge=0, le=1),
    ):
        """Zip of MP4 + caption.txt + optional silent master for posting workflows."""
        try:
            validate_safe_id(edl_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        from backend.export_pack import ExportPackError, build_export_zip

        try:
            zip_path = build_export_zip(
                edl_id,
                settings=state.settings,
                cache_store=state.cache_store,
                include_silent=bool(silent),
            )
        except ExportPackError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return FileResponse(
            zip_path,
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{zip_path.name}"'},
        )

    class TranscribeCaptionsRequest(BaseModel):
        model_config = ConfigDict(extra="forbid")
        audio_hash: str
        language: str | None = "en"

    class TranscribeCaptionsResponse(BaseModel):
        model_config = ConfigDict(extra="forbid")
        words: list[KaraokeWord]
        whisper_available: bool
        message: str = ""

    @app.get("/api/media-usage")
    async def get_media_usage():
        return state.cache_store.get_media_usage().model_dump(mode="json")

    class ResetMediaUsageRequest(BaseModel):
        model_config = ConfigDict(extra="forbid")
        clip_hashes: list[str] | None = None

    @app.post("/api/media-usage/reset")
    async def reset_media_usage(body: ResetMediaUsageRequest | None = None):
        """Clear reuse counters (all clips, or only the listed hashes)."""
        hashes = body.clip_hashes if body else None
        if hashes:
            for h in hashes:
                try:
                    validate_sha256(h)
                except ValueError as exc:
                    raise HTTPException(status_code=400, detail=str(exc)) from exc
        return state.cache_store.reset_media_usage(clip_hashes=hashes).model_dump(mode="json")

    @app.get("/api/captions/status")
    async def captions_status():
        from backend.services.caption_service import whisper_available

        return {
            "whisper_available": whisper_available(),
            "note": (
                "Install faster-whisper for VO transcription; "
                "overlay-timed karaoke works without it."
            ),
        }

    @app.post("/api/captions/transcribe", response_model=TranscribeCaptionsResponse)
    async def transcribe_captions(body: TranscribeCaptionsRequest):
        """Optional VO → karaoke words via faster-whisper (soft dependency)."""
        try:
            validate_sha256(body.audio_hash)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        from backend.services.caption_service import transcribe_audio_words, whisper_available

        if not whisper_available():
            raise HTTPException(
                status_code=503,
                detail=(
                    "faster-whisper is not installed. "
                    "pip install faster-whisper — or enable karaoke from overlays without Whisper."
                ),
            )
        audio_path = state.cache_store.resolve_audio_file(body.audio_hash)
        if audio_path is None:
            raise HTTPException(status_code=404, detail="Audio track not found")
        try:
            words = await asyncio.to_thread(
                transcribe_audio_words,
                audio_path,
                language=body.language,
            )
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except Exception as exc:
            logger.exception("Whisper transcription failed")
            raise HTTPException(status_code=500, detail=f"Transcription failed: {exc}") from exc
        return TranscribeCaptionsResponse(
            words=words,
            whisper_available=True,
            message=f"Transcribed {len(words)} words",
        )

    # ------------------------------------------------------------------
    # References API (Phase 1)
    # ------------------------------------------------------------------

    @app.post("/api/references/import", response_model=ReferenceAsset)
    async def import_reference(file: UploadFile = File(...)):
        if not file.filename:
            raise HTTPException(status_code=400, detail="No filename provided")
            
        settings = get_settings()
        upload_path = settings.uploads_clips_dir / f"ref_upload_{uuid.uuid4().hex}.tmp"
        
        try:
            with upload_path.open("wb") as f:
                while chunk := await file.read(8192):
                    f.write(chunk)
            
            from backend.services.reference_service import ReferenceService
            svc = ReferenceService(settings)
            
            # Execute in thread to not block event loop (can be slow due to extraction)
            asset = await asyncio.to_thread(svc.import_reference_video, upload_path, file.filename)
            return asset
        except MediaValidationError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except Exception as e:
            logger.exception("Failed to import reference")
            raise HTTPException(status_code=500, detail=f"Import failed: {e}")
        finally:
            if upload_path.exists():
                upload_path.unlink()

    @app.get("/api/references", response_model=list[ReferenceAsset])
    def list_references():
        from backend.services.reference_service import ReferenceService
        svc = ReferenceService(get_settings())
        return svc.list_references()

    # Static /projects paths must be registered before /{ref_id} or FastAPI
    # treats "projects" as a reference id.
    @app.get("/api/references/projects", response_model=list[ReferenceAssignmentProject])
    def list_reference_projects():
        from backend.services.reference_matching_service import ReferenceMatchingService
        svc = ReferenceMatchingService(get_settings())
        return svc.list_projects()

    @app.get("/api/references/projects/{project_id}", response_model=ReferenceAssignmentProject)
    def get_reference_project(project_id: str):
        from backend.services.reference_matching_service import ReferenceMatchingService
        svc = ReferenceMatchingService(get_settings())
        project = svc.get_project(project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")
        return project

    @app.post("/api/references/projects", response_model=ReferenceAssignmentProject)
    def create_reference_project(project: ReferenceAssignmentProject):
        from backend.services.reference_matching_service import ReferenceMatchingService
        svc = ReferenceMatchingService(get_settings())
        if not project.project_id:
            project.project_id = f"proj_{uuid.uuid4().hex[:16]}"
        svc.save_project(project)
        return project

    @app.put("/api/references/projects/{project_id}", response_model=ReferenceAssignmentProject)
    def update_reference_project(project_id: str, project: ReferenceAssignmentProject):
        if project.project_id != project_id:
            raise HTTPException(status_code=400, detail="ID mismatch")
        from backend.services.reference_matching_service import ReferenceMatchingService
        svc = ReferenceMatchingService(get_settings())
        svc.save_project(project)
        return project

    @app.delete("/api/references/projects/{project_id}", status_code=204)
    def delete_reference_project(project_id: str):
        from backend.services.reference_matching_service import ReferenceMatchingService
        svc = ReferenceMatchingService(get_settings())
        if not svc.delete_project(project_id):
            raise HTTPException(status_code=404, detail="Project not found")
        return None

    @app.post("/api/references/projects/{project_id}/generate-edl", response_model=GenerateEDLResponse)
    async def generate_reference_edl(project_id: str, req: GenerateReferenceEDLRequest):
        if req.project_id != project_id:
            raise HTTPException(status_code=400, detail="ID mismatch")
        from backend.services.reference_edl_service import ReferenceEDLService
        svc = ReferenceEDLService(get_settings())
        return await svc.generate_edl(req)

    @app.post("/api/references/profiles/{profile_id}/match")
    def match_reference_profile(profile_id: str):
        from backend.services.reference_analysis_service import ReferenceAnalysisService
        from backend.services.reference_matching_service import ReferenceMatchingService

        analysis_svc = ReferenceAnalysisService(get_settings())
        profile = analysis_svc.get_profile(profile_id)
        if not profile:
            raise HTTPException(status_code=404, detail="Profile not found")

        matching_svc = ReferenceMatchingService(get_settings())
        return matching_svc.generate_recommendations(profile)

    @app.get("/api/references/{ref_id}", response_model=ReferenceAsset)
    def get_reference(ref_id: str):
        from backend.services.reference_service import ReferenceService
        svc = ReferenceService(get_settings())
        asset = svc.get_reference(ref_id)
        if not asset:
            raise HTTPException(status_code=404, detail="Reference not found")
        return asset

    @app.delete("/api/references/{ref_id}", status_code=204)
    def delete_reference(ref_id: str):
        from backend.services.reference_service import ReferenceService
        svc = ReferenceService(get_settings())
        if not svc.delete_reference(ref_id):
            raise HTTPException(status_code=404, detail="Reference not found")
        return None

    @app.post("/api/references/{ref_id}/analyze", response_model=ReferenceStyleProfile)
    async def analyze_reference(ref_id: str, provider: str | None = None):
        from backend.services.reference_analysis_service import ReferenceAnalysisService
        svc = ReferenceAnalysisService(get_settings())
        try:
            return await svc.analyze_reference(ref_id, provider)
        except ValueError as e:
            raise HTTPException(status_code=404, detail=str(e))
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    @app.get("/api/references/{ref_id}/profiles", response_model=list[ReferenceStyleProfile])
    def list_reference_profiles(ref_id: str):
        from backend.services.reference_analysis_service import ReferenceAnalysisService
        svc = ReferenceAnalysisService(get_settings())
        return svc.get_profiles_for_reference(ref_id)

    @app.put("/api/references/{ref_id}/profiles/{profile_id}", response_model=ReferenceStyleProfile)
    def update_reference_profile(ref_id: str, profile_id: str, profile: ReferenceStyleProfile):
        if profile.profile_id != profile_id or profile.reference_id != ref_id:
            raise HTTPException(status_code=400, detail="ID mismatch")

        from backend.services.reference_analysis_service import ReferenceAnalysisService
        svc = ReferenceAnalysisService(get_settings())
        svc.save_profile(profile)
        return profile

    @app.get("/api/references/{ref_id}/video")
    def get_reference_video(ref_id: str):
        from backend.services.reference_service import ReferenceService
        svc = ReferenceService(get_settings())
        asset = svc.get_reference(ref_id)
        if not asset or not asset.stored_filename:
            raise HTTPException(status_code=404, detail="Reference video not found")
        path = get_settings().references_assets_dir / asset.stored_filename
        if not path.exists():
            raise HTTPException(status_code=404, detail="Video file missing")
        return FileResponse(path, media_type="video/mp4")

    @app.get("/api/references/{ref_id}/thumbnail")
    def get_reference_thumbnail(ref_id: str):
        from backend.services.reference_service import ReferenceService
        svc = ReferenceService(get_settings())
        asset = svc.get_reference(ref_id)
        if not asset or not asset.thumbnail_path:
            raise HTTPException(status_code=404, detail="Thumbnail not found")

        path = get_settings().references_thumbnails_dir / asset.thumbnail_path
        if not path.exists():
            raise HTTPException(status_code=404, detail="Thumbnail file missing")
        return FileResponse(path, media_type="image/jpeg")

    @app.get("/api/references/{ref_id}/frames/{frame_name}")
    def get_reference_frame(ref_id: str, frame_name: str):
        path = get_settings().references_frames_dir / ref_id / frame_name
        if not path.exists():
            raise HTTPException(status_code=404, detail="Frame not found")
        return FileResponse(path, media_type="image/jpeg")

    return app


app = create_app()
