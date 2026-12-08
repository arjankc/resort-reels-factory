"""Shared hospitality overlay typography + motion for FFmpeg and HyperFrames preview."""

from __future__ import annotations

import textwrap
from collections.abc import Callable
from pathlib import Path

# Prefer editorial sans/serif over Impact-style viral display fonts.
DEFAULT_FONT_CANDIDATES = (
    # Windows — hospitality editorial
    r"C:\Windows\Fonts\segoeuib.ttf",  # Segoe UI Bold
    r"C:\Windows\Fonts\seguisb.ttf",  # Segoe UI Semibold
    r"C:\Windows\Fonts\georgiab.ttf",  # Georgia Bold
    r"C:\Windows\Fonts\constanb.ttf",  # Constantia Bold
    r"C:\Windows\Fonts\calibrib.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
    r"C:\Windows\Fonts\segoeui.ttf",
    r"C:\Windows\Fonts\georgia.ttf",
    r"C:\Windows\Fonts\arial.ttf",
    # Linux
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
    # macOS
    "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
    "/Library/Fonts/Georgia Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
    "/System/Library/Fonts/Supplemental/Helvetica.ttc",
)

OVERLAY_FADE_IN_SEC = 0.35
OVERLAY_FADE_OUT_SEC = 0.28
OVERLAY_SLIDE_PX = 22
OVERLAY_MAX_CHARS_PER_LINE = 20

# CSS / preview mirrors (HyperFrames + storyboard)
OVERLAY_CSS_FONT_STACK = '"Segoe UI", Georgia, "Times New Roman", system-ui, serif'
OVERLAY_CSS_FONT_SIZE_PX = 48
OVERLAY_CSS_HOOK_SIZE_PX = 40


def wrap_overlay_text(text: str, max_chars_per_line: int = OVERLAY_MAX_CHARS_PER_LINE) -> str:
    """Wrap UTF-8 overlay text for 9:16 hospitality cards; preserve casing (no ALL CAPS).

    Avoid orphan last words on short brand lines.
    """
    cleaned = text.strip()
    if not cleaned:
        return ""

    words = cleaned.replace("\n", " ").split()
    # Keep short phrases on one line when they fit a slightly wider card
    if len(words) <= 5 and len(cleaned) <= max(max_chars_per_line + 6, 26):
        return cleaned

    # Balanced two-line split near the midpoint for mid-length hooks
    if 3 <= len(words) <= 7 and len(cleaned) <= 44:
        mid = len(cleaned) / 2.0
        best_idx = None
        best_dist = 1e9
        cursor = 0
        for i, word in enumerate(words[:-1]):
            cursor += len(word)
            gap_at = cursor
            cursor += 1
            dist = abs(gap_at - mid)
            bonus = -1.5 if word.endswith(",") else 0.0
            score = dist + bonus
            if score < best_dist:
                best_dist = score
                best_idx = i
        if best_idx is not None:
            left = " ".join(words[: best_idx + 1]).strip()
            right = " ".join(words[best_idx + 1 :]).strip()
            if left and right and len(right.split()) >= 2:
                return f"{left}\n{right}"

    wrapped_lines: list[str] = []
    for paragraph in cleaned.splitlines():
        para = paragraph.strip()
        if not para:
            continue
        lines = textwrap.wrap(
            para,
            width=max_chars_per_line,
            break_long_words=True,
            break_on_hyphens=True,
        )
        if (
            len(lines) >= 2
            and len(lines[-1].split()) == 1
            and len(lines[-2]) + 1 + len(lines[-1]) <= max_chars_per_line + 4
        ):
            lines[-2] = f"{lines[-2]} {lines[-1]}"
            lines.pop()
        wrapped_lines.extend(lines or [para])
    return "\n".join(wrapped_lines)


def overlay_fontsize(wrapped: str) -> int:
    """Scale overlay type for short editorial hooks vs longer cards."""
    lines = [ln for ln in wrapped.splitlines() if ln.strip()]
    chars = sum(len(ln) for ln in lines)
    if len(lines) <= 1 and chars <= 14:
        return 78
    if len(lines) <= 2 and chars <= 30:
        return 68
    if len(lines) <= 3:
        return 58
    return 50


def overlay_fade_windows(seg_dur: float) -> tuple[float, float]:
    """Return (fade_in, fade_out) seconds scaled to short segments."""
    dur = max(0.15, float(seg_dur))
    fade_in = min(OVERLAY_FADE_IN_SEC, max(0.08, dur * 0.22))
    fade_out = min(OVERLAY_FADE_OUT_SEC, max(0.08, dur * 0.18))
    if fade_in + fade_out >= dur * 0.9:
        fade_in = round(dur * 0.25, 3)
        fade_out = round(dur * 0.2, 3)
    return round(fade_in, 3), round(fade_out, 3)


def drawtext_base_y(position: str) -> str:
    """Platform-safe Y for IG/TikTok chrome: mid-band bottom (~70%), padded top (~12%)."""
    if position == "top":
        return "h*0.12"
    if position == "bottom":
        return "h*0.70-text_h/2"
    return "(h-text_h)/2"


def _esc_commas(expr: str) -> str:
    """Escape commas so expressions survive filter_complex joining."""
    return expr.replace(",", r"\,")


def drawtext_alpha_expr(seg_dur: float) -> str:
    """Opacity ramp: fade in at start, hold, fade out near segment end."""
    fade_in, fade_out = overlay_fade_windows(seg_dur)
    dur = max(0.15, float(seg_dur))
    hold_end = max(fade_in + 0.01, dur - fade_out)
    # if(lt(t,fi), t/fi, if(gt(t,hold_end), (dur-t)/fo, 1))
    raw = (
        f"if(lt(t,{fade_in}),t/{fade_in},"
        f"if(gt(t,{hold_end}),({dur}-t)/{fade_out},1))"
    )
    return _esc_commas(raw)


def drawtext_y_expr(position: str, seg_dur: float) -> str:
    """Y with a short upward slide during fade-in."""
    base = drawtext_base_y(position)
    fade_in, _ = overlay_fade_windows(seg_dur)
    slide = OVERLAY_SLIDE_PX
    # base + if(lt(t,fi), slide*(1-t/fi), 0)
    raw = f"{base}+if(lt(t,{fade_in}),{slide}*(1-t/{fade_in}),0)"
    return _esc_commas(raw)


def build_hospitality_drawtext(
    *,
    font_path: str | None,
    textfile_escaped: str,
    position: str,
    wrapped: str,
    seg_dur: float,
    escape_font_path: Callable[[Path], str],
) -> str:
    """Assemble a soft editorial drawtext filter (colon-separated options)."""
    font_opt = f"fontfile='{escape_font_path(Path(font_path))}':" if font_path else ""
    fontsize = overlay_fontsize(wrapped)
    y_expr = drawtext_y_expr(position, seg_dur)
    alpha = drawtext_alpha_expr(seg_dur)
    return (
        f"drawtext={font_opt}textfile='{textfile_escaped}':reload=0:"
        f"fontsize={fontsize}:fontcolor=white@0.96:"
        f"borderw=3:bordercolor=black@0.45:"
        f"shadowx=0:shadowy=3:shadowcolor=black@0.5:line_spacing=10:"
        f"box=1:boxcolor=black@0.16:boxborderw=14:"
        f"x=(w-text_w)/2:y='{y_expr}':alpha='{alpha}'"
    )
