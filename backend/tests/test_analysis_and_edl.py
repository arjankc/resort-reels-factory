"""Phase 2 & 3 tests: media probing, audio beat detection, caching, and EDL providers."""

from __future__ import annotations

import io
import math
import struct
import subprocess
import wave
from pathlib import Path

import pytest
from starlette.datastructures import UploadFile

from backend.audio_offline import analyze_audio_offline
from backend.cache_store import CacheStore
from backend.config import Settings
from backend.media_utils import (
    MediaValidationError,
    extract_keyframes,
    extract_thumbnail,
    probe_audio,
    probe_image,
    probe_video,
)
from backend.providers import get_provider
from backend.providers.base import ProviderError
from backend.schemas import AudioBeatMap, ClipManifest, EditDecisionList, ManualTagRequest
from backend.services.asset_service import AssetService


def _make_synthetic_video(path: Path, *, duration: float = 5.0, width: int = 1280, height: int = 720, color: str = "teal") -> Path:
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c={color}:s={width}x{height}:r=30:d={duration}",
        "-vf",
        "drawbox=x=100:y=100:w=200:h=120:color=white@0.8:t=fill",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, shell=False)
    assert proc.returncode == 0, f"FFmpeg fixture failed: {proc.stderr}"
    return path


def _make_synthetic_image(path: Path, *, width: int = 1280, height: int = 720, color: str = "coral") -> Path:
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
    assert proc.returncode == 0, f"FFmpeg image fixture failed: {proc.stderr}"
    return path


def _make_beat_wav(path: Path, *, duration: float = 16.0, bpm: int = 120, silent: bool = False) -> Path:
    sr = 22050
    n_samples = int(duration * sr)
    beat_interval = 60.0 / bpm
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray()
        for i in range(n_samples):
            t = i / sr
            if silent:
                sample = 0.0
            else:
                beat_phase = t % beat_interval
                # Sharp percussive pulse every beat + louder drop after 8s
                amp = 0.85 if t >= 8.0 else 0.40
                env = math.exp(-beat_phase * 28.0)
                sample = amp * env * math.sin(2 * math.pi * 110.0 * t)
            val = max(-32767, min(32767, int(sample * 32767)))
            frames.extend(struct.pack("<h", val))
        wf.writeframes(bytes(frames))
    return path


@pytest.fixture
def isolated_settings(tmp_path: Path) -> Settings:
    cfg = Settings(
        DATA_DIR=str(tmp_path / "data"),
        AI_PROVIDER="offline_template",
        GEMINI_API_KEY="",
        OLLAMA_BASE_URL="http://127.0.0.1:59999",  # unreachable port for offline tests
    )
    cfg.ensure_data_dirs()
    return cfg


def test_media_probe_thumbnail_and_keyframes(tmp_path: Path, isolated_settings: Settings) -> None:
    vid = _make_synthetic_video(tmp_path / "clip.mp4", duration=4.0, width=1280, height=720)
    info = probe_video(vid, isolated_settings)
    assert info.width == 1280
    assert info.height == 720
    assert 3.8 <= info.duration_sec <= 4.2

    thumb = extract_thumbnail(vid, tmp_path / "thumb.jpg", info.duration_sec, isolated_settings)
    assert thumb.exists() and thumb.stat().st_size > 0

    frames = extract_keyframes(vid, tmp_path / "kf", info.duration_sec, isolated_settings)
    assert len(frames) == 3

    bad_file = tmp_path / "not_a_video.mp4"
    bad_file.write_text("definitely not an mp4", encoding="utf-8")
    with pytest.raises(MediaValidationError):
        probe_video(bad_file, isolated_settings)


