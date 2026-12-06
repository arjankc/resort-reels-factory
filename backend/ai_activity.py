"""In-process AI activity tracker for live UI feedback during analyze / EDL generation."""

from __future__ import annotations

import threading
from collections import deque
from typing import Any
from uuid import uuid4

from backend.schemas import AiActivitySnapshot, AiCallSummary, ProviderId, utc_now


class AiActivityTracker:
    """Thread-safe current + recent AI operation snapshots (pollable while a request runs)."""

    def __init__(self, *, recent_limit: int = 40) -> None:
        self._lock = threading.RLock()
        self._current: AiActivitySnapshot | None = None
        self._recent: deque[AiActivitySnapshot] = deque(maxlen=recent_limit)

    def start(
        self,
        *,
        kind: str,
        provider: ProviderId,
        model: str | None = None,
        message: str = "Starting…",
        asset_label: str | None = None,
        asset_hashes: list[str] | None = None,
    ) -> str:
        op_id = f"ai_{uuid4().hex[:12]}"
        snap = AiActivitySnapshot(
            operation_id=op_id,
            kind=kind,  # type: ignore[arg-type]
            status="running",
            provider=provider,
            model=model,
            phase="starting",
            message=message,
            progress_pct=5,
            asset_label=asset_label,
            asset_hashes=list(asset_hashes or []),
            started_at=utc_now(),
            updated_at=utc_now(),
        )
        with self._lock:
            self._current = snap
        return op_id

    def update(
        self,
        *,
        operation_id: str | None = None,
        phase: str | None = None,
        message: str | None = None,
        progress_pct: int | None = None,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
        total_tokens: int | None = None,
        estimated_cost_usd: float | None = None,
        model: str | None = None,
    ) -> None:
        with self._lock:
            cur = self._current
            if cur is None:
                return
            if operation_id and cur.operation_id != operation_id:
                return
            updates: dict[str, Any] = {"updated_at": utc_now()}
            if phase is not None:
                updates["phase"] = phase
            if message is not None:
                updates["message"] = message
            if progress_pct is not None:
                updates["progress_pct"] = max(0, min(100, progress_pct))
            if input_tokens is not None:
                updates["input_tokens"] = input_tokens
            if output_tokens is not None:
                updates["output_tokens"] = output_tokens
            if total_tokens is not None:
                updates["total_tokens"] = total_tokens
            if estimated_cost_usd is not None:
                updates["estimated_cost_usd"] = estimated_cost_usd
            if model is not None:
                updates["model"] = model
            self._current = cur.model_copy(update=updates)

    def complete(
        self,
        *,
        operation_id: str | None = None,
        success: bool = True,
        message: str | None = None,
        summary: AiCallSummary | None = None,
        error: str | None = None,
    ) -> AiActivitySnapshot | None:
        with self._lock:
            cur = self._current
            if cur is None:
                return None
            if operation_id and cur.operation_id != operation_id:
                return None
            duration_ms = None
            if cur.started_at:
                duration_ms = int(max(0.0, (utc_now() - cur.started_at).total_seconds() * 1000))
            updates: dict[str, Any] = {
                "status": "completed" if success else "failed",
                "phase": "done" if success else "error",
                "progress_pct": 100 if success else cur.progress_pct,
                "updated_at": utc_now(),
                "duration_ms": duration_ms if summary is None else (summary.duration_ms or duration_ms),
                "error": error,
            }
            if message is not None:
                updates["message"] = message
            elif success:
                updates["message"] = "Finished"
            if summary is not None:
                updates.update(
                    {
                        "input_tokens": summary.input_tokens,
                        "output_tokens": summary.output_tokens,
                        "total_tokens": summary.total_tokens,
                        "estimated_cost_usd": summary.estimated_cost_usd,
                        "model": summary.model or cur.model,
                        "duration_ms": summary.duration_ms or duration_ms,
                    }
                )
            finished = cur.model_copy(update=updates)
            self._recent.appendleft(finished)
            self._current = None
            return finished

    def peek_current(self) -> AiActivitySnapshot | None:
        with self._lock:
            return self._current

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "current": self._current.model_dump(mode="json") if self._current else None,
                "recent": [r.model_dump(mode="json") for r in list(self._recent)[:20]],
            }


_tracker: AiActivityTracker | None = None
_tracker_lock = threading.Lock()


def get_ai_activity_tracker() -> AiActivityTracker:
    global _tracker
    with _tracker_lock:
        if _tracker is None:
            _tracker = AiActivityTracker()
        return _tracker
