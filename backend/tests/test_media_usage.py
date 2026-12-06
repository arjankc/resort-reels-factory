"""Media reuse tracking: persist usage and prefer fresher clips in offline ranking."""

from __future__ import annotations

import math
import struct
import subprocess
import wave
from pathlib import Path

import pytest

from backend.audio_offline import analyze_audio_offline
from backend.cache_store import CacheStore, compute_sha256_file
from backend.config import Settings
from backend.providers.template_provider import TemplateProvider
from backend.schemas import ClipManifest, EDLSegment, EditDecisionList, MediaUsageEntry
from backend.services.media_usage import sort_key_for_diversity, usage_penalty


def _make_video(path: Path, *, width: int = 720, height: int = 1280, duration: float = 4.0, color: str = "teal") -> Path:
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


def _make_wav(path: Path, *, duration: float = 16.0, bpm: int = 120) -> Path:
    sr = 22050
    n = int(duration * sr)
    beat_interval = 60.0 / bpm
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        buf = bytearray()
        for i in range(n):
            t = i / sr
            on_beat = (t % beat_interval) < 0.05
            sample = 0.55 if on_beat else 0.08 * math.sin(2 * math.pi * 220.0 * t)
            buf.extend(struct.pack("<h", int(sample * 32767)))
        wf.writeframes(bytes(buf))
    return path


@pytest.fixture
def usage_env(tmp_path: Path):
    cfg = Settings(DATA_DIR=str(tmp_path / "data"), AI_PROVIDER="offline_template")
    cfg.ensure_data_dirs()
    store = CacheStore(cfg)
    return cfg, store


def test_usage_penalty_and_sort_key() -> None:
    fresh = MediaUsageEntry()
    heavy = MediaUsageEntry(times_rendered=3, times_planned=2)
    assert usage_penalty(fresh) == 0.0
    assert usage_penalty(heavy) > usage_penalty(fresh)
    # Equal hooks: fresher sorts higher when reverse=True
    a = sort_key_for_diversity(8, heavy)
    b = sort_key_for_diversity(8, fresh)
    assert b > a


def test_record_edl_media_usage_generate_and_render(usage_env) -> None:
    cfg, store = usage_env
    clip_hash = "a" * 64
    audio_hash = "b" * 64
    edl = EditDecisionList(
        edl_id="edl_usage_1",
        template_name="u",
        target_vibe="Cozy Slow Morning",
        target_duration_sec=15,
        total_duration_sec=2.0,
        hook_caption="Quiet mornings",
        social_post_caption="Quiet mornings here.",
        hashtags=["#Resort"],
        segments=[
            EDLSegment(
                segment_id="s1",
                clip_hash=clip_hash,
                trim_start=0.0,
                trim_end=2.0,
                transition="cut",
                overlay_text="Slow",
                text_position="center",
            )
        ],
        audio_hash=audio_hash,
        provider="offline_template",
    )
    store.record_edl_media_usage(edl, event="generate")
    planned = store.get_clip_usage(clip_hash)
    assert planned.times_planned == 1
    assert planned.times_rendered == 0
    assert planned.last_edl_id == "edl_usage_1"

    store.record_edl_media_usage(edl, event="render")
    rendered = store.get_clip_usage(clip_hash)
    assert rendered.times_rendered == 1
    assert rendered.times_planned == 1
    assert store.get_audio_usage(audio_hash).times_rendered == 1


