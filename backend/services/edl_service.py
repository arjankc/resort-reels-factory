"""Shared EDL validation, beat-alignment reconciliation, and vibe creative directions."""

from __future__ import annotations

import re
from uuid import uuid4

from backend.brand_loader import (
    BrandProfile,
    campaign_as_vibe_cfg,
    format_brand_context,
    load_brand,
)
from backend.config import Settings, get_settings
from backend.schemas import (
    SUGGESTED_SCENE_TAGS,
    AudioBeatMap,
    ClipManifest,
    EDLDraft,
    EDLSegment,
    EditDecisionList,
    ProviderId,
    SegmentVfx,
    calculate_edl_duration,
    is_overlap_transition,
    normalize_vibe,
    overlap_duration_for_transition,
    overlap_ratio_for_transition,
    utc_now,
)

# Common one-word moods / taxonomy leftovers models copy into overlay_text.
_TAXONOMY_MOOD_WORDS = frozenset(
    {
        "cozy",
        "serene",
        "relaxed",
        "warm",
        "calm",
        "peaceful",
        "luxury",
        "luxurious",
        "romantic",
        "vibrant",
        "elegant",
        "quiet",
        "escape",
        "room",
        "dining",
        "spa",
        "pool",
        "food",
        "nature",
        "architecture",
        "sunset",
        "activity",
        "people",
        "other",
        "unanalyzed",
    }
)