def test_audio_offline_beats_and_silent_guard(tmp_path: Path, isolated_settings: Settings) -> None:
    wav = _make_beat_wav(tmp_path / "beats.wav", duration=16.0, bpm=120)
    audio_info = probe_audio(wav, isolated_settings)
    assert 15.8 <= audio_info.duration_sec <= 16.2

    beat_map = analyze_audio_offline(wav, "a" * 64, "beats.wav", settings=isolated_settings)
    assert isinstance(beat_map, AudioBeatMap)
    assert beat_map.bpm is not None and 95.0 <= beat_map.bpm <= 145.0
    assert len(beat_map.beat_timestamps) >= 8
    assert len(beat_map.cut_timestamps) >= 3
    assert beat_map.beat_timestamps == sorted(beat_map.beat_timestamps)
    assert beat_map.cut_timestamps == sorted(beat_map.cut_timestamps)

    silent_wav = _make_beat_wav(tmp_path / "silent.wav", duration=5.0, silent=True)
    silent_map = analyze_audio_offline(silent_wav, "b" * 64, "silent.wav", settings=isolated_settings)
    assert silent_map.bpm is None
    assert silent_map.beat_timestamps == []
    assert silent_map.cut_timestamps == []
    assert silent_map.warnings


@pytest.mark.asyncio
async def test_critical_cache_dedup_and_filename_update(tmp_path: Path, isolated_settings: Settings) -> None:
    from backend.services.asset_service import AssetService

    vid = _make_synthetic_video(tmp_path / "pool_day.mp4", duration=4.5)
    raw_bytes = vid.read_bytes()

    store = CacheStore(isolated_settings)
    service = AssetService(settings=isolated_settings, cache_store=store)

    # First upload (offline mode creates unanalyzed manifest; then user tags it)
    up1 = UploadFile(file=io.BytesIO(raw_bytes), filename="pool_day_v1.mp4")
    res1 = await service.process_clip_upload(up1)
    assert res1.cache_hit is False
    assert res1.manifest.filename == "pool_day_v1.mp4"
    assert res1.manifest.analyzed is False

    # Manually tag it so it's cached as tagged
    tagged = service.apply_manual_tags(
        res1.manifest.clip_hash,
        ManualTagRequest(
            scene_tag="pool",
            mood="serene",
            camera_motion="static",
            hook_score=8,
            best_segment_start=0.0,
            best_segment_end=3.5,
            text_safe_zone="bottom",
            visual_summary="Teal resort pool preview.",
        ),
    )
    assert tagged.manually_tagged is True

    # Upload exact same bytes with a different filename -> MUST be cache hit & show new filename
    up2 = UploadFile(file=io.BytesIO(raw_bytes), filename="resort_hero_final.mp4")
    res2 = await service.process_clip_upload(up2)
    assert res2.cache_hit is True
    assert res2.manifest.clip_hash == res1.manifest.clip_hash
    assert res2.manifest.filename == "resort_hero_final.mp4"
    assert res2.manifest.scene_tag == "pool"

    stats = store.get_usage_stats()
    assert stats.cache_hits >= 1
    assert stats.gemini_model_requests == 0
    assert stats.ollama_requests == 0


@pytest.mark.asyncio
async def test_image_upload_caching_and_manifest(
    tmp_path: Path,
    isolated_settings: Settings,
) -> None:
    store = CacheStore(isolated_settings)
    service = AssetService(settings=isolated_settings, cache_store=store)

    img_file = _make_synthetic_image(tmp_path / "resort_sunset.jpg", width=1920, height=1080, color="orange")
    raw_bytes = img_file.read_bytes()

    # Upload image in Offline Template Mode
    up1 = UploadFile(file=io.BytesIO(raw_bytes), filename="resort_sunset.jpg")
    res1 = await service.process_clip_upload(up1)

    assert res1.cache_hit is False
    assert res1.manifest.media_type == "image"
    assert res1.manifest.duration_sec == 10.0
    assert res1.manifest.width == 1920
    assert res1.manifest.height == 1080
    assert res1.manifest.filename == "resort_sunset.jpg"

    # Re-upload same image under another name -> cache hit
    up2 = UploadFile(file=io.BytesIO(raw_bytes), filename="sunset_hero.jpg")
    res2 = await service.process_clip_upload(up2)

    assert res2.cache_hit is True
    assert res2.manifest.clip_hash == res1.manifest.clip_hash
    assert res2.manifest.media_type == "image"
    assert res2.manifest.filename == "sunset_hero.jpg"
    assert res2.manifest.duration_sec == 10.0


