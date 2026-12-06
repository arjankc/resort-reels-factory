"""FFprobe/FFmpeg media validation, thumbnail extraction, and keyframe sampling."""

from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from backend.config import Settings, get_settings

ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi"}
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_MEDIA_EXTENSIONS = ALLOWED_VIDEO_EXTENSIONS | ALLOWED_IMAGE_EXTENSIONS
ALLOWED_AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}


class MediaValidationError(ValueError):
    """Raised when an uploaded file fails FFprobe verification or size/type checks."""


@dataclass
class VideoProbeInfo:
    duration_sec: float
    width: int
    height: int
    fps: float
    codec_name: str
    has_audio: bool



@dataclass
class ImageProbeInfo:
    width: int
    height: int
    codec_name: str
    duration_sec: float = 10.0
    fps: float = 30.0
    has_audio: bool = False

def probe_image(path: Path, settings: Settings | None = None) -> ImageProbeInfo:
    """Validate an image file with FFprobe and extract dimensions."""
    cfg = settings or get_settings()
    if not path.exists() or path.stat().st_size <= 0:
        raise MediaValidationError("Uploaded image file is empty")

    data = _run_ffprobe(path, cfg)
    streams = data.get("streams", [])

    video_stream = next(
        (s for s in streams if s.get("codec_type") == "video" and int(s.get("width") or 0) > 0),
        None,
    )
    if video_stream is None:
        raise MediaValidationError("File does not contain a valid image stream")

    return ImageProbeInfo(
        width=int(video_stream["width"]),
        height=int(video_stream["height"]),
        codec_name=video_stream.get("codec_name", "unknown"),
    )

@dataclass
class AudioProbeInfo:
    duration_sec: float
    sample_rate: int | None
    channels: int | None
    codec_name: str


def sanitize_filename(filename: str | None, fallback: str = "media") -> str:
    """Sanitize display filename without trusting it for filesystem storage paths."""
    if not filename:
        return fallback
    base = Path(filename).name.strip()
    cleaned = re.sub(r"[\x00-\x1f<>:\"/\\|?*]+", "_", base)
    return cleaned[:255] or fallback


def parse_fps(rate_str: str | None) -> float:
    """Safely parse FFprobe r_frame_rate / avg_frame_rate strings such as '30000/1001'."""
    if not rate_str or rate_str == "0/0":
        return 30.0
    if "/" in rate_str:
        num_s, den_s = rate_str.split("/", 1)
        try:
            num = float(num_s)
            den = float(den_s)
            if den > 0 and num > 0:
                return round(num / den, 3)
        except ValueError:
            return 30.0
    try:
        val = float(rate_str)
        return round(val, 3) if val > 0 else 30.0
    except ValueError:
        return 30.0


def _run_ffprobe(path: Path, settings: Settings) -> dict:
    cmd = [
        settings.ffprobe_binary,
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=30,
            shell=False,
        )
    except FileNotFoundError as exc:
        raise MediaValidationError(f"FFprobe binary not found ({settings.ffprobe_binary})") from exc
    except subprocess.TimeoutExpired as exc:
        raise MediaValidationError("Timed out while inspecting media file with ffprobe") from exc

    if proc.returncode != 0 or not proc.stdout.strip():
        raise MediaValidationError("Invalid or corrupted media file (ffprobe could not parse container)")

    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise MediaValidationError("FFprobe returned malformed metadata") from exc


def probe_video(path: Path, settings: Settings | None = None) -> VideoProbeInfo:
    """Validate a video file with FFprobe and extract dimensions, FPS, and duration."""
    cfg = settings or get_settings()
    if not path.exists() or path.stat().st_size <= 0:
        raise MediaValidationError("Uploaded video file is empty")

    data = _run_ffprobe(path, cfg)
    streams = data.get("streams", [])
    fmt = data.get("format", {})

    video_stream = next(
        (s for s in streams if s.get("codec_type") == "video" and int(s.get("width") or 0) > 0),
        None,
    )
    if video_stream is None:
        raise MediaValidationError("File does not contain a valid video stream")

    has_audio = any(s.get("codec_type") == "audio" for s in streams)

    raw_dur = video_stream.get("duration") or fmt.get("duration")
    try:
        duration_sec = float(raw_dur)
    except (TypeError, ValueError):
        duration_sec = 0.0

    if duration_sec <= 0.0:
        raise MediaValidationError("Video duration could not be determined or is zero")

    width = int(video_stream["width"])
    height = int(video_stream["height"])
    fps = parse_fps(video_stream.get("avg_frame_rate") or video_stream.get("r_frame_rate"))
    codec_name = str(video_stream.get("codec_name") or "unknown")

    return VideoProbeInfo(
        duration_sec=round(duration_sec, 3),
        width=width,
        height=height,
        fps=fps,
        codec_name=codec_name,
        has_audio=has_audio,
    )


