"""Phase 11 local media library: scan, resolve, tags, collections, render-from-source."""

from __future__ import annotations

import hashlib
import math
import shutil
import struct
import subprocess
import time
import wave
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.cache_store import CacheStore, compute_sha256_file
from backend.config import Settings
from backend.main import create_app
from backend.schemas import (
    BatchTagsRequest,
    MediaAssetUpdateRequest,
    MediaCollectionCreateRequest,
    MediaCollectionUpdateRequest,
    MediaSourceCreateRequest,
)
from backend.services.media_library_service import MediaLibraryService
from backend.schemas import LibraryScanJob


def _wait_scan(svc: MediaLibraryService, job: LibraryScanJob, timeout: float = 90.0) -> LibraryScanJob:
    deadline = time.time() + timeout
    current = job
    while time.time() < deadline:
        latest = svc.get_scan_job(job.job_id)
        if latest is not None:
            current = latest
            if current.status in {"completed", "failed", "cancelled"}:
                return current
        time.sleep(0.1)
    return current


def _make_clip(path: Path, *, color: str = "teal", duration: float = 3.0) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c={color}:s=1280x720:r=30:d={duration}",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, shell=False)
    assert proc.returncode == 0, proc.stderr
    return path


def _make_wav(path: Path, *, duration: float = 6.0) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    sr = 22050
    n = int(duration * sr)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        buf = bytearray()
        for i in range(n):
            t = i / sr
            beat = math.exp(-(t % 0.5) * 24.0)
            sample = 0.6 * beat * math.sin(2 * math.pi * 140.0 * t)
            buf.extend(struct.pack("<h", max(-32767, min(32767, int(sample * 32767)))))
        wf.writeframes(bytes(buf))
    return path


def _make_jpeg(path: Path) -> Path:
    """Minimal valid JPEG via ffmpeg."""
    path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "color=c=orange:s=640x480:d=0.1",
        "-frames:v",
        "1",
        str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=20, shell=False)
    assert proc.returncode == 0, proc.stderr
    return path


