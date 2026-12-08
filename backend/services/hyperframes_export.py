"""Export an EditDecisionList to a HyperFrames HTML composition (derived preview).

EDL remains the source of truth; FFmpeg remains the production renderer.
HTML under ``data/hyperframes/<edl_id>/`` is a derived view for Player scrubbing.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from pathlib import Path

from backend.config import Settings
from backend.schemas import ClipManifest, EditDecisionList, TextSafeZone
from backend.services.overlay_style import (
    OVERLAY_CSS_FONT_SIZE_PX,
    OVERLAY_CSS_FONT_STACK,
    OVERLAY_CSS_HOOK_SIZE_PX,
    OVERLAY_FADE_IN_SEC,
    overlay_fade_windows,
    wrap_overlay_text,
)

COMPOSITION_WIDTH = 1080
COMPOSITION_HEIGHT = 1920
ENTRY_FILENAME = "index.html"

_SAFE_ELEMENT_ID = re.compile(r"[^a-zA-Z0-9_-]+")


@dataclass(frozen=True)
class HyperframesExportResult:
    """Filesystem + URL pointers for a written HyperFrames project."""

    edl_id: str
    project_dir: Path
    entry_path: Path
    project_url: str
    entry: str
    duration_sec: float
    segment_count: int


def hyperframes_project_dir(settings: Settings, edl_id: str) -> Path:
    return settings.hyperframes_dir / edl_id


def hyperframes_project_url(edl_id: str, entry: str = ENTRY_FILENAME) -> str:
    return f"/api/media/hyperframes/{edl_id}/{entry}"


def _element_id(prefix: str, raw: str, index: int) -> str:
    cleaned = _SAFE_ELEMENT_ID.sub("-", raw).strip("-_")
    if not cleaned:
        cleaned = f"{index}"
    if cleaned[0].isdigit():
        cleaned = f"n{cleaned}"
    return f"{prefix}-{cleaned}"


def _overlay_top_pct(position: TextSafeZone) -> str:
    if position == "top":
        return "12%"
    if position == "bottom":
        return "70%"
    return "50%"


def _object_position(position: TextSafeZone) -> str:
    # Mirror FFmpeg/subject bias used in Studio preview.
    if position == "top":
        return "50% 72%"
    if position == "bottom":
        return "50% 22%"
    return "50% 50%"


def _fade_attrs(transition: str) -> str:
    if transition == "fade":
        return ' data-fade-in="0.2" data-fade-out="0.2"'
    return ""


def build_hyperframes_html(
    edl: EditDecisionList,
    clips_by_hash: dict[str, ClipManifest],
    *,
    media_base_url: str = "/api/media",
) -> str:
    """Build a self-contained HyperFrames composition HTML string (9:16)."""
    media_base = media_base_url.rstrip("/")
    # Phase 1: hard-cut timeline (no xfade overlap). Root duration follows this layout.
    timeline_cursor = 0.0
    media_blocks: list[str] = []
    overlay_blocks: list[str] = []

    for idx, seg in enumerate(edl.segments):
        slot = max(0.001, float(seg.trim_end - seg.trim_start))
        start = timeline_cursor
        timeline_cursor += slot
        clip_id = _element_id("clip", seg.segment_id, idx)
        overlay_id = _element_id("overlay", seg.segment_id, idx)
        src = f"{media_base}/clips/{seg.clip_hash}"
        media_start = f"{seg.trim_start:.3f}".rstrip("0").rstrip(".")
        start_s = f"{start:.3f}".rstrip("0").rstrip(".")
        slot_s = f"{slot:.3f}".rstrip("0").rstrip(".")
        obj_pos = _object_position(seg.text_position)
        fade = _fade_attrs(seg.transition)
        warm = " filter: saturate(1.25) contrast(1.1) brightness(1.05);" if seg.vfx == "warm_grade" else ""

        manifest = clips_by_hash.get(seg.clip_hash)
        is_image = manifest is not None and manifest.media_type == "image"

        if is_image:
            media_blocks.append(
                f"""    <img
      id="{html.escape(clip_id, quote=True)}"
      class="clip media-clip"
      src="{html.escape(src, quote=True)}"
      alt=""
      data-start="{start_s}"
      data-duration="{slot_s}"
      data-track-index="0"
      style="object-position: {obj_pos};{warm}"
    />"""
            )
        else:
            media_blocks.append(
                f"""    <video
      id="{html.escape(clip_id, quote=True)}"
      class="media-clip"
      src="{html.escape(src, quote=True)}"
      data-start="{start_s}"
      data-duration="{slot_s}"
      data-media-start="{media_start}"
      data-track-index="0"
      muted
      playsinline
      style="object-position: {obj_pos};{warm}"{fade}
    ></video>"""
            )

        text = wrap_overlay_text(seg.overlay_text or "")
        if text and not edl.karaoke_enabled:
            top = _overlay_top_pct(seg.text_position)
            escaped = html.escape(text).replace("\n", "<br />")
            fade_in, fade_out = overlay_fade_windows(slot)
            overlay_blocks.append(
                f"""    <section
      id="{html.escape(overlay_id, quote=True)}"
      class="clip overlay"
      data-start="{start_s}"
      data-duration="{slot_s}"
      data-track-index="1"
      data-fade-in="{fade_in}"
      data-fade-out="{fade_out}"
      style="top: {top};"
    >
      <span class="overlay-text">{escaped}</span>
    </section>"""
            )

    duration = round(timeline_cursor, 3)
    audio_src = f"{media_base}/audio/{edl.audio_hash}"
    audio_start = f"{float(edl.audio_start_sec):.3f}".rstrip("0").rstrip(".")
    duration_s = f"{duration:.3f}".rstrip("0").rstrip(".")
    audio_block = f"""    <audio
      id="bed-audio"
      src="{html.escape(audio_src, quote=True)}"
      data-start="0"
      data-duration="{duration_s}"
      data-media-start="{audio_start}"
      data-has-audio="true"
      data-track-index="2"
    ></audio>"""

    hook = (edl.hook_caption or "").strip()
    hook_block = ""
    if hook and edl.segments:
        first_slot = max(0.001, float(edl.segments[0].trim_end - edl.segments[0].trim_start))
        hook_dur = f"{min(2.5, first_slot):.3f}".rstrip("0").rstrip(".")
        hook_block = f"""    <section
      id="hook-caption"
      class="clip overlay hook"
      data-start="0"
      data-duration="{hook_dur}"
      data-track-index="3"
      style="top: 18%;"
    >
      <span class="overlay-text hook-text">{html.escape(hook)}</span>
    </section>"""

    title = html.escape(edl.template_name or edl.edl_id)

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width={COMPOSITION_WIDTH}, height={COMPOSITION_HEIGHT}" />
  <title>{title} — HyperFrames preview</title>
  <style>
    body {{ margin: 0; background: #000; }}
    #root {{
      position: relative;
      width: {COMPOSITION_WIDTH}px;
      height: {COMPOSITION_HEIGHT}px;
      overflow: hidden;
      background: #000;
      isolation: isolate;
    }}
    .clip {{
      position: absolute;
      inset: 0;
      display: grid;
      place-items: center;
      box-sizing: border-box;
    }}
    .media-clip {{
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
      object-fit: cover;
      z-index: 0;
    }}
    .overlay {{
      inset: auto 6%;
      height: auto;
      z-index: 2;
      pointer-events: none;
      transform: translateY(-50%);
      animation: overlayEnter {OVERLAY_FADE_IN_SEC}s ease-out both;
    }}
    @keyframes overlayEnter {{
      from {{
        opacity: 0;
        transform: translateY(calc(-50% + 18px));
      }}
      to {{
        opacity: 1;
        transform: translateY(-50%);
      }}
    }}
    .overlay-text {{
      display: inline-block;
      max-width: 100%;
      padding: 0.4em 0.7em;
      font-family: {OVERLAY_CSS_FONT_STACK};
      font-size: {OVERLAY_CSS_FONT_SIZE_PX}px;
      font-weight: 600;
      letter-spacing: 0.01em;
      line-height: 1.2;
      text-align: center;
      color: rgba(255, 255, 255, 0.96);
      text-shadow: 0 2px 10px rgba(0, 0, 0, 0.55), 0 0 1px rgba(0, 0, 0, 0.4);
      background: rgba(0, 0, 0, 0.16);
      border-radius: 4px;
      white-space: pre-line;
    }}
    .hook-text {{
      font-size: {OVERLAY_CSS_HOOK_SIZE_PX}px;
      font-weight: 500;
      color: #f5e6c8;
      background: rgba(0, 0, 0, 0.12);
    }}
  </style>
</head>
<body>
  <div
    id="root"
    data-composition-id="resort-reel"
    data-start="0"
    data-duration="{duration_s}"
    data-width="{COMPOSITION_WIDTH}"
    data-height="{COMPOSITION_HEIGHT}"
    data-no-timeline
  >
{chr(10).join(media_blocks)}
{chr(10).join(overlay_blocks)}
{hook_block}
{audio_block}
  </div>
</body>
</html>
"""