VIBE_DIRECTIONS: dict[str, dict] = {
    "POV: Hidden Luxury Escape": {
        "preferred_scenes": ["architecture", "mountain_view", "pool", "room_view", "sunset", "spa", "nature"],
        "pacing": "medium_cinematic",
        "min_seg_sec": 2.0,
        "max_seg_sec": 4.5,
        "default_transitions": ["cut", "slide", "cut", "wipe", "zoom_in", "circleopen", "fadeblack"],
        "guidance": (
            "Aspirational and immersive hospitality reveal. Structure: HOOK (0-2s strongest visual) -> "
            "PROOF (spaces/amenities) -> FEELING (sunset/detail) -> soft CTA overlay. "
            "Open hard-cut on the highest hook_score clip; cut-heavy mid with one showcase wipe/slide; "
            "fadeblack close; warm_grade on amenity proof; punchy 2-5 word overlays."
        ),
        "template_name": "Luxury Escape Seed Recipe",
        "hook_caption": "POV: You found your quiet escape",
        "social_caption": "Stepping away from the noise for golden light, calm spaces, and slow resort hours.",
        "hashtags": ["#ResortEscape", "#LuxuryTravel", "#HiddenGem", "#HospitalityReels", "#TravelMoments"],
        "overlays": ["POV: Hidden escape", "", "Slow down here", "", "Save this spot"],
    },
    "Fast Beat-Drop Montage": {
        "preferred_scenes": ["pool", "activity", "sunset", "people", "mountain_view", "architecture", "food"],
        "pacing": "fast_montage",
        "min_seg_sec": 1.1,
        "max_seg_sec": 2.6,
        "default_transitions": ["cut", "cut", "zoom_in", "wipe", "cut", "zoom_out", "cut"],
        "guidance": (
            "High-energy viral montage. Structure: HOOK -> rapid PROOF cuts on beats -> DROP visual -> CTA. "
            "First ~1.2s must be the highest hook_score clip with a 2-4 word hook overlay. "
            "Prefer hard cuts and zoom_in/zoom_out; wipe at the drop; "
            "set vfx=flash on the drop hit; keep most overlays empty on filler cuts."
        ),
        "template_name": "Fast Beat-Drop Montage Recipe",
        "hook_caption": "Wait for the beat drop",
        "social_caption": "Every frame synced to the rhythm. A quick look around the property from sunrise to dusk.",
        "hashtags": ["#TravelMontage", "#BeatDrop", "#ResortVibes", "#ReelsEdit", "#WeekendEscape"],
        "overlays": ["Wait for it", "", "Right on cue", "", "Weekend mode"],
    },
    "Cozy Slow Morning": {
        "preferred_scenes": ["room_view", "food", "dining", "nature", "mountain_view", "spa"],
        "pacing": "slow_relaxed",
        "min_seg_sec": 2.8,
        "max_seg_sec": 5.2,
        "default_transitions": ["cut", "fade", "slide", "fadeblack", "zoom_in", "fade"],
        "guidance": (
            "Relaxed morning atmosphere with soft fades/fadeblack/slides after a hard-cut hook. "
            "Open with the strongest cozy hook (coffee/light/view); prioritize room, food, nature; "
            "prefer vfx=warm_grade on lingering amenity shots; linger on the close."
        ),
        "template_name": "Cozy Slow Morning Recipe",
        "hook_caption": "Mornings like this",
        "social_caption": "Unrushed mornings, soft light, and peaceful views before the day begins.",
        "hashtags": ["#SlowMorning", "#CozyStay", "#MorningRoutine", "#ResortLife", "#PeacefulSpaces"],
        "overlays": ["Slow mornings", "", "No rush today", "", "Stay awhile"],
    },
    "Food and Sunset Highlights": {
        "preferred_scenes": ["food", "dining", "sunset", "bonfire", "pool", "mountain_view"],
        "pacing": "medium_warm",
        "min_seg_sec": 1.8,
        "max_seg_sec": 3.8,
        "default_transitions": ["cut", "wipe", "cut", "zoom_in", "circleopen", "slide", "fade"],
        "guidance": (
            "Warm evening hospitality story: food close-ups -> dining atmosphere -> sunset/fire. "
            "Open hard-cut on the most appetizing or golden-hour hook; factual inviting overlays only; never invent dishes; "
            "use warm_grade on food/sunset beats and circleopen or fade for peak golden hour."
        ),
        "template_name": "Food & Sunset Highlights Recipe",
        "hook_caption": "Golden hour & table views",
        "social_caption": "From afternoon light to evening dining moments worth lingering over.",
        "hashtags": ["#GoldenHour", "#ResortDining", "#SunsetViews", "#Hospitality", "#EveningVibes"],
        "overlays": ["Golden hour", "", "Table views", "", "Until sunset"],
    },
    "Nature and Relaxation": {
        "preferred_scenes": ["nature", "spa", "mountain_view", "pool", "bonfire", "sunset"],
        "pacing": "slow_relaxed",
        "min_seg_sec": 2.6,
        "max_seg_sec": 4.8,
        "default_transitions": ["cut", "fade", "slide", "fadeblack", "zoom_out", "slide"],
        "guidance": (
            "Restorative nature and wellness pacing. Favor serene landscapes, water, spa, and firelight. "
            "Hard-cut hook then gentle fades/fadeblack/slides and zoom_out reveals; uncluttered short overlays; "
            "warm_grade on spa/nature proof; protect a strong opening landscape hook."
        ),
        "template_name": "Nature & Relaxation Recipe",
        "hook_caption": "Breathe in the quiet",
        "social_caption": "Surrounded by fresh air, calm water, and open skies.",
        "hashtags": ["#NatureRetreat", "#WellnessTravel", "#Relaxation", "#ScenicStay", "#Unwind"],
        "overlays": ["Breathe out", "", "Quiet air", "", "Reset here"],
    },
}


def get_vibe_config(vibe: str) -> tuple[str, dict]:
    """Return normalized vibe name and creative direction metadata."""
    norm = normalize_vibe(vibe)
    if norm in VIBE_DIRECTIONS:
        return norm, dict(VIBE_DIRECTIONS[norm])
    return norm, dict(VIBE_DIRECTIONS["POV: Hidden Luxury Escape"])


