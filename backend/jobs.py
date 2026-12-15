"""Persistent background render job manager."""

from __future__ import annotations

import asyncio
import json
import logging
import threading
from pathlib import Path
from uuid import uuid4

from pydantic import ValidationError

from backend.cache_store import CacheStore, atomic_write_model, validate_safe_id
from backend.config import Settings, get_settings
from backend.media_utils import probe_video
from backend.renderer import ReelRenderer, RenderError
from backend.schemas import EditDecisionList, RenderJobRecord, utc_now

logger = logging.getLogger(__name__)


class JobManager:
    """Manages persistent render jobs under data/jobs/<job_id>.json."""

    def __init__(
        self,
        settings: Settings | None = None,
        cache_store: CacheStore | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.cache_store = cache_store or CacheStore(self.settings)
        self.renderer = ReelRenderer(settings=self.settings, cache_store=self.cache_store)
        self._lock = threading.RLock()
        self._tasks: dict[str, asyncio.Task] = {}
        self._recover_stale_jobs()

    def _recover_stale_jobs(self) -> None:
        """Mark interrupted jobs as failed upon startup."""
        for path in self.settings.jobs_dir.glob("*.json"):
            try:
                job = self.get_job(path.stem)
                if job and job.status in {"queued", "preparing", "rendering", "validating"}:
                    self._update_job(
                        job.job_id,
                        status="failed",
                        error="Job interrupted by server restart",
                    )
            except Exception:
                pass

    def job_path(self, job_id: str) -> Path:
        validate_safe_id(job_id)
        return self.settings.jobs_dir / f"{job_id}.json"

    def save_job(self, job: RenderJobRecord) -> None:
        with self._lock:
            atomic_write_model(self.job_path(job.job_id), job)

    def get_job(self, job_id: str) -> RenderJobRecord | None:
        path = self.job_path(job_id)
        if not path.exists():
            return None
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            return RenderJobRecord.model_validate(raw)
        except (OSError, json.JSONDecodeError, ValidationError) as exc:
            logger.warning("Failed to load job %s: %s", job_id, exc)
            return None

    def list_jobs(self) -> list[RenderJobRecord]:
        jobs: list[RenderJobRecord] = []
        for path in self.settings.jobs_dir.glob("*.json"):
            job = self.get_job(path.stem)
            if job is not None:
                jobs.append(job)
        jobs.sort(key=lambda j: j.created_at, reverse=True)
        return jobs

    def _update_job(
        self,
        job_id: str,
        *,
        status: str | None = None,
        progress_pct: int | None = None,
        message: str | None = None,
        error: str | None = None,
        output_filename: str | None = None,
        output_url: str | None = None,
        duration_sec: float | None = None,
        file_size_bytes: int | None = None,
    ) -> RenderJobRecord:
        with self._lock:
            job = self.get_job(job_id)
            if job is None:
                raise KeyError(f"Job {job_id} not found")
            updates: dict = {"updated_at": utc_now()}
            if status is not None:
                updates["status"] = status
            if progress_pct is not None:
                updates["progress_pct"] = progress_pct
            if message is not None:
                updates["message"] = message
            if error is not None:
                updates["error"] = error
            if output_filename is not None:
                updates["output_filename"] = output_filename
            if output_url is not None:
                updates["output_url"] = output_url
            if duration_sec is not None:
                updates["duration_sec"] = duration_sec
            if file_size_bytes is not None:
                updates["file_size_bytes"] = file_size_bytes
            updated = job.model_copy(update=updates)
            self.save_job(updated)
            return updated

    def enqueue_render(self, edl: EditDecisionList) -> RenderJobRecord:
        """Persist EDL & queued job record, then dispatch async FFmpeg render."""
        # Ensure latest user-edited EDL is persisted before rendering
        self.cache_store.save_template(edl)

        job_id = f"job_{uuid4().hex[:12]}"
        job = RenderJobRecord(
            job_id=job_id,
            edl_id=edl.edl_id,
            reference_profile_id=edl.reference_profile_id,
            reference_project_id=edl.reference_project_id,
            status="queued",
            progress_pct=0,
            message="Queued for rendering",
        )
        self.save_job(job)

        task = asyncio.create_task(self._run_job(job_id, edl))
        self._tasks[job_id] = task
        task.add_done_callback(lambda _: self._tasks.pop(job_id, None))
        return job

    async def _run_job(self, job_id: str, edl: EditDecisionList) -> None:
        def on_progress(status: str, pct: int, msg: str) -> None:
            self._update_job(job_id, status=status, progress_pct=pct, message=msg)

        try:
            mp4_path = await asyncio.to_thread(
                self.renderer.render_edl,
                edl,
                on_progress=on_progress,
            )
            probe = await asyncio.to_thread(probe_video, mp4_path, self.settings)
            try:
                from backend.export_pack import build_export_zip, write_caption_sidecar

                await asyncio.to_thread(write_caption_sidecar, edl, self.settings)
                await asyncio.to_thread(
                    build_export_zip,
                    edl.edl_id,
                    settings=self.settings,
                    cache_store=self.cache_store,
                )
            except Exception:
                logger.warning(
                    "Failed to write caption/export pack for %s",
                    edl.edl_id,
                    exc_info=True,
                )
            try:
                await asyncio.to_thread(
                    self.cache_store.record_edl_media_usage,
                    edl,
                    event="render",
                )
            except Exception:
                logger.warning("Failed to record media usage for %s", edl.edl_id, exc_info=True)
            self._update_job(
                job_id,
                status="completed",
                progress_pct=100,
                message="MP4 rendered and validated",
                output_filename=mp4_path.name,
                output_url=f"/api/media/outputs/{edl.edl_id}",
                duration_sec=probe.duration_sec,
                file_size_bytes=mp4_path.stat().st_size,
            )
        except RenderError as exc:
            logger.error("Render job %s failed: %s", job_id, exc)
            self._update_job(
                job_id,
                status="failed",
                progress_pct=0,
                message="Render failed",
                error=str(exc),
            )
        except Exception as exc:
            logger.exception("Unexpected render error on job %s", job_id)
            self._update_job(
                job_id,
                status="failed",
                progress_pct=0,
                message="Unexpected render failure",
                error=str(exc),
            )

