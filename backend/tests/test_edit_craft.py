"""Viral edit craft — transitions, VFX, hook-first pacing."""

from __future__ import annotations

import hashlib

from backend.schemas import AudioBeatMap, ClipManifest, EDLSegment
from backend.services.edit_craft import (
    apply_viral_cut_overrides,
    estimate_drop_index,
    opener_hook_boost,
    pick_transition_for_slot,
    pick_vfx_for_slot,
    plan_sfx_hits,
    reshape_boundaries_for_hook,
    slot_role,
)
from backend.services.edl_service import build_beat_grid
from backend.services.sfx_pack import ensure_default_sfx_pack


def _clip(seed: str, *, scene: str = "nature", hook: int = 7) -> ClipManifest:
    h = hashlib.sha256(seed.encode()).hexdigest()
    return ClipManifest(
        clip_hash=h,
        filename=f"{seed}.mp4",
        duration_sec=8.0,
        scene_tag=scene,
        mood="serene",
        camera_motion="static",
        hook_score=hook,
        best_segment_start=0.0,
        best_segment_end=3.0,
        text_safe_zone="center",
        visual_summary=f"{scene} shot",
        analyzed=True,
        provider="offline_template",
    )


def test_opener_always_hard_cut() -> None:
    assert pick_transition_for_slot(0, 6, pacing="slow_relaxed") == "cut"
    assert pick_transition_for_slot(0, 6, pacing="fast_montage") == "cut"


def test_no_stacked_overlaps() -> None:
    mid = pick_transition_for_slot(
        2,
        6,
        pacing="medium_cinematic",
        prev_transition="fade",
        recipe=["fade", "slide", "wipe"],
    )
    assert mid == "cut"


def test_drop_gets_showcase_and_flash() -> None:
    tr = pick_transition_for_slot(3, 7, pacing="fast_montage", drop_idx=3, recipe=["cut", "wipe", "zoom_in"])
    assert tr in {"wipe", "circleopen", "zoom_in", "slide"}
    assert pick_vfx_for_slot(3, role="drop", pacing="fast_montage", clip=_clip("x")) == "flash"
    assert pick_vfx_for_slot(0, role="opener", pacing="fast_montage", clip=_clip("y")) == "none"


def test_warm_grade_on_amenity_proof() -> None:
    food = _clip("plate", scene="food")
    assert pick_vfx_for_slot(2, role="proof", pacing="medium_warm", clip=food) == "warm_grade"


def test_reshape_forces_short_opener_and_close() -> None:
    # Sluggish first cut at 4s should pull earlier for medium pacing
    out = reshape_boundaries_for_hook([4.0, 8.0, 12.0, 15.0], 15.0, "medium_cinematic", bpm=120)
    assert out[0] <= 2.0
    assert out[-1] == 15.0
    assert out[-1] - out[-2] >= 2.0


def test_build_beat_grid_hook_reshape() -> None:
    audio = AudioBeatMap(
        audio_hash="a" * 64,
        filename="bed.mp3",
        duration_sec=30.0,
        bpm=136.0,
        mood="upbeat",
        beat_timestamps=[round(i * 0.441, 3) for i in range(60) if i * 0.441 <= 29.5],
        cut_timestamps=[round(i * 1.764, 3) for i in range(16) if i * 1.764 <= 29.5],
        drop_timestamp=8.0,
        provider="offline_template",
    )
    grid = build_beat_grid(audio, 15, "medium_cinematic", audio_start_sec=0.0)
    assert grid[-1] == 15.0
    assert grid[0] <= 2.2
    assert estimate_drop_index(grid, 8.0, 0.0) not in (None, 0)


def test_opener_hook_boost_dominates() -> None:
    assert opener_hook_boost(9, 0, None) > opener_hook_boost(9, 3, None)
    assert slot_role(0, 5) == "opener"
    assert slot_role(4, 5) == "close"


def test_viral_cut_overrides_force_fast_montage() -> None:
    cfg = apply_viral_cut_overrides(
        {"pacing": "slow_relaxed", "template_name": "Day", "overlays": ["Hi"], "guidance": "calm"}
    )
    assert cfg["pacing"] == "fast_montage"
    assert cfg["viral_cut"] is True
    assert cfg["max_seg_sec"] <= 2.7
    assert "Viral cut" in cfg["guidance"]


def test_fast_montage_beat_grid_is_dense() -> None:
    audio = AudioBeatMap(
        audio_hash="b" * 64,
        filename="bed.mp3",
        duration_sec=30.0,
        bpm=140.0,
        mood="upbeat",
        beat_timestamps=[round(i * 0.429, 3) for i in range(70) if i * 0.429 <= 29.5],
        cut_timestamps=[round(i * 0.857, 3) for i in range(35) if i * 0.857 <= 29.5],
        drop_timestamp=7.5,
        provider="offline_template",
    )
    viral = build_beat_grid(audio, 15, "fast_montage", audio_start_sec=0.0)
    calm = build_beat_grid(audio, 15, "slow_relaxed", audio_start_sec=0.0)
    assert len(viral) >= len(calm)
    assert viral[0] <= 1.6
    assert viral[-1] == 15.0
    assert len(viral) <= 12  # avoid micro-cut spam on 15s viral cuts


def test_plan_sfx_hits_on_viral_cuts() -> None:
    h = "c" * 64
    segs = [
        EDLSegment(segment_id="s1", clip_hash=h, trim_start=0.0, trim_end=1.0, transition="cut", vfx="none"),
        EDLSegment(segment_id="s2", clip_hash=h, trim_start=0.0, trim_end=1.2, transition="cut", vfx="none"),
        EDLSegment(segment_id="s3", clip_hash=h, trim_start=0.0, trim_end=1.5, transition="wipe", vfx="flash"),
        EDLSegment(segment_id="s4", clip_hash=h, trim_start=0.0, trim_end=2.0, transition="cut", vfx="none"),
    ]
    hits = plan_sfx_hits(segs, pacing="fast_montage", drop_idx=2, viral_cut=True)
    assert hits
    kinds = {x.kind for x in hits}
    assert "impact" in kinds
    assert ensure_default_sfx_pack()["whoosh"].is_file()
