from pathlib import Path
import subprocess
from backend.renderer import escape_ffmpeg_filter_path

def detect_scenes(video_path: Path, threshold: float = 0.3) -> list[float]:
    video_path = video_path.resolve()
    # wrap the path in single quotes so spaces are OK, and use escape_ffmpeg_filter_path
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
    return []

print(detect_scenes(Path("test-hf/test-project/package.json")))
