"""Shared local audio beat detection and acoustic analysis (librosa + soundfile)."""

from __future__ import annotations

import logging
import subprocess
import tempfile
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf

from backend.config import Settings, get_settings
from backend.schemas import AudioBeatMap, ProviderId, utc_now

logger = logging.getLogger(__name__)

TARGET_ANALYSIS_SR = 22050


def _load_audio_mono(audio_path: Path, settings: Settings) -> tuple[np.ndarray, int]:
    """Load audio as normalized mono float32 without modifying the original source."""
    try:
        data, sr = sf.read(str(audio_path), dtype="float32", always_2d=True)
        mono = np.mean(data, axis=1)
        if sr != TARGET_ANALYSIS_SR:
            mono = librosa.resample(mono, orig_sr=sr, target_sr=TARGET_ANALYSIS_SR)
            sr = TARGET_ANALYSIS_SR
        return mono.astype(np.float32), sr
    except Exception as sf_exc:
        # Fallback for containers libsndfile cannot decode directly (e.g., M4A/AAC on Windows)
        logger.debug("soundfile.read fallback to FFmpeg WAV decode for %s: %s", audio_path.name, sf_exc)
        with tempfile.TemporaryDirectory(prefix="rrf_audio_") as tmp_dir:
            wav_path = Path(tmp_dir) / "decoded.wav"
            cmd = [
                settings.ffmpeg_binary,
                "-y",
                "-i",
                str(audio_path),
                "-vn",
                "-ac",
                "1",
                "-ar",
                str(TARGET_ANALYSIS_SR),
                "-f",
                "wav",
                str(wav_path),
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, shell=False)
            if proc.returncode != 0 or not wav_path.exists():
                raise ValueError(f"Could not decode audio file: {proc.stderr.strip()[:200]}") from sf_exc
            data, sr = sf.read(str(wav_path), dtype="float32", always_2d=False)
            return np.asarray(data, dtype=np.float32), sr


def _classify_acoustic_mood(
    bpm: float | None,
    rms_mean: float,
    centroid_mean: float,
) -> tuple[str, str]:
    """Derive fallback mood and energy profile from local acoustic features."""
    if rms_mean < 0.02:
        return "ambient", "calm"
    if bpm is not None:
        if bpm >= 122 and rms_mean >= 0.08:
            return "energetic", "high"
        if bpm >= 106 and centroid_mean >= 1800:
            return "upbeat", "high"
        if bpm >= 88:
            return "warm", "moderate"
    if centroid_mean < 1400:
        return "chill", "calm"
    return "warm", "moderate"


def _derive_cut_timestamps(
    beats: list[float],
    bpm: float | None,
    duration_sec: float,
    onset_times: np.ndarray,
    onset_env: np.ndarray,
    drop_timestamp: float | None,
) -> list[float]:
    """Select musically sensible visual cut boundaries (1, 2, or 4 beat phrases)."""
    if not beats:
        return []

    if bpm is not None and bpm >= 130:
        step = 4
    elif bpm is not None and bpm >= 98:
        step = 2
    else:
        step = 1 if len(beats) <= 16 else 2

    candidates: list[float] = []
    # Prefer starting near 0.0 if first beat is slightly delayed, or snap to beats[::step]
    for idx in range(0, len(beats), step):
        beat_t = beats[idx]
        # Nudge slightly to the strongest local onset within +-75ms if available
        if len(onset_times) > 0:
            mask = np.abs(onset_times - beat_t) <= 0.075
            if np.any(mask):
                local_indices = np.where(mask)[0]
                best_idx = local_indices[int(np.argmax(onset_env[local_indices]))]
                beat_t = float(onset_times[best_idx])
        ts = round(max(0.0, min(beat_t, duration_sec)), 3)
        if not candidates or ts - candidates[-1] >= 0.65:
            candidates.append(ts)

    if drop_timestamp is not None and 0.5 < drop_timestamp < duration_sec - 0.5:
        if all(abs(c - drop_timestamp) > 0.45 for c in candidates):
            candidates.append(round(drop_timestamp, 3))
            candidates.sort()

    return candidates


