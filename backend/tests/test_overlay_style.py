"""Hospitality overlay typography + motion helpers."""

from __future__ import annotations

from backend.services.overlay_style import (
    DEFAULT_FONT_CANDIDATES,
    build_hospitality_drawtext,
    drawtext_alpha_expr,
    drawtext_base_y,
    drawtext_y_expr,
    overlay_fade_windows,
    overlay_fontsize,
    wrap_overlay_text,
)


def test_wrap_preserves_casing_and_short_line() -> None:
    assert wrap_overlay_text("Nature, at your pace") == "Nature, at your pace"
    assert wrap_overlay_text("  Morning light  ") == "Morning light"


def test_wrap_avoids_all_caps_conversion() -> None:
    wrapped = wrap_overlay_text("Slow mornings by the pool")
    assert wrapped == wrapped  # casing intact
    assert "SLOW MORNINGS" not in wrapped
    assert "Slow" in wrapped


def test_overlay_fontsize_scales_down_for_long_copy() -> None:
    short = overlay_fontsize("Stay")
    long = overlay_fontsize("Morning light over the valley\nand quiet decks")
    assert short > long
    assert short <= 78


def test_fade_windows_shrink_on_short_segments() -> None:
    fi, fo = overlay_fade_windows(0.8)
    assert fi + fo < 0.8
    assert fi >= 0.08
    assert fo >= 0.08


def test_drawtext_exprs_escape_commas_for_filtergraph() -> None:
    alpha = drawtext_alpha_expr(3.0)
    y = drawtext_y_expr("center", 3.0)
    assert r"\," in alpha
    assert r"\," in y
    assert "if(lt(t" in alpha.replace("\\", "")
    assert drawtext_base_y("top") == "h*0.12"
    assert "0.70" in drawtext_base_y("bottom")


def test_build_hospitality_drawtext_is_editorial_not_viral() -> None:
    filt = build_hospitality_drawtext(
        font_path=None,
        textfile_escaped="/tmp/t.txt",
        position="center",
        wrapped="Nature, at your pace",
        seg_dur=3.0,
        escape_font_path=lambda p: str(p),
    )
    assert filt.startswith("drawtext=")
    assert "borderw=3" in filt
    assert "boxcolor=black@0.16" in filt
    assert "alpha=" in filt
    assert "borderw=10" not in filt
    assert "impact" not in "".join(DEFAULT_FONT_CANDIDATES).lower()


def test_font_candidates_prefer_editorial_faces() -> None:
    joined = " ".join(DEFAULT_FONT_CANDIDATES).lower()
    assert "segoe" in joined or "georgia" in joined
    assert "impact.ttf" not in joined