@pytest.mark.asyncio
async def test_offline_template_mode_zero_network_and_remapping(
    tmp_path: Path,
    isolated_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Block any accidental httpx network request during offline mode
    async def fail_network(*args, **kwargs):
        raise AssertionError("Network request attempted in offline_template mode!")

    import httpx

    monkeypatch.setattr(httpx.AsyncClient, "post", fail_network)
    monkeypatch.setattr(httpx.AsyncClient, "get", fail_network)

    store = CacheStore(isolated_settings)
    provider = get_provider("offline_template", settings=isolated_settings, cache_store=store)

    wav = _make_beat_wav(tmp_path / "song.wav", duration=18.0, bpm=120)
    beat_map = await provider.analyze_audio(wav, "c" * 64, "song.wav")

    clips = [
        ClipManifest(
            clip_hash=f"{i}" * 64,
            filename=f"clip_{i}.mp4",
            duration_sec=8.0,
            scene_tag=tag,
            mood="warm",
            camera_motion="pan",
            hook_score=6 + i,
            best_segment_start=0.5,
            best_segment_end=5.0,
            text_safe_zone="bottom",
            visual_summary=f"Scenic {tag} view.",
            provider="offline_template",
        )
        for i, tag in enumerate(["pool", "mountain_view", "sunset"], start=1)
    ]

    edl_15 = await provider.direct_reel(clips, beat_map, "Fast Beat-Drop Montage", 15)
    assert isinstance(edl_15, EditDecisionList)
    assert 14.0 <= edl_15.total_duration_sec <= 16.0
    for idx in range(1, len(edl_15.segments)):
        assert edl_15.segments[idx].clip_hash != edl_15.segments[idx - 1].clip_hash

    # Save as template & remap onto a completely new set of clip hashes
    saved = edl_15.model_copy(update={"is_saved_template": True, "template_name": "My Saved Beat Recipe"})
    store.save_template(saved)

    new_clips = [
        ClipManifest(
            clip_hash=f"{i + 4}" * 64,
            filename=f"new_clip_{i}.mp4",
            duration_sec=9.0,
            scene_tag=tag,
            mood="calm",
            camera_motion="static",
            hook_score=8,
            best_segment_start=0.0,
            best_segment_end=4.5,
            text_safe_zone="top",
            visual_summary=f"New {tag} clip.",
            provider="offline_template",
        )
        for i, tag in enumerate(["pool", "nature", "architecture"], start=1)
    ]

    edl_remapped = await provider.direct_reel(
        new_clips,
        beat_map,
        "Fast Beat-Drop Montage",
        15,
        template_id=saved.edl_id,
    )
    new_hashes = {c.clip_hash for c in new_clips}
    assert all(seg.clip_hash in new_hashes for seg in edl_remapped.segments)
    assert any("Remapped" in note for note in edl_remapped.notes)

    # Also verify 30s generation and missing-food note
    edl_30 = await provider.direct_reel(new_clips, beat_map, "Food and Sunset Highlights", 30)
    assert 29.0 <= edl_30.total_duration_sec <= 31.0
    assert any("No food" in note for note in edl_30.notes)


@pytest.mark.asyncio
async def test_ollama_reports_unavailable_cleanly(isolated_settings: Settings) -> None:
    provider = get_provider("ollama", settings=isolated_settings)
    health = await provider.health_check()
    assert health.available is False
    assert "not reachable" in health.message.lower()

    with pytest.raises(ProviderError) as exc_info:
        await provider.analyze_clip(Path("missing.mp4"), "1" * 64, "missing.mp4", 5.0)
    assert exc_info.value.provider == "ollama"
