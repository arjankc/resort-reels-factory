"""Phase 5 API integration tests across all FastAPI endpoints and restart persistence."""

from __future__ import annotations

import math
import struct
import subprocess
import time
import wave
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app


def _make_clip(path: Path, *, color: str = "teal", duration: float = 4.0) -> Path:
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


def _make_wav(path: Path, *, duration: float = 10.0) -> Path:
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


def test_full_api_workflow_and_restart_persistence(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    secret_sentinel = "test-gemini-api-key-not-real"
    cfg = Settings(
        DATA_DIR=str(data_dir),
        AI_PROVIDER="offline_template",
        GEMINI_API_KEY=secret_sentinel,
        OLLAMA_BASE_URL="http://127.0.0.1:59999",
    )

    clip1 = _make_clip(tmp_path / "pool.mp4", color="cyan", duration=4.0)
    clip2 = _make_clip(tmp_path / "sunset.mp4", color="orange", duration=4.0)
    audio = _make_wav(tmp_path / "beat.wav", duration=10.0)

    with TestClient(create_app(cfg)) as client:
        # 1. Health & no secret leakage
        health = client.get("/api/health")
        assert health.status_code == 200
        assert secret_sentinel not in health.text
        h_json = health.json()
        assert h_json["active_provider"] == "offline_template"
        assert h_json["rendering_available"] is True

        # 2. Settings & runtime provider switch
        settings_res = client.get("/api/settings")
        assert settings_res.status_code == 200
        assert settings_res.json()["gemini_configured"] is True

        sw = client.patch("/api/settings/provider", json={"provider": "gemini"})
        assert sw.status_code == 200
        assert sw.json()["active_provider"] == "gemini"
        sw_back = client.patch("/api/settings/provider", json={"provider": "offline_template"})
        assert sw_back.status_code == 200

        # 3. Invalid file rejection
        bad = client.post("/api/upload/clips", files=[("files", ("fake.mp4", b"not-video", "video/mp4"))])
        assert bad.status_code == 400

        # 4. Upload two valid clips
        up = client.post(
            "/api/upload/clips",
            files=[
                ("files", ("pool_raw.mp4", clip1.read_bytes(), "video/mp4")),
                ("files", ("sunset_raw.mp4", clip2.read_bytes(), "video/mp4")),
            ],
        )
        assert up.status_code == 200, up.text
        items = up.json()["items"]
        assert len(items) == 2
        h1 = items[0]["manifest"]["clip_hash"]
        h2 = items[1]["manifest"]["clip_hash"]

        # 5. Manual tag first clip, then re-upload with new filename -> cache hit
        tag_res = client.patch(
            f"/api/clips/{h1}/tags",
            json={
                "scene_tag": "pool",
                "mood": "calm",
                "camera_motion": "static",
                "hook_score": 9,
                "best_segment_start": 0.0,
                "best_segment_end": 3.5,
                "text_safe_zone": "top",
                "visual_summary": "Bright cyan resort pool.",
            },
        )
        assert tag_res.status_code == 200
        assert tag_res.json()["manually_tagged"] is True

        dup = client.post(
            "/api/upload/clips",
            files=[("files", ("pool_renamed.mp4", clip1.read_bytes(), "video/mp4"))],
        )
        assert dup.status_code == 200
        assert dup.json()["items"][0]["cache_hit"] is True
        assert dup.json()["items"][0]["manifest"]["filename"] == "pool_renamed.mp4"

        # 6. Upload audio & verify duplicate cache hit
        aud_up = client.post("/api/upload/audio", files={"file": ("beat.wav", audio.read_bytes(), "audio/wav")})
        assert aud_up.status_code == 200, aud_up.text
        audio_hash = aud_up.json()["beat_map"]["audio_hash"]
        assert aud_up.json()["cache_hit"] is False

        aud_dup = client.post("/api/upload/audio", files={"file": ("beat_copy.wav", audio.read_bytes(), "audio/wav")})
        assert aud_dup.status_code == 200
        assert aud_dup.json()["cache_hit"] is True
        assert aud_dup.json()["beat_map"]["filename"] == "beat_copy.wav"

        # 7. Generate EDL (15s) & save modified template
        edl_res = client.post(
            "/api/generate-edl",
            json={
                "clip_hashes": [h1, h2],
                "audio_hash": audio_hash,
                "vibe": "POV: Hidden Luxury Escape",
                "target_duration": 15,
            },
        )
        assert edl_res.status_code == 200, edl_res.text
        edl_payload = edl_res.json()
        assert "edl" in edl_payload
        edl = edl_payload["edl"]
        assert 14.0 <= edl["total_duration_sec"] <= 16.0
        assert edl_payload.get("ai_summary") is not None

        edl["segments"][0]["overlay_text"] = "Morning by the pool"
        save_res = client.post("/api/templates/save", json={"edl": edl, "template_name": "Poolside Hero"})
        assert save_res.status_code == 200
        assert save_res.json()["is_saved_template"] is True

        # 8. Render MP4 & poll job
        render_res = client.post("/api/render", json=save_res.json())
        assert render_res.status_code == 202, render_res.text
        job_id = render_res.json()["job_id"]

        final_job = None
        for _ in range(200):
            jr = client.get(f"/api/jobs/{job_id}")
            assert jr.status_code == 200
            final_job = jr.json()
            if final_job["status"] in {"completed", "failed"}:
                break
            time.sleep(0.25)

        assert final_job is not None
        assert final_job["status"] == "completed", final_job.get("error")

        # 9. Download output & inspect media routes
        dl = client.get(f"{final_job['output_url']}?download=1")
        assert dl.status_code == 200
        assert len(dl.content) > 1000
        assert "attachment" in dl.headers.get("content-disposition", "")

        thumb = client.get(f"/api/media/thumbnails/{h1}")
        assert thumb.status_code == 200

        # 10. Path traversal rejected cleanly
        bad_id = client.get("/api/jobs/..%2F..%2Fsecret")
        assert bad_id.status_code in (400, 404)

    # 11. Simulate backend restart with a fresh Settings & app instance
    restarted_cfg = Settings(DATA_DIR=str(data_dir), AI_PROVIDER="offline_template")
    with TestClient(create_app(restarted_cfg)) as restarted_client:
        lib = restarted_client.get("/api/library")
        assert lib.status_code == 200
        lib_data = lib.json()
        assert len(lib_data["clips"]) == 2
        assert len(lib_data["audio_tracks"]) == 1
        assert len(lib_data["templates"]) >= 1
        assert len(lib_data["outputs"]) == 1
        assert lib_data["stats"]["videos_rendered"] == 1
