"""Automated FFmpeg 9:16 vertical video renderer and startup capability validator."""

from __future__ import annotations

import logging
import os
import subprocess
import tempfile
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
from backend.services.overlay_style import (
    DEFAULT_FONT_CANDIDATES,
    build_hospitality_drawtext,
    drawtext_base_y,
    wrap_overlay_text,
)

logger = logging.getLogger(__name__)

# Re-export for existing tests / callers
__all__ = [
    "DEFAULT_FONT_CANDIDATES",
    "RenderError",
    "RendererCapabilities",
    "ReelRenderer",
    "check_renderer_capabilities",
    "escape_ffmpeg_filter_path",
    "resolve_font_file",
    "wrap_overlay_text",
]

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
    """Resolve configured or hospitality editorial system font for drawtext."""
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


def escape_ffmpeg_filter_path(path: Path) -> str:
    """Escape a filesystem path safely for FFmpeg filter_complex option values (including Windows drive colons)."""
    posix = path.resolve().as_posix()
    return posix.replace("\\", "/").replace(":", r"\:").replace("'", r"\'")


def _drawtext_y_expr(position: str) -> str:
    """Static Y band (tests / callers); motion uses overlay_style.drawtext_y_expr."""
    return drawtext_base_y(position)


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

            # Optional whoosh/impact SFX inputs (N+1 …)
            sfx_hits = list(getattr(edl, "sfx_hits", None) or [])
            sfx_input_indices: list[tuple[int, float, float]] = []  # (ffmpeg_idx, at_sec, gain_db)
            if sfx_hits:
                from backend.services.sfx_pack import resolve_sfx_path

                for hit in sfx_hits[:48]:
                    try:
                        sfx_path = resolve_sfx_path(hit.kind, self.settings)
                    except Exception:
                        logger.warning("Skipping SFX hit %s: unresolved pack", hit.kind, exc_info=True)
                        continue
                    cmd.extend(["-i", str(sfx_path)])
                    sfx_input_indices.append((len(edl.segments) + 1 + len(sfx_input_indices), float(hit.at_sec), float(hit.gain_db)))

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
                        # Still sources often mark full-range JPEG; force TV-range yuv420p for VLC/Meta.
                        "format=yuv420p",
                        "colorspace=bt709:iall=bt709:fast=1:range=tv",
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
                        "colorspace=bt709:iall=bt709:fast=1:range=tv",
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
                        filters.append(
                            "setsar=1,format=yuv420p,colorspace=bt709:iall=bt709:fast=1:range=tv,setpts=PTS-STARTPTS"
                        )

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
                        filters.append(
                            build_hospitality_drawtext(
                                font_path=caps.font_path,
                                textfile_escaped=escaped_txt,
                                position=seg.text_position,
                                wrapped=wrapped,
                                seg_dur=seg_dur,
                                escape_font_path=escape_ffmpeg_filter_path,
                            )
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

            # Trim, loudness-normalize, fade music; optionally amix whoosh/impact under the bed
            final_dur = round(current_dur, 4)
            fade_d = min(1.0, max(0.2, final_dur * 0.35))
            fade_st = max(0.0, round(final_dur - fade_d, 4))
            music_label = "[amusic]" if sfx_input_indices else "[aout]"
            filter_chains.append(
                f"[{audio_input_idx}:a]atrim=0:{final_dur:.4f},asetpts=PTS-STARTPTS,"
                f"loudnorm=I=-14:TP=-1.5:LRA=11,"
                f"aresample=48000,"
                f"afade=t=out:st={fade_st:.4f}:d={fade_d:.4f}{music_label}"
            )
            if sfx_input_indices:
                sfx_labels: list[str] = []
                for i, (inp_idx, at_sec, gain_db) in enumerate(sfx_input_indices):
                    delay_ms = max(0, int(round(at_sec * 1000.0)))
                    vol = 10 ** (gain_db / 20.0)
                    lab = f"[asfx{i}]"
                    # Pad to full duration so amix durations align; adelay then volume.
                    filter_chains.append(
                        f"[{inp_idx}:a]aformat=sample_rates=48000:channel_layouts=mono,"
                        f"volume={vol:.4f},"
                        f"adelay={delay_ms}|{delay_ms},"
                        f"apad=whole_dur={final_dur:.4f},atrim=0:{final_dur:.4f},"
                        f"asetpts=PTS-STARTPTS{lab}"
                    )
                    sfx_labels.append(lab)
                n_mix = 1 + len(sfx_labels)
                inputs = "[amusic]" + "".join(sfx_labels)
                # Music stays dominant; SFX are short hits (normalize durations, no dropout).
                filter_chains.append(
                    f"{inputs}amix=inputs={n_mix}:duration=first:dropout_transition=0:normalize=0[aout]"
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
                    "-colorspace",
                    "bt709",
                    "-color_primaries",
                    "bt709",
                    "-color_trc",
                    "bt709",
                    "-color_range",
                    "tv",
                    "-r",
                    str(out_fps),
                    "-c:a",
                    "aac",
                    "-ar",
                    "48000",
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
