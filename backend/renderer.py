"""Automated FFmpeg 9:16 vertical video renderer and startup capability validator."""

from __future__ import annotations

import logging
import os
import subprocess
import tempfile
import textwrap
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from backend.cache_store import CacheStore, validate_safe_id
from backend.config import Settings, get_settings
from backend.media_utils import probe_video
from backend.schemas import (
    EditDecisionList,
    FADE_TRANSITION_SEC,
    calculate_edl_duration,
    is_overlap_transition,
    overlap_duration_for_transition,
    overlap_ratio_for_transition,
)
from backend.services.edl_service import validate_edl_against_clips

logger = logging.getLogger(__name__)

DEFAULT_FONT_CANDIDATES = (
    # Windows — Impact / Black first for short-form viral punch
    r"C:\Windows\Fonts\impact.ttf",
    r"C:\Windows\Fonts\ariblk.ttf",
    r"C:\Windows\Fonts\seguisb.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
    r"C:\Windows\Fonts\segoeuib.ttf",
    r"C:\Windows\Fonts\calibrib.ttf",
    r"C:\Windows\Fonts\arial.ttf",
    # Linux
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    # macOS
    "/System/Library/Fonts/Supplemental/Impact.ttf",
    "/Library/Fonts/Impact.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
)

# xfade names for overlap-style creative transitions
XFADE_BY_TRANSITION = {
    "fade": "fade",
    "fadeblack": "fadeblack",
    "slide": "slideleft",
    "wipe": "wipeleft",
    "circleopen": "circleopen",
}


def _segment_vfx_filters(vfx: str) -> list[str]:
    """Per-segment hit VFX applied after normalize/zoom, before drawtext."""
    if vfx == "flash":
        # Brief white flash-in at segment start (beat hits / hard cuts).
        return ["fade=t=in:st=0:d=0.12:color=white"]
    if vfx == "warm_grade":
        return [
            "eq=contrast=1.06:saturation=1.14:brightness=0.02",
            "colorbalance=rs=0.05:gs=0.02:bs=-0.04",
        ]
    return []


class RenderError(RuntimeError):
    """Raised when FFmpeg rendering or output validation fails."""


@dataclass
class RendererCapabilities:
    """Startup FFmpeg/FFprobe/drawtext/font availability status."""

    ffmpeg_available: bool
    ffprobe_available: bool
    drawtext_available: bool
    font_path: str | None
    rendering_enabled: bool
    warnings: list[str] = field(default_factory=list)


def resolve_font_file(settings: Settings) -> str | None:
    """Resolve configured or system bold sans-serif font path for drawtext."""
    if settings.font_file.strip():
        custom = Path(settings.font_file.strip())
        if custom.is_file():
            return str(custom)
    for candidate in DEFAULT_FONT_CANDIDATES:
        if Path(candidate).is_file():
            return candidate
    return None


def check_renderer_capabilities(settings: Settings | None = None) -> RendererCapabilities:
    """Inspect FFmpeg, FFprobe, drawtext filter, and font availability without crashing."""
    cfg = settings or get_settings()
    warnings: list[str] = []

    ffmpeg_ok = False
    ffprobe_ok = False
    drawtext_ok = False

    try:
        proc = subprocess.run([cfg.ffmpeg_binary, "-version"], capture_output=True, text=True, timeout=10, shell=False)
        ffmpeg_ok = proc.returncode == 0
        if not ffmpeg_ok:
            warnings.append(f"FFmpeg binary returned non-zero status: {cfg.ffmpeg_binary}")
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired) as exc:
        warnings.append(f"FFmpeg not available ({cfg.ffmpeg_binary}): {exc}")

    try:
        proc = subprocess.run([cfg.ffprobe_binary, "-version"], capture_output=True, text=True, timeout=10, shell=False)
        ffprobe_ok = proc.returncode == 0
        if not ffprobe_ok:
            warnings.append(f"FFprobe binary returned non-zero status: {cfg.ffprobe_binary}")
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired) as exc:
        warnings.append(f"FFprobe not available ({cfg.ffprobe_binary}): {exc}")

    if ffmpeg_ok:
        try:
            proc = subprocess.run([cfg.ffmpeg_binary, "-filters"], capture_output=True, text=True, timeout=10, shell=False)
            drawtext_ok = "drawtext" in proc.stdout
            if not drawtext_ok:
                warnings.append("FFmpeg does not include the 'drawtext' filter (libfreetype missing).")
        except Exception as exc:
            warnings.append(f"Failed to inspect FFmpeg filters: {exc}")

    font_path = resolve_font_file(cfg)
    if font_path is None:
        warnings.append(
            "No suitable TrueType font found for drawtext. Set FONT_FILE in .env to guarantee text rendering."
        )

    rendering_enabled = ffmpeg_ok and ffprobe_ok
    return RendererCapabilities(
        ffmpeg_available=ffmpeg_ok,
        ffprobe_available=ffprobe_ok,
        drawtext_available=drawtext_ok,
        font_path=font_path,
        rendering_enabled=rendering_enabled,
        warnings=warnings,
    )


