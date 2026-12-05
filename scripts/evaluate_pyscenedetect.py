"""Compare fixed keyframe timestamps vs PySceneDetect on local clips.

Read-only evaluation. Writes JSON report under data/test-artifacts/ (gitignored).
Does not modify uploads or replace media_utils extraction.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UPLOADS = ROOT / "data" / "uploads" / "clips"
OUT_DIR = ROOT / "data" / "test-artifacts" / "pyscenedetect"
REPORT_PATH = OUT_DIR / "evaluation_run.json"


def fixed_timestamps(duration: float) -> list[float]:
    if duration <= 0.5:
        return [0.0, duration * 0.5, max(0.0, duration - 0.05)]
    return [
        round(max(0.1, duration * 0.10), 3),
        round(duration * 0.50, 3),
        round(min(duration - 0.1, duration * 0.90), 3),
    ]


def probe_duration(path: Path) -> float:
    import subprocess

    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, shell=False)
    proc.check_returncode()
    data = json.loads(proc.stdout)
    return float(data["format"]["duration"])


def scenedetect_timestamps(path: Path, duration: float) -> tuple[list[float], float, str]:
    try:
        from scenedetect import ContentDetector, detect
    except ImportError:
        return [], 0.0, "scenedetect_not_installed"

    t0 = time.perf_counter()
    try:
        scene_list = detect(str(path), ContentDetector())
    except Exception as exc:  # noqa: BLE001 — evaluation harness
        return [], time.perf_counter() - t0, f"detect_error: {exc}"
    elapsed = time.perf_counter() - t0

    # Midpoints of detected scenes, then thin to ~3 diverse frames
    mids: list[float] = []
    for start, end in scene_list:
        mid = (start.seconds + end.seconds) / 2.0
        if 0.0 <= mid <= duration:
            mids.append(round(mid, 3))
    if not mids:
        return [], elapsed, "no_scenes"

    # Enforce minimum spacing (~0.75s) and cap at 5
    selected: list[float] = []
    for ts in mids:
        if not selected or abs(ts - selected[-1]) >= 0.75:
            selected.append(ts)
        if len(selected) >= 5:
            break
    return selected, elapsed, "ok"


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    videos = sorted(UPLOADS.glob("*.mp4"))[:10]
    rows = []
    for path in videos:
        duration = probe_duration(path)
        fixed = fixed_timestamps(duration)
        t0 = time.perf_counter()
        _ = fixed  # timing baseline for method A is trivial
        fixed_elapsed = time.perf_counter() - t0
        scene_ts, scene_elapsed, status = scenedetect_timestamps(path, duration)
        rows.append(
            {
                "file": path.name,
                "duration_sec": round(duration, 3),
                "method_a_fixed": {"timestamps": fixed, "elapsed_sec": round(fixed_elapsed, 4)},
                "method_b_scenedetect": {
                    "timestamps": scene_ts,
                    "elapsed_sec": round(scene_elapsed, 4),
                    "status": status,
                    "boundary_count": len(scene_ts),
                },
                "notes": (
                    "Single continuous B-roll likely yields 0–1 scenes; fixed 10/50/90 remains useful."
                    if status in {"ok", "no_scenes"} and len(scene_ts) <= 1
                    else ""
                ),
            }
        )

    report = {
        "clip_count": len(rows),
        "rows": rows,
        "recommendation_seed": (
            "Prefer fixed keyframes as default; enable scene detection only when "
            "clips routinely contain multiple visual scenes and vision quality improves."
        ),
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"wrote": str(REPORT_PATH), "clips": len(rows)}, indent=2))


if __name__ == "__main__":
    main()
