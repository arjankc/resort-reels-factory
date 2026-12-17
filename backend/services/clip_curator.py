"""Vibe-aware clip shortlisting for Generate Edit Plan auto-select."""

from __future__ import annotations

from collections import defaultdict

from backend.schemas import ClipManifest, MediaUsageIndex
from backend.services.media_usage import sort_key_for_diversity
from backend.services.overlay_craft import (
    clip_has_on_frame_text,
    clip_is_publish_blocker,
    vibe_suggests_coffee,
    vibe_suggests_engagement,
    vibe_suggests_food,
    vibe_suggests_friends,
    vibe_suggests_nature,
)

# Enough for AI/reconcile without dumping the full library into the prompt.
DEFAULT_LIMIT_BY_DURATION: dict[int, int] = {
    15: 12,
    30: 20,
}
MAX_PER_SCENE = 3
# Prefer clean frames for primary beats; burned-in titles/logos waste overlay slots.
ON_FRAME_TEXT_PENALTY = 18.0
PUBLISH_BLOCKER_PENALTY = 100.0
# Strong push toward floral hall / aisle / stage décor when campaign is engagement.
ENGAGEMENT_EVIDENCE_BONUS = 22.0
ENGAGEMENT_FILENAME_BONUS = 16.0
_ENGAGEMENT_EVIDENCE_CUES = (
    "engagement",
    "wedding",
    "floral arch",
    "floral doorway",
    "aisle",
    "mandap",
    "loveseat",
    "stage decor",
    "reception hall",
    "maroon sash",
    "sashed chair",
    "ceremony",
    "for the couple",
)
# Prefer cups / coffee station evidence for Coffee Outside campaigns.
COFFEE_EVIDENCE_BONUS = 28.0
_COFFEE_EVIDENCE_CUES = (
    "coffee",
    "espresso",
    "latte",
    "cup of coffee",
    "cups of coffee",
    "coffee station",
    "coffee break",
    "roastery",
    "mug of",
    "pour-over",
    "pour over",
    "cup of tea",
    "holding a white coffee",
    "coffee cup",
)
FOOD_EVIDENCE_BONUS = 24.0
_FOOD_EVIDENCE_CUES = (
    "food",
    "plate",
    "plated",
    "buffet",
    "dining",
    "momo",
    "dumpling",
    "meal",
    "dish",
    "restaurant",
    "breakfast",
    "lunch",
    "dinner",
    "fruit",
    "pizza",
)
FRIENDS_EVIDENCE_BONUS = 24.0
_FRIENDS_EVIDENCE_CUES = (
    "people",
    "couple",
    "friends",
    "guest",
    "guests",
    "group",
    "together",
    "laugh",
    "smiling together",
    "family",
)
NATURE_EVIDENCE_BONUS = 14.0
_NATURE_EVIDENCE_CUES = (
    "forest",
    "hillside",
    "valley",
    "trees",
    "mountain",
    "nature",
    "golden hour",
    "sunset",
    "canopy",
    "lantern",
)
# Soft demote for food-only plates when campaign needs people/coffee.
OFF_CAMPAIGN_FOOD_PENALTY = 10.0


def default_shortlist_limit(target_duration: int) -> int:
    return DEFAULT_LIMIT_BY_DURATION.get(int(target_duration), 12)


def _clip_blob(clip: ClipManifest) -> str:
    return " ".join(
        [
            clip.scene_tag or "",
            clip.mood or "",
            clip.visual_summary or "",
            clip.filename or "",
        ]
    ).lower()


def _engagement_evidence_bonus(clip: ClipManifest) -> float:
    """Boost floral-hall / décor stills so lifestyle B-roll does not win engagement vibes."""
    filename = (clip.filename or "").lower()
    blob = _clip_blob(clip)
    bonus = 0.0
    if "engagement_decor" in filename or filename.startswith("engagement"):
        bonus += ENGAGEMENT_FILENAME_BONUS
    if any(cue in blob for cue in _ENGAGEMENT_EVIDENCE_CUES):
        bonus += ENGAGEMENT_EVIDENCE_BONUS
    return bonus