def resolve_creative_direction(
    vibe: str,
    brand_id: str | None = None,
    settings: Settings | None = None,
    *,
    viral_cut: bool = False,
) -> tuple[str, dict, BrandProfile | None]:
    """Resolve vibe config, optionally merging a local brand pack campaign + prompt block."""
    from backend.services.edit_craft import apply_viral_cut_overrides

    brand = load_brand(brand_id, settings)
    cleaned = vibe.strip()
    if brand:
        for campaign in brand.campaigns:
            if campaign.name.lower() == cleaned.lower():
                vibe_cfg = campaign_as_vibe_cfg(campaign)
                guidance = str(vibe_cfg.get("guidance") or "").rstrip()
                brand_block = format_brand_context(brand)
                if brand_block:
                    vibe_cfg["guidance"] = f"{guidance}\n\n{brand_block}".strip()
                vibe_cfg["brand_prompt_block"] = brand.prompt_block
                vibe_cfg["avoid_phrases"] = list(brand.avoid_phrases)
                if not vibe_cfg.get("hashtags") and brand.hashtag_preferences:
                    vibe_cfg["hashtags"] = list(brand.hashtag_preferences[:8])
                if viral_cut:
                    vibe_cfg = apply_viral_cut_overrides(vibe_cfg)
                return campaign.name, vibe_cfg, brand

    norm, vibe_cfg = get_vibe_config(vibe)
    vibe_cfg = dict(vibe_cfg)
    if brand:
        brand_block = format_brand_context(brand)
        guidance = str(vibe_cfg.get("guidance") or "").rstrip()
        if brand_block:
            vibe_cfg["guidance"] = f"{guidance}\n\n{brand_block}".strip()
        vibe_cfg["brand_prompt_block"] = brand.prompt_block
        vibe_cfg["avoid_phrases"] = list(brand.avoid_phrases)
    if viral_cut:
        vibe_cfg = apply_viral_cut_overrides(vibe_cfg)
    return norm, vibe_cfg, brand


def _normalize_overlay_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.strip().lower()).strip()


def _taxonomy_forbidden_keys(clips: list[ClipManifest]) -> frozenset[str]:
    keys = set(SUGGESTED_SCENE_TAGS) | set(_TAXONOMY_MOOD_WORDS)
    for clip in clips:
        keys.add(_normalize_overlay_key(clip.scene_tag))
        keys.add(_normalize_overlay_key(clip.mood))
        # Underscored tags also appear as spaced words: room_view -> room view / roomview
        keys.add(clip.scene_tag.replace("_", " ").lower())
        keys.add(clip.scene_tag.replace("_", "").lower())
    return frozenset(k for k in keys if k)


def is_weak_overlay_text(text: str, *, forbidden: frozenset[str]) -> bool:
    """True when overlay is empty of story value (taxonomy / one-word mood tag)."""
    from backend.services.overlay_craft import is_literal_scene_label

    cleaned = text.strip()
    if not cleaned:
        return False  # empty filler overlays are intentional
    if is_literal_scene_label(cleaned):
        return True
    key = _normalize_overlay_key(cleaned)
    if not key:
        return True
    if key in forbidden:
        return True
    tokens = key.split()
    if len(tokens) == 1 and (tokens[0] in forbidden or len(tokens[0]) <= 12 and tokens[0] in _TAXONOMY_MOOD_WORDS):
        return True
    # Underscore taxonomy like room_view written as "Room view"
    if len(tokens) <= 2 and "".join(tokens) in {t.replace("_", "") for t in SUGGESTED_SCENE_TAGS}:
        return True
    # "Serene spa" / "Cozy room" — every token is still taxonomy, not a story beat
    if 1 < len(tokens) <= 3 and all(t in forbidden for t in tokens):
        return True
    return False


def is_weak_hook_caption(text: str, *, forbidden: frozenset[str]) -> bool:
    cleaned = text.strip()
    if not cleaned:
        return True
    tokens = _normalize_overlay_key(cleaned).split()
    if len(tokens) <= 2 and is_weak_overlay_text(cleaned, forbidden=forbidden):
        return True
    if len(tokens) <= 1:
        return True
    return False


