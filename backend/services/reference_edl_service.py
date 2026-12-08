"""Reference-inspired EDL generation orchestration."""
import logging
from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel

from backend.config import get_settings
from backend.providers.base import ProviderError
from backend.providers.gemini_provider import GeminiProvider
from backend.schemas import GenerateEDLResponse, EditDecisionList
from backend.cache_store import CacheStore
from backend.services.media_library_service import MediaLibraryService
from backend.services.reference_matching_service import ReferenceMatchingService
from backend.services.reference_analysis_service import ReferenceAnalysisService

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
            
        provider = GeminiProvider(self.settings)
        
        # Load all available clips
        all_assets = self.library_service.list_assets()
        clips = []
        for asset in all_assets:
            if asset.media_type == "video" and asset.clip_hash:
                manifest = self.cache_store.get_cached_clip(asset.clip_hash)
                if manifest:
                    clips.append(manifest)
                    
        # Load audio if selected
        audio_hash = req.audio_hash or project.audio_hash
        audio_map = None
        if audio_hash:
            audio_map = self.cache_store.get_cached_audio(audio_hash)
            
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
                closing_message=req.closing_message
            )
            edl.reference_profile_id = profile.profile_id
            edl.reference_project_id = project.project_id
        except ProviderError as e:
            raise HTTPException(status_code=500, detail=str(e))
            
        # Return response
        return GenerateEDLResponse(
            edl=edl,
            ai_summary=None,
            selected_clip_hashes=[s.clip_hash for s in edl.segments]
        )

