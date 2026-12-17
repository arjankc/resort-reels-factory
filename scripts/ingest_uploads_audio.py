"""Hash + beat-analyze unhashed files in data/uploads/audio/.

Copies to <sha256>.<ext>, writes AudioBeatMap cache, upserts library audio index.
Keeps the original filename as latest_filename for Studio display.
"""

from __future__ import annotations

import hashlib
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.audio_offline import analyze_audio_offline
from backend.cache_store import CacheStore
from backend.config import get_settings
from backend.media_utils import probe_audio

AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac", ".mp4", ".mov", ".m4v"}


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    settings = get_settings()
    cs = CacheStore(settings)
    audio_dir = settings.uploads_audio_dir
    audio_dir.mkdir(parents=True, exist_ok=True)

    candidates = [
        p
        for p in sorted(audio_dir.iterdir())
        if p.is_file()
        and p.suffix.lower() in AUDIO_EXTS
        and not (len(p.stem) == 64 and all(c in "0123456789abcdef" for c in p.stem.lower()))
    ]
    if not candidates:
        print("No unhashed audio files found.")
        return 0

    ingested: list[dict] = []
    for src in candidates:
        print(f"\n=== {src.name} ===")
        probe_audio(src, settings)
        digest = _sha256(src)
        dest = audio_dir / f"{digest}{src.suffix.lower()}"
        if not dest.exists():
            shutil.copy2(src, dest)
            print(f"stored {dest.name}")
        else:
            print(f"already stored {dest.name}")

        rel = str(dest.relative_to(settings.data_path)).replace("\\", "/")
        cs.upsert_audio_entry(audio_hash=digest, latest_filename=src.name, stored_path=rel)

        existing = cs.get_cached_audio(digest, current_filename=src.name)
        if existing is not None:
            print(f"beat map cache hit bpm={existing.bpm}")
            ingested.append({"hash": digest, "file": src.name, "bpm": existing.bpm, "cache_hit": True})
            continue

        beat = analyze_audio_offline(dest, digest, src.name, settings=settings)
        cs.save_audio_beat_map(beat, archive_old=True)
        print(f"analyzed bpm={beat.bpm} cuts={len(beat.cut_timestamps)} drop={beat.drop_timestamp}")
        ingested.append(
            {
                "hash": digest,
                "file": src.name,
                "bpm": beat.bpm,
                "cuts": len(beat.cut_timestamps),
                "cache_hit": False,
            }
        )

    out = settings.data_path / "tool_sandbox" / "clean_build_viral" / "ingested_audio.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    import json

    out.write_text(json.dumps(ingested, indent=2), encoding="utf-8")
    print(f"\nWrote {out} ({len(ingested)} tracks)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
