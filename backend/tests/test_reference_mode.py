from pathlib import Path
from backend.config import Settings
from backend.cache_store import CacheStore
from backend.schemas import ReferenceStyleProfile, ReferenceShotProfile, ReferenceTextOverlayProfile, utc_now

def test_reference_profile_persistence(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    cfg = Settings(DATA_DIR=str(data_dir))
    store = CacheStore(cfg)
    
    shot = ReferenceShotProfile(
        shot_index=0,
        start_time_sec=0.0,
        duration_sec=2.5,
        shot_type="wide",
        camera_movement="static",
        transition_in="cut",
        visual_composition="subject center",
        purpose="hook"
    )
    
    profile = ReferenceStyleProfile(
        profile_id="ref_test_001",
        name="Test Reference",
        original_video_hash="a"*64,
        duration_sec=10.0,
        aspect_ratio=0.5625,
        creative_direction="Fast paced fun",
        intended_audience="Everyone",
        pacing="Fast",
        color_and_mood="Bright",
        music_characteristics="Upbeat electronic",
        beat_and_cut_alignment="On beat",
        hook_structure="Start with action",
        story_progression="Linear",
        closing_sequence="Logo fade",
        call_to_action_treatment="Text at bottom",
        shots=[shot],
        text_overlays=[]
    )
    
    # Save
    store.save_reference_profile(profile)
    
    # Load
    loaded = store.get_reference_profile("ref_test_001")
    assert loaded is not None
    assert loaded.name == "Test Reference"
    assert loaded.shots[0].duration_sec == 2.5
    
    # List
    all_profiles = store.list_reference_profiles()
    assert len(all_profiles) == 1
    assert all_profiles[0].profile_id == "ref_test_001"