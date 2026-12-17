"""Whoosh / impact SFX pack for viral cuts.

Resolves short mono WAVs under ``data/library/resources/sfx/``.
Operator-cleared files named ``whoosh.wav`` / ``impact.wav`` win;
otherwise procedural defaults are generated once (no third-party samples).
"""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path
from typing import Literal

from backend.config import Settings, get_settings

SfxKind = Literal["whoosh", "impact"]

_SAMPLE_RATE = 48000


def sfx_dir(settings: Settings | None = None) -> Path:
    cfg = settings or get_settings()
    path = cfg.data_path / "library" / "resources" / "sfx"
    path.mkdir(parents=True, exist_ok=True)
    return path


def resolve_sfx_path(kind: SfxKind, settings: Settings | None = None) -> Path:
    """Return a readable WAV path for ``whoosh`` or ``impact``."""
    root = sfx_dir(settings)
    preferred = root / f"{kind}.wav"
    if preferred.is_file() and preferred.stat().st_size > 44:
        return preferred
    generated = root / f"_generated_{kind}.wav"
    if not generated.is_file() or generated.stat().st_size <= 44:
        _write_procedural(kind, generated)
    return generated


def ensure_default_sfx_pack(settings: Settings | None = None) -> dict[str, Path]:
    """Ensure both SFX kinds resolve; return ``{kind: path}``."""
    return {
        "whoosh": resolve_sfx_path("whoosh", settings),
        "impact": resolve_sfx_path("impact", settings),
    }


def _write_wav_mono(path: Path, samples: list[float], sample_rate: int = _SAMPLE_RATE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for s in samples:
            v = max(-1.0, min(1.0, s))
            frames += struct.pack("<h", int(v * 32767.0))
        wf.writeframes(frames)


def _write_procedural(kind: SfxKind, path: Path) -> None:
    if kind == "whoosh":
        samples = _synth_whoosh()
    else:
        samples = _synth_impact()
    _write_wav_mono(path, samples)


def _synth_whoosh(duration_sec: float = 0.28) -> list[float]:
    """Band-limited noise sweep with a short rising then falling envelope."""
    n = int(_SAMPLE_RATE * duration_sec)
    out: list[float] = []
    # Deterministic LCG noise (no random dependency / reproducibility in tests)
    state = 0xC0FFEE
    for i in range(n):
        state = (1103515245 * state + 12345) & 0x7FFFFFFF
        noise = (state / 0x7FFFFFFF) * 2.0 - 1.0
        t = i / max(1, n - 1)
        # High-pass-ish: emphasize mid/high for whoosh character
        sweep = 0.35 + 0.65 * t
        env = math.sin(math.pi * t) ** 1.35
        out.append(noise * sweep * env * 0.55)
    return out


def _synth_impact(duration_sec: float = 0.14) -> list[float]:
    """Click + decaying low thump for cut/drop hits."""
    n = int(_SAMPLE_RATE * duration_sec)
    out: list[float] = []
    state = 0xBEEF
    for i in range(n):
        t = i / _SAMPLE_RATE
        state = (1103515245 * state + 12345) & 0x7FFFFFFF
        noise = (state / 0x7FFFFFFF) * 2.0 - 1.0
        click = math.exp(-t * 180.0) * (1.0 if i < 48 else 0.0)
        thump = math.sin(2.0 * math.pi * 72.0 * t) * math.exp(-t * 28.0)
        body = noise * math.exp(-t * 55.0) * 0.35
        out.append(max(-1.0, min(1.0, click * 0.9 + thump * 0.75 + body)))
    return out
