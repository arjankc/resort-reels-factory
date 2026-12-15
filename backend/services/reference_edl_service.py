"""Reference-inspired EDL generation orchestration."""
from __future__ import annotations

import logging
from typing import Any

from fastapi import HTTPException

from backend.cache_store import CacheStore
from backend.config import get_settings
from backend.providers import get_provider
from backend.providers.base import ProviderError
from backend.schemas import GenerateEDLResponse
from backend.services.media_library_service import MediaLibraryService
from backend.services.reference_analysis_service import ReferenceAnalysisService
from backend.services.reference_matching_service import ReferenceMatchingService

logger = logging.getLogger(__name__)


class ReferenceEDLService:
    def __init__(self, settings=None):
        self.settings = settings or get_settings()
        self.cache_store = CacheStore(self.settings)
        self.matching_service = ReferenceMatchingService(self.settings)
        self.analysis_service = ReferenceAnalysisService(self.settings)
        self.library_service = MediaLibraryService(self.settings)

    async def generate_edl(self, req: Any) -> GenerateEDLResponse:
        project = self.matching_service.get_project(req.project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")

        profile = self.analysis_service.get_profile(project.profile_id)
        if not profile:
            raise HTTPException(status_code=404, detail="Profile not found")

        # Load analyzed library clips (content hash == ClipManifest.clip_hash)
        all_assets, _total = self.library_service.list_assets(
            media_type="video",
            available=True,
            limit=500,
        )
        clips = []
        for asset in all_assets:
            manifest = self.cache_store.get_cached_clip(asset.sha256)
            if manifest:
                clips.append(manifest)

        # Load audio if selected
        audio_hash = req.audio_hash or project.audio_hash
        audio_map = None
        if audio_hash:
            audio_map = self.cache_store.get_cached_audio(audio_hash)

        provider_id = self.settings.ai_provider
        provider = get_provider(
            provider_id,
            settings=self.settings,
            cache_store=self.cache_store,
        )

        try:
            edl = await provider.direct_reference_reel(
                profile=profile,
                assignments=project.assignments,
                clips=clips,
                audio=audio_map,
                objective=req.objective,
                target_duration=req.target_duration_sec,
                brand_id=req.brand_id,
                opening_text=req.opening_text,
                closing_message=req.closing_message,
            )
        except (NotImplementedError, ProviderError) as primary_exc:
            if provider_id == "offline_template":
                raise HTTPException(status_code=500, detail=str(primary_exc)) from primary_exc
            logger.warning(
                "Reference EDL via %s failed (%s); falling back to offline_template",
                provider_id,
                primary_exc,
            )
            try:
                offline = get_provider(
                    "offline_template",
                    settings=self.settings,
                    cache_store=self.cache_store,
                )
                edl = await offline.direct_reference_reel(
                    profile=profile,
                    assignments=project.assignments,
                    clips=clips,
                    audio=audio_map,
                    objective=req.objective,
                    target_duration=req.target_duration_sec,
                    brand_id=req.brand_id,
                    opening_text=req.opening_text,
                    closing_message=req.closing_message,
                )
            except (NotImplementedError, ProviderError) as fallback_exc:
                raise HTTPException(status_code=500, detail=str(fallback_exc)) from fallback_exc

        edl.reference_profile_id = profile.profile_id
        edl.reference_project_id = project.project_id

        return GenerateEDLResponse(
            edl=edl,
            ai_summary=None,
            selected_clip_hashes=[s.clip_hash for s in edl.segments],
        )
