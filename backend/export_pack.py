"""Post-render social export package: MP4 + caption.txt + optional silent master + zip."""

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


class ExportPackError(RuntimeError):
    """Raised when export pack generation fails."""


def caption_txt_path(settings: Settings, edl_id: str) -> Path:
    return settings.outputs_dir / f"{edl_id}_caption.txt"


def silent_mp4_path(settings: Settings, edl_id: str) -> Path:
    return settings.outputs_dir / f"{edl_id}_silent.mp4"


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


def build_export_zip(
    edl_id: str,
    *,
    settings: Settings | None = None,
    cache_store: CacheStore | None = None,
    include_silent: bool = True,
) -> Path:
    """
    Build zip containing: <edl_id>.mp4, <edl_id>_caption.txt, optional silent MP4.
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

    silent_path: Path | None = None
    if include_silent:
        silent_path = write_silent_master(mp4, edl_id, settings=cfg)

    zip_path = export_zip_path(cfg, edl_id)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(mp4, arcname=mp4.name)
        zf.write(caption_path, arcname=caption_path.name)
        if silent_path is not None and silent_path.is_file():
            zf.write(silent_path, arcname=silent_path.name)
    return zip_path