def _contains_avoid_phrase(text: str, avoid_phrases: list[str]) -> bool:
    """True when copy includes a brand-banned fluff phrase."""
    if not text or not avoid_phrases:
        return False
    lowered = text.lower()
    return any(phrase.lower() in lowered for phrase in avoid_phrases if phrase and phrase.strip())


# Overlay words that claim a specific product/experience — must be grounded in the clip.
_COFFEE_CLAIM_TOKENS = frozenset(
    {"coffee", "sip", "cup", "espresso", "latte", "brew", "roastery", "mug", "pour"}
)
_FOOD_CLAIM_TOKENS = frozenset(
    {"food", "dish", "plate", "lunch", "dinner", "meal", "bite", "appetite", "pizza", "taste"}
)
_FOOD_SCENE_TAGS = frozenset({"food", "dining"})
_COFFEE_CLIP_CUES = frozenset(
    {"coffee", "espresso", "latte", "cup", "mug", "brew", "roastery", "pour-over", "pour over"}
)
_FOOD_CLIP_CUES = frozenset(
    {"pizza", "pasta", "burger", "salad", "dish", "plate", "meal", "food", "dining", "lunch", "dinner"}
)
# Atmosphere / nature lines that must not land on buffet / dining beats.
_NATURE_CLAIM_CUES = (
    "fresh air",
    "among the trees",
    "closer to nature",
    "breathe a little",
    "breathe out",
    "quiet green",
    "quiet air",
    "unhurried air",
    "leaf-light",
    "leaf light",
    "hillside hush",
    "hillside hours",
    "valley lights",
    "cool water",
    "soft water",
    "still blue",
)


def _clip_evidence_blob(clip: ClipManifest) -> str:
    return " ".join(
        [
            clip.scene_tag or "",
            clip.mood or "",
            clip.visual_summary or "",
            clip.filename or "",
        ]
    ).lower()


def overlay_conflicts_with_clip(overlay: str, clip: ClipManifest | None) -> bool:
    """True when on-screen copy names coffee/food that the frame does not support."""
    if clip is None or not overlay.strip():
        return False
    text = _normalize_overlay_key(overlay)
    if not text:
        return False
    blob = _clip_evidence_blob(clip)
    tag = (clip.scene_tag or "").lower()
    # "coffee outside" / "slow sip" claim a beverage the frame must support.
    coffee_claim = any(tok in text for tok in _COFFEE_CLAIM_TOKENS)
    food_claim = any(tok in text for tok in _FOOD_CLAIM_TOKENS)
    coffee_evidence = any(cue in blob for cue in _COFFEE_CLIP_CUES)
    food_evidence = tag in _FOOD_SCENE_TAGS or any(cue in blob for cue in _FOOD_CLIP_CUES)

    # "Coffee outside" / "Slow sip" require beverage cues in the frame — not pizza-only dining.
    if coffee_claim and not coffee_evidence:
        return True
    # Food-forward copy over pure nature / architecture with no dining cues.
    if food_claim and not food_evidence and tag in {"nature", "mountain_view", "architecture", "spa", "sunset"}:
        return True
    # Nature / atmosphere copy on buffet or dining frames (Fresh air on food).
    nature_claim = any(cue in text for cue in _NATURE_CLAIM_CUES)
    if nature_claim and tag in _FOOD_SCENE_TAGS:
        return True
    return False


def collect_recent_overlay_phrases(*, limit_edls: int = 40) -> set[str]:
    """Lowercased overlay phrases from recent cached EDLs — soft cross-reel uniqueness."""
    try:
        from backend.cache_store import CacheStore
        from backend.config import get_settings

        edls = CacheStore(get_settings()).list_templates()[: max(1, limit_edls)]
    except Exception:
        return set()
    used: set[str] = set()
    for edl in edls:
        for seg in edl.segments:
            text = (seg.overlay_text or "").strip().lower()
            if text:
                used.add(text)
    return used


