"""Vibe-aware clip shortlisting for Generate Edit Plan auto-select."""

from __future__ import annotations

from collections import defaultdict

from backend.schemas import ClipManifest, MediaUsageIndex
from backend.services.media_usage import sort_key_for_diversity
from backend.services.overlay_craft import clip_has_on_frame_text

# Enough for AI/reconcile without dumping the full library into the prompt.
DEFAULT_LIMIT_BY_DURATION: dict[int, int] = {
    15: 12,
    30: 20,
}
MAX_PER_SCENE = 3
# Prefer clean frames for primary beats; burned-in titles/logos waste overlay slots.
ON_FRAME_TEXT_PENALTY = 12.0


def default_shortlist_limit(target_duration: int) -> int:
    return DEFAULT_LIMIT_BY_DURATION.get(int(target_duration), 12)


def score_clip_for_vibe(
    clip: ClipManifest,
    preferred_scenes: list[str],
    *,
    desired_scene: str | None = None,
) -> tuple[float, int]:
    """Mirror template_provider vibe scoring for shortlist ranking."""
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
    return score, clip.hook_score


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
    """
    if not clips:
        return []

    preferred_scenes: list[str] = list(vibe_cfg.get("preferred_scenes") or [])
    avoid = avoid_hashes or set()
    pool_limit = limit if limit is not None else default_shortlist_limit(target_duration)
    pool_limit = max(1, int(pool_limit))

    ranked = sorted(
        clips,
        key=lambda c: (
            score_clip_for_vibe(c, preferred_scenes)[0]
            - (40.0 if c.clip_hash in avoid else 0.0),
            *sort_key_for_diversity(
                c.hook_score,
                usage_index.clips.get(c.clip_hash),
                avoid=c.clip_hash in avoid,
            ),
        ),
        reverse=True,
    )

    selected: list[ClipManifest] = []
    per_scene: dict[str, int] = defaultdict(int)
    deferred: list[ClipManifest] = []

    for clip in ranked:
        if len(selected) >= pool_limit:
            break
        tag = clip.scene_tag.lower() or "unknown"
        if per_scene[tag] >= max_per_scene:
            deferred.append(clip)
            continue
        selected.append(clip)
        per_scene[tag] += 1

    # Fill remaining slots if diversity caps left gaps (small libraries).
    if len(selected) < pool_limit:
        selected_hashes = {c.clip_hash for c in selected}
        for clip in deferred:
            if len(selected) >= pool_limit:
                break
            if clip.clip_hash in selected_hashes:
                continue
            selected.append(clip)
            selected_hashes.add(clip.clip_hash)

    return selected
