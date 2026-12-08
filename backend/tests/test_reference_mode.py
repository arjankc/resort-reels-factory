from pathlib import Path
from backend.config import Settings
from backend.cache_store import CacheStore
from backend.schemas import (
    ReferenceStyleProfile, ReferenceShotProfile, 
    ReferenceTextOverlayProfile, ProfileCreativeDirection,
    ProfileTechnical, ProfilePacing, utc_now
)

def test_reference_profile_persistence(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    cfg = Settings(DATA_DIR=str(data_dir))
    store = CacheStore(cfg)
    
    shot = ReferenceShotProfile(
        shot_index=0,
        start_seconds=0.0,
        end_seconds=2.5,
        duration_seconds=2.5,
        shot_type="wide",
        visual_description="subject center",
        editorial_role="hook",
        transition_in="cut",
        transition_out="cut"
    )
    
    profile = ReferenceStyleProfile(
        profile_id="ref_test_001",
        reference_id="ref_123",
        name="Test Reference",
        summary="A test summary",
        creative_direction=ProfileCreativeDirection(
            mood="Bright",
            energy="High",
            visual_style="Cinematic",
            story_structure="Linear",
            hook_type="Action",
            ending_type="Logo fade"
        ),
        technical=ProfileTechnical(
            duration_seconds=10.0,
            width=1080,
            height=1920,
            frame_rate=30.0
        ),
        pacing=ProfilePacing(
            average_shot_duration=2.5,
            minimum_shot_duration=1.0,
            maximum_shot_duration=3.0,
            cut_density="Medium"
        ),
        shot_sequence=[shot]
    )
    
    # Save
    store.save_reference_profile(profile)
    
    # Load
    loaded = store.get_reference_profile("ref_test_001")
    assert loaded is not None
    assert loaded.name == "Test Reference"
    assert loaded.shot_sequence[0].duration_seconds == 2.5
    
    # List
    all_profiles = store.list_reference_profiles()
    assert len(all_profiles) == 1
    assert all_profiles[0].profile_id == "ref_test_001"