def _make_mp4_with_audio(path: Path, *, duration: float = 4.0) -> Path:
    """MP4 container with video + sine audio (music-export style)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c=navy:s=640x360:r=30:d={duration}",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=440:sample_rate=44100:duration={duration}",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-shortest",
        str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=40, shell=False)
    assert proc.returncode == 0, proc.stderr
    return path


@pytest.fixture
def library_env(tmp_path: Path):
    # Keep media under PROJECT_ROOT-ish path: Settings defaults MEDIA roots to PROJECT_ROOT.
    # Place DATA_DIR under tmp, and put source media inside DATA_DIR/library/resources so
    # paths resolve under project... Actually MEDIA_ALLOWED_ROOTS defaults to PROJECT_ROOT only.
    # So register sources under the real project OR add tmp to MEDIA_ALLOWED_ROOTS.
    data_dir = tmp_path / "data"
    media_root = tmp_path / "media"
    media_root.mkdir()
    settings = Settings(
        DATA_DIR=str(data_dir),
        AI_PROVIDER="offline_template",
        MEDIA_ALLOWED_ROOTS=str(tmp_path.resolve()),
        CACHE_SCHEMA_VERSION=1,
        ANALYSIS_VERSION=1,
    )
    store = CacheStore(settings)
    svc = MediaLibraryService(settings=settings, cache_store=store)
    return settings, store, svc, media_root


def test_scan_extensions_spaces_excludes_and_dupes(library_env) -> None:
    settings, store, svc, media_root = library_env
    videos = media_root / "videos"
    videos.mkdir()
    clip_a = _make_clip(videos / "pool morning.mp4", color="cyan")
    clip_b = _make_clip(videos / "sunset.mp4", color="orange")
    # Duplicate bytes under another name
    dupe = videos / "pool_copy.mp4"
    shutil.copy2(clip_a, dupe)
    # Non-media and nested skip dir
    (videos / "readme.txt").write_text("ignore")
    skip = videos / "node_modules" / "pkg"
    skip.mkdir(parents=True)
    _make_clip(skip / "hidden.mp4", color="red")
    _make_jpeg(media_root / "videos" / "deck.jpg")
    _make_wav(media_root / "videos" / "bed.wav")

    src = svc.register_source(
        MediaSourceCreateRequest(name="Test Videos", root_path=str(videos), source_type="mixed")
    )
    job = _wait_scan(svc, svc.start_scan(source_id=src.source_id, full_verify=True))
    assert job.status == "completed"
    assert job.succeeded >= 4

    items, total = svc.list_assets()
    # 2 unique videos (a+dupe share hash) + image + audio = 3 or 4 assets
    hashes = {a.sha256 for a in items}
    sha_a = compute_sha256_file(clip_a)
    assert sha_a in hashes
    asset_a = svc.get_asset(sha_a)
    assert asset_a is not None
    assert len(asset_a.locations) == 2
    assert all(a.filename != "hidden.mp4" for a in items)
    assert any(a.media_type == "image" for a in items)
    assert any(a.media_type == "audio" for a in items)

    # Resolve without uploads copy
    resolved = store.resolve_clip_file(sha_a)
    assert resolved is not None
    assert resolved.resolve() in {clip_a.resolve(), dupe.resolve()}
    assert not list(settings.uploads_clips_dir.glob(f"{sha_a}.*"))


def test_incremental_scan_and_missing_file(library_env) -> None:
    settings, store, svc, media_root = library_env
    root = media_root / "inc"
    root.mkdir()
    clip = _make_clip(root / "stay.mp4", color="blue", duration=2.0)
    src = svc.register_source(MediaSourceCreateRequest(name="Inc", root_path=str(root)))
    j1 = _wait_scan(svc, svc.start_scan(source_id=src.source_id))
    assert j1.status == "completed"
    sha = compute_sha256_file(clip)
    asset = svc.get_asset(sha)
    assert asset and asset.available

    # Incremental: unchanged mtime/size short-circuit
    j2 = _wait_scan(svc, svc.start_scan(source_id=src.source_id, full_verify=False))
    assert j2.status == "completed"
    assert j2.succeeded >= 1

    clip.unlink()
    j3 = _wait_scan(svc, svc.start_scan(source_id=src.source_id, full_verify=True))
    assert j3.status == "completed"
    missing = svc.get_asset(sha)
    assert missing is not None
    assert missing.available is False


def test_tags_collections_and_blocked_roots(library_env) -> None:
    settings, store, svc, media_root = library_env
    root = media_root / "tagme"
    root.mkdir()
    clip = _make_clip(root / "cafe.mp4", color="green", duration=2.0)
    src = svc.register_source(MediaSourceCreateRequest(name="Tagme", root_path=str(root)))
    assert _wait_scan(svc, svc.start_scan(source_id=src.source_id)).status == "completed"
    sha = compute_sha256_file(clip)

    updated = svc.update_asset(
        sha,
        MediaAssetUpdateRequest(user_tags=["Coffee", "day visit"], notes="brunch reel", is_favorite=True),
    )
    assert updated.user_tags == ["coffee", "day_visit"]
    assert updated.is_favorite is True

    batched = svc.batch_tags(
        BatchTagsRequest(asset_ids=[sha], add_tags=["dining"], remove_tags=["coffee"])
    )
    assert "dining" in batched[0].user_tags
    assert "coffee" not in batched[0].user_tags

    col = svc.create_collection(MediaCollectionCreateRequest(name="Brunch", asset_ids=[sha]))
    col = svc.update_collection(
        col.collection_id, MediaCollectionUpdateRequest(add_asset_ids=[], remove_asset_ids=[])
    )
    assert sha in col.asset_ids
    svc.delete_collection(col.collection_id)
    assert svc.list_collections() == []
    # Asset still present
    assert svc.get_asset(sha) is not None

    with pytest.raises(ValueError):
        svc.register_source(
            MediaSourceCreateRequest(name="Bad Cache", root_path=str(settings.cache_clips_dir))
        )


def test_api_library_scan_and_studio_materialize(tmp_path: Path) -> None:
    media_root = tmp_path / "media"
    media_root.mkdir()
    clip = _make_clip(media_root / "hook.mp4", color="purple", duration=3.0)
    audio = _make_wav(media_root / "track.wav", duration=8.0)
    data_dir = tmp_path / "data"
    cfg = Settings(
        DATA_DIR=str(data_dir),
        AI_PROVIDER="offline_template",
        MEDIA_ALLOWED_ROOTS=str(tmp_path.resolve()),
    )

    with TestClient(create_app(cfg)) as client:
        created = client.post(
            "/api/library/sources",
            json={"name": "API Media", "root_path": str(media_root), "source_type": "mixed"},
        )
        assert created.status_code == 200, created.text
        source_id = created.json()["source_id"]

        scan = client.post(f"/api/library/sources/{source_id}/scan")
        assert scan.status_code == 200
        job_id = scan.json()["job_id"]
        deadline = time.time() + 60
        while time.time() < deadline:
            job = client.get(f"/api/library/scan-jobs/{job_id}").json()
            if job["status"] in {"completed", "failed"}:
                break
            time.sleep(0.2)
        assert job["status"] == "completed", job

        assets = client.get("/api/library/assets").json()
        assert assets["total"] >= 2
        video = next(a for a in assets["items"] if a["media_type"] == "video")
        audio_asset = next(a for a in assets["items"] if a["media_type"] == "audio")

        patch = client.patch(
            f"/api/library/assets/{video['asset_id']}",
            json={"user_tags": ["nature", "mountain_view"], "is_favorite": True},
        )
        assert patch.status_code == 200
        assert "nature" in patch.json()["user_tags"]

        add_clip = client.post(f"/api/library/assets/{video['asset_id']}/add-to-studio")
        assert add_clip.status_code == 200
        assert add_clip.json()["kind"] == "clip"
        clip_hash = add_clip.json()["item"]["manifest"]["clip_hash"]

        add_audio = client.post(f"/api/library/assets/{audio_asset['asset_id']}/add-to-studio")
        assert add_audio.status_code == 200
        audio_hash = add_audio.json()["beat_map"]["audio_hash"]

        # Media endpoints resolve library paths
        media = client.get(f"/api/media/clips/{clip_hash}")
        assert media.status_code == 200
        assert len(media.content) > 1000

        stats = client.get("/api/library/stats").json()
        assert stats["total_videos"] >= 1
        assert "day_visit" in stats["editorial_tags"]

        # Source file unchanged after materialize
        assert compute_sha256_file(clip) == video["sha256"]
        assert compute_sha256_file(audio) == audio_asset["sha256"]


def test_render_from_library_source_unchanged(tmp_path: Path) -> None:
    media_root = tmp_path / "media"
    media_root.mkdir()
    clip = _make_clip(media_root / "render_src.mp4", color="teal", duration=4.0)
    audio = _make_wav(media_root / "render_bed.wav", duration=12.0)
    before_clip = clip.read_bytes()
    before_audio = audio.read_bytes()
    sha_clip = hashlib.sha256(before_clip).hexdigest()

    cfg = Settings(
        DATA_DIR=str(tmp_path / "data"),
        AI_PROVIDER="offline_template",
        MEDIA_ALLOWED_ROOTS=str(tmp_path.resolve()),
    )

    with TestClient(create_app(cfg)) as client:
        src = client.post(
            "/api/library/sources",
            json={"name": "Render Src", "root_path": str(media_root)},
        ).json()
        job_id = client.post(f"/api/library/sources/{src['source_id']}/scan").json()["job_id"]
        deadline = time.time() + 60
        while time.time() < deadline:
            st = client.get(f"/api/library/scan-jobs/{job_id}").json()["status"]
            if st in {"completed", "failed"}:
                break
            time.sleep(0.2)

        assets = client.get("/api/library/assets").json()["items"]
        video = next(a for a in assets if a["media_type"] == "video")
        audio_a = next(a for a in assets if a["media_type"] == "audio")
        clip_item = client.post(f"/api/library/assets/{video['asset_id']}/add-to-studio").json()["item"]
        beat = client.post(f"/api/library/assets/{audio_a['asset_id']}/add-to-studio").json()["beat_map"]

        edl_res = client.post(
            "/api/generate-edl",
            json={
                "clip_hashes": [clip_item["manifest"]["clip_hash"]],
                "audio_hash": beat["audio_hash"],
                "vibe": "POV: Hidden Luxury Escape",
                "target_duration": 15,
            },
        )
        assert edl_res.status_code == 200, edl_res.text
        edl_payload = edl_res.json()
        edl = edl_payload["edl"] if "edl" in edl_payload else edl_payload

        render = client.post("/api/render", json=edl)
        assert render.status_code in {200, 202}, render.text
        job_id = render.json()["job_id"]
        deadline = time.time() + 120
        while time.time() < deadline:
            job = client.get(f"/api/jobs/{job_id}").json()
            if job["status"] in {"completed", "failed"}:
                break
            time.sleep(0.3)
        assert job["status"] == "completed", job
        assert job.get("output_url") or job.get("output_filename")

        assert clip.read_bytes() == before_clip
        assert audio.read_bytes() == before_audio
        assert compute_sha256_file(clip) == sha_clip
        # No silent copy into uploads for this hash
        assert not list((tmp_path / "data" / "uploads" / "clips").glob(f"{sha_clip}.*"))


def test_audio_source_indexes_mp4_as_music(library_env) -> None:
    """MP4 under source_type=audio is music; same file under videos stays video."""
    settings, store, svc, media_root = library_env
    music_dir = media_root / "music_tracks"
    video_dir = media_root / "broll"
    music_dir.mkdir()
    video_dir.mkdir()

    track = _make_mp4_with_audio(music_dir / "hook_song.mp4", duration=3.0)
    # Distinct bytes for the videos-source control (same container shape)
    broll = _make_mp4_with_audio(video_dir / "hook_song.mp4", duration=2.5)

    music_src = svc.register_source(
        MediaSourceCreateRequest(name="Music Folder", root_path=str(music_dir), source_type="audio")
    )
    video_src = svc.register_source(
        MediaSourceCreateRequest(name="Videos Folder", root_path=str(video_dir), source_type="videos")
    )

    assert _wait_scan(svc, svc.start_scan(source_id=music_src.source_id)).status == "completed"
    assert _wait_scan(svc, svc.start_scan(source_id=video_src.source_id)).status == "completed"

    music_sha = compute_sha256_file(track)
    video_sha = compute_sha256_file(broll)
    music_asset = svc.get_asset(music_sha)
    video_asset = svc.get_asset(video_sha)
    assert music_asset is not None
    assert music_asset.media_type == "audio"
    assert music_asset.duration_sec and music_asset.duration_sec > 0
    assert music_asset.sample_rate
    assert video_asset is not None
    assert video_asset.media_type == "video"

    resolved = store.resolve_audio_file(music_sha)
    assert resolved is not None
    assert resolved.resolve() == track.resolve()
    assert store.resolve_clip_file(music_sha) is None

    beat = svc.materialize_audio_for_studio(music_sha)
    assert beat.audio_hash == music_sha
    assert beat.duration_sec > 0


def test_delete_asset_removes_index_keeps_file_by_default(tmp_path: Path) -> None:
    data = tmp_path / "data"
    media_root = tmp_path / "media"
    clip = _make_clip(media_root / "gone_later.mp4", color="purple", duration=2.0)
    cfg = Settings(
        DATA_DIR=str(data),
        AI_PROVIDER="offline_template",
        MEDIA_ALLOWED_ROOTS=str(tmp_path),
    )
    cfg.ensure_data_dirs()
    store = CacheStore(cfg)
    svc = MediaLibraryService(settings=cfg, cache_store=store)
    src = svc.register_source(
        MediaSourceCreateRequest(name="Del Media", root_path=str(media_root), source_type="mixed")
    )
    assert _wait_scan(svc, svc.start_scan(source_id=src.source_id)).status == "completed"
    sha = compute_sha256_file(clip)
    assert svc.get_asset(sha) is not None

    result = svc.delete_asset(sha, delete_files=False)
    assert result["removed_from_library"] is True
    assert svc.get_asset(sha) is None
    assert clip.is_file()

    assert _wait_scan(svc, svc.start_scan(source_id=src.source_id)).status == "completed"
    assert svc.get_asset(sha) is not None

    result2 = svc.delete_asset(sha, delete_files=True)
    assert result2["removed_from_library"] is True
    assert not clip.exists()
    assert svc.get_asset(sha) is None
