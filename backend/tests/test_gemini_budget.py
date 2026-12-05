"""Tests for Gemini usage ledger, Asia/Kathmandu daily reset, budget guard, and dormant Ollama handling."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app
from backend.providers import get_provider
from backend.providers.base import ProviderError
from backend.schemas import AudioBeatMap, ClipManifest
from backend.services.usage_service import GeminiUsageService


def test_unconfigured_pricing_reports_limitation_not_zero(tmp_path: Path) -> None:
    cfg = Settings(
        DATA_DIR=str(tmp_path / "data"),
        AI_PROVIDER="gemini",
        GEMINI_API_KEY="test-key",
        GEMINI_INPUT_COST_PER_1M_USD="",
        GEMINI_OUTPUT_COST_PER_1M_USD="",
    )
    svc = GeminiUsageService(cfg)
    svc.record_request(
        model="gemini-4-hydrogen",
        request_type="clip_analysis",
        asset_hashes=["a" * 64],
        success=True,
        input_tokens=1500,
        output_tokens=200,
        total_tokens=1700,
        usage_metadata={"prompt_token_count": 1500, "candidates_token_count": 200},
    )

    report = svc.get_usage_report()
    assert report.budget.pricing_configured is False
    assert report.today.request_count == 1
    assert report.today.input_tokens == 1500
    assert report.today.output_tokens == 200
    assert report.today.estimated_cost_usd is None
    assert report.today.estimation_status == "pricing_unconfigured"
    assert "GEMINI_INPUT_COST_PER_1M_USD" in report.today.estimation_note
    assert "not an official" in report.disclaimer.lower()


def test_asia_kathmandu_daily_reset_and_history_preservation(tmp_path: Path) -> None:
    cfg = Settings(
        DATA_DIR=str(tmp_path / "data"),
        APP_TIMEZONE="Asia/Kathmandu",
        GEMINI_INPUT_COST_PER_1M_USD=1.0,
        GEMINI_OUTPUT_COST_PER_1M_USD=4.0,
    )
    svc = GeminiUsageService(cfg)

    # 2026-12-04 18:00 UTC == 2026-12-04 23:45 NPT (Asia/Kathmandu is UTC+05:45)
    day1_ts = datetime(2026, 12, 4, 18, 0, tzinfo=timezone.utc)
    # 2026-12-04 18:30 UTC == 2026-12-05 00:15 NPT (next local day!)
    day2_ts = datetime(2026, 12, 4, 18, 30, tzinfo=timezone.utc)

    svc.record_request(
        model="gemini-4-hydrogen",
        request_type="clip_analysis",
        asset_hashes=["1" * 64],
        success=True,
        input_tokens=500_000,
        output_tokens=100_000,
        timestamp_utc=day1_ts,
    )
    svc.record_request(
        model="gemini-4-hydrogen",
        request_type="edl_generation",
        asset_hashes=["1" * 64, "2" * 64],
        success=True,
        input_tokens=100_000,
        output_tokens=25_000,
        timestamp_utc=day2_ts,
    )

    report = svc.get_usage_report(now_utc=day2_ts)
    assert report.current_local_date == "2026-12-05"
    assert report.today.request_count == 1
    assert report.today.estimated_cost_usd == pytest.approx(0.20, rel=1e-4)  # 0.1*1 + 0.025*4 = 0.20

    assert len(report.history) == 2
    assert report.history[0].local_date == "2026-12-05"
    assert report.history[1].local_date == "2026-12-04"
    assert report.history[1].estimated_cost_usd == pytest.approx(0.90, rel=1e-4)  # 0.5*1 + 0.1*4 = 0.90


@pytest.mark.asyncio
async def test_budget_warning_and_stop_threshold_blocks_gemini(tmp_path: Path) -> None:
    cfg = Settings(
        DATA_DIR=str(tmp_path / "data"),
        AI_PROVIDER="gemini",
        GEMINI_API_KEY="test-key",
        GEMINI_DAILY_BUDGET_USD=5.00,
        GEMINI_BUDGET_WARNING_USD=4.00,
        GEMINI_BUDGET_STOP_USD=5.00,
        GEMINI_INPUT_COST_PER_1M_USD=1.0,
        GEMINI_OUTPUT_COST_PER_1M_USD=1.0,
    )
    svc = GeminiUsageService(cfg)

    # Spend $4.20 -> warning active, stop not yet reached
    svc.record_request(
        model="gemini-4-hydrogen",
        request_type="clip_analysis",
        asset_hashes=["a" * 64],
        success=True,
        input_tokens=4_000_000,
        output_tokens=200_000,
    )
    rep1 = svc.get_usage_report()
    assert rep1.today.warning_active is True
    assert rep1.today.stop_reached is False

    # Spend another $0.90 -> $5.10 >= $5.00 stop threshold
    svc.record_request(
        model="gemini-4-hydrogen",
        request_type="edl_generation",
        asset_hashes=["a" * 64],
        success=True,
        input_tokens=800_000,
        output_tokens=100_000,
    )
    rep2 = svc.get_usage_report()
    assert rep2.today.stop_reached is True

    provider = get_provider("gemini", settings=cfg)
    clip = ClipManifest(
        clip_hash="a" * 64,
        filename="pool.mp4",
        duration_sec=5.0,
        scene_tag="pool",
        mood="calm",
        camera_motion="pan",
        hook_score=8,
        best_segment_start=0.0,
        best_segment_end=4.0,
        text_safe_zone="top",
        visual_summary="Pool.",
        provider="gemini",
    )
    beat_map = AudioBeatMap(
        audio_hash="b" * 64,
        filename="song.wav",
        duration_sec=16.0,
        bpm=120.0,
        mood="upbeat",
        beat_timestamps=[0.5, 1.0],
        cut_timestamps=[2.0, 4.0],
    )
    with pytest.raises(ProviderError) as exc_info:
        await provider.direct_reel([clip], beat_map, "POV: Hidden Luxury Escape", 15)
    assert exc_info.value.status_code == 429
    assert "stop threshold" in str(exc_info.value).lower()


def test_api_usage_endpoint_and_active_ollama(tmp_path: Path) -> None:
    cfg = Settings(
        DATA_DIR=str(tmp_path / "data"),
        AI_PROVIDER="offline_template",
        OLLAMA_BASE_URL="http://127.0.0.1:59999",  # unreachable — isolate from live Colab/local Ollama
    )
    with TestClient(create_app(cfg)) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        h = health.json()
        assert h["active_providers"] == ["gemini", "ollama", "offline_template"]
        assert "deferred" not in (h["providers"]["ollama"].get("details") or {})
        # Without a running Ollama server, health reports unavailable but switching is allowed
        assert h["providers"]["ollama"]["available"] is False

        sw = client.patch("/api/settings/provider", json={"provider": "ollama"})
        assert sw.status_code == 200
        assert sw.json()["active_provider"] == "ollama"

        usage = client.get("/api/usage")
        assert usage.status_code == 200
        u = usage.json()
        assert u["timezone"] == "Asia/Kathmandu"
        assert u["today"]["estimation_status"] == "no_requests"
