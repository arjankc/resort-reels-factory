"""Phase 4 tests: FFmpeg renderer capabilities, 9:16 crop, transitions, text, audio, and job lifecycle."""

from __future__ import annotations

import asyncio
import math
import struct
import subprocess
import wave
from pathlib import Path

import pytest

from backend.cache_store import CacheStore, compute_sha256_file
from backend.config import Settings
from backend.jobs import JobManager
from backend.media_utils import probe_image, probe_video
from backend.renderer import (
    XFADE_BY_TRANSITION,
    ReelRenderer,
    RenderError,
    _segment_vfx_filters,
    check_renderer_capabilities,
    wrap_overlay_text,
)
from backend.schemas import ClipManifest, EDLSegment, EditDecisionList, calculate_edl_duration


def _make_video(path: Path, *, width: int, height: int, duration: float, color: str) -> Path:
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c={color}:s={width}x{height}:r=30:d={duration}",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, shell=False)
    assert proc.returncode == 0, proc.stderr
    return path


def _make_image(path: Path, *, width: int, height: int, color: str) -> Path:
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c={color}:s={width}x{height}:d=1",
        "-vframes",
        "1",
        str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, shell=False)
    assert proc.returncode == 0, proc.stderr
    return path


def _make_wav(path: Path, *, duration: float = 4.0) -> Path:
    sr = 22050
    n = int(duration * sr)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        buf = bytearray()
        for i in range(n):
            sample = 0.4 * math.sin(2 * math.pi * 220.0 * (i / sr))
            buf.extend(struct.pack("<h", int(sample * 32767)))
        wf.writeframes(bytes(buf))
    return path


@pytest.fixture
def render_env(tmp_path: Path):
    cfg = Settings(DATA_DIR=str(tmp_path / "data"), AI_PROVIDER="offline_template")
    cfg.ensure_data_dirs()
    store = CacheStore(cfg)
    return cfg, store


def test_renderer_capabilities_and_text_wrapping(render_env) -> None:
    cfg, _ = render_env
    caps = check_renderer_capabilities(cfg)
    assert caps.ffmpeg_available is True
    assert caps.ffprobe_available is True
    assert caps.drawtext_available is True
    assert caps.rendering_enabled is True

    wrapped = wrap_overlay_text("Morning sun by the mountain resort pool & café terrace", max_chars_per_line=18)
    assert "\n" in wrapped
    assert "café" in wrapped


