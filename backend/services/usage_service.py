"""Local Gemini API usage ledger and daily budget guard (Asia/Kathmandu reset)."""

from __future__ import annotations

import json
import logging
import os
import threading
from datetime import datetime, timedelta, timezone, tzinfo
from typing import Any, Literal
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import ValidationError

from backend.config import Settings, get_settings
from backend.schemas import (
    DailyGeminiUsageSummary,
    GeminiBudgetConfigView,
    GeminiUsageRecord,
    GeminiUsageReport,
    utc_now,
)

logger = logging.getLogger(__name__)


def extract_sdk_usage(response: Any) -> tuple[int | None, int | None, int | None, dict[str, Any]]:
    """Extract token counts and scalar usage metadata from a google-genai response."""
    meta = getattr(response, "usage_metadata", None)
    if meta is None:
        return None, None, None, {}

    def _get_int(attr: str) -> int | None:
        val = getattr(meta, attr, None)
        if isinstance(val, int) and val >= 0:
            return val
        return None

    in_tok = _get_int("prompt_token_count")
    out_tok = _get_int("candidates_token_count")
    tot_tok = _get_int("total_token_count")

    extra: dict[str, Any] = {}
    for field_name in (
        "prompt_token_count",
        "candidates_token_count",
        "total_token_count",
        "cached_content_token_count",
        "thoughts_token_count",
        "tool_use_prompt_token_count",
    ):
        val = getattr(meta, field_name, None)
        if isinstance(val, (int, float, str, bool)):
            extra[field_name] = val

    return in_tok, out_tok, tot_tok, extra