def uniquify_overlays_within_edl(segments: list[EDLSegment]) -> list[EDLSegment]:
    """Clear duplicate non-empty overlay phrases within a single reel."""
    seen: set[str] = set()
    out: list[EDLSegment] = []
    for seg in segments:
        text = (seg.overlay_text or "").strip()
        key = text.lower()
        if text and key in seen:
            out.append(seg.model_copy(update={"overlay_text": ""}))
            continue
        if text:
            seen.add(key)
        out.append(seg)
    return out


def grounded_overlay_for_clip(
    preferred: str,
    clip: ClipManifest | None,
    *,
    phrase_pool: list[str],
    allow_empty: bool = True,
    avoid_phrases: set[str] | None = None,
) -> str:
    """Keep preferred overlay when it fits the clip; otherwise pick a fitting fallback or clear."""
    avoid = {p.lower() for p in (avoid_phrases or set()) if p}
    candidate = (preferred or "").strip()
    if (
        candidate
        and candidate.lower() not in avoid
        and not overlay_conflicts_with_clip(candidate, clip)
    ):
        return candidate

    for phrase in phrase_pool:
        p = phrase.strip()
        if not p or p.lower() in avoid:
            continue
        if clip is None or not overlay_conflicts_with_clip(p, clip):
            return p

    if clip is not None:
        tag = (clip.scene_tag or "").lower()
        blob = _clip_evidence_blob(clip)
        fallbacks = []
        if any(cue in blob for cue in _COFFEE_CLIP_CUES):
            fallbacks.append("Coffee outside")
        if tag in _FOOD_SCENE_TAGS or any(cue in blob for cue in _FOOD_CLIP_CUES):
            fallbacks.append("Worth slowing down")
        if tag in {"nature", "mountain_view", "sunset"}:
            fallbacks.append("Among the trees")
        if tag == "people":
            fallbacks.append("Good company")
        for fb in fallbacks:
            if fb.lower() not in avoid:
                return fb

    if allow_empty:
        return ""
    if candidate and candidate.lower() not in avoid:
        return candidate
    # Never default to another campaign's CTA ("Take a break") — use a neutral brand line.
    for phrase in phrase_pool:
        p = phrase.strip()
        if p and p.lower() not in avoid and p.lower() != "take a break":
            return p
    return "Find your pace"


