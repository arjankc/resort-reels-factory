"""Tests for reference EDL generation service."""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.config import Settings
from backend.providers.base import ProviderError
from backend.schemas import (
    AudioBeatMap,
    EditDecisionList,
    EDLSegment,
    GenerateReferenceEDLRequest,
    ProfileCreativeDirection,
    ProfilePacing,
    ProfileTechnical,
    ReferenceAssignmentProject,
    ReferenceShotProfile,
    ReferenceStyleProfile,
    ShotAssignment,
)
from backend.services.reference_edl_service import ReferenceEDLService


@pytest.fixture
def mock_settings(tmp_path):
    settings = Settings(DATA_DIR=str(tmp_path / "data"))
    settings.ai_provider = "offline_template"
    return settings


def _edl() -> EditDecisionList:
    return EditDecisionList(
        edl_id="edl_123",
        template_name="Test Template",
        target_vibe="reference_inspired",
        target_duration_sec=15,
        total_duration_sec=15.0,
        segments=[
            EDLSegment(
                segment_id="seg1",
                clip_hash="a" * 64,
                trim_start=1.0,
                trim_end=4.0,
            )
        ],
        audio_hash="b" * 64,
        provider="offline_template",
    )


@pytest.mark.asyncio
async def test_reference_edl_generation(mock_settings):
    with (
        patch("backend.services.reference_matching_service.ReferenceMatchingService.get_project") as mock_get_project,
        patch("backend.services.reference_analysis_service.ReferenceAnalysisService.get_profile") as mock_get_profile,
        patch("backend.services.media_library_service.MediaLibraryService.list_assets") as mock_list_assets,
        patch("backend.cache_store.CacheStore.get_cached_clip") as mock_get_cached_clip,
        patch("backend.cache_store.CacheStore.get_cached_audio") as mock_get_cached_audio,
        patch("backend.services.reference_edl_service.get_provider") as mock_get_provider,
    ):
        project = ReferenceAssignmentProject(
            project_id="proj_123",
            profile_id="prof_123",
            name="Test Project",
            assignments=[
                ShotAssignment(
                    shot_index=0,
                    asset_hash="a" * 64,
                    source_start_seconds=1.0,
                    source_end_seconds=4.0,
                )
            ],
            audio_hash="b" * 64,
        )
        mock_get_project.return_value = project

        profile = ReferenceStyleProfile(
            profile_id="prof_123",
            reference_id="ref_123",
            name="Test Profile",
            summary="test profile summary",
            creative_direction=ProfileCreativeDirection(
                mood="calm",
                energy="low",
                visual_style="clean",
                story_structure="linear",
                hook_type="none",
                ending_type="none",
            ),
            technical=ProfileTechnical(
                duration_seconds=15.0,
                width=1080,
                height=1920,
                frame_rate=30.0,
            ),
            pacing=ProfilePacing(
                average_shot_duration=3.0,
                minimum_shot_duration=1.0,
                maximum_shot_duration=5.0,
                cut_density="Low",
            ),
            shot_sequence=[
                ReferenceShotProfile(
                    shot_index=0,
                    start_seconds=0.0,
                    end_seconds=3.0,
                    duration_seconds=3.0,
                    shot_type="wide",
                    visual_description="desc",
                    editorial_role="role",
                    transition_in="cut",
                    transition_out="cut",
                )
            ],
        )
        mock_get_profile.return_value = profile
        mock_list_assets.return_value = ([], 0)
        mock_get_cached_clip.return_value = None
        mock_get_cached_audio.return_value = AudioBeatMap(
            audio_hash="b" * 64,
            filename="test.mp3",
            duration_sec=60.0,
            cut_timestamps=[3.0, 6.0],
            bpm=120,
            mood="happy",
        )

        provider = MagicMock()
        provider.direct_reference_reel = AsyncMock(return_value=_edl())
        mock_get_provider.return_value = provider

        svc = ReferenceEDLService(mock_settings)
        req = GenerateReferenceEDLRequest(
            project_id="proj_123",
            target_duration_sec=15,
            objective="test reel",
        )

        res = await svc.generate_edl(req)
        assert res.edl.edl_id == "edl_123"
        assert res.edl.reference_project_id == "proj_123"
        provider.direct_reference_reel.assert_called_once()
        _args, kwargs = provider.direct_reference_reel.call_args
        assert kwargs["objective"] == "test reel"
        assert kwargs["target_duration"] == 15
        assert kwargs["assignments"] == project.assignments
        mock_get_provider.assert_called_with(
            "offline_template",
            settings=mock_settings,
            cache_store=svc.cache_store,
        )


@pytest.mark.asyncio
async def test_reference_edl_falls_back_to_offline(mock_settings):
    mock_settings.ai_provider = "gemini"

    with (
        patch("backend.services.reference_matching_service.ReferenceMatchingService.get_project") as mock_get_project,
        patch("backend.services.reference_analysis_service.ReferenceAnalysisService.get_profile") as mock_get_profile,
        patch("backend.services.media_library_service.MediaLibraryService.list_assets") as mock_list_assets,
        patch("backend.cache_store.CacheStore.get_cached_audio") as mock_get_cached_audio,
        patch("backend.services.reference_edl_service.get_provider") as mock_get_provider,
    ):
        project = ReferenceAssignmentProject(
            project_id="proj_fb",
            profile_id="prof_fb",
            name="Fallback Project",
            assignments=[],
            audio_hash="b" * 64,
        )
        mock_get_project.return_value = project
        mock_get_profile.return_value = ReferenceStyleProfile(
            profile_id="prof_fb",
            reference_id="ref_fb",
            name="FB Profile",
            summary="summary",
            creative_direction=ProfileCreativeDirection(
                mood="calm",
                energy="low",
                visual_style="clean",
                story_structure="linear",
                hook_type="none",
                ending_type="none",
            ),
            technical=ProfileTechnical(
                duration_seconds=15.0,
                width=1080,
                height=1920,
                frame_rate=30.0,
            ),
            pacing=ProfilePacing(
                average_shot_duration=3.0,
                minimum_shot_duration=1.0,
                maximum_shot_duration=5.0,
                cut_density="Low",
            ),
            shot_sequence=[],
        )
        mock_list_assets.return_value = ([], 0)
        mock_get_cached_audio.return_value = AudioBeatMap(
            audio_hash="b" * 64,
            filename="test.mp3",
            duration_sec=60.0,
            cut_timestamps=[3.0],
            bpm=100,
            mood="calm",
        )

        gemini = MagicMock()
        gemini.direct_reference_reel = AsyncMock(
            side_effect=ProviderError("gemini", "budget exceeded")
        )
        offline = MagicMock()
        offline.direct_reference_reel = AsyncMock(return_value=_edl())

        def _provider(pid, **_kwargs):
            return gemini if pid == "gemini" else offline

        mock_get_provider.side_effect = _provider

        svc = ReferenceEDLService(mock_settings)
        req = GenerateReferenceEDLRequest(
            project_id="proj_fb",
            target_duration_sec=15,
            objective="fallback test",
        )
        res = await svc.generate_edl(req)
        assert res.edl.edl_id == "edl_123"
        gemini.direct_reference_reel.assert_called_once()
        offline.direct_reference_reel.assert_called_once()
