"""AI activity tracker + poll endpoint smoke tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.ai_activity import AiActivityTracker, get_ai_activity_tracker
from backend.config import Settings
from backend.main import create_app
from backend.schemas import AiCallSummary


def test_tracker_start_update_complete_snapshot():
    tracker = AiActivityTracker(recent_limit=5)
    op = tracker.start(
        kind="clip_analysis",
        provider="gemini",
        model="gemini-2.5-flash",
        message="Analyzing pool.mp4…",
        asset_label="pool.mp4",
        asset_hashes=["a" * 64],
    )
    assert op.startswith("ai_")
    live = tracker.peek_current()
    assert live is not None
    assert live.status == "running"
    assert live.progress_pct == 5

    tracker.update(
        operation_id=op,
        phase="vision",
        message="Running Gemini…",
        progress_pct=70,
        input_tokens=1200,
        output_tokens=400,
        total_tokens=1600,
        estimated_cost_usd=0.0012,
    )
    live = tracker.peek_current()
    assert live is not None
    assert live.phase == "vision"
    assert live.total_tokens == 1600
    assert live.estimated_cost_usd == 0.0012

    summary = AiCallSummary(
        provider="gemini",
        model="gemini-2.5-flash",
        kind="clip_analysis",
        input_tokens=1200,
        output_tokens=400,
        total_tokens=1600,
        estimated_cost_usd=0.0012,
        duration_ms=900,
        message="Clip analysis done · 1600 tokens · ~$0.0012",
    )
    finished = tracker.complete(operation_id=op, success=True, message=summary.message, summary=summary)
    assert finished is not None
    assert finished.status == "completed"
    assert finished.total_tokens == 1600
    assert finished.message == summary.message
    assert not finished.message.startswith("Analyzing")
    assert tracker.peek_current() is None

    snap = tracker.snapshot()
    assert snap["current"] is None
    assert len(snap["recent"]) == 1
    assert snap["recent"][0]["operation_id"] == op
    assert snap["recent"][0]["message"] == summary.message


def test_ai_activity_endpoint(tmp_path):
    import backend.ai_activity as ai_mod

    ai_mod._tracker = AiActivityTracker()
    cfg = Settings(DATA_DIR=str(tmp_path / "data"), AI_PROVIDER="offline_template")
    with TestClient(create_app(cfg)) as client:
        empty = client.get("/api/ai-activity")
        assert empty.status_code == 200
        body = empty.json()
        assert body["current"] is None
        assert isinstance(body["recent"], list)

        tracker = get_ai_activity_tracker()
        op = tracker.start(
            kind="edl_generation",
            provider="offline_template",
            message="Generating…",
        )
        live = client.get("/api/ai-activity")
        assert live.status_code == 200
        cur = live.json()["current"]
        assert cur is not None
        assert cur["operation_id"] == op
        assert cur["status"] == "running"

        tracker.complete(operation_id=op, success=True, message="Done")
        done = client.get("/api/ai-activity")
        assert done.json()["current"] is None
        assert len(done.json()["recent"]) >= 1
