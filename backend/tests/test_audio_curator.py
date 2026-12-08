"""Audio bed windowing and selection tests."""

from __future__ import annotations

import hashlib

from backend.schemas import AudioBeatMap, MediaUsageEntry, MediaUsageIndex
from backend.services.audio_curator import pick_audio_bed, resolve_audio_start_sec
from backend.renderer import wrap_overlay_text


def _hash(seed: str) -> str:
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()


def _audio(
    seed: str,
    *,
    duration: float,
    drop: float | None = None,
    cuts: list[float] | None = None,
) -> AudioBeatMap:
    return AudioBeatMap(
        audio_hash=_hash(seed),
        filename=f"{seed}.mp3",
        duration_sec=duration,
        bpm=120.0,
        mood="upbeat",
        beat_timestamps=cuts or [],
        cut_timestamps=cuts or [],
        drop_timestamp=drop,
        provider="offline_template",
    )


def test_wrap_keeps_short_brand_line_on_one_line() -> None:
    wrapped = wrap_overlay_text("Nature, at your pace")
    assert "\n" not in wrapped
    assert wrapped == "Nature, at your pace"


def test_wrap_avoids_single_word_orphan() -> None:
    wrapped = wrap_overlay_text("Morning light over the valley", max_chars_per_line=18)
    lines = wrapped.splitlines()
    assert len(lines[-1].split()) >= 1
    # Should not end with a lonely "VALLEY" after a full prior line when mergeable
    if len(lines) >= 2:
        assert not (len(lines[-1].split()) == 1 and len(lines[-2]) + len(lines[-1]) < 18)


def test_resolve_audio_start_uses_drop_window() -> None:
    audio = _audio("drop", duration=90.0, drop=24.0, cuts=[5.0, 10.0, 18.0, 21.0, 30.0])
    start = resolve_audio_start_sec(audio, 15)
    assert start == 21.0  # nearest cut at/before drop-3


def test_resolve_audio_start_mid_track_for_long_bed() -> None:
    audio = _audio("long", duration=120.0, cuts=[20.0, 30.0, 35.0, 40.0])
    start = resolve_audio_start_sec(audio, 15)
    assert start >= 20.0
    assert start <= 120.0 - 15.0


def test_pick_audio_prefers_fresh_long_bed() -> None:
    short_used = _audio("short", duration=13.0)
    long_fresh = _audio("long", duration=177.0)
    usage = MediaUsageIndex(
        audio={
            short_used.audio_hash: MediaUsageEntry(times_planned=5, times_rendered=3),
        }
    )
    pick = pick_audio_bed([short_used, long_fresh], usage, target_duration=15)
    assert pick is not None
    assert pick.audio_hash == long_fresh.audio_hash
