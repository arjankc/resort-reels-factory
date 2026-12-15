"""Post-render social export package: MP4 + caption.txt + cover + optional silent master + zip."""

from __future__ import annotations

import logging
import subprocess
import zipfile
from pathlib import Path

from backend.cache_store import CacheStore, validate_safe_id
from backend.config import Settings, get_settings
from backend.schemas import EditDecisionList
from backend.services.caption_service import build_caption_txt

logger = logging.getLogger(__name__)

# IG/TikTok cover: slightly after first frame so fade/black opens are avoided.
DEFAULT_COVER_TIME_SEC = 0.5


class ExportPackError(RuntimeError):
    """Raised when export pack generation fails."""


def caption_txt_path(settings: Settings, edl_id: str) -> Path:
    return settings.outputs_dir / f"{edl_id}_caption.txt"


def silent_mp4_path(settings: Settings, edl_id: str) -> Path:
    return settings.outputs_dir / f"{edl_id}_silent.mp4"


def cover_jpg_path(settings: Settings, edl_id: str) -> Path:
    return settings.outputs_dir / f"{edl_id}_cover.jpg"


def export_zip_path(settings: Settings, edl_id: str) -> Path:
    return settings.outputs_dir / f"{edl_id}_export.zip"


def write_caption_sidecar(edl: EditDecisionList, settings: Settings | None = None) -> Path:
    cfg = settings or get_settings()
    validate_safe_id(edl.edl_id)
    path = caption_txt_path(cfg, edl.edl_id)
    path.write_text(build_caption_txt(edl), encoding="utf-8")
    return path


def write_silent_master(
    source_mp4: Path,
    edl_id: str,
    *,
    settings: Settings | None = None,
) -> Path:
    """Remux video without audio for in-app music attach workflows."""
    cfg = settings or get_settings()
    validate_safe_id(edl_id)
    out = silent_mp4_path(cfg, edl_id)
    cmd = [
        cfg.ffmpeg_binary,
        "-y",
        "-i",
        str(source_mp4),
        "-c:v",
        "copy",
        "-an",
        str(out),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120, shell=False)
    if proc.returncode != 0:
        err = (proc.stderr or "").strip()[-400:]
        raise ExportPackError(f"Silent master encode failed: {err}")
    return out


def write_cover_frame(
    source_mp4: Path,
    edl_id: str,
    *,
    settings: Settings | None = None,
    time_sec: float = DEFAULT_COVER_TIME_SEC,
) -> Path:
    """Extract a single JPEG cover frame for Instagram/TikTok reel posters."""
    cfg = settings or get_settings()
    validate_safe_id(edl_id)
    out = cover_jpg_path(cfg, edl_id)
    seek = max(0.0, float(time_sec))
    cmd = [
        cfg.ffmpeg_binary,
        "-y",
        "-ss",
        f"{seek:.3f}",
        "-i",
        str(source_mp4),
        "-frames:v",
        "1",
        "-q:v",
        "2",
        str(out),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, shell=False)
    if proc.returncode != 0 or not out.is_file():
        err = (proc.stderr or "").strip()[-400:]
        raise ExportPackError(f"Cover frame extract failed: {err}")
    return out


def build_export_zip(
    edl_id: str,
    *,
    settings: Settings | None = None,
    cache_store: CacheStore | None = None,
    include_silent: bool = True,
    include_cover: bool = True,
    cover_time_sec: float = DEFAULT_COVER_TIME_SEC,
) -> Path:
    """
    Build zip containing: <edl_id>.mp4, caption.txt, optional cover.jpg + silent MP4.
    Regenerates caption from saved template EDL when present.
    """
    cfg = settings or get_settings()
    store = cache_store or CacheStore(cfg)
    validate_safe_id(edl_id)

    mp4 = store.resolve_output_file(edl_id)
    if mp4 is None:
        raise ExportPackError(f"Rendered MP4 not found for {edl_id}")

    edl = store.get_template(edl_id)
    if edl is not None:
        caption_path = write_caption_sidecar(edl, cfg)
    else:
        caption_path = caption_txt_path(cfg, edl_id)
        if not caption_path.is_file():
            caption_path.write_text("", encoding="utf-8")

    cover_path: Path | None = None
    if include_cover:
        try:
            cover_path = write_cover_frame(mp4, edl_id, settings=cfg, time_sec=cover_time_sec)
        except ExportPackError:
            logger.warning("Cover frame skipped for %s", edl_id, exc_info=True)

    silent_path: Path | None = None
    if include_silent:
        silent_path = write_silent_master(mp4, edl_id, settings=cfg)

    zip_path = export_zip_path(cfg, edl_id)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(mp4, arcname=mp4.name)
        zf.write(caption_path, arcname=caption_path.name)
        if cover_path is not None and cover_path.is_file():
            zf.write(cover_path, arcname=cover_path.name)
        if silent_path is not None and silent_path.is_file():
            zf.write(silent_path, arcname=silent_path.name)
    return zip_path