def probe_audio(path: Path, settings: Settings | None = None) -> AudioProbeInfo:
    """Validate an audio file with FFprobe and extract duration and sample rate."""
    cfg = settings or get_settings()
    if not path.exists() or path.stat().st_size <= 0:
        raise MediaValidationError("Uploaded audio file is empty")

    data = _run_ffprobe(path, cfg)
    streams = data.get("streams", [])
    fmt = data.get("format", {})

    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if audio_stream is None:
        raise MediaValidationError("File does not contain a valid audio stream")

    raw_dur = audio_stream.get("duration") or fmt.get("duration")
    try:
        duration_sec = float(raw_dur)
    except (TypeError, ValueError):
        duration_sec = 0.0

    if duration_sec <= 0.0:
        raise MediaValidationError("Audio duration could not be determined or is zero")

    sr_raw = audio_stream.get("sample_rate")
    ch_raw = audio_stream.get("channels")
    return AudioProbeInfo(
        duration_sec=round(duration_sec, 3),
        sample_rate=int(sr_raw) if sr_raw else None,
        channels=int(ch_raw) if ch_raw else None,
        codec_name=str(audio_stream.get("codec_name") or "unknown"),
    )


def extract_thumbnail(
    video_path: Path,
    output_path: Path,
    duration_sec: float,
    settings: Settings | None = None,
    is_image: bool = False,
) -> Path:
    """Extract a single JPEG thumbnail for UI display using FFmpeg."""
    cfg = settings or get_settings()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_out = output_path.with_suffix(".tmp.jpg")

    cmd = [
        cfg.ffmpeg_binary,
        "-y",
    ]
    
    if not is_image:
        seek_sec = min(max(duration_sec * 0.25, 0.2), max(duration_sec - 0.1, 0.0))
        cmd.extend(["-ss", f"{seek_sec:.3f}"])

    cmd.extend([
        "-i", str(video_path),
        "-frames:v", "1",
        "-vf", "scale=480:-2",
        "-q:v", "3",
        str(tmp_out),
    ])
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, shell=False)
    if proc.returncode != 0 or not tmp_out.exists() or tmp_out.stat().st_size == 0:
        if tmp_out.exists():
            tmp_out.unlink(missing_ok=True)
        raise MediaValidationError(f"Failed to extract video thumbnail: {proc.stderr.strip()[:200]}")

    os.replace(tmp_out, output_path)
    return output_path


def extract_keyframes(
    video_path: Path,
    out_dir: Path,
    duration_sec: float,
    settings: Settings | None = None,
    is_image: bool = False,
    max_frames: int = 3,
) -> list[Path]:
    """Extract representative keyframes for Ollama vision (stills or begin/mid/end)."""
    cfg = settings or get_settings()
    out_dir.mkdir(parents=True, exist_ok=True)
    frame_budget = max(1, min(3, int(max_frames)))

    if is_image:
        frame_path = out_dir / "keyframe_1.jpg"
        cmd = [
            cfg.ffmpeg_binary,
            "-y",
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            "-vf",
            # Keep frames tiny for Colab/Cloudflare tunnels (HTTP 524 on long prompts).
            "scale='min(256,iw)':-2",
            "-q:v",
            "8",
            str(frame_path),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, shell=False)
        if proc.returncode != 0 or not frame_path.exists() or frame_path.stat().st_size == 0:
            raise MediaValidationError(
                f"Could not prepare image keyframe: {(proc.stderr or '')[:200]}"
            )
        return [frame_path]

    if duration_sec <= 0.5:
        candidates = [0.0, duration_sec * 0.5, max(0.0, duration_sec - 0.05)]
    else:
        candidates = [
            round(max(0.1, duration_sec * 0.10), 3),
            round(duration_sec * 0.50, 3),
            round(min(duration_sec - 0.1, duration_sec * 0.90), 3),
        ]
    # Prefer mid when shrinking: mid / begin+mid / begin+mid+end
    if frame_budget == 1:
        timestamps = [candidates[1]]
    elif frame_budget == 2:
        timestamps = [candidates[0], candidates[1]]
    else:
        timestamps = candidates

    frames: list[Path] = []
    for idx, ts in enumerate(timestamps, start=1):
        frame_path = out_dir / f"keyframe_{idx}.jpg"
        cmd = [
            cfg.ffmpeg_binary,
            "-y",
            "-ss",
            f"{ts:.3f}",
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            "-vf",
            # Smaller JPEG keyframes → fewer vision tokens → fewer Cloudflare 524s.
            "scale='min(256,iw)':-2",
            "-q:v",
            "8",
            str(frame_path),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, shell=False)
        if proc.returncode == 0 and frame_path.exists() and frame_path.stat().st_size > 0:
            frames.append(frame_path)

    if not frames:
        raise MediaValidationError("Could not extract keyframes from video clip")
    return frames


def safe_extension(filename: str | None, allowed: set[str], default_ext: str) -> str:
    """Return a safe lowercase file extension from allowed set."""
    if filename:
        ext = Path(filename).suffix.lower()
        if ext in allowed:
            return ext
    return default_ext