def analyze_audio_offline(
    audio_path: Path,
    audio_hash: str,
    filename: str,
    *,
    settings: Settings | None = None,
    provider: ProviderId = "offline_template",
    model: str | None = None,
) -> AudioBeatMap:
    """Perform deterministic local beat, onset, and drop analysis on an audio track."""
    cfg = settings or get_settings()
    warnings: list[str] = []

    y, sr = _load_audio_mono(audio_path, cfg)
    duration_sec = round(float(len(y) / sr), 3) if sr > 0 else 0.0
    if duration_sec <= 0.0:
        raise ValueError("Audio track has zero duration")

    peak = float(np.max(np.abs(y))) if len(y) > 0 else 0.0
    rms_all = float(np.sqrt(np.mean(np.square(y)))) if len(y) > 0 else 0.0

    # Guard against silent or near-silent audio so we never fabricate beat timestamps
    if peak < 1e-4 or rms_all < 1e-5:
        warnings.append("Audio track is silent or near-silent; beat detection skipped.")
        return AudioBeatMap(
            audio_hash=audio_hash,
            filename=filename,
            duration_sec=duration_sec,
            bpm=None,
            mood="ambient",
            beat_timestamps=[],
            cut_timestamps=[],
            drop_timestamp=None,
            energy_profile="silent",
            warnings=warnings,
            schema_version=cfg.cache_schema_version,
            analysis_version=cfg.analysis_version,
            provider=provider,
            model=model,
            created_at=utc_now(),
        )

    # Normalize amplitude for analysis only
    y_norm = y / peak

    if duration_sec < 1.5:
        warnings.append("Audio track is shorter than 1.5s; beat estimation may be unavailable.")
        return AudioBeatMap(
            audio_hash=audio_hash,
            filename=filename,
            duration_sec=duration_sec,
            bpm=None,
            mood="ambient",
            beat_timestamps=[],
            cut_timestamps=[],
            drop_timestamp=None,
            energy_profile="short",
            warnings=warnings,
            schema_version=cfg.cache_schema_version,
            analysis_version=cfg.analysis_version,
            provider=provider,
            model=model,
            created_at=utc_now(),
        )

    hop_length = 512
    onset_env = librosa.onset.onset_strength(y=y_norm, sr=sr, hop_length=hop_length)
    onset_times = librosa.frames_to_time(np.arange(len(onset_env)), sr=sr, hop_length=hop_length)

    tempo_raw, beat_frames = librosa.beat.beat_track(
        onset_envelope=onset_env,
        sr=sr,
        hop_length=hop_length,
        trim=False,
    )
    tempo_val = float(np.atleast_1d(tempo_raw)[0]) if tempo_raw is not None else 0.0
    bpm: float | None = round(tempo_val, 2) if tempo_val > 20.0 else None

    beat_times_raw = librosa.frames_to_time(beat_frames, sr=sr, hop_length=hop_length)
    beat_timestamps: list[float] = []
    for t in beat_times_raw:
        ts = round(float(t), 3)
        if 0.0 <= ts <= duration_sec and (not beat_timestamps or ts > beat_timestamps[-1]):
            beat_timestamps.append(ts)

    if not beat_timestamps:
        warnings.append("No reliable rhythmic beats detected in audio; falling back to even spacing.")
        bpm = None

    # RMS energy & spectral centroid for drop + mood
    rms_frames = librosa.feature.rms(y=y_norm, hop_length=hop_length)[0]
    centroid = librosa.feature.spectral_centroid(y=y_norm, sr=sr, hop_length=hop_length)[0]
    centroid_mean = float(np.mean(centroid)) if len(centroid) > 0 else 1500.0

    # Smooth RMS (~0.5s window) and detect strongest positive energy rise (drop)
    drop_timestamp: float | None = None
    if len(rms_frames) >= 20 and duration_sec >= 4.0:
        frames_per_half_sec = max(3, int(round(0.5 * sr / hop_length)))
        kernel = np.ones(frames_per_half_sec, dtype=np.float32) / frames_per_half_sec
        smoothed_rms = np.convolve(rms_frames, kernel, mode="same")
        rms_diff = np.diff(smoothed_rms, prepend=smoothed_rms[0])

        start_idx = int(len(rms_diff) * 0.20)
        end_idx = int(len(rms_diff) * 0.88)
        if end_idx > start_idx:
            window = rms_diff[start_idx:end_idx]
            peak_rel = int(np.argmax(window))
            peak_val = float(window[peak_rel])
            baseline = float(np.std(rms_diff)) + 1e-6
            if peak_val > baseline * 1.5:
                raw_drop = float(librosa.frames_to_time(start_idx + peak_rel, sr=sr, hop_length=hop_length))
                if beat_timestamps:
                    nearest_beat = min(beat_timestamps, key=lambda b: abs(b - raw_drop))
                    if abs(nearest_beat - raw_drop) <= 0.6:
                        raw_drop = nearest_beat
                drop_timestamp = round(max(0.0, min(raw_drop, duration_sec)), 3)

    cut_timestamps = _derive_cut_timestamps(
        beats=beat_timestamps,
        bpm=bpm,
        duration_sec=duration_sec,
        onset_times=onset_times,
        onset_env=onset_env,
        drop_timestamp=drop_timestamp,
    )

    mood, energy_profile = _classify_acoustic_mood(bpm, rms_all, centroid_mean)

    return AudioBeatMap(
        audio_hash=audio_hash,
        filename=filename,
        duration_sec=duration_sec,
        bpm=bpm,
        mood=mood,
        beat_timestamps=beat_timestamps,
        cut_timestamps=cut_timestamps,
        drop_timestamp=drop_timestamp,
        energy_profile=energy_profile,
        warnings=warnings,
        schema_version=cfg.cache_schema_version,
        analysis_version=cfg.analysis_version,
        provider=provider,
        model=model,
        created_at=utc_now(),
    )