def test_renderer_full_pipeline_mixed_aspects_transitions_and_audio_loop(tmp_path: Path, render_env) -> None:
    cfg, store = render_env

    # Create 16:9 horizontal clip AND 9:16 vertical clip AND short 3s audio (forces audio loop)
    v1_src = _make_video(cfg.uploads_clips_dir / "v1.mp4", width=1920, height=1080, duration=4.0, color="navy")
    h1 = compute_sha256_file(v1_src)
    v1_final = cfg.uploads_clips_dir / f"{h1}.mp4"
    v1_src.rename(v1_final)
    store.upsert_clip_entry(h1, "landscape.mp4", str(v1_final.relative_to(cfg.data_path)))
    store.save_clip_manifest(
        ClipManifest(
            clip_hash=h1,
            filename="landscape.mp4",
            duration_sec=4.0,
            scene_tag="pool",
            mood="calm",
            camera_motion="pan",
            hook_score=8,
            best_segment_start=0.0,
            best_segment_end=3.0,
            text_safe_zone="top",
            visual_summary="Poolside blue water.",
            provider="offline_template",
        )
    )

    v2_src = _make_video(cfg.uploads_clips_dir / "v2.mp4", width=720, height=1280, duration=4.0, color="orange")
    h2 = compute_sha256_file(v2_src)
    v2_final = cfg.uploads_clips_dir / f"{h2}.mp4"
    v2_src.rename(v2_final)
    store.upsert_clip_entry(h2, "portrait.mp4", str(v2_final.relative_to(cfg.data_path)))
    store.save_clip_manifest(
        ClipManifest(
            clip_hash=h2,
            filename="portrait.mp4",
            duration_sec=4.0,
            scene_tag="sunset",
            mood="warm",
            camera_motion="static",
            hook_score=9,
            best_segment_start=0.0,
            best_segment_end=3.0,
            text_safe_zone="bottom",
            visual_summary="Warm sunset sky.",
            provider="offline_template",
        )
    )

    a_src = _make_wav(cfg.uploads_audio_dir / "short.wav", duration=2.5)
    ah = compute_sha256_file(a_src)
    a_final = cfg.uploads_audio_dir / f"{ah}.wav"
    a_src.rename(a_final)
    store.upsert_audio_entry(ah, "short.wav", str(a_final.relative_to(cfg.data_path)))

    segments = [
        EDLSegment(
            segment_id="seg_01",
            clip_hash=h1,
            trim_start=0.0,
            trim_end=2.5,
            transition="cut",
            overlay_text="Morning escape — café terrace",
            text_position="top",
        ),
        EDLSegment(
            segment_id="seg_02",
            clip_hash=h2,
            trim_start=0.25,
            trim_end=2.75,
            transition="fade",
            overlay_text="Golden hour views",
            text_position="bottom",
        ),
        EDLSegment(
            segment_id="seg_03",
            clip_hash=h1,
            trim_start=0.5,
            trim_end=2.75,
            transition="zoom_in",
            overlay_text="",
            text_position="center",
        ),
    ]
    expected_dur = calculate_edl_duration(segments)  # 2.5 + (2.5 - 0.25) + 2.25 = 7.0s

    edl = EditDecisionList(
        edl_id="edl_render_test_1",
        template_name="Render Test",
        target_vibe="POV: Hidden Luxury Escape",
        target_duration_sec=7,
        total_duration_sec=expected_dur,
        hook_caption="Morning escape",
        social_post_caption="Morning escape.",
        hashtags=["#resort"],
        segments=segments,
        audio_hash=ah,
        provider="offline_template",
    )

    renderer = ReelRenderer(settings=cfg, cache_store=store)
    out_mp4 = renderer.render_edl(edl)

    assert out_mp4.exists() and out_mp4.stat().st_size > 0
    out_probe = probe_video(out_mp4, cfg)
    assert out_probe.width == 1080
    assert out_probe.height == 1920
    assert out_probe.codec_name.lower() == "h264"
    assert out_probe.has_audio is True
    assert abs(out_probe.duration_sec - expected_dur) <= 0.4


def test_renderer_rejects_invalid_trim_range(render_env) -> None:
    cfg, store = render_env
    v1_src = _make_video(cfg.uploads_clips_dir / "v1.mp4", width=1080, height=1920, duration=2.0, color="green")
    h1 = compute_sha256_file(v1_src)
    v1_final = cfg.uploads_clips_dir / f"{h1}.mp4"
    v1_src.rename(v1_final)
    store.upsert_clip_entry(h1, "short.mp4", str(v1_final.relative_to(cfg.data_path)))
    store.save_clip_manifest(
        ClipManifest(
            clip_hash=h1,
            filename="short.mp4",
            duration_sec=2.0,
            scene_tag="nature",
            mood="calm",
            camera_motion="static",
            hook_score=7,
            best_segment_start=0.0,
            best_segment_end=2.0,
            text_safe_zone="center",
            visual_summary="Green forest.",
            provider="offline_template",
        )
    )
    a_src = _make_wav(cfg.uploads_audio_dir / "a.wav", duration=3.0)
    ah = compute_sha256_file(a_src)
    a_final = cfg.uploads_audio_dir / f"{ah}.wav"
    a_src.rename(a_final)
    store.upsert_audio_entry(ah, "a.wav", str(a_final.relative_to(cfg.data_path)))

    bad_edl = EditDecisionList(
        edl_id="edl_bad_trim",
        template_name="Bad Trim",
        target_vibe="Cozy Slow Morning",
        target_duration_sec=5,
        total_duration_sec=5.0,
        hook_caption="Test",
        social_post_caption="Test",
        hashtags=["#test"],
        segments=[
            EDLSegment(
                segment_id="s1",
                clip_hash=h1,
                trim_start=0.0,
                trim_end=5.0,  # exceeds 2.0s duration!
                transition="cut",
                overlay_text="",
                text_position="center",
            )
        ],
        audio_hash=ah,
        provider="offline_template",
    )

    renderer = ReelRenderer(settings=cfg, cache_store=store)
    with pytest.raises(RenderError, match="exceeds clip duration"):
        renderer.render_edl(bad_edl)


