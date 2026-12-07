import sys
from pathlib import Path
import subprocess

def escape_ffmpeg_filter_path(path: Path) -> str:
    posix = path.resolve().as_posix()
    return posix.replace('\\', '/').replace(':', r'\:').replace("'", r"\'")

def detect_scenes(video_path: Path, threshold: float = 0.3) -> list[float]:
    movie_path = escape_ffmpeg_filter_path(video_path)
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "frame=pkt_pts_time",
        "-of", "default=noprint_wrappers=1:nokey=1",
        "-f", "lavfi", f"movie='{movie_path}',select=gt(scene\\,{threshold})"
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        print("ERROR:", proc.stderr)
        return []
    timestamps = []
    for line in proc.stdout.splitlines():
        line = line.strip()
        if line:
            timestamps.append(float(line))
    return timestamps

print(detect_scenes(Path("backend/tests/test_api.py")))