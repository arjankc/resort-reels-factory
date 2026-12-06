"""Karaoke ASS captions: overlay-timed words, optional Whisper VO, resort name replacements."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Iterable

from backend.config import Settings, get_settings
from backend.schemas import EditDecisionList, KaraokeWord, is_overlap_transition

logger = logging.getLogger(__name__)

DEFAULT_REPLACEMENTS: dict[str, str] = {}


def load_replacements(settings: Settings | None = None) -> dict[str, str]:
    """Load optional caption replacements from data/caption_replacements.json."""
    cfg = settings or get_settings()
    path = Path(cfg.data_dir) / "caption_replacements.json"
    if not path.is_file():
        return dict(DEFAULT_REPLACEMENTS)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            return {str(k): str(v) for k, v in raw.items() if str(k).strip()}
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Failed to load caption replacements: %s", exc)
    return dict(DEFAULT_REPLACEMENTS)


def apply_replacements(text: str, replacements: dict[str, str] | None = None) -> str:
    """Apply case-insensitive whole-token replacements (resort/product names)."""
    if not text:
        return text
    reps = replacements if replacements is not None else load_replacements()
    out = text
    for wrong, right in reps.items():
        if not wrong:
            continue
        out = re.sub(re.escape(wrong), right, out, flags=re.IGNORECASE)
    return out


def _ass_time(sec: float) -> str:
    """ASS timestamp H:MM:SS.cc"""
    if sec < 0:
        sec = 0.0
    centi = int(round(sec * 100))
    h, rem = divmod(centi, 360_000)
    m, rem = divmod(rem, 6_000)
    s, c = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{c:02d}"


def _escape_ass(text: str) -> str:
    return text.replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}")


def _segment_timeline(edl: EditDecisionList) -> list[tuple[float, float, str]]:
    """Return (start, end, overlay_text) for each segment on the rendered timeline."""
    cursor = 0.0
    spans: list[tuple[float, float, str]] = []
    for idx, seg in enumerate(edl.segments):
        seg_dur = seg.trim_end - seg.trim_start
        overlap = 0.0
        if idx > 0 and is_overlap_transition(seg.transition):
            from backend.schemas import overlap_duration_for_transition, overlap_ratio_for_transition

            prev_dur = edl.segments[idx - 1].trim_end - edl.segments[idx - 1].trim_start
            nominal = overlap_duration_for_transition(seg.transition)
            ratio = overlap_ratio_for_transition(seg.transition)
            overlap = min(nominal, prev_dur * ratio, seg_dur * ratio)
            cursor = max(0.0, cursor - overlap)
        start = cursor
        end = cursor + seg_dur
        text = (seg.overlay_text or "").strip()
        if text:
            spans.append((start, end, text))
        cursor = end
    return spans


def words_from_overlays(edl: EditDecisionList, *, replacements: dict[str, str] | None = None) -> list[KaraokeWord]:
    """Split overlay phrases into timed words across each segment span (mute-first B-roll)."""
    reps = replacements if replacements is not None else load_replacements()
    words: list[KaraokeWord] = []
    for start, end, text in _segment_timeline(edl):
        cleaned = apply_replacements(text, reps)
        tokens = [t for t in re.split(r"\s+", cleaned) if t]
        if not tokens:
            continue
        span = max(0.05, end - start)
        slot = span / len(tokens)
        for i, tok in enumerate(tokens):
            w_start = start + i * slot
            w_end = start + (i + 1) * slot if i + 1 < len(tokens) else end
            words.append(KaraokeWord(start=round(w_start, 3), end=round(w_end, 3), text=tok))
    return words


def resolve_karaoke_words(edl: EditDecisionList) -> list[KaraokeWord]:
    """Prefer explicit karaoke_words; otherwise derive from segment overlays."""
    existing = list(getattr(edl, "karaoke_words", None) or [])
    if existing:
        reps = load_replacements()
        return [
            KaraokeWord(
                start=w.start,
                end=w.end,
                text=apply_replacements(w.text, reps),
            )
            for w in existing
        ]
    return words_from_overlays(edl)


def _wrap_word_groups(words: list[KaraokeWord], *, max_words: int = 5, max_chars: int = 24) -> list[list[KaraokeWord]]:
    groups: list[list[KaraokeWord]] = []
    current: list[KaraokeWord] = []
    chars = 0
    for w in words:
        next_chars = chars + len(w.text) + (1 if current else 0)
        if current and (len(current) >= max_words or next_chars > max_chars):
            groups.append(current)
            current = []
            chars = 0
        current.append(w)
        chars += len(w.text) + (1 if len(current) > 1 else 0)
    if current:
        groups.append(current)
    return groups


def build_karaoke_ass(
    words: Iterable[KaraokeWord],
    out_path: Path,
    *,
    play_res_x: int = 1080,
    play_res_y: int = 1920,
    font_name: str = "Arial",
    fontsize: int = 72,
    margin_v: int = 360,
) -> Path:
    """
    Write ASS with mid-band MarginV (~70% band) and per-word highlight events.
    MarginV=360 on 1920 lifts captions above typical IG/TikTok chrome.
    """
    word_list = list(words)
    groups = _wrap_word_groups(word_list)
    lines: list[str] = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {play_res_x}",
        f"PlayResY: {play_res_y}",
        "WrapStyle: 0",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
        "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Word,{font_name},{fontsize},&H00FFFFFF,&H00000000,&H00101010,&H80000000,"
        f"-1,0,0,0,100,100,0,0,1,6,0,2,80,80,{margin_v},1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    for group in groups:
        for active_idx, active in enumerate(group):
            parts: list[str] = []
            for i, w in enumerate(group):
                esc = _escape_ass(w.text)
                if i == active_idx:
                    parts.append(r"{\c&H00E6C600&}" + esc + r"{\c&H00FFFFFF&}")
                else:
                    parts.append(esc)
            dialogue = " ".join(parts)
            lines.append(
                f"Dialogue: 0,{_ass_time(active.start)},{_ass_time(active.end)},Word,,0,0,0,,{dialogue}"
            )
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path


def whisper_available() -> bool:
    try:
        import faster_whisper  # noqa: F401

        return True
    except ImportError:
        return False


def transcribe_audio_words(
    audio_path: Path,
    *,
    language: str | None = "en",
    model_size: str = "small",
    replacements: dict[str, str] | None = None,
) -> list[KaraokeWord]:
    """
    Transcribe VO/speech with faster-whisper word timestamps.
    Raises RuntimeError if faster-whisper is not installed.
    """
    if not whisper_available():
        raise RuntimeError(
            "faster-whisper is not installed. Run: pip install faster-whisper "
            "(optional Phase B VO karaoke dependency)."
        )
    from faster_whisper import WhisperModel

    model = WhisperModel(model_size, device="auto", compute_type="int8")
    segments, _info = model.transcribe(
        str(audio_path),
        language=language,
        word_timestamps=True,
        vad_filter=True,
        beam_size=5,
    )
    reps = replacements if replacements is not None else load_replacements()
    words: list[KaraokeWord] = []
    for seg in segments:
        if not seg.words:
            continue
        for w in seg.words:
            token = apply_replacements((w.word or "").strip(), reps)
            if not token:
                continue
            words.append(
                KaraokeWord(
                    start=round(float(w.start), 3),
                    end=round(float(w.end), 3),
                    text=token,
                )
            )
    return words


def build_caption_txt(edl: EditDecisionList) -> str:
    """Social export caption.txt body: hook + social + hashtags."""
    hook = (edl.hook_caption or "").strip()
    social = (edl.social_post_caption or "").strip()
    tags = " ".join(edl.hashtags).strip()
    parts = [p for p in (hook, social, tags) if p]
    return "\n\n".join(parts) + ("\n" if parts else "")
