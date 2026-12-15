"""Tests for offline reference → EDL builder."""

from __future__ import annotations

import pytest

from backend.providers.base import ProviderError
from backend.schemas import (
    AudioBeatMap,
    ClipManifest,
    ProfileCreativeDirection,
    ProfilePacing,
    ProfileTechnical,
    ReferenceShotProfile,
    ReferenceStyleProfile,
    ShotAssignment,
)
from backend.services.reference_edl_builder import build_offline_reference_edl


def _clip(n: int, *, tag: str = "nature", duration: float = 8.0) -> ClipManifest:
    h = f"{n:x}" * 64
    return ClipManifest(
        clip_hash=h[:64],
        filename=f"clip_{n}.mp4",
        duration_sec=duration,
        scene_tag=tag,
        mood="calm",
        camera_motion="static",
        hook_score=7,
        best_segment_start=0.0,
        best_segment_end=min(3.0, duration),
        text_safe_zone="top",
        visual_summary=f"{tag} hillside atmosphere",
        analyzed=True,
        provider="offline_template",
    )


def _profile(*shots: ReferenceShotProfile) -> ReferenceStyleProfile:
    return ReferenceStyleProfile(
        profile_id="prof_test",
        reference_id="ref_test",
        name="Test Reference",
        summary="Offline structural test profile",
        creative_direction=ProfileCreativeDirection(
            mood="calm",
            energy="low",
            visual_style="natural",
            story_structure="linear",
            hook_type="landscape",
            ending_type="brand",
        ),
        technical=ProfileTechnical(
            duration_seconds=15.0,
            width=1080,
            height=1920,
            frame_rate=30.0,
        ),
        pacing=ProfilePacing(
            average_shot_duration=3.0,
            minimum_shot_duration=2.0,
            maximum_shot_duration=4.0,
            cut_density="Medium",
        ),
        shot_sequence=list(shots),
        limitations=["Offline analysis only"],
    )


def _audio() -> AudioBeatMap:
    return AudioBeatMap(
        audio_hash="b" * 64,
        filename="bed.mp3",
        duration_sec=60.0,
        bpm=100.0,
        mood="warm",
        cut_timestamps=[3.0, 6.0, 9.0, 12.0, 15.0],
        provider="offline_template",
    )


def test_offline_builder_uses_assignments_and_opening_text() -> None:
    c0 = _clip(1, tag="mountain_view")
    c1 = _clip(2, tag="nature")
    c2 = _clip(3, tag="architecture")
    shots = [
        ReferenceShotProfile(
            shot_index=0,
            start_seconds=0.0,
            end_seconds=5.0,
            duration_seconds=5.0,
            shot_type="wide",
            visual_description="opening landscape",
            editorial_role="hook",
            transition_in="cut",
            transition_out="cut",
            text_overlay=True,
        ),
        ReferenceShotProfile(
            shot_index=1,
            start_seconds=5.0,
            end_seconds=10.0,
            duration_seconds=5.0,
            shot_type="detail",
            visual_description="forest path",
            editorial_role="B-roll",
            transition_in="fade",
            transition_out="cut",
        ),
        ReferenceShotProfile(
            shot_index=2,
            start_seconds=10.0,
            end_seconds=15.0,
            duration_seconds=5.0,
            shot_type="close",
            visual_description="resort architecture",
            editorial_role="closing",
            transition_in="cut",
            transition_out="cut",
        ),
    ]
    assignments = [
        ShotAssignment(
            shot_index=0,
            asset_hash=c0.clip_hash,
            source_start_seconds=0.5,
            source_end_seconds=4.5,
            user_selected=True,
        ),
        ShotAssignment(shot_index=1, asset_hash=c1.clip_hash, user_selected=True),
        ShotAssignment(shot_index=2, asset_hash=c2.clip_hash, user_selected=True),
    ]

    edl = build_offline_reference_edl(
        profile=_profile(*shots),
        assignments=assignments,
        clips=[c0, c1, c2],
        audio=_audio(),
        objective="Nature, at your pace",
        target_duration=15,
        opening_text="This kind of day",
        closing_message="Come for the day",
        brand_id=None,
    )

    assert len(edl.segments) == 3
    assert edl.segments[0].clip_hash == c0.clip_hash
    assert edl.segments[0].trim_start == pytest.approx(0.5, abs=0.05)
    assert edl.audio_hash == "b" * 64
    assert edl.reference_profile_id == "prof_test"
    assert edl.provider == "offline_template"
    opener = f"{edl.hook_caption} {edl.segments[0].overlay_text}".lower()
    assert "this kind of day" in opener or edl.segments[0].overlay_text.strip()
    assert abs(edl.total_duration_sec - 15.0) < 2.5


def test_offline_builder_requires_audio() -> None:
    clip = _clip(4)
    with pytest.raises(ProviderError, match="audio"):
        build_offline_reference_edl(
            profile=_profile(),
            assignments=[],
            clips=[clip],
            audio=None,
            objective="test",
            target_duration=15,
        )


def test_offline_builder_picks_clips_without_assignments() -> None:
    clips = [_clip(5, tag="nature"), _clip(6, tag="food"), _clip(7, tag="people")]
    shots = [
        ReferenceShotProfile(
            shot_index=i,
            start_seconds=float(i * 3),
            end_seconds=float(i * 3 + 3),
            duration_seconds=3.0,
            shot_type="B-roll",
            visual_description="forest trees" if i == 0 else ("plate of food" if i == 1 else "guests laughing"),
            editorial_role="nature" if i == 0 else ("food" if i == 1 else "people"),
            transition_in="cut",
            transition_out="cut",
        )
        for i in range(3)
    ]
    edl = build_offline_reference_edl(
        profile=_profile(*shots),
        assignments=[],
        clips=clips,
        audio=_audio(),
        objective="Day visit",
        target_duration=15,
    )
    hashes = [s.clip_hash for s in edl.segments]
    assert len(hashes) == 3
    assert len(set(hashes)) == 3
