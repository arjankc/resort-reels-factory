"""Pass-scoped Ollama residency: ensure_only + unload between vision and EDL."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.config import Settings
from backend.providers.ollama_provider import (
    PASS_KEEP_ALIVE,
    OllamaProvider,
    _models_match,
)
from backend.schemas import AudioBeatMap, ClipManifest


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    cfg = Settings(
        DATA_DIR=str(tmp_path / "data"),
        AI_PROVIDER="ollama",
        OLLAMA_BASE_URL="http://127.0.0.1:11434",
        OLLAMA_VISION_MODEL="vision-big:7b",
        OLLAMA_TEXT_MODEL="text-big:14b",
        OLLAMA_TIMEOUT_SEC=30,
        GEMINI_API_KEY="",
    )
    cfg.ensure_data_dirs()
    return cfg


def test_models_match_tags() -> None:
    assert _models_match("qwen2.5:7b", "qwen2.5:7b")
    assert _models_match("qwen2.5", "qwen2.5:latest")
    assert not _models_match("qwen2.5vl:7b", "qwen2.5:7b")


@pytest.mark.asyncio
async def test_ensure_only_unloads_other_resident_models(settings: Settings) -> None:
    provider = OllamaProvider(settings=settings, cache_store=MagicMock())

    with (
        patch.object(
            provider,
            "_list_loaded_models",
            new=AsyncMock(return_value=["vision-big:7b", "text-big:14b"]),
        ),
        patch.object(provider, "_unload_model", new=AsyncMock()) as unload,
    ):
        await provider._ensure_only("text-big:14b")
        unload.assert_awaited_once_with("vision-big:7b")


@pytest.mark.asyncio
async def test_ensure_only_noop_when_only_target_loaded(settings: Settings) -> None:
    provider = OllamaProvider(settings=settings, cache_store=MagicMock())

    with (
        patch.object(
            provider,
            "_list_loaded_models",
            new=AsyncMock(return_value=["text-big:14b"]),
        ),
        patch.object(provider, "_unload_model", new=AsyncMock()) as unload,
    ):
        await provider._ensure_only("text-big:14b")
        unload.assert_not_awaited()


@pytest.mark.asyncio
async def test_direct_reel_ensures_text_and_unloads_after(settings: Settings, tmp_path: Path) -> None:
    provider = OllamaProvider(settings=settings, cache_store=MagicMock())
    provider.cache_store.get_media_usage = MagicMock(
        return_value=MagicMock(clips={}),
    )
    provider.cache_store.record_usage = MagicMock()

    clip = ClipManifest(
        clip_hash="a" * 64,
        filename="pool.mp4",
        duration_sec=5.0,
        scene_tag="pool",
        mood="bright midday pool terrace",
        camera_motion="static",
        hook_score=8,
        best_segment_start=0.0,
        best_segment_end=2.5,
        text_safe_zone="top",
        visual_summary="A clear pool with lounge chairs under soft daylight.",
        analyzed=True,
        provider="ollama",
        model="vision-big:7b",
    )
    audio = AudioBeatMap(
        audio_hash="b" * 64,
        filename="track.mp3",
        duration_sec=20.0,
        bpm=100.0,
        beat_timestamps=[i * 0.6 for i in range(30)],
        cut_timestamps=[2.0, 4.0, 6.0, 8.0, 10.0, 12.0, 14.0],
        drop_timestamp=8.0,
        energy_profile="medium",
        mood="uplifting",
        provider="offline_template",
    )

    edl_json = (
        '{"template_name":"Test","hook_caption":"POV: Quiet pool hour",'
        '"social_post_caption":"Soft light by the water.",'
        '"hashtags":["#Pool"],'
        '"segments":[{"clip_hash":"'
        + clip.clip_hash
        + '","trim_start":0.0,"trim_end":2.5,"transition":"cut",'
        '"overlay_text":"POV: Quiet pool hour","text_position":"top"}]}'
    )

    mock_resp = MagicMock()
    mock_resp.raise_for_status = MagicMock()
    mock_resp.json.return_value = {"message": {"content": edl_json}}

    mock_client = AsyncMock()
    mock_client.__aenter__.return_value = mock_client
    mock_client.__aexit__.return_value = None
    mock_client.post = AsyncMock(return_value=mock_resp)

    with (
        patch.object(provider, "_require_model", new=AsyncMock()),
        patch.object(provider, "_ensure_only", new=AsyncMock()) as ensure,
        patch.object(provider, "_unload_model", new=AsyncMock()) as unload,
        patch("backend.providers.ollama_provider.httpx.AsyncClient", return_value=mock_client),
    ):
        edl = await provider.direct_reel([clip], audio, "POV: Hidden Luxury Escape", 15)

    ensure.assert_awaited_once_with("text-big:14b")
    unload.assert_awaited_once_with("text-big:14b")
    assert edl.segments
    posted = mock_client.post.await_args
    assert posted.args[0].endswith("/api/chat")
    assert posted.kwargs["json"]["keep_alive"] == PASS_KEEP_ALIVE
    assert posted.kwargs["json"]["model"] == "text-big:14b"


@pytest.mark.asyncio
async def test_analyze_clip_ensures_vision_keep_alive(settings: Settings, tmp_path: Path) -> None:
    provider = OllamaProvider(settings=settings, cache_store=MagicMock())
    provider.cache_store.record_usage = MagicMock()

    video = tmp_path / "clip.mp4"
    video.write_bytes(b"fake")

    analysis_json = (
        '{"scene_tag":"pool","mood":"bright midday pool terrace",'
        '"camera_motion":"static","hook_score":8,'
        '"best_segment_start":0.0,"best_segment_end":2.0,'
        '"text_safe_zone":"top",'
        '"visual_summary":"A clear outdoor pool with lounge chairs and soft daylight."}'
    )
    mock_resp = MagicMock()
    mock_resp.raise_for_status = MagicMock()
    mock_resp.json.return_value = {"message": {"content": analysis_json}}

    mock_client = AsyncMock()
    mock_client.__aenter__.return_value = mock_client
    mock_client.__aexit__.return_value = None
    mock_client.post = AsyncMock(return_value=mock_resp)

    fake_frame = tmp_path / "f.jpg"
    fake_frame.write_bytes(b"\xff\xd8\xff")

    with (
        patch.object(provider, "_require_model", new=AsyncMock()),
        patch.object(provider, "_ensure_only", new=AsyncMock()) as ensure,
        patch.object(provider, "_unload_model", new=AsyncMock()) as unload,
        patch(
            "backend.providers.ollama_provider.extract_keyframes",
            return_value=[fake_frame],
        ),
        patch("backend.providers.ollama_provider.httpx.AsyncClient", return_value=mock_client),
    ):
        manifest = await provider.analyze_clip(
            video,
            "c" * 64,
            "clip.mp4",
            4.0,
            width=1080,
            height=1920,
            fps=30.0,
        )

    ensure.assert_awaited_once_with("vision-big:7b")
    # Vision pass stays warm for Analyze-all; no per-clip unload.
    unload.assert_not_awaited()
    assert manifest.scene_tag == "pool"
    assert mock_client.post.await_args.kwargs["json"]["keep_alive"] == PASS_KEEP_ALIVE
    assert mock_client.post.await_args.kwargs["json"]["model"] == "vision-big:7b"
