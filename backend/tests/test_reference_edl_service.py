"""Tests for reference EDL generation service."""
import pytest
from unittest.mock import AsyncMock, patch

from backend.config import Settings
from backend.providers.base import ProviderError
from backend.schemas import (
    GenerateReferenceEDLRequest,
    ReferenceStyleProfile,
    ReferenceAssignmentProject,
    ShotAssignment,
    ClipManifest,
    AudioBeatMap,
    EditDecisionList,
    EDLSegment,
    ProfileCreativeDirection,
    ProfileTechnical,
    ProfilePacing,
    ReferenceShotProfile
)
from backend.services.reference_edl_service import ReferenceEDLService

@pytest.fixture
def mock_settings(tmp_path):
    settings = Settings(DATA_DIR=str(tmp_path / "data"))
    settings.gemini_api_key = "fake_key"
    return settings

@pytest.mark.asyncio
async def test_reference_edl_generation(mock_settings):
    # Setup mocks
    with patch("backend.services.reference_matching_service.ReferenceMatchingService.get_project") as mock_get_project, \
         patch("backend.services.reference_analysis_service.ReferenceAnalysisService.get_profile") as mock_get_profile, \
         patch("backend.services.media_library_service.MediaLibraryService.list_assets") as mock_list_assets, \
         patch("backend.cache_store.CacheStore.get_cached_clip") as mock_get_cached_clip, \
         patch("backend.cache_store.CacheStore.get_cached_audio") as mock_get_cached_audio, \
         patch("backend.providers.gemini_provider.GeminiProvider.direct_reference_reel", new_callable=AsyncMock) as mock_direct_ref:
         
        # Mock project
        project = ReferenceAssignmentProject(
            project_id="proj_123",
            profile_id="prof_123",
            name="Test Project",
            assignments=[
                ShotAssignment(shot_index=0, asset_hash="a"*64, source_start_seconds=1.0, source_end_seconds=4.0)
            ],
            audio_hash="b"*64
        )
        mock_get_project.return_value = project
        
        # Mock profile
        profile = ReferenceStyleProfile(
            profile_id="prof_123",
            reference_id="ref_123",
            name="Test Profile",
            summary="test profile summary",
            creative_direction=ProfileCreativeDirection(mood="calm", energy="low", visual_style="clean", story_structure="linear", hook_type="none", ending_type="none"),
            technical=ProfileTechnical(duration_seconds=15.0, width=1080, height=1920, frame_rate=30.0),
            pacing=ProfilePacing(average_shot_duration=3.0, minimum_shot_duration=1.0, maximum_shot_duration=5.0, cut_density="Low"),
            shot_sequence=[ReferenceShotProfile(shot_index=0, start_seconds=0.0, end_seconds=3.0, duration_seconds=3.0, shot_type="wide", visual_description="desc", editorial_role="role", transition_in="cut", transition_out="cut")]
        )
        mock_get_profile.return_value = profile
        
        mock_list_assets.return_value = []
        mock_get_cached_clip.return_value = None
        mock_get_cached_audio.return_value = AudioBeatMap(audio_hash="b"*64, filename="test.mp3", duration_sec=60.0, cut_timestamps=[3.0, 6.0], bpm=120, mood="happy")
        
        edl = EditDecisionList(
            edl_id="edl_123",
            template_name="Test Template",
            target_vibe="reference_inspired",
            target_duration_sec=15,
            total_duration_sec=15.0,
            segments=[EDLSegment(segment_id="seg1", clip_hash="a"*64, trim_start=1.0, trim_end=4.0)],
            audio_hash="b"*64,
            provider="gemini"
        )
        mock_direct_ref.return_value = edl
        
        svc = ReferenceEDLService(mock_settings)
        req = GenerateReferenceEDLRequest(
            project_id="proj_123",
            target_duration_sec=15,
            objective="test reel"
        )
        
        res = await svc.generate_edl(req)
        assert res.edl.edl_id == "edl_123"
        mock_direct_ref.assert_called_once()
        args, kwargs = mock_direct_ref.call_args
        assert kwargs["objective"] == "test reel"
        assert kwargs["target_duration"] == 15
        assert kwargs["assignments"] == project.assignments