@pytest.mark.asyncio
async def test_render_job_lifecycle_persistence(tmp_path: Path, render_env) -> None:
    cfg, store = render_env
    v1_src = _make_video(cfg.uploads_clips_dir / "v1.mp4", width=1080, height=1920, duration=3.0, color="blue")
    h1 = compute_sha256_file(v1_src)
    v1_final = cfg.uploads_clips_dir / f"{h1}.mp4"
    v1_src.rename(v1_final)
    store.upsert_clip_entry(h1, "blue.mp4", str(v1_final.relative_to(cfg.data_path)))
    store.save_clip_manifest(
        ClipManifest(
            clip_hash=h1,
            filename="blue.mp4",
            duration_sec=3.0,
            scene_tag="pool",
            mood="calm",
            camera_motion="static",
            hook_score=8,
            best_segment_start=0.0,
            best_segment_end=2.5,
            text_safe_zone="center",
            visual_summary="Pool.",
            provider="offline_template",
        )
    )
    a_src = _make_wav(cfg.uploads_audio_dir / "a.wav", duration=3.0)
    ah = compute_sha256_file(a_src)
    a_final = cfg.uploads_audio_dir / f"{ah}.wav"
    a_src.rename(a_final)
    store.upsert_audio_entry(ah, "a.wav", str(a_final.relative_to(cfg.data_path)))

    edl = EditDecisionList(
        edl_id="edl_job_test",
        template_name="Job Test",
        target_vibe="POV: Hidden Luxury Escape",
        target_duration_sec=5,
        total_duration_sec=2.0,
        hook_caption="Escape",
        social_post_caption="Escape.",
        hashtags=["#resort"],
        segments=[
            EDLSegment(
                segment_id="s1",
                clip_hash=h1,
                trim_start=0.0,
                trim_end=2.0,
                transition="cut",
                overlay_text="Relax",
                text_position="center",
            )
        ],
        audio_hash=ah,
        provider="offline_template",
    )

    mgr = JobManager(settings=cfg, cache_store=store)
    job = mgr.enqueue_render(edl)
    assert job.status == "queued"

    for _ in range(60):
        await asyncio.sleep(0.25)
        current = mgr.get_job(job.job_id)
        assert current is not None
        if current.status in {"completed", "failed"}:
            break

    final_job = mgr.get_job(job.job_id)
    assert final_job is not None
    assert final_job.status == "completed", final_job.error
    assert final_job.output_url == "/api/media/outputs/edl_job_test"

    # Simulate backend restart by reading job from a fresh JobManager instance
    restarted_mgr = JobManager(settings=cfg, cache_store=CacheStore(cfg))
    persisted = restarted_mgr.get_job(job.job_id)
    assert persisted is not None
    assert persisted.status == "completed"


