"""EDL → HyperFrames HTML mapping tests (preview export only)."""

from __future__ import annotations

import hashlib
from pathlib import Path

from backend.config import Settings
from backend.schemas import ClipManifest, EDLSegment, EditDecisionList
from backend.services.hyperframes_export import (
    COMPOSITION_HEIGHT,
    COMPOSITION_WIDTH,
    build_hyperframes_html,
    export_edl_to_hyperframes,
)


def _hash(seed: str) -> str:
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()


def _manifest(clip_hash: str, *, media_type: str = "video") -> ClipManifest:
    return ClipManifest(
        media_type=media_type,  # type: ignore[arg-type]
        clip_hash=clip_hash,
        filename="pool.mp4" if media_type == "video" else "deck.jpg",
        duration_sec=12.0,
        scene_tag="pool",
        mood="serene",
        camera_motion="static",
        hook_score=8,
        best_segment_start=0.0,
        best_segment_end=4.0,
        text_safe_zone="center",
        visual_summary="Pool deck morning light.",
        provider="offline_template",
    )


def _sample_edl() -> EditDecisionList:
    clip_a = _hash("clip-a")
    clip_b = _hash("clip-b")
    audio = _hash("audio-bed")
    return EditDecisionList(
        edl_id="edl-hf-test-1",
        template_name="Morning Pool Cut",
        target_vibe="serene",
        target_duration_sec=15,
        total_duration_sec=1.0,
        hook_caption="Wake to water",
        social_post_caption="Slow mornings by the pool.",
        hashtags=["#resort"],
        segments=[
            EDLSegment(
                segment_id="seg-1",
                clip_hash=clip_a,
                trim_start=1.0,
                trim_end=4.0,
                transition="cut",
                vfx="none",
                overlay_text="Morning light",
                text_position="center",
            ),
            EDLSegment(
                segment_id="seg-2",
                clip_hash=clip_b,
                trim_start=0.5,
                trim_end=3.5,
                transition="fade",
                vfx="warm_grade",
                overlay_text="Stay awhile",
                text_position="top",
            ),
        ],
        audio_hash=audio,
        audio_start_sec=2.25,
        provider="offline_template",
    )


def test_build_html_maps_segments_trims_and_9x16() -> None:
    edl = _sample_edl()
    clips = {
        edl.segments[0].clip_hash: _manifest(edl.segments[0].clip_hash),
        edl.segments[1].clip_hash: _manifest(edl.segments[1].clip_hash),
    }
    doc = build_hyperframes_html(edl, clips)

    assert f'data-width="{COMPOSITION_WIDTH}"' in doc
    assert f'data-height="{COMPOSITION_HEIGHT}"' in doc
    assert 'data-composition-id="resort-reel"' in doc
    assert "data-no-timeline" in doc
    assert doc.count("<video") == 2
    assert 'data-media-start="1"' in doc or 'data-media-start="1.0"' in doc
    assert 'data-media-start="0.5"' in doc
    assert "Morning light" in doc
    assert "Stay awhile" in doc
    assert "Wake to water" in doc
    assert f"/api/media/clips/{edl.segments[0].clip_hash}" in doc
    assert f"/api/media/audio/{edl.audio_hash}" in doc
    assert 'data-media-start="2.25"' in doc
    assert 'data-fade-in="0.2"' in doc  # fade transition on seg-2
    assert "saturate(1.25)" in doc  # warm_grade
    assert "overlayEnter" in doc  # hospitality text enter motion
    assert "Georgia" in doc or "Segoe UI" in doc
    assert doc.count('data-track-index="1"') == 2
    assert 'class="clip overlay"' in doc
    # Overlay sections carry fade windows matching FFmpeg motion
    assert doc.count("data-fade-in=") >= 3  # 2 overlays + optional video fade


def test_image_segment_emits_img_not_video() -> None:
    edl = _sample_edl()
    img_hash = edl.segments[0].clip_hash
    clips = {
        img_hash: _manifest(img_hash, media_type="image"),
        edl.segments[1].clip_hash: _manifest(edl.segments[1].clip_hash),
    }
    doc = build_hyperframes_html(edl, clips)
    assert doc.count("<img") == 1
    assert doc.count("<video") == 1


def test_overlay_text_is_html_escaped() -> None:
    edl = _sample_edl()
    edl.segments[0].overlay_text = '<script>alert("x")</script>'
    clips = {
        edl.segments[0].clip_hash: _manifest(edl.segments[0].clip_hash),
        edl.segments[1].clip_hash: _manifest(edl.segments[1].clip_hash),
    }
    doc = build_hyperframes_html(edl, clips)
    assert "<script>" not in doc
    assert "&lt;script&gt;" in doc


def test_export_writes_project_under_hyperframes_dir(tmp_path: Path) -> None:
    settings = Settings(DATA_DIR=str(tmp_path / "data"), AI_PROVIDER="offline_template")
    edl = _sample_edl()
    clips = {
        edl.segments[0].clip_hash: _manifest(edl.segments[0].clip_hash),
        edl.segments[1].clip_hash: _manifest(edl.segments[1].clip_hash),
    }
    result = export_edl_to_hyperframes(edl, clips, settings=settings)

    assert result.entry_path.is_file()
    assert result.entry_path.name == "index.html"
    assert result.project_dir == settings.hyperframes_dir / edl.edl_id
    assert result.project_url == f"/api/media/hyperframes/{edl.edl_id}/index.html"
    assert result.segment_count == 2
    assert abs(result.duration_sec - 6.0) < 1e-6  # 3s + 3s
    body = result.entry_path.read_text(encoding="utf-8")
    assert "data-no-timeline" in body
    assert "Morning light" in body