class GeminiUsageService:
    """Append-only local ledger for Gemini requests with timezone-aware daily budget checks."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.settings.ensure_data_dirs()
        self._lock = threading.RLock()

    def _local_tz(self) -> tzinfo:
        try:
            return ZoneInfo(self.settings.app_timezone)
        except (ZoneInfoNotFoundError, Exception):
            try:
                return ZoneInfo("Asia/Kathmandu")
            except (ZoneInfoNotFoundError, Exception):
                # Asia/Kathmandu is fixed UTC+05:45 (no DST)
                return timezone(timedelta(hours=5, minutes=45))

    def current_local_date(self, now_utc: datetime | None = None) -> str:
        ref = now_utc or utc_now()
        if ref.tzinfo is None:
            ref = ref.replace(tzinfo=timezone.utc)
        return ref.astimezone(self._local_tz()).strftime("%Y-%m-%d")

    def pricing_configured(self) -> bool:
        return (
            self.settings.gemini_input_cost_per_1m_usd is not None
            and self.settings.gemini_output_cost_per_1m_usd is not None
            and self.settings.gemini_input_cost_per_1m_usd >= 0.0
            and self.settings.gemini_output_cost_per_1m_usd >= 0.0
        )

    def estimate_record_cost(
        self,
        input_tokens: int | None,
        output_tokens: int | None,
    ) -> float | None:
        """Compute estimated USD cost ONLY when valid pricing rates & token counts exist."""
        if not self.pricing_configured():
            return None
        if input_tokens is None or output_tokens is None:
            return None
        in_rate = float(self.settings.gemini_input_cost_per_1m_usd or 0.0)
        out_rate = float(self.settings.gemini_output_cost_per_1m_usd or 0.0)
        cost = (input_tokens / 1_000_000.0) * in_rate + (output_tokens / 1_000_000.0) * out_rate
        return round(cost, 6)

    def record_request(
        self,
        *,
        model: str,
        request_type: Literal["clip_analysis", "edl_generation", "file_upload", "other"],
        asset_hashes: list[str],
        success: bool,
        error_message: str | None = None,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
        total_tokens: int | None = None,
        usage_metadata: dict[str, Any] | None = None,
        timestamp_utc: datetime | None = None,
    ) -> GeminiUsageRecord:
        ts = timestamp_utc or utc_now()
        local_date = self.current_local_date(ts)
        est_cost = self.estimate_record_cost(input_tokens, output_tokens)

        rec = GeminiUsageRecord(
            request_id=f"gem_{uuid4().hex[:12]}",
            timestamp_utc=ts,
            local_date=local_date,
            timezone=self.settings.app_timezone,
            model=model,
            request_type=request_type,
            asset_hashes=asset_hashes,
            success=success,
            error_message=error_message[:300] if error_message else None,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            usage_metadata=usage_metadata or {},
            estimated_cost_usd=est_cost,
        )

        log_path = self.settings.gemini_usage_log_path
        with self._lock:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with log_path.open("a", encoding="utf-8") as fh:
                fh.write(rec.model_dump_json() + "\n")
                fh.flush()
                os.fsync(fh.fileno())
        return rec

    def read_all_records(self) -> list[GeminiUsageRecord]:
        log_path = self.settings.gemini_usage_log_path
        if not log_path.exists():
            return []
        records: list[GeminiUsageRecord] = []
        with self._lock:
            for line in log_path.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    records.append(GeminiUsageRecord.model_validate_json(stripped))
                except (json.JSONDecodeError, ValidationError) as exc:
                    logger.warning("Skipping malformed gemini usage log entry: %s", exc)
        return records

    def _summarize_day(self, date_str: str, day_records: list[GeminiUsageRecord]) -> DailyGeminiUsageSummary:
        if not day_records:
            return DailyGeminiUsageSummary(
                local_date=date_str,
                estimation_status="no_requests",
                estimation_note="No Gemini model requests recorded for this day.",
            )

        req_count = len(day_records)
        ok_count = sum(1 for r in day_records if r.success)
        fail_count = req_count - ok_count
        in_tok = sum(r.input_tokens or 0 for r in day_records)
        out_tok = sum(r.output_tokens or 0 for r in day_records)
        tot_tok = sum(r.total_tokens or ((r.input_tokens or 0) + (r.output_tokens or 0)) for r in day_records)
        tok_avail_reqs = sum(1 for r in day_records if r.input_tokens is not None and r.output_tokens is not None)

        pricing_ok = self.pricing_configured()
        cost_sum: float | None = None
        if not pricing_ok:
            status = "pricing_unconfigured"
            note = (
                "Cost estimate unavailable: set GEMINI_INPUT_COST_PER_1M_USD and "
                "GEMINI_OUTPUT_COST_PER_1M_USD in .env to calculate spend."
            )
        elif tok_avail_reqs == 0:
            status = "tokens_unavailable"
            note = "Cost estimate unavailable: SDK responses for this day did not include token counts."
        else:
            # Calculate from recorded token totals on requests where token counts are present
            cost_vals = [
                r.estimated_cost_usd
                if r.estimated_cost_usd is not None
                else self.estimate_record_cost(r.input_tokens, r.output_tokens)
                for r in day_records
                if r.input_tokens is not None and r.output_tokens is not None
            ]
            cost_sum = round(sum(c for c in cost_vals if c is not None), 6)
            if tok_avail_reqs < req_count:
                status = "partial"
                note = (
                    f"Partial estimate ({tok_avail_reqs}/{req_count} requests reported token counts). "
                    "Not an official Google billing statement."
                )
            else:
                status = "accurate"
                note = "Local estimate from recorded SDK tokens and configured pricing rates (not an official Google bill)."

        warning_active = (
            cost_sum is not None and cost_sum >= self.settings.gemini_budget_warning_usd
        )
        stop_reached = (
            cost_sum is not None and cost_sum >= self.settings.gemini_budget_stop_usd
        )

        return DailyGeminiUsageSummary(
            local_date=date_str,
            request_count=req_count,
            success_count=ok_count,
            failure_count=fail_count,
            input_tokens=in_tok,
            output_tokens=out_tok,
            total_tokens=tot_tok,
            tokens_available_requests=tok_avail_reqs,
            estimated_cost_usd=cost_sum,
            estimation_status=status,
            estimation_note=note,
            warning_active=warning_active,
            stop_reached=stop_reached,
        )

    def get_usage_report(self, now_utc: datetime | None = None) -> GeminiUsageReport:
        today_str = self.current_local_date(now_utc)
        records = self.read_all_records()

        by_day: dict[str, list[GeminiUsageRecord]] = {}
        for rec in records:
            by_day.setdefault(rec.local_date, []).append(rec)

        today_summary = self._summarize_day(today_str, by_day.get(today_str, []))
        history = [
            self._summarize_day(day, by_day[day])
            for day in sorted(by_day.keys(), reverse=True)
        ]

        budget = GeminiBudgetConfigView(
            daily_budget_usd=self.settings.gemini_daily_budget_usd,
            warning_threshold_usd=self.settings.gemini_budget_warning_usd,
            stop_threshold_usd=self.settings.gemini_budget_stop_usd,
            input_cost_per_1m_usd=self.settings.gemini_input_cost_per_1m_usd,
            output_cost_per_1m_usd=self.settings.gemini_output_cost_per_1m_usd,
            pricing_configured=self.pricing_configured(),
        )

        recent = sorted(records, key=lambda r: r.timestamp_utc, reverse=True)[:50]
        return GeminiUsageReport(
            timezone=self.settings.app_timezone,
            current_local_date=today_str,
            budget=budget,
            today=today_summary,
            history=history,
            recent_requests=recent,
        )

    def check_budget_allows_request(self, now_utc: datetime | None = None) -> DailyGeminiUsageSummary:
        """Raise BudgetExceededError-style ValueError if stop threshold is reached."""
        report = self.get_usage_report(now_utc)
        if report.today.stop_reached:
            raise PermissionError(
                f"Daily Gemini local budget stop threshold (${self.settings.gemini_budget_stop_usd:.2f}) "
                f"reached for {report.current_local_date} ({self.settings.app_timezone}). "
                f"Estimated spend today: ${report.today.estimated_cost_usd:.4f}. "
                "Switch to Offline Template mode or adjust GEMINI_BUDGET_STOP_USD in .env."
            )
        return report.today