def test_renderer_still_image_ken_burns_and_video(render_env) -> None:
    cfg, store = render_env

    # 1. Create a 1920x1080 horizontal image (PNG)
    img_src = _make_image(cfg.uploads_clips_dir / "img1.png", width=1920, height=1080, color="darkcyan")
    img_probe = probe_image(img_src, cfg)
    assert img_probe.width == 1920
    assert img_probe.height == 1080
    assert img_probe.duration_sec == 10.0
    assert img_probe.has_audio is False

    h_img = compute_sha256_file(img_src)
    img_final = cfg.uploads_clips_dir / f"{h_img}.png"
    img_src.rename(img_final)
    store.upsert_clip_entry(h_img, "scenic.png", str(img_final.relative_to(cfg.data_path)))
    store.save_clip_manifest(
        ClipManifest(
            clip_hash=h_img,
            filename="scenic.png",
            duration_sec=10.0,
            media_type="image",
            scene_tag="mountain_view",
            mood="serene",
            camera_motion="static",
            hook_score=9,
            best_segment_start=0.0,
            best_segment_end=3.5,
            text_safe_zone="top",
            visual_summary="Cyan mountain landscape still image.",
            provider="offline_template",
        )
    )

    # 2. Create a 1080x1920 vertical video clip
    v1_src = _make_video(cfg.uploads_clips_dir / "v1.mp4", width=1080, height=1920, duration=3.5, color="indigo")
    h_vid = compute_sha256_file(v1_src)
    v1_final = cfg.uploads_clips_dir / f"{h_vid}.mp4"
    v1_src.rename(v1_final)
    store.upsert_clip_entry(h_vid, "villa.mp4", str(v1_final.relative_to(cfg.data_path)))
    store.save_clip_manifest(
        ClipManifest(
            clip_hash=h_vid,
            filename="villa.mp4",
            duration_sec=3.5,
            media_type="video",
            scene_tag="room_tour",
            mood="luxurious",
            camera_motion="pan",
            hook_score=8,
            best_segment_start=0.0,
            best_segment_end=2.5,
            text_safe_zone="bottom",
            visual_summary="Indigo villa bedroom.",
            provider="offline_template",
        )
    )

    # 3. Create audio track
    a_src = _make_wav(cfg.uploads_audio_dir / "audio.wav", duration=6.0)
    h_audio = compute_sha256_file(a_src)
    a_final = cfg.uploads_audio_dir / f"{h_audio}.wav"
    a_src.rename(a_final)
    store.upsert_audio_entry(h_audio, "audio.wav", str(a_final.relative_to(cfg.data_path)))

    # 4. Construct mixed EDL (Image with Ken Burns zoom + Video with fade)
    segments = [
        EDLSegment(
            segment_id="seg_img_01",
            clip_hash=h_img,
            trim_start=0.0,
            trim_end=2.5,
            transition="cut",
            overlay_text="POV: Your mountain retreat",
            text_position="top",
        ),
        EDLSegment(
            segment_id="seg_vid_02",
            clip_hash=h_vid,
            trim_start=0.5,
            trim_end=2.5,
            transition="fade",
            overlay_text="Step inside",
            text_position="bottom",
        ),
    ]
    expected_dur = calculate_edl_duration(segments)

    edl = EditDecisionList(
        edl_id="edl_image_test_01",
        template_name="Image + Video Reel",
        target_vibe="POV: Hidden Luxury Escape",
        target_duration_sec=5,
        total_duration_sec=expected_dur,
        hook_caption="POV: Your mountain retreat",
        social_post_caption="A peaceful morning overlooking the peaks.",
        hashtags=["#retreat", "#luxury"],
        segments=segments,
        audio_hash=h_audio,
        provider="offline_template",
    )

    renderer = ReelRenderer(settings=cfg, cache_store=store)
    out_mp4 = renderer.render_edl(edl)

    assert out_mp4.exists() and out_mp4.stat().st_size > 0
    probe = probe_video(out_mp4, cfg)
    assert probe.width == 1080
    assert probe.height == 1920
    assert probe.codec_name.lower() == "h264"
    assert probe.has_audio is True
    assert abs(probe.duration_sec - expected_dur) <= 0.4


def test_xfade_and_vfx_helpers() -> None:
    assert XFADE_BY_TRANSITION["fadeblack"] == "fadeblack"
    assert XFADE_BY_TRANSITION["circleopen"] == "circleopen"
    assert "fade=t=in" in _segment_vfx_filters("flash")[0]
    assert any("eq=" in f for f in _segment_vfx_filters("warm_grade"))
    assert _segment_vfx_filters("none") == []


