from pathlib import Path
from backend.config import Settings
from backend.schemas import ReferenceAsset
from backend.services.reference_service import ReferenceService
from fastapi.testclient import TestClient
from backend.main import app

def test_reference_asset_schema() -> None:
    asset = ReferenceAsset(
        reference_id="ref_test_01",
        original_filename="test.mp4",
        stored_filename="ref_test_01.mp4",
        file_hash="a" * 64,
        file_size=1024,
        duration_seconds=5.0,
        width=1080,
        height=1920,
        frame_rate=30.0,
        aspect_ratio=1080/1920,
        video_codec="h264",
        has_audio=True
    )
    assert asset.reference_id == "ref_test_01"
    assert asset.scene_timeline == []

# Will run integration test for API next.

import shutil
from pathlib import Path
import subprocess
import pytest
from backend.config import Settings
from backend.services.reference_service import ReferenceService
from backend.media_utils import MediaValidationError
from backend.schemas import ReferenceAsset

@pytest.fixture
def temp_settings(tmp_path: Path) -> Settings:
    settings = Settings(DATA_DIR=str(tmp_path / "data"))
    settings.ensure_data_dirs()
    # ensure reference dirs
    settings.references_assets_dir.mkdir(parents=True, exist_ok=True)
    settings.references_thumbnails_dir.mkdir(parents=True, exist_ok=True)
    settings.references_frames_dir.mkdir(parents=True, exist_ok=True)
    settings.references_analyses_dir.mkdir(parents=True, exist_ok=True)
    settings.references_profiles_dir.mkdir(parents=True, exist_ok=True)
    return settings

@pytest.fixture
def dummy_video(tmp_path: Path) -> Path:
    out = tmp_path / "dummy.mp4"
    # Create a 2-second red video
    subprocess.run([
        "ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=red:s=640x360:d=2",
        "-c:v", "libx264", "-tune", "stillimage", "-pix_fmt", "yuv420p",
        str(out)
    ], check=True, capture_output=True)
    return out

@pytest.fixture
def corrupt_video(tmp_path: Path) -> Path:
    out = tmp_path / "corrupt.mp4"
    out.write_text("not a video")
    return out

def test_import_and_delete_reference(temp_settings: Settings, dummy_video: Path):
    svc = ReferenceService(temp_settings)
    
    # Import
    asset = svc.import_reference_video(dummy_video, "dummy.mp4")
    
    assert asset.original_filename == "dummy.mp4"
    assert asset.analysis_status == "complete"
    assert asset.duration_seconds > 0
    assert asset.width == 640
    assert asset.height == 360
    assert len(asset.scene_timeline) >= 1
    assert len(asset.extracted_frames) >= 1
    
    # List
    refs = svc.list_references()
    assert len(refs) == 1
    assert refs[0].reference_id == asset.reference_id
    
    # Get
    fetched = svc.get_reference(asset.reference_id)
    assert fetched is not None
    assert fetched.file_hash == asset.file_hash
    
    # Duplicate detection
    asset2 = svc.import_reference_video(dummy_video, "dummy.mp4")
    assert asset2.reference_id == asset.reference_id # Should return the same one
    
    # Deletion
    assert svc.delete_reference(asset.reference_id) is True
    assert svc.get_reference(asset.reference_id) is None
    assert len(svc.list_references()) == 0

    # Ensure files are deleted
    assert not (temp_settings.references_assets_dir / asset.stored_filename).exists()
    assert not (temp_settings.references_analyses_dir / f"{asset.reference_id}.json").exists()
    assert not (temp_settings.references_frames_dir / asset.reference_id).exists()

def test_import_corrupt_video(temp_settings: Settings, corrupt_video: Path):
    svc = ReferenceService(temp_settings)
    with pytest.raises(MediaValidationError):
        svc.import_reference_video(corrupt_video, "corrupt.mp4")
