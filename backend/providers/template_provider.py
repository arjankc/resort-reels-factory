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
    TransitionType,
    calculate_edl_duration,
    is_overlap_transition,
    overlap_duration_for_transition,
    utc_now,
)
from backend.services.edl_service import (
    build_beat_grid,
    check_vibe_scene_notes,
    clamp_segment_to_clip,
    get_vibe_config,
)

BUILTIN_RECIPES: dict[str, dict] = {
    "POV: Hidden Luxury Escape": {
        "template_name": "Luxury Escape Seed Recipe",
        "hook_caption": "POV: You found your quiet escape",
        "social_caption": "Stepping away from the noise for golden light, calm spaces, and slow resort hours.",
        "hashtags": ["#ResortEscape", "#LuxuryTravel", "#HiddenGem", "#HospitalityReels", "#TravelMoments"],
        "overlays": ["POV: Hidden escape", "", "Slow down here", "", "Save this spot"],
        "transitions": ["cut", "slide", "zoom_in", "wipe", "cut"],
    },
    "Fast Beat-Drop Montage": {
        "template_name": "Fast Beat-Drop Montage Recipe",
        "hook_caption": "Wait for the beat drop",
        "social_caption": "Every frame synced to the rhythm. A quick look around the property from sunrise to dusk.",
        "hashtags": ["#TravelMontage", "#BeatDrop", "#ResortVibes", "#ReelsEdit", "#WeekendEscape"],
        "overlays": ["Wait for it", "", "Right on cue", "", "Weekend mode"],
        "transitions": ["cut", "cut", "zoom_in", "wipe", "cut"],
    },
    "Cozy Slow Morning": {
        "template_name": "Cozy Slow Morning Recipe",
        "hook_caption": "Mornings like this",
        "social_caption": "Unrushed mornings, soft light, and peaceful views before the day begins.",
        "hashtags": ["#SlowMorning", "#CozyStay", "#MorningRoutine", "#ResortLife", "#PeacefulSpaces"],
        "overlays": ["Slow mornings", "", "No rush today", "", "Stay awhile"],
        "transitions": ["cut", "fade", "slide", "zoom_in", "fade"],
    },
    "Food and Sunset Highlights": {
        "template_name": "Food & Sunset Highlights Recipe",
        "hook_caption": "Golden hour & table views",
        "social_caption": "From afternoon light to evening dining moments worth lingering over.",
        "hashtags": ["#GoldenHour", "#ResortDining", "#SunsetViews", "#Hospitality", "#EveningVibes"],
        "overlays": ["Golden hour", "", "Table views", "", "Until sunset"],
        "transitions": ["cut", "wipe", "zoom_in", "slide", "cut"],
    },
    "Nature and Relaxation": {
        "template_name": "Nature & Relaxation Recipe",
        "hook_caption": "Breathe in the quiet",
        "social_caption": "Surrounded by fresh air, calm water, and open skies.",
        "hashtags": ["#NatureRetreat", "#WellnessTravel", "#Relaxation", "#ScenicStay", "#Unwind"],
        "overlays": ["Breathe out", "", "Quiet air", "", "Reset here"],
        "transitions": ["cut", "fade", "zoom_in", "slide", "fade"],
    },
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
    ) -> EditDecisionList:
        norm_vibe, vibe_cfg = get_vibe_config(vibe)
        recipe = BUILTIN_RECIPES.get(norm_vibe, BUILTIN_RECIPES["POV: Hidden Luxury Escape"])
        preferred_scenes: list[str] = vibe_cfg["preferred_scenes"]

        source_template: EditDecisionList | None = None
        if template_id:
            source_template = self.cache_store.get_template(template_id)
        else:
            saved_matches = [t for t in self.cache_store.list_templates(vibe=norm_vibe) if t.is_saved_template]
            if saved_matches:
                source_template = saved_matches[0]

        desired_scenes: list[str | None] = []
        template_transitions: list[TransitionType] = recipe["transitions"]
        template_overlays: list[str] = recipe["overlays"]
        template_name = recipe["template_name"]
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

        start_sec = 0.0
        if audio_start_sec is not None:
            start_sec = audio_start_sec
        elif audio.drop_timestamp and audio.drop_timestamp > 4.0:
            # Let's auto-align so the drop happens roughly 3 seconds in.
            target_start = max(0.0, audio.drop_timestamp - 3.0)
            # Snap to a real cut timestamp
            valid_cuts = [c for c in audio.cut_timestamps if c <= target_start]
            start_sec = valid_cuts[-1] if valid_cuts else target_start
            
        boundaries = build_beat_grid(audio, target_duration, vibe_cfg["pacing"], start_sec)

        # Choose clips per boundary slot, maximizing scene diversity & avoiding adjacent repeats
        used_counts: dict[str, int] = {c.clip_hash: 0 for c in clips}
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
                adjacent_penalty = 50.0 if (len(clips) > 1 and c.clip_hash == prev_hash) else 0.0
                # Put strongest hook clip first or right at the musical drop
                hook_boost = float(hook) * 1.5 if (idx == 0 or idx == drop_idx) else 0.0
                return (base_score + hook_boost - repeat_penalty - adjacent_penalty, hook)

            chosen = max(clips, key=rank_key)
            used_counts[chosen.clip_hash] += 1
            prev_hash = chosen.clip_hash

            # Vary starting offset slightly if clip is reused
            occurrence = used_counts[chosen.clip_hash]
            pref_start = chosen.best_segment_start
            if occurrence > 1 and chosen.duration_sec > raw_dur + 1.0:
                pref_start = min(chosen.duration_sec - raw_dur, (occurrence - 1) * (chosen.duration_sec / 3.0))

            trim_start, trim_end = clamp_segment_to_clip(chosen, raw_dur, preferred_start=pref_start)
            overlay_text = template_overlays[idx] if idx < len(template_overlays) else ""

            segments.append(
                EDLSegment(
                    segment_id=f"seg_{idx + 1:02d}",
                    clip_hash=chosen.clip_hash,
                    trim_start=trim_start,
                    trim_end=trim_end,
                    transition=transition,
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

        return EditDecisionList(
            edl_id=edl_id,
            template_name=template_name,
            target_vibe=norm_vibe,
            target_duration_sec=target_duration,
            total_duration_sec=calculate_edl_duration(segments),
            hook_caption=recipe["hook_caption"],
            social_post_caption=recipe["social_caption"],
            hashtags=recipe["hashtags"],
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