def clip_has_coffee_evidence(clip: ClipManifest) -> bool:
    return any(cue in _clip_blob(clip) for cue in _COFFEE_EVIDENCE_CUES)


def clip_has_food_evidence(clip: ClipManifest) -> bool:
    return any(cue in _clip_blob(clip) for cue in _FOOD_EVIDENCE_CUES)


def clip_has_friends_evidence(clip: ClipManifest) -> bool:
    blob = _clip_blob(clip)
    if (clip.scene_tag or "").lower() == "people":
        return True
    return any(cue in blob for cue in _FRIENDS_EVIDENCE_CUES)


def clip_has_nature_evidence(clip: ClipManifest) -> bool:
    tag = (clip.scene_tag or "").lower()
    if tag in {"nature", "mountain_view", "sunset"}:
        return True
    return any(cue in _clip_blob(clip) for cue in _NATURE_EVIDENCE_CUES)


def _coffee_evidence_bonus(clip: ClipManifest) -> float:
    """Boost cup / coffee-station evidence so generic nature does not win Coffee Outside."""
    if clip_has_coffee_evidence(clip):
        return COFFEE_EVIDENCE_BONUS
    return 0.0


def _food_evidence_bonus(clip: ClipManifest) -> float:
    if clip_has_food_evidence(clip):
        return FOOD_EVIDENCE_BONUS
    return 0.0


def _friends_evidence_bonus(clip: ClipManifest) -> float:
    if clip_has_friends_evidence(clip):
        return FRIENDS_EVIDENCE_BONUS
    return 0.0


def _nature_evidence_bonus(clip: ClipManifest) -> float:
    if clip_has_nature_evidence(clip):
        return NATURE_EVIDENCE_BONUS
    return 0.0


def score_clip_for_vibe(
    clip: ClipManifest,
    preferred_scenes: list[str],
    *,
    desired_scene: str | None = None,
    engagement_mode: bool = False,
    coffee_mode: bool = False,
    food_mode: bool = False,
    friends_mode: bool = False,
    nature_mode: bool = False,
) -> tuple[float, int]:
    """Mirror template_provider vibe scoring for shortlist ranking."""
    if clip_is_publish_blocker(clip):
        return -PUBLISH_BLOCKER_PENALTY, clip.hook_score

    score = float(clip.hook_score) * 2.0
    tag = clip.scene_tag.lower()
    preferred = [s.lower() for s in preferred_scenes]
    if desired_scene and tag == desired_scene.lower():
        score += 18.0
    elif tag in preferred:
        rank_bonus = (len(preferred) - preferred.index(tag)) * 2.5
        score += rank_bonus
    if clip.analyzed or clip.manually_tagged:
        score += 3.0
    if clip_has_on_frame_text(clip):
        score -= ON_FRAME_TEXT_PENALTY
    if engagement_mode:
        score += _engagement_evidence_bonus(clip)
    if coffee_mode:
        score += _coffee_evidence_bonus(clip)
        # Food plates without coffee steal Coffee Outside cuts.
        if clip_has_food_evidence(clip) and not clip_has_coffee_evidence(clip):
            score -= OFF_CAMPAIGN_FOOD_PENALTY
    if food_mode:
        score += _food_evidence_bonus(clip)
    if friends_mode:
        score += _friends_evidence_bonus(clip)
        if clip_has_food_evidence(clip) and not clip_has_friends_evidence(clip):
            score -= OFF_CAMPAIGN_FOOD_PENALTY
    if nature_mode and not food_mode and not coffee_mode:
        score += _nature_evidence_bonus(clip)
    return score, clip.hook_score


