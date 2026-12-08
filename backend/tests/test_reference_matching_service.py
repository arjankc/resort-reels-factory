import pytest
from pathlib import Path
from backend.config import Settings
from backend.schemas import (
    MediaAsset,
    ClipManifest,
    ReferenceStyleProfile,
    ReferenceShotProfile,
    ProfileCreativeDirection,
    ProfileTechnical,
    ProfilePacing,
    ShotMatchScore
)
from backend.services.reference_matching_service import ReferenceMatchingService

def test_score_clip_for_shot():
    # Setup dummy objects
    shot = ReferenceShotProfile(
        shot_index=0,
        start_seconds=0.0,
        end_seconds=2.0,
        duration_seconds=2.0,
        shot_type="wide",
        visual_description="A sweeping mountain view from the resort.",
        editorial_role="establishing shot",
        transition_in="cut",
        transition_out="cut",
        text_overlay=False
    )
    
    asset = MediaAsset(
        asset_id="a"*64,
        media_type="video",
        filename="mountains.mp4",
        source_id="test",
        sha256="b"*64,
        file_size_bytes=1000,
        is_favorite=True
    )
    
    manifest = ClipManifest(
        clip_hash="b"*64,
        filename="mountains.mp4",
        duration_sec=5.0,
        scene_tag="mountain_view",
        mood="peaceful",
        camera_motion="static",
        hook_score=8,
        best_segment_start=0.0,
        best_segment_end=2.0,
        text_safe_zone="center",
        visual_summary="mountain view from the resort",
        provider="gemini"
    )
    
    svc = ReferenceMatchingService(Settings())
    match = svc.score_clip_for_shot(shot, asset, manifest)
    
    # Assert
    assert match.clip_hash == "b"*64
    assert match.score > 0
    assert any("mountain_view" in r for r in match.reasons)
    assert any("Sufficient duration" in r for r in match.reasons)
    assert any("favorite" in r for r in match.reasons)
