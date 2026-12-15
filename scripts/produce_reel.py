#!/usr/bin/env python3
"""Produce a reel via the public API — no hand-crafted EDLs.

Example:
  python scripts/produce_reel.py \\
    --brand treebones \\
    --vibe "Treebones: Engagement & Celebration Décor" \\
    --auto-clips --auto-audio --render
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


def _request(method: str, url: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"HTTP {exc.code} {url}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise SystemExit(f"Cannot reach API at {url}: {exc}") from exc


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate (and optionally render) a reel via API")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000", help="API root")
    parser.add_argument("--brand", default="treebones")
    parser.add_argument("--vibe", required=True)
    parser.add_argument("--duration", type=int, choices=(15, 30), default=15)
    parser.add_argument("--provider", default="offline_template")
    parser.add_argument("--audio-hash", default=None)
    parser.add_argument("--clip-hash", action="append", default=[], dest="clip_hashes")
    parser.add_argument("--auto-clips", action="store_true")
    parser.add_argument("--auto-audio", action="store_true")
    parser.add_argument("--render", action="store_true", help="Enqueue FFmpeg render and poll")
    parser.add_argument(
        "--export-pack",
        action="store_true",
        help="After successful render, download export zip (MP4 + caption + cover + silent)",
    )
    parser.add_argument("--poll-sec", type=float, default=2.0)
    args = parser.parse_args()

    if not args.clip_hashes and not args.auto_clips:
        parser.error("Pass --clip-hash ... or --auto-clips")
    if not args.audio_hash and not args.auto_audio:
        parser.error("Pass --audio-hash or --auto-audio")

    payload: dict[str, Any] = {
        "vibe": args.vibe,
        "target_duration": args.duration,
        "provider": args.provider,
        "brand_id": args.brand,
        "clip_hashes": args.clip_hashes,
        "auto_select_clips": args.auto_clips,
        "auto_select_audio": args.auto_audio,
    }
    if args.audio_hash:
        payload["audio_hash"] = args.audio_hash

    base = args.base_url.rstrip("/")
    print(f"Generating EDL via {base}/api/generate-edl …")
    result = _request("POST", f"{base}/api/generate-edl", payload)
    edl = result.get("edl") or result
    edl_id = edl.get("edl_id")
    overlays = [s.get("overlay_text", "") for s in edl.get("segments", [])]
    print(f"edl_id={edl_id}")
    print(f"audio_hash={edl.get('audio_hash')}")
    print(f"overlays={overlays!r}")
    print(f"hook={edl.get('hook_caption')!r}")

    if not args.render:
        print(json.dumps({"edl_id": edl_id, "overlays": overlays}, indent=2))
        return 0

    print(f"Rendering {edl_id} …")
    job = _request("POST", f"{base}/api/render", edl)
    job_id = job.get("job_id")
    if not job_id:
        raise SystemExit(f"Unexpected render response: {job}")

    while True:
        status = _request("GET", f"{base}/api/jobs/{job_id}")
        state = status.get("status")
        print(f"  job {job_id}: {state}")
        if state in {"completed", "failed", "cancelled"}:
            print(json.dumps(status, indent=2)[:2000])
            if state != "completed":
                return 1
            if args.export_pack and edl_id:
                pack_url = f"{base}/api/media/outputs/{edl_id}/export-pack"
                out_path = Path.cwd() / f"{edl_id}_export.zip"
                print(f"Downloading export pack → {out_path}")
                req = urllib.request.Request(pack_url, method="GET")
                with urllib.request.urlopen(req, timeout=120) as resp:
                    out_path.write_bytes(resp.read())
                print(f"export_pack={out_path}")
            return 0
        time.sleep(args.poll_sec)


if __name__ == "__main__":
    sys.exit(main())
