"""Shared EDL validation, beat-alignment reconciliation, and vibe creative directions."""

from __future__ import annotations

from uuid import uuid4

from backend.config import Settings, get_settings
from backend.schemas import (
    AudioBeatMap,
    ClipManifest,
    EDLDraft,
    EDLSegment,
    EditDecisionList,
    ProviderId,
    calculate_edl_duration,
    is_overlap_transition,
    normalize_vibe,
    overlap_duration_for_transition,
    utc_now,
)

VIBE_DIRECTIONS: dict[str, dict] = {
    "POV: Hidden Luxury Escape": {
        "preferred_scenes": ["architecture", "mountain_view", "pool", "room_tour", "sunset", "spa", "nature"],
        "pacing": "medium_cinematic",
        "min_seg_sec": 2.0,
        "max_seg_sec": 4.5,
        "default_transitions": ["cut", "slide", "zoom_in", "wipe"],
        "guidance": (
            "Aspirational and immersive hospitality reveal. Structure: HOOK (0-2s strongest visual) → "
            "PROOF (spaces/amenities) → FEELING (sunset/detail) → soft CTA overlay. "
            "Open hard-cut on the highest hook_score clip; mix slide/wipe sparingly; punchy 2-5 word overlays."
        ),
    },
    "Fast Beat-Drop Montage": {
        "preferred_scenes": ["pool", "activity", "sunset", "people", "mountain_view", "architecture", "food"],
        "pacing": "fast_montage",
        "min_seg_sec": 1.1,
        "max_seg_sec": 2.6,
        "default_transitions": ["cut", "zoom_in", "wipe", "cut"],
        "guidance": (
            "High-energy viral montage. Structure: HOOK → rapid PROOF cuts on beats → DROP visual → CTA. "
            "First 1.5s must be the highest hook_score clip with a 2-4 word ALL-CAPS style overlay. "
            "Prefer hard cuts and zoom_in; use wipe at the drop; keep most overlays empty on filler cuts."
        ),
    },
    "Cozy Slow Morning": {
        "preferred_scenes": ["room_tour", "food", "dining", "nature", "mountain_view", "spa"],
        "pacing": "slow_relaxed",
        "min_seg_sec": 2.8,
        "max_seg_sec": 5.2,
        "default_transitions": ["fade", "slide", "zoom_in"],
        "guidance": (
            "Relaxed morning atmosphere with soft fades/slides, calm visual progression, and sparse text. "
            "Still open with the strongest cozy hook (coffee/light/view); prioritize room, food, nature."
        ),
    },
    "Food and Sunset Highlights": {
        "preferred_scenes": ["food", "dining", "sunset", "bonfire", "pool", "mountain_view"],
        "pacing": "medium_warm",
        "min_seg_sec": 1.8,
        "max_seg_sec": 3.8,
        "default_transitions": ["cut", "wipe", "zoom_in", "slide"],
        "guidance": (
            "Warm evening hospitality story: food close-ups → dining atmosphere → sunset/fire. "
            "Open on the most appetizing or golden-hour hook; factual inviting overlays only; never invent dishes."
        ),
    },
    "Nature and Relaxation": {
        "preferred_scenes": ["nature", "spa", "mountain_view", "pool", "bonfire", "sunset"],
        "pacing": "slow_relaxed",
        "min_seg_sec": 2.6,
        "max_seg_sec": 4.8,
        "default_transitions": ["fade", "slide", "zoom_in"],
        "guidance": (
            "Restorative nature and wellness pacing. Favor serene landscapes, water, spa, and firelight. "
            "Gentle fades/slides; uncluttered short overlays; still protect a strong opening landscape hook."
        ),
    },
}


def get_vibe_config(vibe: str) -> tuple[str, dict]:
    """Return normalized vibe name and creative direction metadata."""
    norm = normalize_vibe(vibe)
    if norm in VIBE_DIRECTIONS:
        return norm, VIBE_DIRECTIONS[norm]
    return norm, VIBE_DIRECTIONS["POV: Hidden Luxury Escape"]


