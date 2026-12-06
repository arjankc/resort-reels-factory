"""Phase 1 foundational tests: schemas, hashing, cache store, and provider registry."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.cache_store import CacheStore, compute_sha256_file, validate_safe_id, validate_sha256
from backend.config import Settings
from backend.providers import get_provider
from backend.schemas import (
    AudioBeatMap,
    ClipAnalysisDraft,
    ClipManifest,
    EDLSegment,
    EditDecisionList,
    calculate_edl_duration,
)


@pytest.fixture
def temp_store(tmp_path: Path) -> CacheStore:
    settings = Settings(
        DATA_DIR=str(tmp_path / "data"),
        CACHE_SCHEMA_VERSION=1,
        ANALYSIS_VERSION=1,
        AI_PROVIDER="offline_template",
    )
    return CacheStore(settings)


def _sample_hash(seed: str) -> str:
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()


def test_sha256_streaming_hash(tmp_path: Path) -> None:
    payload = b"resort-pool-footage-" * 100_000
    f = tmp_path / "sample.mp4"
    f.write_bytes(payload)
    expected = hashlib.sha256(payload).hexdigest()
    assert compute_sha256_file(f, chunk_size=4096) == expected


def test_strict_schema_forbids_extra_fields() -> None:
    with pytest.raises(ValidationError):
        ClipAnalysisDraft(
            scene_tag="pool",
            mood="serene",
            camera_motion="pan",
            hook_score=8,
            best_segment_start=0.5,
            best_segment_end=4.0,
            text_safe_zone="top",
            visual_summary="Poolside deck in morning sun.",
            unexpected_field="reject_me",
        )


def test_clip_manifest_segment_validation() -> None:
    h = _sample_hash("clip1")
    with pytest.raises(ValidationError):
        ClipManifest(
            clip_hash=h,
            filename="pool.mp4",
            duration_sec=8.0,
            scene_tag="pool",
            mood="serene",
            camera_motion="pan",
            hook_score=8,
            best_segment_start=5.0,
            best_segment_end=3.0,  # invalid
            text_safe_zone="top",
            visual_summary="Pool deck.",
            provider="gemini",
        )
    with pytest.raises(ValidationError):
        ClipManifest(
            clip_hash=h,
            filename="pool.mp4",
            duration_sec=8.0,
            scene_tag="pool",
            mood="serene",
            camera_motion="pan",
            hook_score=11,  # out of range
            best_segment_start=0.0,
            best_segment_end=3.0,
            text_safe_zone="top",
            visual_summary="Pool deck.",
            provider="gemini",
        )


def test_audio_beat_map_timestamp_validation() -> None:
    h = _sample_hash("audio1")
    with pytest.raises(ValidationError):
        AudioBeatMap(
            audio_hash=h,
            filename="track.mp3",
            duration_sec=20.0,
            bpm=120.0,
            mood="upbeat",
            beat_timestamps=[0.5, 1.5, 1.0],  # out of order
            cut_timestamps=[0.5, 2.5],
            drop_timestamp=8.0,
        )
    with pytest.raises(ValidationError):
        AudioBeatMap(
            audio_hash=h,
            filename="track.mp3",
            duration_sec=20.0,
            bpm=120.0,
            mood="upbeat",
            beat_timestamps=[0.5, 21.0],  # exceeds duration
            cut_timestamps=[0.5],
            drop_timestamp=None,
        )


def test_edl_duration_calculation_with_fade_overlap() -> None:
    h1 = _sample_hash("c1")
    h2 = _sample_hash("c2")
    ah = _sample_hash("a1")
    segments = [
        EDLSegment(segment_id="s1", clip_hash=h1, trim_start=0.0, trim_end=5.0, transition="fade"),
        EDLSegment(segment_id="s2", clip_hash=h2, trim_start=1.0, trim_end=6.0, transition="fade"),
        EDLSegment(segment_id="s3", clip_hash=h1, trim_start=0.0, trim_end=5.25, transition="cut"),
    ]
    # Segment 0 ignores incoming transition -> 5.0
    # Segment 1 has fade -> 5.0 - 0.25 = 4.75
    # Segment 2 has cut -> 5.25
    # Total = 15.0
    assert calculate_edl_duration(segments) == 15.0

    edl = EditDecisionList(
        edl_id="edl_test_1",
        template_name="Luxury Escape",
        target_vibe="POV: Hidden Luxury Escape",
        target_duration_sec=15,
        total_duration_sec=999.0,  # should be overridden/reconciled by server validator
        hook_caption="Hidden retreat",
        social_post_caption="Quiet mornings by the water.",
        hashtags=["resort", "#luxuryescape", "resort"],
        segments=segments,
        audio_hash=ah,
        provider="offline_template",
    )
    assert edl.total_duration_sec == 15.0
    assert edl.hashtags == ["#resort", "#luxuryescape"]


def test_edl_duration_fadeblack_and_circleopen_overlap() -> None:
    h1 = _sample_hash("fb1")
    h2 = _sample_hash("fb2")
    segments = [
        EDLSegment(segment_id="s1", clip_hash=h1, trim_start=0.0, trim_end=4.0, transition="cut"),
        EDLSegment(
            segment_id="s2",
            clip_hash=h2,
            trim_start=0.0,
            trim_end=4.0,
            transition="fadeblack",
            vfx="warm_grade",
        ),
        EDLSegment(
            segment_id="s3",
            clip_hash=h1,
            trim_start=0.0,
            trim_end=3.0,
            transition="circleopen",
            vfx="flash",
        ),
    ]
    # 4.0 + (4.0 - 0.25) + (3.0 - 0.35) = 10.4
    assert calculate_edl_duration(segments) == 10.4


def test_cache_store_hit_filename_override_and_version_archive(temp_store: CacheStore) -> None:
    h = _sample_hash("clip_dup")
    manifest = ClipManifest(
        clip_hash=h,
        filename="original_name.mp4",
        duration_sec=10.0,
        scene_tag="pool",
        mood="calm",
        camera_motion="static",
        hook_score=9,
        best_segment_start=1.0,
        best_segment_end=6.0,
        text_safe_zone="bottom",
        visual_summary="Sunlight shimmering across water.",
        provider="gemini",
        model="gemini-4-hydrogen",
    )
    temp_store.save_clip_manifest(manifest)

    # Same hash uploaded later with new filename
    hit = temp_store.get_cached_clip(h, current_filename="renamed_upload.mp4")
    assert hit is not None
    assert hit.clip_hash == h
    assert hit.filename == "renamed_upload.mp4"

    # Version mismatch should trigger miss & preserve old file in archive when overwritten
    v2_settings = Settings(
        DATA_DIR=str(temp_store.settings.data_path),
        CACHE_SCHEMA_VERSION=2,
        ANALYSIS_VERSION=1,
    )
    v2_store = CacheStore(v2_settings)
    assert v2_store.get_cached_clip(h) is None

    v2_manifest = manifest.model_copy(update={"schema_version": 2, "filename": "v2.mp4"})
    v2_store.save_clip_manifest(v2_manifest, archive_old=True)
    archived = list(v2_settings.cache_archive_dir.glob(f"clip_{h}_s1_a1_*.json"))
    assert len(archived) == 1
    assert json.loads(archived[0].read_text(encoding="utf-8"))["schema_version"] == 1


def test_safe_identifier_validation() -> None:
    h = _sample_hash("ok")
    assert validate_sha256(h) == h
    assert validate_safe_id("edl_2026_abc-1") == "edl_2026_abc-1"
    with pytest.raises(ValueError):
        validate_sha256("../etc/passwd")
    with pytest.raises(ValueError):
        validate_safe_id("../../secret")


def test_provider_registry(temp_store: CacheStore) -> None:
    assert get_provider("gemini", settings=temp_store.settings, cache_store=temp_store).provider_id == "gemini"
    assert get_provider("ollama", settings=temp_store.settings, cache_store=temp_store).provider_id == "ollama"
    assert (
        get_provider("offline_template", settings=temp_store.settings, cache_store=temp_store).provider_id
        == "offline_template"
    )
