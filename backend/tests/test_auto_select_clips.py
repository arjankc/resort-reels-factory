"""API tests for Generate Edit Plan auto_select_clips."""

from __future__ import annotations

import math
import struct
import subprocess
import wave
from pathlib import Path

from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app
from backend.schemas import GenerateEDLRequest
from pydantic import ValidationError
import pytest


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


def test_request_requires_hashes_or_auto_flag() -> None:
    with pytest.raises(ValidationError):
        GenerateEDLRequest(
            clip_hashes=[],
            audio_hash="b" * 64,
            vibe="POV: Hidden Luxury Escape",
            auto_select_clips=False,
        )
    with pytest.raises(ValidationError):
        GenerateEDLRequest(
            clip_hashes=["a" * 64],
            audio_hash=None,
            vibe="POV: Hidden Luxury Escape",
            auto_select_audio=False,
        )
    ok = GenerateEDLRequest(
        clip_hashes=[],
        audio_hash="b" * 64,
        vibe="POV: Hidden Luxury Escape",
        auto_select_clips=True,
    )
    assert ok.auto_select_clips is True
    auto_audio = GenerateEDLRequest(
        clip_hashes=["a" * 64],
        audio_hash=None,
        vibe="POV: Hidden Luxury Escape",
        auto_select_audio=True,
    )
    assert auto_audio.auto_select_audio is True


def test_auto_select_generate_returns_pool(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    cfg = Settings(DATA_DIR=str(data_dir), AI_PROVIDER="offline_template")
    clip1 = _make_clip(tmp_path / "pool.mp4", color="cyan")
    clip2 = _make_clip(tmp_path / "nature.mp4", color="green")
    audio = _make_wav(tmp_path / "beat.wav")

    with TestClient(create_app(cfg)) as client:
        up = client.post(
            "/api/upload/clips",
            files=[
                ("files", ("pool.mp4", clip1.read_bytes(), "video/mp4")),
                ("files", ("nature.mp4", clip2.read_bytes(), "video/mp4")),
            ],
        )
        assert up.status_code == 200, up.text
        hashes = [item["manifest"]["clip_hash"] for item in up.json()["items"]]

        # Tag so offline generate has usable scene metadata
        for h, scene in zip(hashes, ["pool", "nature"], strict=True):
            tag = client.patch(
                f"/api/clips/{h}/tags",
                json={
                    "scene_tag": scene,
                    "mood": "serene",
                    "camera_motion": "static",
                    "hook_score": 8,
                    "best_segment_start": 0.0,
                    "best_segment_end": 3.0,
                    "text_safe_zone": "center",
                    "visual_summary": f"{scene} view",
                },
            )
            assert tag.status_code == 200, tag.text

        aud = client.post("/api/upload/audio", files={"file": ("beat.wav", audio.read_bytes(), "audio/wav")})
        assert aud.status_code == 200, aud.text
        audio_hash = aud.json()["beat_map"]["audio_hash"]

        auto = client.post(
            "/api/generate-edl",
            json={
                "clip_hashes": [],
                "audio_hash": audio_hash,
                "vibe": "POV: Hidden Luxury Escape",
                "target_duration": 15,
                "auto_select_clips": True,
            },
        )
        assert auto.status_code == 200, auto.text
        body = auto.json()
        assert "edl" in body
        selected = body.get("selected_clip_hashes") or []
        assert len(selected) >= 1
        assert set(selected).issubset(set(hashes))

        # Manual override: only first hash
        manual = client.post(
            "/api/generate-edl",
            json={
                "clip_hashes": [hashes[0]],
                "audio_hash": audio_hash,
                "vibe": "POV: Hidden Luxury Escape",
                "target_duration": 15,
                "auto_select_clips": False,
            },
        )
        assert manual.status_code == 200, manual.text
        assert manual.json()["selected_clip_hashes"] == [hashes[0]]