@pytest.mark.asyncio
async def test_offline_avoids_timeline_hashes(usage_env) -> None:
    cfg, store = usage_env
    clips_meta: list[ClipManifest] = []
    for i, color in enumerate(("navy", "orange", "green")):
        src = _make_video(cfg.uploads_clips_dir / f"a{i}.mp4", color=color, duration=5.0)
        h = compute_sha256_file(src)
        final = cfg.uploads_clips_dir / f"{h}.mp4"
        src.rename(final)
        store.upsert_clip_entry(h, f"a{i}.mp4", str(final.relative_to(cfg.data_path)))
        m = ClipManifest(
            clip_hash=h,
            filename=f"a{i}.mp4",
            duration_sec=5.0,
            scene_tag="nature",
            mood="calm",
            camera_motion="static",
            hook_score=8,
            best_segment_start=0.0,
            best_segment_end=3.0,
            text_safe_zone="center",
            visual_summary=f"Clip {i}",
            provider="offline_template",
        )
        store.save_clip_manifest(m)
        clips_meta.append(m)

    wav_src = _make_wav(cfg.uploads_audio_dir / "avoid.wav", duration=12.0)
    ah = compute_sha256_file(wav_src)
    wav = cfg.uploads_audio_dir / f"{ah}.wav"
    wav_src.rename(wav)
    store.upsert_audio_entry(ah, "avoid.wav", str(wav.relative_to(cfg.data_path)))
    beat = analyze_audio_offline(wav, audio_hash=ah, filename="avoid.wav", settings=cfg)
    store.save_audio_beat_map(beat)

    provider = TemplateProvider(settings=cfg, cache_store=store)
    avoid = [clips_meta[0].clip_hash, clips_meta[1].clip_hash]
    edl = await provider.direct_reel(
        clips=clips_meta,
        audio=beat,
        vibe="Nature and Relaxation",
        target_duration=15,
        avoid_clip_hashes=avoid,
    )
    used = {s.clip_hash for s in edl.segments}
    # With a third equal-quality clip available, timeline avoid should prefer it
    assert clips_meta[2].clip_hash in used
    # Avoided clips should not dominate every slot
    assert not used.issubset(set(avoid))


@pytest.mark.asyncio
async def test_offline_provider_prefers_unused_clip(usage_env, tmp_path: Path) -> None:
    cfg, store = usage_env
    clips_meta: list[ClipManifest] = []
    for i, color in enumerate(("navy", "orange")):
        src = _make_video(cfg.uploads_clips_dir / f"c{i}.mp4", color=color, duration=5.0)
        h = compute_sha256_file(src)
        final = cfg.uploads_clips_dir / f"{h}.mp4"
        src.rename(final)
        store.upsert_clip_entry(h, f"c{i}.mp4", str(final.relative_to(cfg.data_path)))
        m = ClipManifest(
            clip_hash=h,
            filename=f"c{i}.mp4",
            duration_sec=5.0,
            scene_tag="pool" if i == 0 else "nature",
            mood="calm",
            camera_motion="static",
            hook_score=8,
            best_segment_start=0.0,
            best_segment_end=3.0,
            text_safe_zone="center",
            visual_summary=f"Clip {i}",
            provider="offline_template",
        )
        store.save_clip_manifest(m)
        clips_meta.append(m)

    wav_src = _make_wav(cfg.uploads_audio_dir / "t.wav", duration=10.0)
    ah = compute_sha256_file(wav_src)
    wav = cfg.uploads_audio_dir / f"{ah}.wav"
    wav_src.rename(wav)
    store.upsert_audio_entry(ah, "t.wav", str(wav.relative_to(cfg.data_path)))
    beat = analyze_audio_offline(wav, audio_hash=ah, filename="t.wav", settings=cfg)
    store.save_audio_beat_map(beat)

    # Mark first clip as heavily rendered so offline ranking should prefer the second
    heavy_edl = EditDecisionList(
        edl_id="edl_prior",
        template_name="prior",
        target_vibe="POV: Hidden Luxury Escape",
        target_duration_sec=15,
        total_duration_sec=2.0,
        hook_caption="Prior use",
        social_post_caption="Prior use",
        hashtags=["#x"],
        segments=[
            EDLSegment(
                segment_id="s1",
                clip_hash=clips_meta[0].clip_hash,
                trim_start=0.0,
                trim_end=2.0,
                transition="cut",
                overlay_text="Old",
                text_position="center",
            )
        ],
        audio_hash=ah,
        provider="offline_template",
    )
    for _ in range(4):
        store.record_edl_media_usage(heavy_edl, event="render")

    provider = TemplateProvider(settings=cfg, cache_store=store)
    edl = await provider.direct_reel(
        clips=clips_meta,
        audio=beat,
        vibe="Nature and Relaxation",
        target_duration=15,
    )
    used_hashes = {s.clip_hash for s in edl.segments}
    # Fresh clip should appear; heavily used clip should not dominate every slot
    assert clips_meta[1].clip_hash in used_hashes
    first_slots = [s.clip_hash for s in edl.segments[:3]]
    assert first_slots.count(clips_meta[0].clip_hash) < 3
