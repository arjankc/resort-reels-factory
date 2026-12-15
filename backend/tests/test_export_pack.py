"""Export pack helpers — caption / cover / zip paths."""

from __future__ import annotations

from pathlib import Path

from backend.config import Settings
from backend.export_pack import (
    cover_jpg_path,
    export_zip_path,
    write_cover_frame,
)
from backend.schemas import EDLSegment, EditDecisionList
from backend.export_pack import write_caption_sidecar


def test_write_caption_and_cover_paths(tmp_path: Path) -> None:
    settings = Settings(DATA_DIR=str(tmp_path / "data"))
    settings.outputs_dir.mkdir(parents=True, exist_ok=True)

    # Minimal valid MP4 via ffmpeg color source
    mp4 = settings.outputs_dir / "edl_packtest.mp4"
    import subprocess

    proc = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=green:s=1080x1920:r=30:d=2",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(mp4),
        ],
        capture_output=True,
        text=True,
        timeout=60,
        shell=False,
    )
    assert proc.returncode == 0, proc.stderr

    edl = EditDecisionList(
        edl_id="edl_packtest",
        template_name="Pack Test",
        target_vibe="Nature and Relaxation",
        target_duration_sec=15,
        total_duration_sec=2.0,
        hook_caption="Stay awhile",
        social_post_caption="A quiet hillside day.",
        hashtags=["#Treebones"],
        segments=[
            EDLSegment(
                segment_id="seg_01",
                clip_hash="a" * 64,
                trim_start=0.0,
                trim_end=2.0,
            )
        ],
        audio_hash="b" * 64,
        provider="offline_template",
    )
    cap = write_caption_sidecar(edl, settings)
    assert cap.is_file()
    assert "Stay awhile" in cap.read_text(encoding="utf-8")

    cover = write_cover_frame(mp4, "edl_packtest", settings=settings, time_sec=0.3)
    assert cover.is_file()
    assert cover_jpg_path(settings, "edl_packtest") == cover
    assert export_zip_path(settings, "edl_packtest").name.endswith("_export.zip")
