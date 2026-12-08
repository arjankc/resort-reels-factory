"""Offline deterministic template provider (zero network, zero LLM calls)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from uuid import uuid4

from backend.audio_offline import analyze_audio_offline
from backend.cache_store import CacheStore
from backend.config import Settings, get_settings
from backend.providers.base import AIProvider, ProviderHealth
from backend.schemas import (
    AudioBeatMap,
    ClipManifest,
    EDLSegment,
    EditDecisionList,
    MediaType,
    SegmentVfx,
    TransitionType,
    calculate_edl_duration,
    is_overlap_transition,
    overlap_duration_for_transition,
    utc_now,
    ReferenceStyleProfile,
    ReferenceAsset,
    ProfileCreativeDirection,
    ProfileTechnical,
    ProfilePacing,
    ReferenceShotProfile,
)
from backend.services.edl_service import (
    build_beat_grid,
    check_vibe_scene_notes,
    clamp_segment_to_clip,
    grounded_overlay_for_clip,
    resolve_creative_direction,
    sanitize_story_copy,
)
from backend.services.media_usage import usage_penalty

# Offline transition patterns only; story copy lives in edl_service.VIBE_DIRECTIONS.
BUILTIN_TRANSITIONS: dict[str, list[str]] = {
    "POV: Hidden Luxury Escape": ["cut", "slide", "zoom_in", "circleopen", "wipe"],
    "Fast Beat-Drop Montage": ["cut", "cut", "zoom_in", "wipe", "zoom_out"],
    "Cozy Slow Morning": ["cut", "fade", "fadeblack", "slide", "zoom_in"],
    "Food and Sunset Highlights": ["cut", "wipe", "zoom_in", "circleopen", "slide"],
    "Nature and Relaxation": ["cut", "fade", "fadeblack", "zoom_out", "slide"],
}


class TemplateProvider(AIProvider):
    """Deterministic local provider operating strictly offline without any LLM calls."""

    provider_id = "offline_template"

    def __init__(
        self,
        settings: Settings | None = None,
        cache_store: CacheStore | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.cache_store = cache_store or CacheStore(self.settings)

    async def health_check(self) -> ProviderHealth:
        return ProviderHealth(
            provider="offline_template",
            available=True,
            configured=True,
            message="Offline Template Mode active (0 network / 0 LLM calls)",
            models=[],
        )

    async def analyze_clip(
        self,
        video_path: Path,
        clip_hash: str,
        filename: str,
        duration_sec: float,
        width: int | None = None,
        height: int | None = None,
        fps: float | None = None,
        media_type: MediaType = "video",
    ) -> ClipManifest:
        # Honest offline representation: never fake AI semantic understanding
        best_end = round(min(duration_sec, max(0.5, min(duration_sec, 4.0))), 3)
        return ClipManifest(
            clip_hash=clip_hash,
            filename=filename,
            duration_sec=duration_sec,
            media_type=media_type,
            scene_tag="unanalyzed",
            mood="neutral",
            camera_motion="unknown",
            hook_score=5,
            best_segment_start=0.0,
            best_segment_end=best_end,
            text_safe_zone="bottom",
            visual_summary=(
                "Unanalyzed footage uploaded in Offline Template Mode. "
                "Switch to Gemini or Ollama for AI scene analysis, or apply manual tags."
            ),
            analyzed=False,
            manually_tagged=False,
            width=width,
            height=height,
            fps=fps,
            schema_version=self.settings.cache_schema_version,
            analysis_version=self.settings.analysis_version,
            provider="offline_template",
            model=None,
            created_at=utc_now(),
        )

    async def analyze_reference_reel(
        self,
        asset: ReferenceAsset,
        frames: list[Path],
    ) -> ReferenceStyleProfile:
        """Offline analysis simply translates existing metadata into a basic style profile."""
        
        shot_sequence = []
        for i, scene in enumerate(asset.scene_timeline):
            shot_sequence.append(ReferenceShotProfile(
                shot_index=i,
                start_seconds=scene.start_seconds,
                end_seconds=scene.end_seconds,
                duration_seconds=scene.duration_seconds,
                shot_type="Unknown",
                visual_description="Offline analysis block",
                editorial_role="B-roll",
                transition_in="cut",
                transition_out="cut",
                confidence=0.1
            ))
            
        return ReferenceStyleProfile(
            profile_id=f"prof_{asset.reference_id}",
            reference_id=asset.reference_id,
            name=f"{asset.original_filename} (Offline)",
            summary="Basic offline structural analysis based on ffmpeg scene detection.",
            creative_direction=ProfileCreativeDirection(
                mood="Unknown",
                energy="Unknown",
                visual_style="Unknown",
                story_structure="Linear",
                hook_type="Unknown",
                ending_type="Unknown"
            ),
            technical=ProfileTechnical(
                duration_seconds=asset.duration_seconds,
                width=asset.width,
                height=asset.height,
                frame_rate=asset.frame_rate
            ),
            pacing=ProfilePacing(
                average_shot_duration=asset.duration_seconds / len(shot_sequence) if shot_sequence else asset.duration_seconds,
                minimum_shot_duration=min([s.duration_seconds for s in shot_sequence]) if shot_sequence else asset.duration_seconds,
                maximum_shot_duration=max([s.duration_seconds for s in shot_sequence]) if shot_sequence else asset.duration_seconds,
                cut_density="Medium"
            ),
            shot_sequence=shot_sequence,
            limitations=["No visual AI analysis performed in offline mode."]
        )

    async def direct_reference_reel(
        self,
        profile: ReferenceStyleProfile,
        assignments: list[Any],  # Avoid importing ShotAssignment here if not needed or we can import it
        clips: list[ClipManifest],
        audio: AudioBeatMap | None,
        objective: str,
        target_duration: int,
        *,
        brand_id: str | None = None,
        opening_text: str | None = None,
        closing_message: str | None = None,
    ) -> EditDecisionList:
        raise NotImplementedError("Template provider does not support Reference EDL generation yet.")

    async def analyze_audio(
        self,
        audio_path: Path,
        audio_hash: str,
        filename: str,
    ) -> AudioBeatMap:
        return await asyncio.to_thread(
            analyze_audio_offline,
            audio_path,
            audio_hash,
            filename,
            settings=self.settings,
            provider="offline_template",
            model=None,
        )

    def _score_clip_for_vibe(
        self,
        clip: ClipManifest,
        preferred_scenes: list[str],
        desired_scene: str | None = None,
    ) -> tuple[float, int]:
        score = float(clip.hook_score) * 2.0
        tag = clip.scene_tag.lower()
        if desired_scene and tag == desired_scene.lower():
            score += 18.0
        elif tag in preferred_scenes:
            rank_bonus = (len(preferred_scenes) - preferred_scenes.index(tag)) * 2.5
            score += rank_bonus
        if clip.analyzed or clip.manually_tagged:
            score += 3.0
        return score, clip.hook_score

    def _remap_template_preferences(
        self,
        template: EditDecisionList,
        clips: list[ClipManifest],
    ) -> tuple[list[str | None], list[TransitionType], list[str], str]:
        """Extract scene preferences & transitions from a saved template for remapping."""
        desired_scenes: list[str | None] = []
        transitions: list[TransitionType] = []
        overlays: list[str] = []
        current_hashes = {c.clip_hash for c in clips}

        for seg in template.segments:
            if seg.clip_hash in current_hashes:
                matched = next(c for c in clips if c.clip_hash == seg.clip_hash)
                desired_scenes.append(matched.scene_tag)
            else:
                old_manifest = self.cache_store.get_cached_clip(seg.clip_hash)
                desired_scenes.append(old_manifest.scene_tag if old_manifest else None)
            transitions.append(seg.transition)
            overlays.append(seg.overlay_text)

        return desired_scenes, transitions, overlays, template.template_name

    async def direct_reel(
        self,
        clips: list[ClipManifest],
        audio: AudioBeatMap,
        vibe: str,
        target_duration: int,
        *,
        audio_start_sec: float | None = None,
        template_id: str | None = None,
        brand_id: str | None = None,
        avoid_clip_hashes: list[str] | None = None,
    ) -> EditDecisionList:
        from backend.services.media_usage import timeline_avoid_penalty

        norm_vibe, vibe_cfg, _brand = resolve_creative_direction(
            vibe, brand_id=brand_id, settings=self.settings
        )
        transitions = BUILTIN_TRANSITIONS.get(
            norm_vibe,
            list(vibe_cfg.get("default_transitions") or BUILTIN_TRANSITIONS["POV: Hidden Luxury Escape"]),
        )
        preferred_scenes: list[str] = list(vibe_cfg.get("preferred_scenes") or [])
        avoid_set = {h for h in (avoid_clip_hashes or []) if h}

        # Only seed from a template when the user explicitly selected one (no silent lock-in)
        source_template: EditDecisionList | None = None
        if template_id:
            source_template = self.cache_store.get_template(template_id)

        desired_scenes: list[str | None] = []
        template_transitions: list[TransitionType] = transitions  # type: ignore[assignment]
        template_overlays: list[str] = list(vibe_cfg.get("overlays") or [])
        template_name = str(vibe_cfg.get("template_name") or norm_vibe)
        extra_notes: list[str] = []

        if source_template is not None:
            desired_scenes, template_transitions, template_overlays, tmpl_name = self._remap_template_preferences(
                source_template,
                clips,
            )
            template_name = f"{tmpl_name} (Remapped)"
            old_hashes = {s.clip_hash for s in source_template.segments}
            available_hashes = {c.clip_hash for c in clips}
            if not old_hashes.issubset(available_hashes):
                extra_notes.append(
                    f"Remapped saved template '{source_template.template_name}' to currently available clips."
                )
        if avoid_set:
            extra_notes.append(
                f"Preferring unused / off-timeline clips (avoiding {len(avoid_set)} already on the storyboard)."
            )

        from backend.services.audio_curator import resolve_audio_start_sec

        start_sec = resolve_audio_start_sec(
            audio,
            target_duration,
            explicit_start=audio_start_sec,
        )
        boundaries = build_beat_grid(audio, target_duration, vibe_cfg["pacing"], start_sec)

        # Choose clips per boundary slot, maximizing scene diversity & avoiding adjacent repeats
        used_counts: dict[str, int] = {c.clip_hash: 0 for c in clips}
        media_usage = self.cache_store.get_media_usage()
        historical = {h: media_usage.clips.get(h) for h in used_counts}
        segments: list[EDLSegment] = []
        prev_hash: str | None = None
        prev_end = 0.0

        drop_idx: int | None = None
        if audio.drop_timestamp is not None and 1.0 < audio.drop_timestamp < target_duration - 1.0:
            drop_idx = min(range(len(boundaries)), key=lambda i: abs(boundaries[i] - audio.drop_timestamp))

        for idx, boundary_end in enumerate(boundaries):
            seg_dur = max(0.8, boundary_end - prev_end)
            prev_end = boundary_end

            transition: TransitionType = template_transitions[idx % len(template_transitions)]
            if idx == 0 and is_overlap_transition(transition):
                transition = "cut"

            # Account for incoming xfade overlap so rendered duration matches target_duration
            raw_dur = seg_dur + (
                overlap_duration_for_transition(transition)
                if idx > 0 and is_overlap_transition(transition)
                else 0.0
            )

            desired_scene = desired_scenes[idx] if idx < len(desired_scenes) else None

            def rank_key(c: ClipManifest) -> tuple[float, int]:
                base_score, hook = self._score_clip_for_vibe(c, preferred_scenes, desired_scene)
                repeat_penalty = used_counts[c.clip_hash] * 8.0
                history_penalty = usage_penalty(historical.get(c.clip_hash))
                avoid_penalty = timeline_avoid_penalty(c.clip_hash, avoid_set)
                adjacent_penalty = 50.0 if (len(clips) > 1 and c.clip_hash == prev_hash) else 0.0
                # Put strongest hook clip first or right at the musical drop
                hook_boost = float(hook) * 1.5 if (idx == 0 or idx == drop_idx) else 0.0
                return (
                    base_score
                    + hook_boost
                    - repeat_penalty
                    - adjacent_penalty
                    - history_penalty
                    - avoid_penalty,
                    hook,
                )

            chosen = max(clips, key=rank_key)
            used_counts[chosen.clip_hash] += 1
            prev_hash = chosen.clip_hash

            # Vary starting offset slightly if clip is reused
            occurrence = used_counts[chosen.clip_hash]
            pref_start = chosen.best_segment_start
            if occurrence > 1 and chosen.duration_sec > raw_dur + 1.0:
                pref_start = min(chosen.duration_sec - raw_dur, (occurrence - 1) * (chosen.duration_sec / 3.0))

            trim_start, trim_end = clamp_segment_to_clip(chosen, raw_dur, preferred_start=pref_start)
            raw_overlay = template_overlays[idx] if idx < len(template_overlays) else ""
            overlay_text = grounded_overlay_for_clip(
                raw_overlay,
                chosen,
                phrase_pool=[p for p in template_overlays if p.strip()],
                allow_empty=idx > 0,
            )

            vfx: SegmentVfx = "none"
            if idx == drop_idx and vibe_cfg.get("pacing") == "fast_montage":
                vfx = "flash"
            elif idx > 0 and norm_vibe in {
                "Cozy Slow Morning",
                "Nature and Relaxation",
                "Food and Sunset Highlights",
                "POV: Hidden Luxury Escape",
            } and idx % 2 == 1:
                vfx = "warm_grade"

            segments.append(
                EDLSegment(
                    segment_id=f"seg_{idx + 1:02d}",
                    clip_hash=chosen.clip_hash,
                    trim_start=trim_start,
                    trim_end=trim_end,
                    transition=transition,
                    vfx=vfx,
                    overlay_text=overlay_text,
                    text_position=chosen.text_safe_zone,
                )
            )

        # Fine-tune final segment if clip duration allows landing squarely on target_duration
        total = calculate_edl_duration(segments)
        diff = round(target_duration - total, 3)
        if abs(diff) > 0.1 and segments:
            last_seg = segments[-1]
            last_clip = next(c for c in clips if c.clip_hash == last_seg.clip_hash)
            new_end = round(last_seg.trim_end + diff, 3)
            if last_seg.trim_start + 0.7 <= new_end <= last_clip.duration_sec:
                segments[-1] = last_seg.model_copy(update={"trim_end": new_end})

        notes = check_vibe_scene_notes(clips, norm_vibe) + extra_notes
        edl_id = f"edl_{uuid4().hex[:12]}"

        segments, hook_caption, social_caption, hashtags = sanitize_story_copy(
            segments=segments,
            hook_caption=str(vibe_cfg.get("hook_caption") or ""),
            social_post_caption=str(vibe_cfg.get("social_caption") or ""),
            hashtags=list(vibe_cfg.get("hashtags") or []),
            clips=clips,
            vibe_cfg=vibe_cfg,
        )

        return EditDecisionList(
            edl_id=edl_id,
            template_name=template_name,
            target_vibe=norm_vibe,
            target_duration_sec=target_duration,
            total_duration_sec=calculate_edl_duration(segments),
            hook_caption=hook_caption,
            social_post_caption=social_caption,
            hashtags=hashtags,
            segments=segments,
            audio_hash=audio.audio_hash,
            audio_start_sec=start_sec,
            is_saved_template=False,
            notes=notes,
            schema_version=self.settings.cache_schema_version,
            provider="offline_template",
            model=None,
            created_at=utc_now(),
        )

    async def analyze_reference_reel(
        self,
        asset: ReferenceAsset,
        frames: list[Path],
    ) -> ReferenceStyleProfile:
        """Offline analysis simply translates existing metadata into a basic style profile."""
        
        shot_sequence = []
        for i, scene in enumerate(asset.scene_timeline):
            shot_sequence.append(ReferenceShotProfile(
                shot_index=i,
                start_seconds=scene.start_seconds,
                end_seconds=scene.end_seconds,
                duration_seconds=scene.duration_seconds,
                shot_type="Unknown",
                visual_description="Offline analysis block",
                editorial_role="B-roll",
                transition_in="cut",
                transition_out="cut",
                confidence=0.1
            ))
            
        return ReferenceStyleProfile(
            profile_id=f"prof_{asset.reference_id}",
            reference_id=asset.reference_id,
            name=f"{asset.original_filename} (Offline)",
            summary="Basic offline structural analysis based on ffmpeg scene detection.",
            creative_direction=ProfileCreativeDirection(
                mood="Unknown",
                energy="Unknown",
                visual_style="Unknown",
                story_structure="Linear",
                hook_type="Unknown",
                ending_type="Unknown"
            ),
            technical=ProfileTechnical(
                duration_seconds=asset.duration_seconds,
                width=asset.width,
                height=asset.height,
                frame_rate=asset.frame_rate
            ),
            pacing=ProfilePacing(
                average_shot_duration=asset.duration_seconds / len(shot_sequence) if shot_sequence else asset.duration_seconds,
                minimum_shot_duration=min([s.duration_seconds for s in shot_sequence]) if shot_sequence else asset.duration_seconds,
                maximum_shot_duration=max([s.duration_seconds for s in shot_sequence]) if shot_sequence else asset.duration_seconds,
                cut_density="Medium"
            ),
            shot_sequence=shot_sequence,
            limitations=["No visual AI analysis performed in offline mode."]
        )

    async def direct_reference_reel(
        self,
        profile: ReferenceStyleProfile,
        assignments: list[Any],  # Avoid importing ShotAssignment here if not needed or we can import it
        clips: list[ClipManifest],
        audio: AudioBeatMap | None,
        objective: str,
        target_duration: int,
        *,
        brand_id: str | None = None,
        opening_text: str | None = None,
        closing_message: str | None = None,
    ) -> EditDecisionList:
        raise NotImplementedError("Template provider does not support Reference EDL generation yet.")
