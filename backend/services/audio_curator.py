"""Audio bed selection and timeline windowing for Generate Edit Plan."""

from __future__ import annotations

from backend.schemas import AudioBeatMap, MediaUsageIndex
from backend.services.media_usage import usage_penalty


def resolve_audio_start_sec(
    audio: AudioBeatMap,
    target_duration: int,
    *,
    explicit_start: float | None = None,
) -> float:
    """Pick an in-point so we are not stuck on the same intro every reel.

    Priority:
    1. Explicit request start (clamped)
    2. Drop-aligned window (drop ~3s into the reel)
    3. Mid-track cut when the bed is long enough
    4. 0.0
    """
    max_start = max(0.0, float(audio.duration_sec) - float(target_duration) - 0.25)
    if max_start <= 0.05:
        return 0.0

    if explicit_start is not None:
        return round(min(max(0.0, float(explicit_start)), max_start), 3)

    if audio.drop_timestamp is not None and audio.drop_timestamp > 4.0:
        target = max(0.0, float(audio.drop_timestamp) - 3.0)
        valid_cuts = [c for c in audio.cut_timestamps if 0.0 <= c <= target + 0.05]
        start = valid_cuts[-1] if valid_cuts else target
        return round(min(start, max_start), 3)

    # Long beds: start around 25–40% in, snapped to a cut when possible
    if audio.duration_sec >= float(target_duration) * 2.5:
        ideal = min(max_start, audio.duration_sec * 0.28)
        nearby = [c for c in audio.cut_timestamps if abs(c - ideal) <= 4.0 and c <= max_start]
        if nearby:
            return round(min(nearby, key=lambda c: abs(c - ideal)), 3)
        return round(ideal, 3)

    return 0.0


def pick_audio_bed(
    tracks: list[AudioBeatMap],
    usage_index: MediaUsageIndex,
    *,
    target_duration: int,
    prefer_hash: str | None = None,
) -> AudioBeatMap | None:
    """Choose a music bed: prefer unused / less-reused tracks that cover the reel."""
    if not tracks:
        return None
    if prefer_hash:
        for t in tracks:
            if t.audio_hash == prefer_hash:
                return t

    def rank(track: AudioBeatMap) -> tuple[float, float, float]:
        entry = usage_index.audio.get(track.audio_hash)
        penalty = usage_penalty(entry)
        # Prefer beds long enough for the reel without looping the intro only
        length_bonus = 8.0 if track.duration_sec >= float(target_duration) + 5.0 else 0.0
        if track.duration_sec >= float(target_duration) * 2.0:
            length_bonus += 4.0
        score = length_bonus - penalty
        return (score, track.duration_sec, -penalty)

    return max(tracks, key=rank)