def sanitize_story_copy(
    *,
    segments: list[EDLSegment],
    hook_caption: str,
    social_post_caption: str,
    hashtags: list[str],
    clips: list[ClipManifest],
    vibe_cfg: dict,
    avoid_overlay_phrases: set[str] | None = None,
) -> tuple[list[EDLSegment], str, str, list[str]]:
    """Replace taxonomy/one-word overlays and weak hooks with vibe-native story phrases."""
    from backend.services.overlay_craft import (
        apply_overlay_craft,
        clip_has_on_frame_text,
        extract_named_subjects,
        library_looks_like_engagement,
        vibe_suggests_engagement,
    )

    forbidden = _taxonomy_forbidden_keys(clips)
    avoid_phrases = [str(p) for p in (vibe_cfg.get("avoid_phrases") or []) if str(p).strip()]
    recipe_overlays: list[str] = list(vibe_cfg.get("overlays") or [])
    fallback_hook = str(vibe_cfg.get("hook_caption") or "POV: You found your quiet escape")
    fallback_social = str(vibe_cfg.get("social_caption") or social_post_caption)
    fallback_tags = list(vibe_cfg.get("hashtags") or hashtags)
    clips_by_hash = {c.clip_hash: c for c in clips}
    engagement_mode = vibe_suggests_engagement(vibe_cfg) or library_looks_like_engagement(clips)
    named_subjects = extract_named_subjects(clips) if engagement_mode else None
    recent_avoid = {
        p.lower()
        for p in (avoid_overlay_phrases if avoid_overlay_phrases is not None else collect_recent_overlay_phrases())
        if p
    }

    phrase_pool = [p for p in recipe_overlays if p.strip()]
    phrase_idx = 0

    def next_phrase() -> str:
        nonlocal phrase_idx
        if not phrase_pool:
            return "Celebrate here" if engagement_mode else "Stay awhile"
        for _ in range(len(phrase_pool)):
            phrase = phrase_pool[phrase_idx % len(phrase_pool)]
            phrase_idx += 1
            if phrase.strip().lower() not in recent_avoid:
                return phrase
        phrase = phrase_pool[phrase_idx % len(phrase_pool)]
        phrase_idx += 1
        return phrase

    def needs_story_fix(text: str) -> bool:
        return (
            is_weak_overlay_text(text, forbidden=forbidden)
            or _contains_avoid_phrase(text, avoid_phrases)
        )

    sanitized: list[EDLSegment] = []
    for idx, seg in enumerate(segments):
        overlay = seg.overlay_text.strip()
        recipe_slot = recipe_overlays[idx] if idx < len(recipe_overlays) else None
        clip = clips_by_hash.get(seg.clip_hash)

        # Welcome boards / name plaques already carry readable text.
        if clip_has_on_frame_text(clip):
            sanitized.append(seg.model_copy(update={"overlay_text": ""}))
            continue

        if idx == 0:
            # Opener must always carry a punchy story line.
            if named_subjects:
                overlay = named_subjects
            elif needs_story_fix(overlay) or not overlay:
                if (
                    recipe_slot
                    and recipe_slot.strip()
                    and not needs_story_fix(recipe_slot)
                ):
                    overlay = recipe_slot.strip()
                elif (
                    hook_caption.strip()
                    and not is_weak_hook_caption(hook_caption, forbidden=forbidden)
                    and not _contains_avoid_phrase(hook_caption, avoid_phrases)
                ):
                    overlay = hook_caption.strip()[:48]
                else:
                    overlay = next_phrase()
            overlay = grounded_overlay_for_clip(
                overlay,
                clip,
                phrase_pool=phrase_pool,
                allow_empty=False,
                avoid_phrases=recent_avoid,
            )
        elif recipe_slot == "":
            # Preserve sparse filler pattern from vibe recipe.
            overlay = ""
        else:
            if needs_story_fix(overlay):
                if recipe_slot and recipe_slot.strip() and not needs_story_fix(recipe_slot):
                    overlay = recipe_slot.strip()
                elif recipe_slot and recipe_slot.strip():
                    overlay = recipe_slot.strip()
                else:
                    # Alternate empty filler vs story phrase for slots beyond the recipe.
                    overlay = next_phrase() if idx % 2 == 0 else ""
            overlay = grounded_overlay_for_clip(
                overlay,
                clip,
                phrase_pool=phrase_pool,
                allow_empty=True,
                avoid_phrases=recent_avoid,
            )

        sanitized.append(seg.model_copy(update={"overlay_text": overlay}))

    # Final craft pass: re-home names off signage, kill literal labels, engagement beats.
    sanitized = apply_overlay_craft(
        sanitized,
        clips,
        phrase_pool=phrase_pool,
        force_engagement=engagement_mode,
    )
    sanitized = uniquify_overlays_within_edl(sanitized)
    # Opener must not be empty after craft (unless every clip is signage).
    if sanitized and not sanitized[0].overlay_text.strip():
        opener_clip = clips_by_hash.get(sanitized[0].clip_hash)
        if not clip_has_on_frame_text(opener_clip):
            opener = named_subjects or next_phrase()
            sanitized[0] = sanitized[0].model_copy(update={"overlay_text": opener})
        else:
            for i, seg in enumerate(sanitized):
                clip = clips_by_hash.get(seg.clip_hash)
                if clip_has_on_frame_text(clip):
                    continue
                fill = named_subjects or next_phrase()
                sanitized[i] = seg.model_copy(update={"overlay_text": fill})
                break

    hook = hook_caption.strip()
    if (
        is_weak_hook_caption(hook, forbidden=forbidden)
        or _contains_avoid_phrase(hook, avoid_phrases)
    ):
        hook = named_subjects or fallback_hook

    social = social_post_caption.strip()
    if (
        not social
        or is_weak_hook_caption(social, forbidden=forbidden)
        or _contains_avoid_phrase(social, avoid_phrases)
    ):
        social = fallback_social

    tags = [t.strip() for t in hashtags if t and t.strip()]
    if len(tags) < 2:
        tags = fallback_tags

    return sanitized, hook, social, tags


