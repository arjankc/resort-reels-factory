import pytest
from pathlib import Path
from backend.config import Settings
from backend.services.reference_analysis_service import ReferenceAnalysisService
from backend.services.reference_service import ReferenceService
from backend.schemas import ReferenceAsset

@pytest.fixture
def temp_settings(tmp_path: Path) -> Settings:
    settings = Settings(DATA_DIR=str(tmp_path / "data"))
    settings.ensure_data_dirs()
    settings.references_assets_dir.mkdir(parents=True, exist_ok=True)
    settings.references_thumbnails_dir.mkdir(parents=True, exist_ok=True)
    settings.references_frames_dir.mkdir(parents=True, exist_ok=True)
    settings.references_analyses_dir.mkdir(parents=True, exist_ok=True)
    settings.references_profiles_dir.mkdir(parents=True, exist_ok=True)
    return settings

def test_offline_analysis(temp_settings: Settings):
    ref_svc = ReferenceService(temp_settings)
    analysis_svc = ReferenceAnalysisService(temp_settings)
    
    # Mock an asset directly into the analyses_dir
    asset = ReferenceAsset(
        reference_id="ref_offline_test",
        original_filename="offline.mp4",
        stored_filename="ref_offline_test.mp4",
        file_hash="x"*64,
        file_size=1024,
        duration_seconds=10.0,
        width=1920,
        height=1080,
        frame_rate=30.0,
        aspect_ratio=1.77,
        video_codec="h264",
        has_audio=True,
        scene_timeline=[]
    )
    meta_path = temp_settings.references_analyses_dir / f"{asset.reference_id}.json"
    meta_path.write_text(asset.model_dump_json(), encoding="utf-8")
    
    import asyncio
    profile = asyncio.run(analysis_svc.analyze_reference(asset.reference_id, provider_override="offline_template"))
    
    assert profile is not None
    assert profile.reference_id == "ref_offline_test"
    assert profile.creative_direction.mood == "Unknown" # fallback from offline template
    assert len(profile.limitations) == 1
    
    # Test fetch/list
    fetched = analysis_svc.get_profile(profile.profile_id)
    assert fetched is not None
    assert fetched.name == "offline.mp4 (Offline)"
    
    profiles = analysis_svc.list_profiles()
    assert len(profiles) == 1