def wrap_overlay_text(text: str, max_chars_per_line: int = 18) -> str:
    """Wrap UTF-8 overlay text for viral 9:16 cards; short lines, ALL CAPS punch.

    Avoid orphan last words (e.g. "NATURE, AT YOUR" / "PACE") on short brand lines.
    """
    cleaned = text.strip()
    if not cleaned:
        return ""
    # Short hospitality hooks read better in caps on vertical video
    if len(cleaned) <= 48:
        cleaned = cleaned.upper()

    words = cleaned.replace("\n", " ").split()
    # Keep short phrases on one line when they fit a slightly wider card
    if len(words) <= 5 and len(cleaned) <= max(max_chars_per_line + 6, 24):
        return cleaned

    # Balanced two-line split near the midpoint for mid-length hooks
    if 3 <= len(words) <= 7 and len(cleaned) <= 42:
        mid = len(cleaned) / 2.0
        best_idx = None
        best_dist = 1e9
        cursor = 0
        for i, word in enumerate(words[:-1]):
            cursor += len(word)
            # space after word
            gap_at = cursor
            cursor += 1
            dist = abs(gap_at - mid)
            # Prefer breaks after commas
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
        # If wrap left a single orphan word on the last line, pull it up when possible
        if len(lines) >= 2 and len(lines[-1].split()) == 1 and len(lines[-2]) + 1 + len(lines[-1]) <= max_chars_per_line + 4:
            lines[-2] = f"{lines[-2]} {lines[-1]}"
            lines.pop()
        wrapped_lines.extend(lines or [para])
    return "\n".join(wrapped_lines)


def _overlay_fontsize(wrapped: str) -> int:
    """Scale overlay type for short punchy vs longer cards."""
    lines = [ln for ln in wrapped.splitlines() if ln.strip()]
    chars = sum(len(ln) for ln in lines)
    if len(lines) <= 1 and chars <= 12:
        return 96
    if len(lines) <= 2 and chars <= 28:
        return 84
    if len(lines) <= 3:
        return 72
    return 64


def escape_ffmpeg_filter_path(path: Path) -> str:
    """Escape a filesystem path safely for FFmpeg filter_complex option values (including Windows drive colons)."""
    posix = path.resolve().as_posix()
    return posix.replace("\\", "/").replace(":", r"\:").replace("'", r"\'")


def _drawtext_y_expr(position: str) -> str:
    """Platform-safe Y for IG/TikTok chrome: mid-band bottom (~70%), padded top (~12%)."""
    if position == "top":
        return "h*0.12"
    if position == "bottom":
        # ~70% down the frame — above typical Reels/TikTok UI chrome
        return "h*0.70-text_h/2"
    return "(h-text_h)/2"


def _crop_xy_for_safe_zone(text_safe_zone: str, out_w: int, out_h: int) -> str:
    """Scale-to-cover crop with light subject bias from text_safe_zone (negative space for text).

    Avoid commas inside expressions — FFmpeg filter graphs use comma as the filter separator.
    """
    x = f"(iw-{out_w})/2"
    # text at top ⇒ keep subject lower; text at bottom ⇒ keep subject higher
    if text_safe_zone == "top":
        y = f"(ih-{out_h})*0.72"
    elif text_safe_zone == "bottom":
        y = f"(ih-{out_h})*0.22"
    else:
        y = f"(ih-{out_h})/2"
    return f"crop={out_w}:{out_h}:{x}:{y}"