def export_edl_to_hyperframes(
    edl: EditDecisionList,
    clips_by_hash: dict[str, ClipManifest],
    *,
    settings: Settings,
    media_base_url: str = "/api/media",
) -> HyperframesExportResult:
    """Write ``index.html`` under ``data/hyperframes/<edl_id>/`` and return URLs."""
    settings.ensure_data_dirs()
    project_dir = hyperframes_project_dir(settings, edl.edl_id)
    project_dir.mkdir(parents=True, exist_ok=True)
    entry_path = project_dir / ENTRY_FILENAME
    html_doc = build_hyperframes_html(edl, clips_by_hash, media_base_url=media_base_url)
    entry_path.write_text(html_doc, encoding="utf-8")
    # Composition length is the hard-cut sum (may differ slightly from FFmpeg xfade total).
    hard_cut_duration = round(
        sum(max(0.001, float(s.trim_end - s.trim_start)) for s in edl.segments),
        3,
    )
    return HyperframesExportResult(
        edl_id=edl.edl_id,
        project_dir=project_dir,
        entry_path=entry_path,
        project_url=hyperframes_project_url(edl.edl_id, ENTRY_FILENAME),
        entry=ENTRY_FILENAME,
        duration_sec=hard_cut_duration,
        segment_count=len(edl.segments),
    )