def build_beat_grid(
    audio: AudioBeatMap,
    target_duration: int,
    pacing: str,
    audio_start_sec: float = 0.0,
) -> list[float]:
    """Build target cumulative boundary timestamps (excluding 0.0) aligned to audio beats."""
    min_seg = 1.1 if pacing == "fast_montage" else (2.6 if pacing == "slow_relaxed" else 1.8)
    max_seg = 2.6 if pacing == "fast_montage" else (5.0 if pacing == "slow_relaxed" else 3.8)

    # We shift the relevant cut timestamps back to 0.0 to match the audio trimming in FFmpeg.
    start = audio_start_sec
    end = start + target_duration
    
    # Take cuts in the desired window and zero-reference them
    raw_cuts = [
        round(c - start, 3) 
        for c in audio.cut_timestamps 
        if start + 0.6 <= c <= end + 0.5
    ]

    # Extend beat grid using BPM if audio track is shorter than target_duration
    if (not raw_cuts or raw_cuts[-1] < target_duration - min_seg) and audio.bpm and audio.bpm > 20:
        beat_sec = 60.0 / audio.bpm
        step_beats = 2 if pacing == "fast_montage" else (6 if pacing == "slow_relaxed" else 4)
        interval = max(min_seg, min(max_seg, beat_sec * step_beats))
        cursor = raw_cuts[-1] + interval if raw_cuts else interval
        while cursor <= target_duration + 0.25:
            raw_cuts.append(round(cursor, 3))
            cursor += interval

    selected: list[float] = []
    last = 0.0
    for ts in raw_cuts:
        delta = ts - last
        if delta < min_seg:
            continue
        if delta > max_seg:
            # Split long gap evenly
            n_parts = max(2, int(round(delta / ((min_seg + max_seg) / 2))))
            part_len = delta / n_parts
            for i in range(1, n_parts + 1):
                split_t = round(last + part_len * i, 3)
                if split_t <= target_duration + 0.25:
                    selected.append(split_t)
                    last = split_t
        else:
            if ts <= target_duration + 0.25:
                selected.append(round(ts, 3))
                last = ts

    # Ensure we reach target_duration cleanly
    if not selected:
        count = max(3, int(round(target_duration / ((min_seg + max_seg) / 2))))
        step = target_duration / count
        selected = [round(step * i, 3) for i in range(1, count + 1)]
    elif target_duration - selected[-1] >= min_seg * 0.7:
        selected.append(float(target_duration))
    else:
        selected[-1] = float(target_duration)

    return selected


def clamp_segment_to_clip(
    clip: ClipManifest,
    desired_duration: float,
    preferred_start: float | None = None,
) -> tuple[float, float]:
    """Choose a valid [trim_start, trim_end] within clip bounds matching desired_duration."""
    max_dur = clip.duration_sec
    dur = min(max_dur, max(0.5, desired_duration))

    start = preferred_start if preferred_start is not None else clip.best_segment_start
    start = max(0.0, min(start, max(0.0, max_dur - dur)))
    end = min(max_dur, start + dur)
    if end - start < 0.5 and max_dur >= 0.5:
        start = 0.0
        end = min(max_dur, max(0.5, dur))
    return round(start, 3), round(end, 3)


def check_vibe_scene_notes(clips: list[ClipManifest], vibe: str) -> list[str]:
    """Generate transparent adaptation notes when a preset's signature footage is absent."""
    notes: list[str] = []
    tags = {c.scene_tag.lower() for c in clips}
    if all(not c.analyzed and not c.manually_tagged for c in clips):
        notes.append(
            "Clips are currently unanalyzed (Offline Template Mode). Switch to Gemini/Ollama for semantic tags or add manual tags."
        )
        return notes

    if vibe == "Food and Sunset Highlights" and not (tags & {"food", "dining", "sunset"}):
        notes.append(
            "No food, dining, or sunset scenes were found in the selected clips; adapted sequence using best available resort footage."
        )
    elif vibe == "Cozy Slow Morning" and not (tags & {"room_tour", "food", "dining", "nature"}):
        notes.append(
            "No room, food, or nature scenes were found; adapted Cozy Slow Morning pacing to available clips."
        )
    return notes