def _campaign_modes(vibe_cfg: dict) -> dict[str, bool]:
    return {
        "engagement_mode": vibe_suggests_engagement(vibe_cfg),
        "coffee_mode": vibe_suggests_coffee(vibe_cfg),
        "food_mode": vibe_suggests_food(vibe_cfg),
        "friends_mode": vibe_suggests_friends(vibe_cfg),
        "nature_mode": vibe_suggests_nature(vibe_cfg),
    }


def _evidence_predicate(modes: dict[str, bool]):
    if modes["coffee_mode"]:
        return clip_has_coffee_evidence
    if modes["food_mode"]:
        return clip_has_food_evidence
    if modes["friends_mode"]:
        return clip_has_friends_evidence
    if modes["engagement_mode"]:
        return lambda c: _engagement_evidence_bonus(c) > 0
    if modes["nature_mode"]:
        return clip_has_nature_evidence
    return None


def shortlist_clips_for_vibe(
    clips: list[ClipManifest],
    usage_index: MediaUsageIndex,
    vibe_cfg: dict,
    *,
    target_duration: int = 15,
    avoid_hashes: set[str] | None = None,
    limit: int | None = None,
    max_per_scene: int = MAX_PER_SCENE,
) -> list[ClipManifest]:
    """Pick a diverse, vibe-fit pool ordered best-first.

    Ranking combines vibe/scene affinity, hook_score, and media-usage penalties.
    Scene-tag caps keep the pool from collapsing to one amenity.
    Campaign modes pin required evidence (coffee/food/friends) to the front when
    any exists in the library. Publish blockers (foreign venues, CapCut) are dropped.
    """
    if not clips:
        return []

    preferred_scenes: list[str] = list(vibe_cfg.get("preferred_scenes") or [])
    modes = _campaign_modes(vibe_cfg)
    avoid = avoid_hashes or set()
    pool_limit = limit if limit is not None else default_shortlist_limit(target_duration)
    pool_limit = max(1, int(pool_limit))

    eligible = [c for c in clips if not clip_is_publish_blocker(c)]
    if not eligible:
        eligible = list(clips)

    def rank_score(c: ClipManifest) -> float:
        return (
            score_clip_for_vibe(c, preferred_scenes, **modes)[0]
            - (40.0 if c.clip_hash in avoid else 0.0)
        )

    ranked = sorted(
        eligible,
        key=lambda c: (
            rank_score(c),
            *sort_key_for_diversity(
                c.hook_score,
                usage_index.clips.get(c.clip_hash),
                avoid=c.clip_hash in avoid,
            ),
        ),
        reverse=True,
    )

    evidence_fn = _evidence_predicate(modes)
    evidence_first: list[ClipManifest] = []
    if evidence_fn is not None:
        evidence_pool = [c for c in ranked if evidence_fn(c)]
        # Pin at least one evidence clip when available (two for 15s+ shortlists).
        min_evidence = 1 if pool_limit <= 4 else min(2, len(evidence_pool))
        evidence_first = evidence_pool[:min_evidence]

    selected: list[ClipManifest] = []
    per_scene: dict[str, int] = defaultdict(int)
    deferred: list[ClipManifest] = []
    selected_hashes: set[str] = set()

    def try_add(clip: ClipManifest, *, respect_cap: bool = True) -> bool:
        if clip.clip_hash in selected_hashes or len(selected) >= pool_limit:
            return False
        tag = clip.scene_tag.lower() or "unknown"
        if respect_cap and per_scene[tag] >= max_per_scene:
            deferred.append(clip)
            return False
        selected.append(clip)
        selected_hashes.add(clip.clip_hash)
        per_scene[tag] += 1
        return True

    for clip in evidence_first:
        try_add(clip, respect_cap=False)

    for clip in ranked:
        if len(selected) >= pool_limit:
            break
        try_add(clip)

    if len(selected) < pool_limit:
        for clip in deferred:
            if len(selected) >= pool_limit:
                break
            if clip.clip_hash in selected_hashes:
                continue
            selected.append(clip)
            selected_hashes.add(clip.clip_hash)

    return selected
