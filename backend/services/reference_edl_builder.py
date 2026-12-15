"""Deterministic offline Reference → EDL builder (no LLM)."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from backend.config import Settings, get_settings
from backend.providers.base import ProviderError
from backend.schemas import (
    AudioBeatMap,
    ClipManifest,
    EDLSegment,
    EditDecisionList,
    ReferenceShotProfile,
    ReferenceStyleProfile,
    TransitionType,
    calculate_edl_duration,
    utc_now,
)
from backend.services.edl_service import (
    clamp_segment_to_clip,
    resolve_creative_direction,
    sanitize_story_copy,
)
from backend.services.overlay_craft import clip_has_on_frame_text

_ALLOWED_TRANSITIONS: frozenset[str] = frozenset(
    {
        "cut",
        "fade",
        "fadeblack",
        "zoom_in",
        "zoom_out",
        "slide",
        "wipe",
        "circleopen",
    }
)

_ROLE_TAG_HINTS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("food", ("food", "dining", "plate", "buffet", "meal")),
    ("dining", ("dining", "table", "cafe", "coffee", "brunch")),
    ("nature", ("nature", "forest", "tree", "green", "hill", "landscape")),
    ("mountain_view", ("mountain", "valley", "view", "vista")),
    ("architecture", ("architecture", "building", "villa", "hall", "door", "entrance")),
    ("people", ("people", "couple", "guest", "friends", "gathering")),
    ("pool", ("pool", "water", "swim")),
    ("spa", ("spa", "calm", "wellness")),
    ("room_view", ("room", "interior", "stay", "suite")),
    ("activity", ("activity", "walk", "hike", "trail")),
    ("sunset", ("sunset", "golden", "evening", "dusk")),
)


def _assignment_clip_hash(assignment: Any) -> str | None:
    return getattr(assignment, "asset_hash", None) or getattr(assignment, "assigned_clip_hash", None)


def _preferred_tags(role: str, description: str) -> list[str]:
    blob = f"{role} {description}".lower()
    tags: list[str] = []
    for tag, keys in _ROLE_TAG_HINTS:
        if any(k in blob for k in keys):
            tags.append(tag)
    return tags


def _pick_clip(
    clips: list[ClipManifest],
    *,
    used: set[str],
    role: str,
    description: str,
) -> ClipManifest | None:
    if not clips:
        return None
    preferred = set(_preferred_tags(role, description))
    ranked = sorted(
        clips,
        key=lambda c: (
            0 if c.clip_hash in used else 1,
            2 if (c.scene_tag or "").lower() in preferred else 0,
            int(c.hook_score),
            0 if clip_has_on_frame_text(c) else 1,
        ),
        reverse=True,
    )
    for clip in ranked:
        if clip.clip_hash not in used:
            return clip
    return ranked[0]


def _safe_transition(name: str | None) -> TransitionType:
    value = (name or "cut").strip().lower()
    if value in _ALLOWED_TRANSITIONS:
        return value  # type: ignore[return-value]
    return "cut"


def _fallback_shots(
    *,
    assignments: list[Any],
    clips: list[ClipManifest],
    target_duration: int,
) -> list[ReferenceShotProfile]:
    if assignments:
        n = len(assignments)
        slice_dur = max(1.0, float(target_duration) / max(1, n))
        shots: list[ReferenceShotProfile] = []
        cursor = 0.0
        for i, assignment in enumerate(assignments):
            idx = int(getattr(assignment, "shot_index", i))
            shots.append(
                ReferenceShotProfile(
                    shot_index=idx,
                    start_seconds=cursor,
                    end_seconds=cursor + slice_dur,
                    duration_seconds=slice_dur,
                    shot_type="Unknown",
                    visual_description="",
                    editorial_role="B-roll",
                    transition_in="cut",
                    transition_out="cut",
                    text_overlay=False,
                )
            )
            cursor += slice_dur
        return shots

    n = min(5, max(1, len(clips)))
    slice_dur = max(1.0, float(target_duration) / n)
    return [
        ReferenceShotProfile(
            shot_index=i,
            start_seconds=i * slice_dur,
            end_seconds=(i + 1) * slice_dur,
            duration_seconds=slice_dur,
            shot_type="Unknown",
            visual_description="",
            editorial_role="B-roll",
            transition_in="cut",
            transition_out="cut",
            text_overlay=False,
        )
        for i in range(n)
    ]


def build_offline_reference_edl(
    *,
    profile: ReferenceStyleProfile,
    assignments: list[Any],
    clips: list[ClipManifest],
    audio: AudioBeatMap | None,
    objective: str,
    target_duration: int,
    brand_id: str | None = None,
    opening_text: str | None = None,
    closing_message: str | None = None,
    provider: str = "offline_template",
    model: str | None = None,
    settings: Settings | None = None,
) -> EditDecisionList:
    """Build a validated EDL from reference shot sequence + user assignments."""
    cfg = settings or get_settings()
    if audio is None:
        raise ProviderError(provider, "Reference EDL requires an audio_hash / beat map.")
    if not clips:
        raise ProviderError(provider, "No analyzed library clips available for reference EDL.")

    clips_by_hash = {c.clip_hash: c for c in clips}
    assign_by_index = {
        int(getattr(a, "shot_index", -1)): a
        for a in assignments
        if getattr(a, "shot_index", None) is not None
    }

    shots = list(profile.shot_sequence or [])
    if not shots:
        shots = _fallback_shots(
            assignments=assignments,
            clips=clips,
            target_duration=target_duration,
        )

    used: set[str] = set()
    segments: list[EDLSegment] = []
    for idx, shot in enumerate(shots):
        shot_index = int(shot.shot_index)
        assignment = assign_by_index.get(shot_index)
        clip: ClipManifest | None = None
        preferred_start: float | None = None
        desired = max(0.8, min(float(shot.duration_seconds or 2.5), float(target_duration)))

        if assignment is not None:
            h = _assignment_clip_hash(assignment)
            if h and h in clips_by_hash:
                clip = clips_by_hash[h]
            start = getattr(assignment, "source_start_seconds", None)
            end = getattr(assignment, "source_end_seconds", None)
            if start is not None and end is not None and float(end) > float(start):
                preferred_start = float(start)
                desired = max(0.8, float(end) - float(start))

        if clip is None:
            clip = _pick_clip(
                clips,
                used=used,
                role=str(shot.editorial_role or ""),
                description=str(shot.visual_description or ""),
            )
        if clip is None:
            continue

        used.add(clip.clip_hash)
        trim_start, trim_end = clamp_segment_to_clip(
            clip,
            desired_duration=desired,
            preferred_start=preferred_start if preferred_start is not None else 0.0,
        )
        transition = "cut" if idx == 0 else _safe_transition(shot.transition_in)
        overlay = ""
        if shot.text_overlay and not clip_has_on_frame_text(clip):
            overlay = "Stay awhile"
        if idx == 0 and opening_text and opening_text.strip() and not clip_has_on_frame_text(clip):
            overlay = opening_text.strip()[:48]
        segments.append(
            EDLSegment(
                segment_id=f"seg_{idx + 1:02d}",
                clip_hash=clip.clip_hash,
                trim_start=trim_start,
                trim_end=trim_end,
                transition=transition,
                vfx="none",
                overlay_text=overlay,
                text_position=clip.text_safe_zone,
            )
        )

    if not segments:
        raise ProviderError(provider, "Could not map reference shots to library clips.")

    # Fit to target duration by adjusting the last segment when possible.
    total = calculate_edl_duration(segments)
    diff = round(float(target_duration) - total, 3)
    if abs(diff) > 0.15:
        last = segments[-1]
        last_clip = clips_by_hash[last.clip_hash]
        new_end = round(last.trim_end + diff, 3)
        if last.trim_start + 0.7 <= new_end <= last_clip.duration_sec:
            segments[-1] = last.model_copy(update={"trim_end": new_end})
        elif diff < 0 and (last.trim_end - last.trim_start) + diff >= 0.8:
            segments[-1] = last.model_copy(update={"trim_end": round(last.trim_end + diff, 3)})

    if closing_message and closing_message.strip():
        for i in range(len(segments) - 1, -1, -1):
            clip = clips_by_hash.get(segments[i].clip_hash)
            if clip_has_on_frame_text(clip):
                continue
            segments[i] = segments[i].model_copy(
                update={
                    "overlay_text": closing_message.strip()[:48],
                    "text_position": "center",
                }
            )
            break

    vibe_hint = (
        "Treebones: Day at Your Pace"
        if brand_id == "treebones"
        else "Nature and Relaxation"
    )
    norm_vibe, vibe_cfg, _brand = resolve_creative_direction(vibe_hint, brand_id=brand_id, settings=cfg)
    vibe_cfg = dict(vibe_cfg)
    vibe_cfg["template_name"] = str(vibe_cfg.get("template_name") or profile.name or "Reference Inspired")
    if objective:
        vibe_cfg["guidance"] = f"{vibe_cfg.get('guidance', '')} Objective: {objective}".strip()
    if opening_text and opening_text.strip():
        vibe_cfg["hook_caption"] = opening_text.strip()[:160]
    if closing_message and closing_message.strip():
        overlays = list(vibe_cfg.get("overlays") or [])
        if overlays:
            overlays[-1] = closing_message.strip()[:48]
            vibe_cfg["overlays"] = overlays

    segments, hook, social, tags = sanitize_story_copy(
        segments=segments,
        hook_caption=str(vibe_cfg.get("hook_caption") or opening_text or "Stay awhile"),
        social_post_caption=str(
            vibe_cfg.get("social_caption") or objective or "A quieter day on the hillside."
        ),
        hashtags=list(vibe_cfg.get("hashtags") or ["#ResortReels"]),
        clips=clips,
        vibe_cfg=vibe_cfg,
        avoid_overlay_phrases=set(),
    )

    notes = [
        f"Offline reference EDL from profile {profile.profile_id}",
        f"Objective: {objective}" if objective else "Reference-inspired cut",
    ]
    if profile.limitations:
        notes.extend(profile.limitations[:3])

    return EditDecisionList(
        edl_id=f"edl_ref_{uuid4().hex[:10]}",
        template_name=str(vibe_cfg.get("template_name") or "Reference Inspired"),
        target_vibe=norm_vibe if norm_vibe else "reference_inspired",
        target_duration_sec=int(target_duration),
        total_duration_sec=calculate_edl_duration(segments),
        hook_caption=hook,
        social_post_caption=social,
        hashtags=tags,
        segments=segments,
        audio_hash=audio.audio_hash,
        audio_start_sec=0.0,
        is_saved_template=False,
        notes=notes,
        reference_profile_id=profile.profile_id,
        schema_version=cfg.cache_schema_version,
        provider=provider,  # type: ignore[arg-type]
        model=model,
        created_at=utc_now(),
    )
