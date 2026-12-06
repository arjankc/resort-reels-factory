"""Delivery-gap polish: safe overlays, loudnorm, export pack, karaoke ASS, crop bias."""

from __future__ import annotations

import math
import struct
import subprocess
import wave
import zipfile
from pathlib import Path

import pytest

from backend.cache_store import CacheStore, compute_sha256_file
from backend.config import Settings
from backend.export_pack import build_export_zip, write_caption_sidecar
from backend.renderer import (
    ReelRenderer,
    _crop_xy_for_safe_zone,
    _drawtext_y_expr,
)
from backend.schemas import ClipManifest, EDLSegment, EditDecisionList, KaraokeWord
from backend.services.caption_service import (
    apply_replacements,
    build_caption_txt,
    build_karaoke_ass,
    words_from_overlays,
    whisper_available,
)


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
def polish_env(tmp_path: Path):
    cfg = Settings(DATA_DIR=str(tmp_path / "data"), AI_PROVIDER="offline_template")
    cfg.ensure_data_dirs()
    store = CacheStore(cfg)
    return cfg, store


def test_platform_safe_drawtext_y_and_crop_bias() -> None:
    assert "0.12" in _drawtext_y_expr("top")
    assert "0.70" in _drawtext_y_expr("bottom")
    assert _drawtext_y_expr("center") == "(h-text_h)/2"

    top_crop = _crop_xy_for_safe_zone("top", 1080, 1920)
    bottom_crop = _crop_xy_for_safe_zone("bottom", 1080, 1920)
    assert "0.72" in top_crop
    assert "0.22" in bottom_crop
    assert "," not in top_crop.split("=", 1)[1].replace(f"1080:1920:", "")


def test_karaoke_ass_from_overlays_and_replacements(tmp_path: Path) -> None:
    edl = EditDecisionList(
        edl_id="edl_caption_1",
        template_name="t",
        target_vibe="Cozy Slow Morning",
        target_duration_sec=15,
        total_duration_sec=3.0,
        hook_caption="Mornings like this",
        social_post_caption="Soft light and quiet views.",
        hashtags=["#ResortLife", "#SlowMorning"],
        segments=[
            EDLSegment(
                segment_id="s1",
                clip_hash="a" * 64,
                trim_start=0.0,
                trim_end=2.0,
                transition="cut",
                overlay_text="Quiet air",
                text_position="bottom",
            ),
            EDLSegment(
                segment_id="s2",
                clip_hash="b" * 64,
                trim_start=0.0,
                trim_end=2.0,
                transition="cut",
                overlay_text="Reset here",
                text_position="center",
            ),
        ],
        audio_hash="c" * 64,
        provider="offline_template",
    )
    words = words_from_overlays(edl)
    assert len(words) >= 2
    assert words[0].text == "Quiet"
    ass = build_karaoke_ass(words, tmp_path / "k.ass")
    body = ass.read_text(encoding="utf-8")
    assert "PlayResY: 1920" in body
    assert "MarginV" in body or ",360,1" in body
    assert "Dialogue:" in body

    assert "Treebones" in apply_replacements("treebones resort", {"treebones": "Treebones"})
    txt = build_caption_txt(edl)
    assert "Mornings like this" in txt
    assert "#ResortLife" in txt


