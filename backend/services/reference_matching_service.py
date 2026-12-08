from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from backend.cache_store import CacheStore
from backend.config import Settings, get_settings
from backend.schemas import (
    ClipManifest,
    MediaAsset,
    ReferenceShotProfile,
    ReferenceStyleProfile,
    ShotAssignment,
    ShotMatchScore,
    ReferenceAssignmentProject,
    utc_now
)
from backend.services.media_library_service import MediaLibraryService

logger = logging.getLogger(__name__)

# Very basic heuristic mapping for Treebones style tags
ROLE_TO_SCENE_MAP = {
    "establishing": ["mountain_view", "architecture", "landscape", "nature", "pool"],
    "b-roll": ["nature", "architecture", "food", "dining", "details"],
    "action": ["activity", "people", "pool"],
    "close-up": ["food", "dining", "details", "coffee"],
    "transition": ["nature", "architecture", "atmosphere"],
    "hook": ["mountain_view", "pool", "people", "food", "sunset"]
}

class ReferenceMatchingService:
    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.library_svc = MediaLibraryService(self.settings)
        self.cache_store = CacheStore(self.settings)

    def _get_all_analyzed_clips(self) -> dict[str, tuple[MediaAsset, ClipManifest]]:
        assets = self.library_svc.list_assets(media_type="video", available=True)
        clips = {}
        for asset in assets:
            if asset.analysis_status == "complete":
                manifest = self.cache_store.get_cached_clip(asset.sha256)
                if manifest:
                    clips[asset.sha256] = (asset, manifest)
        return clips

    def score_clip_for_shot(
        self,
        shot: ReferenceShotProfile,
        asset: MediaAsset,
        manifest: ClipManifest
    ) -> ShotMatchScore:
        score = 0.0
        reasons = []

        # 1. Duration Check
        if manifest.duration_sec < shot.duration_seconds:
            # Heavily penalize but don't strictly ban if it's close
            if manifest.duration_sec >= shot.duration_seconds * 0.8:
                score -= 10.0
                reasons.append("Slightly shorter than reference duration.")
            else:
                score -= 50.0
                reasons.append("Too short for this shot.")
        else:
            score += 5.0
            reasons.append("Sufficient duration.")

        # 2. Editorial Role & Category Compatibility
        role_lower = shot.editorial_role.lower()
        matched_role = False
        for role_key, tags in ROLE_TO_SCENE_MAP.items():
            if role_key in role_lower:
                if manifest.scene_tag in tags:
                    score += 15.0
                    reasons.append(f"Scene category '{manifest.scene_tag}' fits the '{role_key}' role.")
                    matched_role = True
                    break
        
        # If no explicit mapping matched, but it's the exact same word
        if not matched_role and manifest.scene_tag in role_lower:
            score += 10.0
            reasons.append(f"Scene category '{manifest.scene_tag}' directly matches shot description.")

        # 3. Hook Score for Hooks
        if "hook" in role_lower:
            score += manifest.hook_score * 2.0
            if manifest.hook_score >= 7:
                reasons.append("Strong hook potential.")

        # 4. Keyword matches in visual description
        desc_lower = shot.visual_description.lower()
        manifest_desc = manifest.visual_summary.lower()
        
        # Simple overlap check
        desc_words = set(desc_lower.split())
        man_words = set(manifest_desc.split())
        overlap = desc_words.intersection(man_words)
        if overlap:
            score += len(overlap) * 2.0
            if len(overlap) > 2:
                reasons.append("Strong visual description overlap.")

        # 5. Technical Quality / Favorites
        if asset.is_favorite:
            score += 10.0
            reasons.append("Marked as favorite.")

        # Cap score for sorting
        return ShotMatchScore(
            clip_hash=manifest.clip_hash,
            score=round(score, 1),
            reasons=reasons
        )

    def generate_recommendations(self, profile: ReferenceStyleProfile) -> dict[int, list[ShotMatchScore]]:
        """Returns a dict mapping shot_index to a sorted list of top match scores."""
        clips = self._get_all_analyzed_clips()
        if not clips:
            return {}

        recommendations: dict[int, list[ShotMatchScore]] = {}
        
        # Keep track of used clips to penalize reuse across shots
        used_clip_hashes = set()

        for shot in profile.shot_sequence:
            scores = []
            for h, (asset, manifest) in clips.items():
                match = self.score_clip_for_shot(shot, asset, manifest)
                if h in used_clip_hashes:
                    match.score -= 20.0
                    match.reasons.append("Clip already highly recommended for another shot.")
                scores.append(match)
            
            # Sort highest score first
            scores.sort(key=lambda s: s.score, reverse=True)
            
            # Keep top 10
            top_scores = scores[:10]
            recommendations[shot.shot_index] = top_scores
            
            if top_scores and top_scores[0].score > 0:
                used_clip_hashes.add(top_scores[0].clip_hash)

        return recommendations

    def get_project(self, project_id: str) -> ReferenceAssignmentProject | None:
        path = self.settings.references_projects_dir / f"{project_id}.json"
        if not path.exists():
            return None
        return ReferenceAssignmentProject.model_validate_json(path.read_text(encoding="utf-8"))

    def list_projects(self) -> list[ReferenceAssignmentProject]:
        projects = []
        for path in self.settings.references_projects_dir.glob("*.json"):
            try:
                projects.append(ReferenceAssignmentProject.model_validate_json(path.read_text(encoding="utf-8")))
            except Exception as e:
                logger.warning(f"Failed to load project {path}: {e}")
        return sorted(projects, key=lambda p: p.updated_at, reverse=True)

    def save_project(self, project: ReferenceAssignmentProject) -> None:
        project.updated_at = utc_now()
        path = self.settings.references_projects_dir / f"{project.project_id}.json"
        path.write_text(project.model_dump_json(indent=2), encoding="utf-8")

    def delete_project(self, project_id: str) -> bool:
        path = self.settings.references_projects_dir / f"{project_id}.json"
        if path.exists():
            path.unlink()
            return True
        return False