def build_beat_grid(
    audio: AudioBeatMap,
    target_duration: int,
    pacing: str,
    audio_start_sec: float = 0.0,
) -> list[float]:
    """Build target cumulative boundary timestamps (excluding 0.0) aligned to audio beats."""
    from backend.services.edit_craft import reshape_boundaries_for_hook

    # Viral densification: ~7–10 cuts in 15s (scroll-stop without 15+ micro-cuts).
    min_seg = 1.05 if pacing == "fast_montage" else (2.2 if pacing == "slow_relaxed" else 1.55)
    max_seg = 2.15 if pacing == "fast_montage" else (4.6 if pacing == "slow_relaxed" else 3.4)
    if audio.bpm and audio.bpm >= 130 and pacing != "slow_relaxed":
        min_seg = min(min_seg, 0.95 if pacing == "fast_montage" else 1.2)
        max_seg = min(max_seg, 2.0 if pacing == "fast_montage" else 2.9)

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
        step_beats = 1 if pacing == "fast_montage" else (6 if pacing == "slow_relaxed" else 4)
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

    return reshape_boundaries_for_hook(
        selected,
        float(target_duration),
        pacing,
        bpm=audio.bpm,
    )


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
    elif vibe == "Cozy Slow Morning" and not (tags & {"room_view", "food", "dining", "nature"}):
        notes.append(
            "No room, food, or nature scenes were found; adapted Cozy Slow Morning pacing to available clips."
        )
    return notes


