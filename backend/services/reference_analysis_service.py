from __future__ import annotations

import logging
from pathlib import Path
import json

from backend.config import Settings, get_settings
from backend.providers import get_provider
from backend.schemas import ReferenceAsset, ReferenceStyleProfile
from backend.cache_store import CacheStore
from backend.services.reference_service import ReferenceService

logger = logging.getLogger(__name__)

class ReferenceAnalysisService:
    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.cache_store = CacheStore(self.settings)

    async def analyze_reference(self, reference_id: str, provider_override: str | None = None) -> ReferenceStyleProfile:
        ref_svc = ReferenceService(self.settings)
        asset = ref_svc.get_reference(reference_id)
        if not asset:
            raise ValueError(f"Reference not found: {reference_id}")
            
        provider_name = provider_override or self.settings.ai_provider
        provider = get_provider(provider_name)
        
        frames_dir = self.settings.references_frames_dir / reference_id
        frames = sorted(list(frames_dir.glob("*.jpg")))
        
        # Update status
        asset.analysis_status = "analyzing"
        meta_path = self.settings.references_analyses_dir / f"{reference_id}.json"
        meta_path.write_text(asset.model_dump_json(indent=2), encoding="utf-8")
        
        try:
            profile = await provider.analyze_reference_reel(asset, frames)
            
            # Save profile
            profile_path = self.settings.references_profiles_dir / f"{profile.profile_id}.json"
            profile_path.write_text(profile.model_dump_json(indent=2), encoding="utf-8")
            
            # Update status
            asset.analysis_status = "complete"
            meta_path.write_text(asset.model_dump_json(indent=2), encoding="utf-8")
            
            return profile
        except Exception as e:
            logger.exception("Failed to analyze reference")
            asset.analysis_status = "failed"
            meta_path.write_text(asset.model_dump_json(indent=2), encoding="utf-8")
            raise e
            
    def get_profile(self, profile_id: str) -> ReferenceStyleProfile | None:
        path = self.settings.references_profiles_dir / f"{profile_id}.json"
        if not path.exists():
            return None
        return ReferenceStyleProfile.model_validate_json(path.read_text(encoding="utf-8"))
        
    def list_profiles(self) -> list[ReferenceStyleProfile]:
        profiles = []
        for path in self.settings.references_profiles_dir.glob("*.json"):
            try:
                profiles.append(ReferenceStyleProfile.model_validate_json(path.read_text(encoding="utf-8")))
            except Exception as e:
                logger.warning(f"Failed to load profile {path}: {e}")
        return sorted(profiles, key=lambda p: p.created_at, reverse=True)
        
    def get_profiles_for_reference(self, reference_id: str) -> list[ReferenceStyleProfile]:
        return [p for p in self.list_profiles() if p.reference_id == reference_id]
        
    def save_profile(self, profile: ReferenceStyleProfile) -> None:
        path = self.settings.references_profiles_dir / f"{profile.profile_id}.json"
        path.write_text(profile.model_dump_json(indent=2), encoding="utf-8")
        
    def delete_profile(self, profile_id: str) -> bool:
        path = self.settings.references_profiles_dir / f"{profile_id}.json"
        if path.exists():
            path.unlink()
            return True
        return False
