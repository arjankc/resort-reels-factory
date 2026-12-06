"""Helpers for media reuse tracking and selection penalties."""

from __future__ import annotations

from datetime import datetime, timezone

from backend.schemas import MediaUsageEntry, utc_now

# Weight render history more than draft generation so published reels drive rotation.
RENDER_PENALTY = 12.0
PLAN_PENALTY = 3.0
# Soft recency bump: ~1 point per day for the first week after last use
RECENCY_DAY_PENALTY = 1.0
RECENCY_MAX_DAYS = 7.0
# Strong push away from clips already on the active storyboard when regenerating
AVOID_TIMELINE_PENALTY = 40.0


def empty_usage() -> MediaUsageEntry:
    return MediaUsageEntry()


def usage_penalty(entry: MediaUsageEntry | None, *, now: datetime | None = None) -> float:
    """Higher = less desirable for the next reel when vibe/hook scores are similar."""
    if entry is None:
        return 0.0
    penalty = entry.times_rendered * RENDER_PENALTY + entry.times_planned * PLAN_PENALTY
    if entry.last_used_at is not None:
        stamp = entry.last_used_at
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        ref = now or utc_now()
        age_days = max(0.0, (ref - stamp).total_seconds() / 86400.0)
        # Recently used → higher penalty; older usage fades
        freshness = max(0.0, RECENCY_MAX_DAYS - age_days)
        penalty += freshness * RECENCY_DAY_PENALTY
    return penalty


def sort_key_for_diversity(
    hook_score: int,
    entry: MediaUsageEntry | None,
    *,
    now: datetime | None = None,
    avoid: bool = False,
) -> tuple[float, int, int]:
    """Sort descending: high hook with low reuse wins."""
    e = entry or empty_usage()
    score = float(hook_score) - usage_penalty(e, now=now)
    if avoid:
        score -= AVOID_TIMELINE_PENALTY
    return (score, -e.times_rendered, -e.times_planned)


def timeline_avoid_penalty(clip_hash: str, avoid_hashes: set[str] | None) -> float:
    if avoid_hashes and clip_hash in avoid_hashes:
        return AVOID_TIMELINE_PENALTY
    return 0.0