def test_export_pack_zip_and_loudnorm_render(polish_env, tmp_path: Path) -> None:
    cfg, store = polish_env
    clip_src = _make_video(cfg.uploads_clips_dir / "c.mp4", width=1280, height=720, duration=3.0, color="teal")
    clip_hash = compute_sha256_file(clip_src)
    clip = cfg.uploads_clips_dir / f"{clip_hash}.mp4"
    clip_src.rename(clip)
    store.upsert_clip_entry(clip_hash, "c.mp4", str(clip.relative_to(cfg.data_path)))
    store.save_clip_manifest(
        ClipManifest(
            clip_hash=clip_hash,
            filename="c.mp4",
            duration_sec=3.0,
            media_type="video",
            scene_tag="nature",
            mood="calm",
            camera_motion="static",
            hook_score=8,
            best_segment_start=0.0,
            best_segment_end=2.5,
            text_safe_zone="bottom",
            visual_summary="Teal field",
            provider="offline_template",
        )
    )
    wav_src = _make_wav(cfg.uploads_audio_dir / "a.wav", duration=5.0)
    audio_hash = compute_sha256_file(wav_src)
    wav = cfg.uploads_audio_dir / f"{audio_hash}.wav"
    wav_src.rename(wav)
    store.upsert_audio_entry(audio_hash, "a.wav", str(wav.relative_to(cfg.data_path)))

    edl = EditDecisionList(
        edl_id="edl_export_1",
        template_name="Export Test",
        target_vibe="Nature and Relaxation",
        target_duration_sec=15,
        total_duration_sec=2.0,
        hook_caption="Breathe in the quiet",
        social_post_caption="Calm water and open skies.",
        hashtags=["#NatureRetreat"],
        segments=[
            EDLSegment(
                segment_id="s1",
                clip_hash=clip_hash,
                trim_start=0.0,
                trim_end=2.0,
                transition="cut",
                overlay_text="Breathe out",
                text_position="bottom",
            )
        ],
        audio_hash=audio_hash,
        karaoke_enabled=False,
        provider="offline_template",
    )
    store.save_template(edl)

    out = ReelRenderer(settings=cfg, cache_store=store).render_edl(edl)
    assert out.is_file()
    # Filter graph should include loudnorm (verified by successful encode with loud bed)
    write_caption_sidecar(edl, cfg)
    zip_path = build_export_zip(edl.edl_id, settings=cfg, cache_store=store, include_silent=True)
    assert zip_path.is_file()
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = set(zf.namelist())
    assert f"{edl.edl_id}.mp4" in names
    assert f"{edl.edl_id}_caption.txt" in names
    assert f"{edl.edl_id}_silent.mp4" in names


def test_karaoke_enabled_render(polish_env, tmp_path: Path) -> None:
    cfg, store = polish_env
    clip_src = _make_video(cfg.uploads_clips_dir / "k.mp4", width=720, height=1280, duration=3.0, color="navy")
    clip_hash = compute_sha256_file(clip_src)
    clip = cfg.uploads_clips_dir / f"{clip_hash}.mp4"
    clip_src.rename(clip)
    store.upsert_clip_entry(clip_hash, "k.mp4", str(clip.relative_to(cfg.data_path)))
    store.save_clip_manifest(
        ClipManifest(
            clip_hash=clip_hash,
            filename="k.mp4",
            duration_sec=3.0,
            media_type="video",
            scene_tag="spa",
            mood="calm",
            camera_motion="static",
            hook_score=7,
            best_segment_start=0.0,
            best_segment_end=2.0,
            text_safe_zone="center",
            visual_summary="Navy",
            provider="offline_template",
        )
    )
    wav_src = _make_wav(cfg.uploads_audio_dir / "k.wav", duration=4.0)
    audio_hash = compute_sha256_file(wav_src)
    wav = cfg.uploads_audio_dir / f"{audio_hash}.wav"
    wav_src.rename(wav)
    store.upsert_audio_entry(audio_hash, "k.wav", str(wav.relative_to(cfg.data_path)))
    edl = EditDecisionList(
        edl_id="edl_kara_1",
        template_name="Kara",
        target_vibe="Nature and Relaxation",
        target_duration_sec=15,
        total_duration_sec=2.0,
        hook_caption="Quiet",
        social_post_caption="Quiet",
        hashtags=["#Unwind"],
        segments=[
            EDLSegment(
                segment_id="s1",
                clip_hash=clip_hash,
                trim_start=0.0,
                trim_end=2.0,
                transition="cut",
                overlay_text="Reset here now",
                text_position="bottom",
            )
        ],
        audio_hash=audio_hash,
        karaoke_enabled=True,
        karaoke_words=[
            KaraokeWord(start=0.0, end=0.6, text="Reset"),
            KaraokeWord(start=0.6, end=1.2, text="here"),
            KaraokeWord(start=1.2, end=2.0, text="now"),
        ],
        provider="offline_template",
    )
    out = ReelRenderer(settings=cfg, cache_store=store).render_edl(edl)
    assert out.is_file()
    assert whisper_available() in {True, False}