def reconcile_edl_draft(
    draft: EDLDraft,
    *,
    clips: list[ClipManifest],
    audio: AudioBeatMap,
    vibe: str,
    target_duration: int,
    provider: ProviderId,
    model: str | None,
    settings: Settings | None = None,
    extra_notes: list[str] | None = None,
) -> EditDecisionList:
    """Validate an AI-generated EDLDraft against real clip bounds, beats, and target duration."""
    cfg = settings or get_settings()
    norm_vibe, vibe_cfg = get_vibe_config(vibe)
    clips_by_hash = {c.clip_hash: c for c in clips}
    ranked_clips = sorted(clips, key=lambda c: c.hook_score, reverse=True)

    segments: list[EDLSegment] = []
    last_hash: str | None = None

    for idx, seg_draft in enumerate(draft.segments):
        clip = clips_by_hash.get(seg_draft.clip_hash)
        if clip is None:
            # Attempt unambiguous prefix match if LLM abbreviated hash
            prefix_matches = [c for h, c in clips_by_hash.items() if h.startswith(seg_draft.clip_hash)]
            if len(prefix_matches) == 1:
                clip = prefix_matches[0]
            else:
                clip = next((c for c in ranked_clips if c.clip_hash != last_hash), ranked_clips[0])

        req_dur = max(0.8, seg_draft.trim_end - seg_draft.trim_start)
        trim_start, trim_end = clamp_segment_to_clip(
            clip,
            desired_duration=req_dur,
            preferred_start=seg_draft.trim_start,
        )
        # Opening segment must hard-cut; later overlap transitions stay as drafted
        if idx == 0 and is_overlap_transition(seg_draft.transition):
            transition = "cut"
        else:
            transition = seg_draft.transition
        text_pos = seg_draft.text_position or clip.text_safe_zone

        segments.append(
            EDLSegment(
                segment_id=f"seg_{idx + 1:02d}",
                clip_hash=clip.clip_hash,
                trim_start=trim_start,
                trim_end=trim_end,
                transition=transition,
                overlay_text=seg_draft.overlay_text.strip(),
                text_position=text_pos,
            )
        )
        last_hash = clip.clip_hash

    # Sacred first 1.5–2.5s: force highest hook_score clip as opener when available
    if ranked_clips and segments:
        best = ranked_clips[0]
        if segments[0].clip_hash != best.clip_hash:
            open_dur = min(2.5, max(1.4, segments[0].trim_end - segments[0].trim_start))
            ts, te = clamp_segment_to_clip(
                best,
                desired_duration=open_dur,
                preferred_start=best.best_segment_start,
            )
            opener_overlay = segments[0].overlay_text.strip()
            if not opener_overlay:
                opener_overlay = (draft.hook_caption or "").strip()[:48]
            segments[0] = segments[0].model_copy(
                update={
                    "clip_hash": best.clip_hash,
                    "trim_start": ts,
                    "trim_end": te,
                    "transition": "cut",
                    "overlay_text": opener_overlay,
                    "text_position": best.text_safe_zone,
                }
            )
            last_hash = best.clip_hash

    # Reconcile total_duration_sec to closely match target_duration (within +-0.75s)
    current_total = calculate_edl_duration(segments)
    tolerance = 0.75

    if abs(current_total - target_duration) > tolerance:
        # Step 1: Adjust existing segment trims proportionally (respecting clip bounds)
        fade_overlap_total = sum(
            min(
                overlap_duration_for_transition(segments[i].transition),
                (segments[i - 1].trim_end - segments[i - 1].trim_start) * (
                    0.45 if segments[i].transition in {"slide", "wipe"} else 0.4
                ),
                (segments[i].trim_end - segments[i].trim_start) * (
                    0.45 if segments[i].transition in {"slide", "wipe"} else 0.4
                ),
            )
            for i in range(1, len(segments))
            if is_overlap_transition(segments[i].transition)
        )
        desired_sum = float(target_duration) + fade_overlap_total
        raw_sum = sum(s.trim_end - s.trim_start for s in segments)
        scale = desired_sum / raw_sum if raw_sum > 0 else 1.0

        adjusted: list[EDLSegment] = []
        for s in segments:
            clip = clips_by_hash[s.clip_hash]
            new_dur = max(0.8, min(clip.duration_sec, (s.trim_end - s.trim_start) * scale))
            ts, te = clamp_segment_to_clip(clip, new_dur, preferred_start=s.trim_start)
            adjusted.append(s.model_copy(update={"trim_start": ts, "trim_end": te}))
        segments = adjusted
        current_total = calculate_edl_duration(segments)

    # Step 2: If still short (e.g. clips were shorter than scaled duration), append non-adjacent clips
    guard = 0
    while current_total < target_duration - tolerance and guard < 20:
        guard += 1
        needed = target_duration - current_total
        last_h = segments[-1].clip_hash if segments else None
        candidate = next((c for c in ranked_clips if c.clip_hash != last_h), ranked_clips[0])
        seg_dur = min(candidate.duration_sec, max(1.2, min(needed + (0.25 if len(segments) > 0 else 0.0), vibe_cfg["max_seg_sec"])))
        ts, te = clamp_segment_to_clip(candidate, seg_dur)
        segments.append(
            EDLSegment(
                segment_id=f"seg_{len(segments) + 1:02d}",
                clip_hash=candidate.clip_hash,
                trim_start=ts,
                trim_end=te,
                transition="cut",
                overlay_text="",
                text_position=candidate.text_safe_zone,
            )
        )
        current_total = calculate_edl_duration(segments)

    # Step 3: If still slightly over target_duration, trim the last segment(s) down cleanly
    while current_total > target_duration + tolerance and len(segments) > 1:
        excess = current_total - target_duration
        last_seg = segments[-1]
        last_dur = last_seg.trim_end - last_seg.trim_start
        if last_dur - excess >= 0.9:
            segments[-1] = last_seg.model_copy(update={"trim_end": round(last_seg.trim_end - excess, 3)})
        else:
            segments.pop()
        current_total = calculate_edl_duration(segments)

    # Final exact trim tweak on last segment if within reach of clip duration
    current_total = calculate_edl_duration(segments)
    diff = round(target_duration - current_total, 3)
    if abs(diff) > 0.1 and segments:
        last_seg = segments[-1]
        last_clip = clips_by_hash[last_seg.clip_hash]
        proposed_end = round(last_seg.trim_end + diff, 3)
        if last_seg.trim_start + 0.7 <= proposed_end <= last_clip.duration_sec:
            segments[-1] = last_seg.model_copy(update={"trim_end": proposed_end})
        elif proposed_end > last_clip.duration_sec and last_seg.trim_start > 0:
            # Shift trim_start earlier to recover headroom
            needed_dur = (last_seg.trim_end - last_seg.trim_start) + diff
            if 0.7 <= needed_dur <= last_clip.duration_sec:
                ns, ne = clamp_segment_to_clip(last_clip, needed_dur, preferred_start=0.0)
                segments[-1] = last_seg.model_copy(update={"trim_start": ns, "trim_end": ne})

    notes = check_vibe_scene_notes(clips, norm_vibe)
    if extra_notes:
        notes.extend(extra_notes)

    edl_id = f"edl_{uuid4().hex[:12]}"
    return EditDecisionList(
        edl_id=edl_id,
        template_name=draft.template_name.strip(),
        target_vibe=norm_vibe,
        target_duration_sec=target_duration,
        total_duration_sec=calculate_edl_duration(segments),
        hook_caption=draft.hook_caption.strip(),
        social_post_caption=draft.social_post_caption.strip(),
        hashtags=draft.hashtags,
        segments=segments,
        audio_hash=audio.audio_hash,
        is_saved_template=False,
        notes=notes,
        schema_version=cfg.cache_schema_version,
        provider=provider,
        model=model,
        created_at=utc_now(),
    )


def validate_edl_against_clips(
    edl: EditDecisionList,
    clips_by_hash: dict[str, ClipManifest],
) -> None:
    """Strictly validate user-edited EDL segments against cached ClipManifests before rendering."""
    if not edl.segments:
        raise ValueError("EDL must contain at least one segment")

    for idx, seg in enumerate(edl.segments, start=1):
        clip = clips_by_hash.get(seg.clip_hash)
        if clip is None:
            raise ValueError(f"Segment {idx} references missing clip hash {seg.clip_hash}")
        if seg.trim_start < 0:
            raise ValueError(f"Segment {idx} trim_start cannot be negative")
        if seg.trim_end <= seg.trim_start:
            raise ValueError(f"Segment {idx} trim_end must be greater than trim_start")
        if seg.trim_end > clip.duration_sec + 0.05:
            raise ValueError(
                f"Segment {idx} trim_end ({seg.trim_end:.2f}s) exceeds clip duration ({clip.duration_sec:.2f}s)"
            )
