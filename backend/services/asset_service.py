"""Asset ingestion, SHA-256 deduplication, cache lookup, and manual tagging service."""

from __future__ import annotations

import asyncio
import hashlib
import os
import tempfile
from pathlib import Path

from fastapi import UploadFile

from backend.cache_store import CacheStore, validate_sha256
from backend.config import Settings, get_settings
from backend.media_utils import (
    ALLOWED_AUDIO_EXTENSIONS,
    ALLOWED_VIDEO_EXTENSIONS,
    ALLOWED_IMAGE_EXTENSIONS,
    ALLOWED_MEDIA_EXTENSIONS,
    ImageProbeInfo,
    probe_image,
    MediaValidationError,
    extract_thumbnail,
    probe_audio,
    probe_video,
    safe_extension,
    sanitize_filename,
)
from backend.providers import get_provider
from backend.schemas import (
    AudioBeatMap,
    AudioUploadResponse,
    ClipManifest,
    ClipUploadItem,
    ManualTagRequest,
    ProviderId,
    utc_now,
)


class AssetService:
    """Handles streaming upload, FFprobe validation, SHA-256 caching, and provider analysis."""

    def __init__(
        self,
        settings: Settings | None = None,
        cache_store: CacheStore | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.cache_store = cache_store or CacheStore(self.settings)

    async def _stream_upload_to_temp(
        self,
        upload: UploadFile,
        dest_dir: Path,
    ) -> tuple[Path, str, int]:
        """Stream an UploadFile to disk while computing SHA-256 and enforcing upload limits."""
        dest_dir.mkdir(parents=True, exist_ok=True)
        hasher = hashlib.sha256()
        total_bytes = 0
        max_bytes = self.settings.max_upload_bytes

        tmp_file = tempfile.NamedTemporaryFile(
            mode="wb",
            dir=dest_dir,
            prefix=".upload_",
            suffix=".tmp",
            delete=False,
        )
        tmp_path = Path(tmp_file.name)
        try:
            while True:
                chunk = await upload.read(1024 * 1024)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > max_bytes:
                    raise MediaValidationError(
                        f"File exceeds maximum allowed size of {self.settings.max_upload_size_mb} MB"
                    )
                hasher.update(chunk)
                tmp_file.write(chunk)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
            tmp_file.close()
        except Exception:
            tmp_file.close()
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise

        if total_bytes == 0:
            tmp_path.unlink(missing_ok=True)
            raise MediaValidationError("Uploaded file is empty")

        return tmp_path, hasher.hexdigest(), total_bytes

    async def process_clip_upload(
        self,
        upload: UploadFile,
        *,
        provider_override: ProviderId | None = None,
        force_reanalyze: bool = False,
    ) -> ClipUploadItem:
        display_name = sanitize_filename(upload.filename, fallback="clip.mp4")
        tmp_path, clip_hash, _ = await self._stream_upload_to_temp(
            upload,
            self.settings.uploads_clips_dir,
        )

        raw_ext = Path(upload.filename or "").suffix.lower()
        is_image = raw_ext in ALLOWED_IMAGE_EXTENSIONS

        # Validate media with FFprobe before keeping it
        try:
            if is_image:
                probe = await asyncio.to_thread(probe_image, tmp_path, self.settings)
                media_type = "image"
                ext = safe_extension(display_name, ALLOWED_IMAGE_EXTENSIONS, ".jpg")
            else:
                probe = await asyncio.to_thread(probe_video, tmp_path, self.settings)
                media_type = "video"
                ext = safe_extension(display_name, ALLOWED_VIDEO_EXTENSIONS, ".mp4")
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise

        stored_path = self.settings.uploads_clips_dir / f"{clip_hash}{ext}"
        existing_file = self.cache_store.resolve_clip_file(clip_hash)
        if existing_file is not None:
            stored_path = existing_file
            tmp_path.unlink(missing_ok=True)
        else:
            os.replace(tmp_path, stored_path)

        rel_stored = str(stored_path.relative_to(self.settings.data_path))

        # Ensure thumbnail exists
        thumb_path = self.settings.thumbnails_dir / f"{clip_hash}.jpg"
        if not thumb_path.exists():
            await asyncio.to_thread(
                extract_thumbnail,
                stored_path,
                thumb_path,
                probe.duration_sec,
                self.settings,
                is_image,
            )
        rel_thumb = str(thumb_path.relative_to(self.settings.data_path))

        # Record latest filename in library index regardless of cache hit/miss
        self.cache_store.upsert_clip_entry(
            clip_hash=clip_hash,
            latest_filename=display_name,
            stored_path=rel_stored,
            thumbnail_path=rel_thumb,
        )

        active_provider_id = provider_override or self.settings.ai_provider
        cached = None if force_reanalyze else self.cache_store.get_cached_clip(
            clip_hash,
            current_filename=display_name,
        )

        # If cached manifest is genuinely analyzed (or manually tagged), serve cache hit without calling AI!
        # Also serve cache hit in offline_template mode when already registered as unanalyzed.
        if cached is not None and (
            cached.analyzed or cached.manually_tagged or active_provider_id == "offline_template"
        ):
            self.cache_store.record_usage(cache_hits=1)
            warnings: list[str] = []
            if not cached.analyzed and not cached.manually_tagged:
                warnings.append(
                    "Clip is unanalyzed (Offline Template Mode). Switch to Gemini/Ollama to analyze or add manual tags."
                )
            return ClipUploadItem(
                manifest=cached,
                cache_hit=True,
                asset_url=f"/api/media/clips/{clip_hash}",
                thumbnail_url=f"/api/media/thumbnails/{clip_hash}",
                warnings=warnings,
            )

        self.cache_store.record_usage(cache_misses=1)
        item = await self._analyze_clip_with_activity(
            stored_path=stored_path,
            clip_hash=clip_hash,
            display_name=display_name,
            duration_sec=probe.duration_sec,
            width=probe.width,
            height=probe.height,
            fps=probe.fps,
            media_type=media_type,
            provider_id=active_provider_id,
        )
        warnings = list(item.warnings)
        if not item.manifest.analyzed:
            warnings.append(
                "Clip marked as unanalyzed in Offline Template Mode. Switch to Gemini/Ollama for AI analysis or add manual tags."
            )
        return item.model_copy(update={"warnings": warnings})

    async def reanalyze_clip(
        self,
        clip_hash: str,
        *,
        provider_override: ProviderId | None = None,
    ) -> ClipUploadItem:
        validate_sha256(clip_hash)
        stored_path = self.cache_store.resolve_clip_file(clip_hash)
        if stored_path is None:
            raise FileNotFoundError(f"Clip {clip_hash} not found in local storage")

        index = self.cache_store.get_library_index()
        entry = index.clips.get(clip_hash)
        display_name = entry.latest_filename if entry else stored_path.name
        is_image = stored_path.suffix.lower() in ALLOWED_IMAGE_EXTENSIONS
        if is_image:
            probe = await asyncio.to_thread(probe_image, stored_path, self.settings)
            media_type = "image"
        else:
            probe = await asyncio.to_thread(probe_video, stored_path, self.settings)
            media_type = "video"

        active_provider_id = provider_override or self.settings.ai_provider
        self.cache_store.record_usage(cache_misses=1)
        return await self._analyze_clip_with_activity(
            stored_path=stored_path,
            clip_hash=clip_hash,
            display_name=display_name,
            duration_sec=probe.duration_sec,
            width=probe.width,
            height=probe.height,
            fps=probe.fps,
            media_type=media_type,
            provider_id=active_provider_id,
        )

    async def _analyze_clip_with_activity(
        self,
        *,
        stored_path: Path,
        clip_hash: str,
        display_name: str,
        duration_sec: float,
        width: int | None,
        height: int | None,
        fps: float | None,
        media_type: str,
        provider_id: ProviderId,
    ) -> ClipUploadItem:
        import time as _time

        from backend.ai_activity import get_ai_activity_tracker
        from backend.schemas import AiCallSummary

        provider = get_provider(provider_id, settings=self.settings, cache_store=self.cache_store)
        tracker = get_ai_activity_tracker()
        model_hint = None
        if provider_id == "gemini":
            model_hint = self.settings.gemini_model
        elif provider_id == "ollama":
            model_hint = self.settings.ollama_vision_model
        op_id = tracker.start(
            kind="clip_analysis",
            provider=provider_id,  # type: ignore[arg-type]
            model=model_hint,
            message=f"Analyzing {display_name}…",
            asset_label=display_name,
            asset_hashes=[clip_hash],
        )
        t0 = _time.monotonic()
        try:
            manifest = await provider.analyze_clip(
                video_path=stored_path,
                clip_hash=clip_hash,
                filename=display_name,
                duration_sec=duration_sec,
                width=width,
                height=height,
                fps=fps,
                media_type=media_type,  # type: ignore[arg-type]
            )
            self.cache_store.save_clip_manifest(manifest, archive_old=True)
            duration_ms = int((_time.monotonic() - t0) * 1000)
            live = tracker.peek_current()
            done_msg = f"Analyzed {display_name}"
            if live is not None:
                tok = live.total_tokens
                if tok is None and (live.input_tokens is not None or live.output_tokens is not None):
                    tok = (live.input_tokens or 0) + (live.output_tokens or 0)
                if tok is not None:
                    done_msg += f" · {tok} tokens"
                if live.estimated_cost_usd is not None:
                    done_msg += f" · ~${live.estimated_cost_usd:.4f}"
            summary = AiCallSummary(
                provider=provider_id,  # type: ignore[arg-type]
                model=(live.model if live else None) or model_hint,
                kind="clip_analysis",
                input_tokens=live.input_tokens if live else None,
                output_tokens=live.output_tokens if live else None,
                total_tokens=live.total_tokens if live else None,
                estimated_cost_usd=live.estimated_cost_usd if live else None,
                duration_ms=duration_ms,
                message=done_msg,
            )
            tracker.complete(
                operation_id=op_id,
                success=True,
                message=summary.message,
                summary=summary,
            )
            return ClipUploadItem(
                manifest=manifest,
                cache_hit=False,
                asset_url=f"/api/media/clips/{clip_hash}",
                thumbnail_url=f"/api/media/thumbnails/{clip_hash}",
                warnings=[],
                ai_summary=summary,
            )
        except Exception as exc:
            tracker.complete(
                operation_id=op_id,
                success=False,
                message=f"Analysis failed: {exc}",
                error=str(exc),
            )
            raise

    def apply_manual_tags(self, clip_hash: str, req: ManualTagRequest) -> ClipManifest:
        validate_sha256(clip_hash)
        existing = self.cache_store.get_cached_clip(clip_hash)
        if existing is None:
            stored = self.cache_store.resolve_clip_file(clip_hash)
            if stored is None:
                raise FileNotFoundError(f"Clip {clip_hash} not found")
            is_image = stored.suffix.lower() in ALLOWED_IMAGE_EXTENSIONS
            probe = probe_image(stored, self.settings) if is_image else probe_video(stored, self.settings)
            index = self.cache_store.get_library_index()
            entry = index.clips.get(clip_hash)
            duration_sec = probe.duration_sec
            filename = entry.latest_filename if entry else stored.name
            width, height, fps = probe.width, probe.height, probe.fps
            media_type = "image" if is_image else "video"
        else:
            duration_sec = existing.duration_sec
            filename = existing.filename
            width, height, fps = existing.width, existing.height, existing.fps
            media_type = existing.media_type

        end = req.best_segment_end if req.best_segment_end is not None else min(duration_sec, max(0.5, req.best_segment_start + 4.0))
        end = round(min(duration_sec, max(req.best_segment_start + 0.5, end)), 3)
        start = round(max(0.0, min(req.best_segment_start, max(0.0, end - 0.5))), 3)

        updated = ClipManifest(
            clip_hash=clip_hash,
            filename=filename,
            duration_sec=duration_sec,
            media_type=media_type,
            scene_tag=req.scene_tag.strip(),
            mood=req.mood.strip(),
            camera_motion=req.camera_motion.strip(),
            hook_score=req.hook_score,
            best_segment_start=start,
            best_segment_end=end,
            text_safe_zone=req.text_safe_zone,
            visual_summary=req.visual_summary.strip(),
            analyzed=existing.analyzed if existing else False,
            manually_tagged=True,
            width=width,
            height=height,
            fps=fps,
            schema_version=self.settings.cache_schema_version,
            analysis_version=self.settings.analysis_version,
            provider=existing.provider if existing else "offline_template",
            model=existing.model if existing else None,
            created_at=utc_now(),
        )
        self.cache_store.save_clip_manifest(updated, archive_old=True)
        return updated

    async def process_audio_upload(
        self,
        upload: UploadFile,
        *,
        provider_override: ProviderId | None = None,
        force_reanalyze: bool = False,
    ) -> AudioUploadResponse:
        display_name = sanitize_filename(upload.filename, fallback="audio.mp3")
        tmp_path, audio_hash, _ = await self._stream_upload_to_temp(
            upload,
            self.settings.uploads_audio_dir,
        )

        try:
            await asyncio.to_thread(probe_audio, tmp_path, self.settings)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise

        ext = safe_extension(display_name, ALLOWED_AUDIO_EXTENSIONS, ".mp3")
        stored_path = self.settings.uploads_audio_dir / f"{audio_hash}{ext}"
        existing_file = self.cache_store.resolve_audio_file(audio_hash)
        if existing_file is not None:
            stored_path = existing_file
            tmp_path.unlink(missing_ok=True)
        else:
            os.replace(tmp_path, stored_path)

        rel_stored = str(stored_path.relative_to(self.settings.data_path))
        self.cache_store.upsert_audio_entry(
            audio_hash=audio_hash,
            latest_filename=display_name,
            stored_path=rel_stored,
        )

        cached = None if force_reanalyze else self.cache_store.get_cached_audio(
            audio_hash,
            current_filename=display_name,
        )
        if cached is not None:
            self.cache_store.record_usage(cache_hits=1)
            return AudioUploadResponse(
                beat_map=cached,
                cache_hit=True,
                asset_url=f"/api/media/audio/{audio_hash}",
                warnings=cached.warnings,
            )

        self.cache_store.record_usage(cache_misses=1)
        active_provider_id = provider_override or self.settings.ai_provider
        provider = get_provider(active_provider_id, settings=self.settings, cache_store=self.cache_store)
        beat_map = await provider.analyze_audio(
            audio_path=stored_path,
            audio_hash=audio_hash,
            filename=display_name,
        )
        self.cache_store.save_audio_beat_map(beat_map, archive_old=True)
        return AudioUploadResponse(
            beat_map=beat_map,
            cache_hit=False,
            asset_url=f"/api/media/audio/{audio_hash}",
            warnings=beat_map.warnings,
        )
