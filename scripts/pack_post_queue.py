"""Pack rendered reels into data/tool_sandbox/post_queue for Meta/TikTok upload.

Ensures playable social encodes (yuv420p + TV-range + 48 kHz AAC), writes scene
captions with Treebones footer, and extracts a cover JPEG.

Examples:
  PYTHONPATH=. backend/.venv/Scripts/python.exe scripts/pack_post_queue.py \\
    --from-summary data/tool_sandbox/clean_build_v2/summary.json --start-index 4

  PYTHONPATH=. backend/.venv/Scripts/python.exe scripts/pack_post_queue.py \\
    --edl-id edl_v2_01_591a9d18 --slug 04_food_worth_slowing
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.config import get_settings  # noqa: E402
from backend.export_pack import write_cover_frame  # noqa: E402

QUEUE = ROOT / "data" / "tool_sandbox" / "post_queue"
FOOTER = (
    "\n\nWhere nature meets luxury.\n\n"
    "📍 Lakuri Phedi, Lalitpur\n"
    "📞 01-591-7063\n"
    "🌐 www.treebonesnepal.com\n"
)

HASHTAG_BY_VIBE = {
    "Day at Your Pace": "#TreebonesResort #DayVisit #NatureMeetsLuxury #LakuriPhedi",
    "Coffee Outside": "#TreebonesResort #CoffeeOutside #NatureMeetsLuxury #LakuriPhedi",
    "Food Worth Slowing": "#TreebonesResort #CanopyRestaurant #NatureMeetsLuxury #LakuriPhedi",
    "Nature and Atmosphere": "#TreebonesResort #NatureGetaway #NatureMeetsLuxury #LakuriPhedi",
    "Friends and Time": "#TreebonesResort #FriendsOuting #NatureMeetsLuxury #LakuriPhedi",
    "Take a Break": "#TreebonesResort #TakeABreak #NatureMeetsLuxury #LakuriPhedi",
    "Weekend on the Hillside": "#TreebonesResort #WeekendEscape #NatureMeetsLuxury #LakuriPhedi",
    "Golden Hour": "#TreebonesResort #SunsetVibes #NatureMeetsLuxury #LakuriPhedi",
    "Stay a Little Longer": "#TreebonesResort #GlampingNepal #NatureMeetsLuxury #LakuriPhedi",
}


def slugify(text: str) -> str:
    s = text.lower().replace("treebones:", "").strip()
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s[:48] or "reel"


def tags_for_vibe(vibe: str) -> str:
    for key, tags in HASHTAG_BY_VIBE.items():
        if key.lower() in (vibe or "").lower():
            return tags
    return "#TreebonesResort #NatureMeetsLuxury #LakuriPhedi"


def playable_encode(src: Path, dst: Path, ffmpeg: str) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg,
        "-y",
        "-i",
        str(src),
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "18",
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
        "-c:a",
        "aac",
        "-ar",
        "48000",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        str(dst),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300, shell=False)
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or "")[-500:])


def caption_body(edl_path: Path | None, vibe: str, overlays: list[str]) -> str:
    hook = next((t for t in overlays if t), "")
    social = ""
    if edl_path and edl_path.is_file():
        edl = json.loads(edl_path.read_text(encoding="utf-8"))
        social = (edl.get("social_post_caption") or "").strip()
        hook = hook or (edl.get("hook_caption") or "").strip()
    if social and "Every frame synced" not in social and len(social) >= 20:
        body = social
    else:
        lines = [hook] if hook else ["Nature, at your pace"]
        lines.append("A Treebones day on the hillside — only what the footage shows.")
        body = "\n".join(lines)
    if "Where nature meets luxury" not in body:
        body = body.rstrip() + FOOTER
    if "#" not in body.split("\n")[-1]:
        body = body.rstrip() + "\n" + tags_for_vibe(vibe)
    return body.rstrip() + "\n"


def pack_one(
    *,
    edl_id: str,
    slug: str,
    vibe: str,
    overlays: list[str],
    edl_json: Path | None,
    settings,
) -> Path:
    src = settings.outputs_dir / f"{edl_id}.mp4"
    if not src.is_file():
        raise FileNotFoundError(src)
    QUEUE.mkdir(parents=True, exist_ok=True)
    mp4_dst = QUEUE / f"{slug}.mp4"
    cap_dst = QUEUE / f"{slug}_caption.txt"
    cover_dst = QUEUE / f"{slug}_cover.jpg"

    print(f"encode {src.name} -> {mp4_dst.name}")
    playable_encode(src, mp4_dst, settings.ffmpeg_binary)
    cap_dst.write_text(caption_body(edl_json, vibe, overlays), encoding="utf-8")
    # Cover via export_pack into outputs, then copy
    tmp_cover = write_cover_frame(mp4_dst, edl_id, settings=settings, time_sec=0.5)
    cover_dst.write_bytes(tmp_cover.read_bytes())
    print(f"  caption={cap_dst.name} cover={cover_dst.name}")
    return mp4_dst


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--from-summary", type=Path, help="clean_build summary.json")
    ap.add_argument("--start-index", type=int, default=1, help="Queue file number prefix start")
    ap.add_argument("--edl-id", help="Single edl_id under data/outputs")
    ap.add_argument("--slug", help="Queue basename without extension")
    ap.add_argument("--vibe", default="")
    args = ap.parse_args()
    settings = get_settings()

    if args.from_summary:
        summary = json.loads(args.from_summary.read_text(encoding="utf-8"))
        build_dir = args.from_summary.parent
        n = args.start_index
        for row in summary.get("results") or []:
            if row.get("status") != "completed":
                continue
            edl_id = row["edl_id"]
            vibe = row.get("vibe") or ""
            slug = f"{n:02d}_{slugify(vibe)}"
            edl_json = build_dir / f"edl_{int(row['index']):02d}.json"
            pack_one(
                edl_id=edl_id,
                slug=slug,
                vibe=vibe,
                overlays=row.get("overlays") or [],
                edl_json=edl_json if edl_json.is_file() else None,
                settings=settings,
            )
            n += 1
        return

    if not args.edl_id or not args.slug:
        ap.error("Provide --from-summary or both --edl-id and --slug")
    pack_one(
        edl_id=args.edl_id,
        slug=args.slug,
        vibe=args.vibe,
        overlays=[],
        edl_json=None,
        settings=settings,
    )


if __name__ == "__main__":
    main()