class ReelRenderer:
    """Converts a validated EditDecisionList into a verified 1080x1920 H.264/AAC MP4."""

    def __init__(
        self,
        settings: Settings | None = None,
        cache_store: CacheStore | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.cache_store = cache_store or CacheStore(self.settings)

    def render_edl(
        self,
        edl: EditDecisionList,
        *,
        on_progress: Callable[[str, int, str], None] | None = None,
    ) -> Path:
        """Render the given EDL synchronously and return the validated MP4 path."""
        validate_safe_id(edl.edl_id)
        caps = check_renderer_capabilities(self.settings)
        if not caps.rendering_enabled:
            raise RenderError("; ".join(caps.warnings) or "FFmpeg/FFprobe unavailable")

        def notify(status: str, pct: int, msg: str) -> None:
            if on_progress:
                on_progress(status, pct, msg)

        notify("preparing", 10, "Validating clips, trim bounds, and audio track")

        # Validate clips against stored manifests & files
        clips_by_hash = {}
        clip_paths: dict[str, Path] = {}
        for seg in edl.segments:
            if seg.clip_hash not in clips_by_hash:
                manifest = self.cache_store.get_cached_clip(seg.clip_hash)
                clip_file = self.cache_store.resolve_clip_file(seg.clip_hash)
                if clip_file is None:
                    raise RenderError(f"Source video file missing for clip {seg.clip_hash}")
                if manifest is None:
                    from backend.schemas import ClipManifest
                    from backend.media_utils import ALLOWED_IMAGE_EXTENSIONS, probe_video, probe_image
                    
                    is_image = clip_file.suffix.lower() in ALLOWED_IMAGE_EXTENSIONS
                    if is_image:
                        probe = probe_image(clip_file, self.settings)
                        duration_sec = 10.0
                        media_type = "image"
                    else:
                        probe = probe_video(clip_file, self.settings)
                        duration_sec = probe.duration_sec
                        media_type = "video"

                    manifest = ClipManifest(
                        clip_hash=seg.clip_hash,
                        filename=clip_file.name,
                        duration_sec=duration_sec,
                        media_type=media_type,
                        scene_tag="other",
                        mood="neutral",
                        camera_motion="unknown",
                        hook_score=5,
                        best_segment_start=0.0,
                        best_segment_end=min(duration_sec, 4.0),
                        text_safe_zone="center",
                        visual_summary="Clip loaded from disk",
                        provider="offline_template",
                    )
                clips_by_hash[seg.clip_hash] = manifest
                clip_paths[seg.clip_hash] = clip_file

        try:
            validate_edl_against_clips(edl, clips_by_hash)
        except ValueError as exc:
            raise RenderError(str(exc)) from exc

        audio_path = self.cache_store.resolve_audio_file(edl.audio_hash)
        if audio_path is None:
            raise RenderError(f"Source audio track missing for hash {edl.audio_hash}")

        out_w = self.settings.output_width
        out_h = self.settings.output_height
        out_fps = self.settings.output_fps
        expected_duration = calculate_edl_duration(edl.segments)

        final_mp4 = self.settings.outputs_dir / f"{edl.edl_id}.mp4"
        tmp_mp4 = self.settings.outputs_dir / f".tmp_{edl.edl_id}.mp4"
        if tmp_mp4.exists():
            tmp_mp4.unlink(missing_ok=True)

        notify("rendering", 30, "Building FFmpeg filter graph and encoding 9:16 video")

        with tempfile.TemporaryDirectory(prefix=f"rrf_render_{edl.edl_id}_") as work_dir_str:
            work_dir = Path(work_dir_str)
            cmd: list[str] = [self.settings.ffmpeg_binary, "-y"]

            # Input 0..N-1: each segment uses its own trimmed video input (-ss / -t) or image input
            for seg in edl.segments:
                seg_dur = round(seg.trim_end - seg.trim_start, 4)
                manifest = clips_by_hash[seg.clip_hash]
                if manifest.media_type == "image":
                    cmd.extend(["-i", str(clip_paths[seg.clip_hash])])
                else:
                    cmd.extend(
                        [
                            "-ss",
                            f"{seg.trim_start:.4f}",
                            "-t",
                            f"{seg_dur:.4f}",
                            "-i",
                            str(clip_paths[seg.clip_hash]),
                        ]
                    )

            # Input N: looped user audio track (with offset)
            audio_input_idx = len(edl.segments)
            audio_start_opt = ["-ss", str(edl.audio_start_sec)] if getattr(edl, "audio_start_sec", 0.0) > 0.0 else []
            cmd.extend(["-stream_loop", "-1"] + audio_start_opt + ["-i", str(audio_path)])

            filter_chains: list[str] = []
            seg_durations: list[float] = []

            for idx, seg in enumerate(edl.segments):
                seg_dur = round(seg.trim_end - seg.trim_start, 4)
                seg_durations.append(seg_dur)

                manifest = clips_by_hash[seg.clip_hash]
                if manifest.media_type == "image":
                    total_frames = max(1, int(round(seg_dur * out_fps)))
                    scale_w = out_w * 4
                    scale_h = out_h * 4
                    filters = [
                        f"scale={scale_w}:{scale_h}:force_original_aspect_ratio=increase",
                        f"crop={scale_w}:{scale_h}",
                        f"zoompan=z='min(zoom+0.0015,1.15)':d={total_frames}:"
                        f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                        f"s={out_w}x{out_h}:fps={out_fps}",
                        "setsar=1",
                        f"fps={out_fps}",
                        "format=yuv420p",
                        "setpts=PTS-STARTPTS",
                    ]
                else:
                    # Base 9:16 scale-to-cover + subject-biased crop + normalize FPS/SAR/timebase
                    crop_filter = _crop_xy_for_safe_zone(seg.text_position, out_w, out_h)
                    filters = [
                        f"scale={out_w}:{out_h}:force_original_aspect_ratio=increase",
                        crop_filter,
                        "setsar=1",
                        f"fps={out_fps}",
                        "format=yuv420p",
                        "setpts=PTS-STARTPTS",
                    ]

                    # Progressive zoom_in / zoom_out punch (then concat, not xfade)
                    if seg.transition in {"zoom_in", "zoom_out"}:
                        total_frames = max(1, int(round(seg_dur * out_fps)))
                        zoom_w = out_w * 2
                        zoom_h = out_h * 2
                        filters.append(f"scale={zoom_w}:{zoom_h}")
                        if seg.transition == "zoom_in":
                            z_expr = f"min(1.0+0.18*(on/{total_frames}),1.18)"
                        else:
                            z_expr = f"max(1.15-0.15*(on/{total_frames}),1.0)"
                        filters.append(
                            f"zoompan=z='{z_expr}':d=1:"
                            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                            f"s={out_w}x{out_h}:fps={out_fps}"
                        )
                        filters.append("setsar=1,format=yuv420p,setpts=PTS-STARTPTS")

                filters.extend(_segment_vfx_filters(getattr(seg, "vfx", "none") or "none"))

                # When karaoke ASS is burned globally, skip per-segment drawtext to avoid double captions
                karaoke_on = bool(getattr(edl, "karaoke_enabled", False))
                wrapped = wrap_overlay_text(seg.overlay_text)
                if wrapped and not karaoke_on:
                    if not caps.drawtext_available:
                        logger.warning("Skipping overlay_text on %s: FFmpeg drawtext unavailable", seg.segment_id)
                    else:
                        txt_path = work_dir / f"text_{idx:02d}.txt"
                        txt_path.write_text(wrapped, encoding="utf-8")
                        escaped_txt = escape_ffmpeg_filter_path(txt_path)
                        font_opt = f"fontfile='{escape_ffmpeg_filter_path(Path(caps.font_path))}':" if caps.font_path else ""
                        y_expr = _drawtext_y_expr(seg.text_position)
                        fontsize = _overlay_fontsize(wrapped)
                        filters.append(
                            f"drawtext={font_opt}textfile='{escaped_txt}':reload=0:"
                            f"fontsize={fontsize}:fontcolor=white:"
                            f"borderw=10:bordercolor=black@0.95:"
                            f"shadowx=3:shadowy=5:shadowcolor=black@0.75:line_spacing=14:"
                            f"box=1:boxcolor=black@0.25:boxborderw=18:"
                            f"x=(w-text_w)/2:y={y_expr}"
                        )

                filters.append("settb=AVTB")
                filter_chains.append(f"[{idx}:v]" + ",".join(filters) + f"[v{idx}]")

            # Chain segments: hard cuts, zoom (already baked), or xfade
            current_label = "[v0]"
            current_dur = seg_durations[0]
            for idx in range(1, len(edl.segments)):
                seg = edl.segments[idx]
                seg_dur = seg_durations[idx]
                prev_dur = seg_durations[idx - 1]

                xfade_name = XFADE_BY_TRANSITION.get(seg.transition)
                if xfade_name and is_overlap_transition(seg.transition):
                    nominal = overlap_duration_for_transition(seg.transition)
                    ratio = overlap_ratio_for_transition(seg.transition)
                    overlap = min(nominal, prev_dur * ratio, seg_dur * ratio)
                    offset = max(0.05, round(current_dur - overlap, 4))
                    next_label = f"[xf{idx}]"
                    filter_chains.append(
                        f"{current_label}[v{idx}]xfade=transition={xfade_name}:duration={overlap:.4f}:offset={offset:.4f}{next_label}"
                    )
                    current_label = next_label
                    current_dur = current_dur + seg_dur - overlap
                else:
                    next_label = f"[cc{idx}]"
                    filter_chains.append(f"{current_label}[v{idx}]concat=n=2:v=1:a=0{next_label}")
                    current_label = next_label
                    current_dur = current_dur + seg_dur

            # Optional karaoke ASS burn-in (mid-band; skips drawtext when enabled)
            if bool(getattr(edl, "karaoke_enabled", False)):
                from backend.services.caption_service import build_karaoke_ass, resolve_karaoke_words

                words = resolve_karaoke_words(edl)
                ass_path = work_dir / "karaoke.ass"
                build_karaoke_ass(
                    words,
                    ass_path,
                    play_res_x=out_w,
                    play_res_y=out_h,
                    font_name="Arial",
                )
                escaped_ass = escape_ffmpeg_filter_path(ass_path)
                next_label = "[vkara]"
                filter_chains.append(f"{current_label}ass='{escaped_ass}'{next_label}")
                current_label = next_label

            # Trim, loudness-normalize, then fade out music track
            final_dur = round(current_dur, 4)
            fade_d = min(1.0, max(0.2, final_dur * 0.35))
            fade_st = max(0.0, round(final_dur - fade_d, 4))
            filter_chains.append(
                f"[{audio_input_idx}:a]atrim=0:{final_dur:.4f},asetpts=PTS-STARTPTS,"
                f"loudnorm=I=-14:TP=-1.5:LRA=11,"
                f"afade=t=out:st={fade_st:.4f}:d={fade_d:.4f}[aout]"
            )

            filter_complex = ";".join(filter_chains)
            cmd.extend(
                [
                    "-filter_complex",
                    filter_complex,
                    "-map",
                    current_label,
                    "-map",
                    "[aout]",
                    "-c:v",
                    "libx264",
                    "-crf",
                    str(self.settings.video_crf),
                    "-preset",
                    "medium",
                    "-pix_fmt",
                    "yuv420p",
                    "-r",
                    str(out_fps),
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-movflags",
                    "+faststart",
                    "-t",
                    f"{final_dur:.4f}",
                    str(tmp_mp4),
                ]
            )

            try:
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300, shell=False)
            except subprocess.TimeoutExpired as exc:
                tmp_mp4.unlink(missing_ok=True)
                raise RenderError("FFmpeg rendering timed out after 300 seconds") from exc

            if proc.returncode != 0:
                tmp_mp4.unlink(missing_ok=True)
                err_tail = proc.stderr.strip()[-600:]
                raise RenderError(f"FFmpeg render failed (code {proc.returncode}): {err_tail}")

        notify("validating", 85, "Validating rendered MP4 dimensions, codecs, audio, and duration")

        try:
            self._validate_output_mp4(tmp_mp4, expected_duration)
        except Exception:
            tmp_mp4.unlink(missing_ok=True)
            raise

        os.replace(tmp_mp4, final_mp4)
        self.cache_store.record_usage(videos_rendered=1)
        notify("validating", 98, "Finalizing rendered MP4")
        return final_mp4

    def _validate_output_mp4(self, mp4_path: Path, expected_duration: float) -> None:
        """Verify exported MP4 exists, is non-empty, 1080x1920, H.264, has audio, and matches duration."""
        if not mp4_path.exists() or mp4_path.stat().st_size <= 0:
            raise RenderError("Rendered MP4 is missing or zero bytes")

        probe = probe_video(mp4_path, self.settings)
        if probe.width != self.settings.output_width or probe.height != self.settings.output_height:
            raise RenderError(
                f"Output resolution mismatch: expected {self.settings.output_width}x{self.settings.output_height}, "
                f"got {probe.width}x{probe.height}"
            )
        if probe.codec_name.lower() != "h264":
            raise RenderError(f"Output video codec must be h264, got {probe.codec_name}")
        if not probe.has_audio:
            raise RenderError("Rendered MP4 is missing an audio stream")
        if abs(probe.duration_sec - expected_duration) > 0.75:
            raise RenderError(
                f"Output duration mismatch: expected ~{expected_duration:.2f}s, got {probe.duration_sec:.2f}s"
            )