def _apply_default_hit_vfx(
    segments: list[EDLSegment],
    clips_by_hash: dict[str, ClipManifest],
    vibe_cfg: dict,
    audio: AudioBeatMap,
) -> list[EDLSegment]:
    """Sparse flash near the drop and warm_grade on amenity/proof beats when drafts omit VFX."""
    if len(segments) < 2:
        return segments

    pacing = str(vibe_cfg.get("pacing") or "")
    drop_idx: int | None = None
    if audio.drop_timestamp is not None and pacing in {
        "fast_montage",
        "medium_warm",
        "medium_cinematic",
    }:
        # Approximate timeline midpoints to find the nearest segment to the drop.
        t = 0.0
        best_i = 1
        best_dist = float("inf")
        for i, seg in enumerate(segments):
            mid = t + (seg.trim_end - seg.trim_start) / 2.0
            dist = abs(mid - float(audio.drop_timestamp))
            if i > 0 and dist < best_dist:
                best_dist = dist
                best_i = i
            t += seg.trim_end - seg.trim_start
        drop_idx = best_i

    warm_scenes = {
        "food",
        "dining",
        "spa",
        "room_view",
        "sunset",
        "nature",
        "architecture",
        "pool",
        "mountain_view",
    }
    out: list[EDLSegment] = []
    for i, seg in enumerate(segments):
        vfx: SegmentVfx = "none"
        if i == 0:
            vfx = "none"
        elif drop_idx is not None and i == drop_idx:
            vfx = "flash"
        elif i > 0 and i % 2 == 1:
            clip = clips_by_hash.get(seg.clip_hash)
            tag = (clip.scene_tag if clip else "").lower()
            if tag in warm_scenes or pacing in {"slow_relaxed", "medium_warm", "medium_cinematic"}:
                vfx = "warm_grade"
        out.append(seg.model_copy(update={"vfx": vfx}))
    return out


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
    brand_id: str | None = None,
    avoid_clip_hashes: list[str] | None = None,
    audio_start_sec: float | None = None,
) -> EditDecisionList:
    """Validate an AI-generated EDLDraft against real clip bounds, beats, and target duration."""
    cfg = settings or get_settings()
    norm_vibe, vibe_cfg, _brand = resolve_creative_direction(vibe, brand_id=brand_id, settings=cfg)
    clips_by_hash = {c.clip_hash: c for c in clips}
    from backend.cache_store import CacheStore
    from backend.services.media_usage import sort_key_for_diversity

    avoid_set = {h for h in (avoid_clip_hashes or []) if h}
    usage_index = CacheStore(cfg).get_media_usage()
    ranked_clips = sorted(
        clips,
        key=lambda c: sort_key_for_diversity(
            c.hook_score,
            usage_index.clips.get(c.clip_hash),
            avoid=c.clip_hash in avoid_set,
        ),
        reverse=True,
    )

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
        vfx: SegmentVfx = getattr(seg_draft, "vfx", None) or "none"

        segments.append(
            EDLSegment(
                segment_id=f"seg_{idx + 1:02d}",
                clip_hash=clip.clip_hash,
                trim_start=trim_start,
                trim_end=trim_end,
                transition=transition,
                vfx=vfx,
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
                (segments[i - 1].trim_end - segments[i - 1].trim_start)
                * overlap_ratio_for_transition(segments[i].transition),
                (segments[i].trim_end - segments[i].trim_start)
                * overlap_ratio_for_transition(segments[i].transition),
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
        used_in_edl = {s.clip_hash for s in segments}
        # Prefer unused-in-EDL and historically fresher clips when appending filler
        candidate = next(
            (c for c in ranked_clips if c.clip_hash != last_h and c.clip_hash not in used_in_edl),
            next((c for c in ranked_clips if c.clip_hash != last_h), ranked_clips[0]),
        )
        seg_dur = min(candidate.duration_sec, max(1.2, min(needed + (0.25 if len(segments) > 0 else 0.0), vibe_cfg["max_seg_sec"])))
        ts, te = clamp_segment_to_clip(candidate, seg_dur)
        segments.append(
            EDLSegment(
                segment_id=f"seg_{len(segments) + 1:02d}",
                clip_hash=candidate.clip_hash,
                trim_start=ts,
                trim_end=te,
                transition="cut",
                vfx="none",
                overlay_text="",
                text_position=candidate.text_safe_zone,
            )
        )
        current_total = calculate_edl_duration(segments)

    # Sparse hit-VFX fill when the draft left everything at none
    if segments and all((s.vfx or "none") == "none" for s in segments):
        segments = _apply_default_hit_vfx(segments, clips_by_hash, vibe_cfg, audio)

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

    segments, hook_caption, social_post_caption, hashtags = sanitize_story_copy(
        segments=segments,
        hook_caption=draft.hook_caption,
        social_post_caption=draft.social_post_caption,
        hashtags=list(draft.hashtags),
        clips=clips,
        vibe_cfg=vibe_cfg,
    )

    notes = check_vibe_scene_notes(clips, norm_vibe)
    if extra_notes:
        notes.extend(extra_notes)

    from backend.services.audio_curator import resolve_audio_start_sec

    start_sec = resolve_audio_start_sec(
        audio,
        target_duration,
        explicit_start=audio_start_sec,
    )

    edl_id = f"edl_{uuid4().hex[:12]}"
    return EditDecisionList(
        edl_id=edl_id,
        template_name=draft.template_name.strip() or str(vibe_cfg.get("template_name") or norm_vibe),
        target_vibe=norm_vibe,
        target_duration_sec=target_duration,
        total_duration_sec=calculate_edl_duration(segments),
        hook_caption=hook_caption,
        social_post_caption=social_post_caption,
        hashtags=hashtags,
        segments=segments,
        audio_hash=audio.audio_hash,
        audio_start_sec=start_sec,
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