def test_renderer_new_transitions_and_hit_vfx(render_env) -> None:
    cfg, store = render_env
    v1_src = _make_video(cfg.uploads_clips_dir / "nv1.mp4", width=720, height=1280, duration=3.0, color="teal")
    h1 = compute_sha256_file(v1_src)
    v1_final = cfg.uploads_clips_dir / f"{h1}.mp4"
    v1_src.rename(v1_final)
    store.upsert_clip_entry(h1, "nv1.mp4", str(v1_final.relative_to(cfg.data_path)))
    store.save_clip_manifest(
        ClipManifest(
            clip_hash=h1,
            filename="nv1.mp4",
            duration_sec=3.0,
            scene_tag="pool",
            mood="bright",
            camera_motion="static",
            hook_score=8,
            best_segment_start=0.0,
            best_segment_end=2.5,
            text_safe_zone="center",
            visual_summary="Teal pool water.",
            provider="offline_template",
        )
    )
    v2_src = _make_video(cfg.uploads_clips_dir / "nv2.mp4", width=1080, height=1920, duration=3.0, color="orange")
    h2 = compute_sha256_file(v2_src)
    v2_final = cfg.uploads_clips_dir / f"{h2}.mp4"
    v2_src.rename(v2_final)
    store.upsert_clip_entry(h2, "nv2.mp4", str(v2_final.relative_to(cfg.data_path)))
    store.save_clip_manifest(
        ClipManifest(
            clip_hash=h2,
            filename="nv2.mp4",
            duration_sec=3.0,
            scene_tag="sunset",
            mood="warm",
            camera_motion="static",
            hook_score=9,
            best_segment_start=0.0,
            best_segment_end=2.5,
            text_safe_zone="bottom",
            visual_summary="Warm sunset.",
            provider="offline_template",
        )
    )
    a_src = _make_wav(cfg.uploads_audio_dir / "nv_audio.wav", duration=8.0)
    ah = compute_sha256_file(a_src)
    a_final = cfg.uploads_audio_dir / f"{ah}.wav"
    a_src.rename(a_final)
    store.upsert_audio_entry(ah, "nv_audio.wav", str(a_final.relative_to(cfg.data_path)))

    segments = [
        EDLSegment(
            segment_id="seg_01",
            clip_hash=h1,
            trim_start=0.0,
            trim_end=2.2,
            transition="cut",
            vfx="none",
            overlay_text="Hook",
            text_position="top",
        ),
        EDLSegment(
            segment_id="seg_02",
            clip_hash=h2,
            trim_start=0.0,
            trim_end=2.2,
            transition="fadeblack",
            vfx="warm_grade",
            overlay_text="Golden hour",
            text_position="bottom",
        ),
        EDLSegment(
            segment_id="seg_03",
            clip_hash=h1,
            trim_start=0.2,
            trim_end=2.2,
            transition="circleopen",
            vfx="flash",
            overlay_text="",
            text_position="center",
        ),
        EDLSegment(
            segment_id="seg_04",
            clip_hash=h2,
            trim_start=0.0,
            trim_end=2.0,
            transition="zoom_out",
            vfx="none",
            overlay_text="Save this",
            text_position="bottom",
        ),
    ]
    expected_dur = calculate_edl_duration(segments)
    edl = EditDecisionList(
        edl_id="edl_vfx_transitions",
        template_name="VFX Transition Test",
        target_vibe="Fast Beat-Drop Montage",
        target_duration_sec=8,
        total_duration_sec=expected_dur,
        hook_caption="Wait for the beat",
        social_post_caption="Beat-synced resort cuts.",
        hashtags=["#resort"],
        segments=segments,
        audio_hash=ah,
        provider="offline_template",
    )

    out_mp4 = ReelRenderer(settings=cfg, cache_store=store).render_edl(edl)
    assert out_mp4.exists() and out_mp4.stat().st_size > 0
    probe = probe_video(out_mp4, cfg)
    assert probe.width == 1080 and probe.height == 1920
    assert abs(probe.duration_sec - expected_dur) <= 0.5
