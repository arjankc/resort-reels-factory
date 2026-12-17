"""Strict Pydantic v2 data contracts for Resort Reels Factory."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ProviderId = Literal["gemini", "ollama", "offline_template"]
MediaType = Literal["video", "image"]
TextSafeZone = Literal["top", "center", "bottom"]
TransitionType = Literal[
    "cut",
    "fade",
    "fadeblack",
    "zoom_in",
    "zoom_out",
    "slide",
    "wipe",
    "circleopen",
]
SegmentVfx = Literal["none", "flash", "warm_grade"]
JobStatus = Literal["queued", "preparing", "rendering", "validating", "completed", "failed"]

# Transitions that use xfade and shorten total duration by overlap
OVERLAP_TRANSITIONS = frozenset({"fade", "fadeblack", "slide", "wipe", "circleopen"})
SLIDE_LIKE_TRANSITIONS = frozenset({"slide", "wipe", "circleopen"})


def is_overlap_transition(transition: str) -> bool:
    """Return True when a transition consumes overlap time in the rendered timeline."""
    return transition in OVERLAP_TRANSITIONS

SUGGESTED_SCENE_TAGS = (
    "pool",
    "mountain_view",
    "dining",
    "food",
    "room_tour",
    "bonfire",
    "nature",
    "architecture",
    "spa",
    "activity",
    "people",
    "sunset",
    "other",
)

SceneTagDraft = Literal[
    "pool",
    "mountain_view",
    "dining",
    "food",
    "room_tour",
    "bonfire",
    "nature",
    "architecture",
    "spa",
    "activity",
    "people",
    "sunset",
    "other",
]

CameraMotionDraft = Literal[
    "static",
    "pan",
    "tilt",
    "tracking",
    "handheld",
    "drone",
    "zoom",
    "unknown",
]

VIBE_PRESETS = (
    "POV: Hidden Luxury Escape",
    "Fast Beat-Drop Montage",
    "Cozy Slow Morning",
    "Food and Sunset Highlights",
    "Nature and Relaxation",
)

FADE_TRANSITION_SEC = 0.25
SLIDE_WIPE_TRANSITION_SEC = 0.35


def overlap_duration_for_transition(
    transition: str,
    *,
    fade_duration_sec: float = FADE_TRANSITION_SEC,
) -> float:
    """Nominal xfade duration used for timeline math."""
    if transition in SLIDE_LIKE_TRANSITIONS:
        return SLIDE_WIPE_TRANSITION_SEC
    return fade_duration_sec


def overlap_ratio_for_transition(transition: str) -> float:
    """Fraction of adjacent segment duration that may be consumed by an xfade."""
    if transition in SLIDE_LIKE_TRANSITIONS:
        return 0.45
    return 0.4


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


def normalize_vibe(vibe: str) -> str:
    """Normalize display aliases for built-in creative vibe presets."""
    cleaned = vibe.strip()
    aliases = {
        "pov: hidden luxury escape": "POV: Hidden Luxury Escape",
        "luxury escape": "POV: Hidden Luxury Escape",
        "luxury_escape": "POV: Hidden Luxury Escape",
        "fast beat-drop montage": "Fast Beat-Drop Montage",
        "fast montage": "Fast Beat-Drop Montage",
        "fast_montage": "Fast Beat-Drop Montage",
        "cozy slow morning": "Cozy Slow Morning",
        "slow morning": "Cozy Slow Morning",
        "slow_morning": "Cozy Slow Morning",
        "food and sunset highlights": "Food and Sunset Highlights",
        "food & sunset highlights": "Food and Sunset Highlights",
        "food and sunset": "Food and Sunset Highlights",
        "food_and_sunset": "Food and Sunset Highlights",
        "nature and relaxation": "Nature and Relaxation",
        "nature_and_relaxation": "Nature and Relaxation",
    }
    return aliases.get(cleaned.lower(), cleaned)


def calculate_edl_duration(
    segments: list[EDLSegment],
    fade_duration_sec: float = FADE_TRANSITION_SEC,
) -> float:
    """Compute exact rendered video duration accounting for xfade overlaps."""
    if not segments:
        return 0.0
    total = 0.0
    for idx, seg in enumerate(segments):
        seg_dur = seg.trim_end - seg.trim_start
        if idx > 0 and is_overlap_transition(seg.transition):
            prev_dur = segments[idx - 1].trim_end - segments[idx - 1].trim_start
            nominal = overlap_duration_for_transition(seg.transition, fade_duration_sec=fade_duration_sec)
            ratio = overlap_ratio_for_transition(seg.transition)
            effective_overlap = min(nominal, prev_dur * ratio, seg_dur * ratio)
            total += seg_dur - effective_overlap
        else:
            total += seg_dur
    return round(max(0.0, total), 3)


def segment_timeline_starts(
    segments: list[EDLSegment],
    fade_duration_sec: float = FADE_TRANSITION_SEC,
) -> list[float]:
    """Return output-timeline times when each segment becomes active (matches renderer)."""
    if not segments:
        return []
    starts: list[float] = [0.0]
    current_dur = segments[0].trim_end - segments[0].trim_start
    for idx in range(1, len(segments)):
        seg = segments[idx]
        seg_dur = seg.trim_end - seg.trim_start
        prev_dur = segments[idx - 1].trim_end - segments[idx - 1].trim_start
        if is_overlap_transition(seg.transition):
            nominal = overlap_duration_for_transition(seg.transition, fade_duration_sec=fade_duration_sec)
            ratio = overlap_ratio_for_transition(seg.transition)
            overlap = min(nominal, prev_dur * ratio, seg_dur * ratio)
            offset = max(0.0, round(current_dur - overlap, 4))
            starts.append(offset)
            current_dur = current_dur + seg_dur - overlap
        else:
            starts.append(round(current_dur, 4))
            current_dur = current_dur + seg_dur
    return starts


# ---------------------------------------------------------------------------
# AI-facing Draft Schemas (never trusted for hashes, filenames, or durations)
# ---------------------------------------------------------------------------


class ClipAnalysisDraft(BaseModel):
    """Structured semantic output expected from vision AI providers."""

    model_config = ConfigDict(extra="forbid")

    scene_tag: SceneTagDraft
    mood: str = Field(min_length=1, max_length=64)
    camera_motion: CameraMotionDraft
    hook_score: int = Field(ge=1, le=10)
    best_segment_start: float = Field(ge=0.0)
    best_segment_end: float = Field(ge=0.1)
    text_safe_zone: TextSafeZone
    visual_summary: str = Field(min_length=3, max_length=400)


class EDLSegmentDraft(BaseModel):
    """Single segment proposal returned by an AI provider."""

    model_config = ConfigDict(extra="forbid")

    clip_hash: str = Field(min_length=8, max_length=64)
    trim_start: float = Field(ge=0.0)
    trim_end: float = Field(ge=0.1)
    transition: TransitionType
    vfx: SegmentVfx = "none"
    overlay_text: str = Field(default="", max_length=120)
    text_position: TextSafeZone


class EDLDraft(BaseModel):
    """Structured EDL creative plan returned by an AI provider."""

    model_config = ConfigDict(extra="forbid")

    template_name: str = Field(min_length=2, max_length=120)
    hook_caption: str = Field(min_length=1, max_length=160)
    social_post_caption: str = Field(min_length=1, max_length=1000)
    hashtags: list[str] = Field(min_length=1, max_length=15)
    segments: list[EDLSegmentDraft] = Field(min_length=1, max_length=30)


# ---------------------------------------------------------------------------
# Public Application Contracts
# ---------------------------------------------------------------------------


class ClipManifest(BaseModel):
    """Validated, content-addressed manifest for an uploaded video clip."""

    model_config = ConfigDict(extra="forbid")

    media_type: MediaType = "video"
    clip_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    filename: str = Field(min_length=1, max_length=255)
    duration_sec: float = Field(gt=0.0)
    scene_tag: str = Field(min_length=1, max_length=64)
    mood: str = Field(min_length=1, max_length=64)
    camera_motion: str = Field(min_length=1, max_length=32)
    hook_score: int = Field(ge=1, le=10)
    best_segment_start: float = Field(ge=0.0)
    best_segment_end: float = Field(gt=0.0)
    text_safe_zone: TextSafeZone
    visual_summary: str = Field(min_length=1, max_length=500)

    # Server / Cache Metadata
    analyzed: bool = True
    manually_tagged: bool = False
    width: int | None = Field(default=None, gt=0)
    height: int | None = Field(default=None, gt=0)
    fps: float | None = Field(default=None, gt=0.0)
    schema_version: int = Field(default=1, ge=1)
    analysis_version: int = Field(default=1, ge=1)
    provider: ProviderId
    model: str | None = None
    created_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def validate_segment_bounds(self) -> ClipManifest:
        if self.best_segment_start < 0:
            raise ValueError("best_segment_start cannot be negative")
        if self.best_segment_end <= self.best_segment_start:
            raise ValueError("best_segment_end must be greater than best_segment_start")
        if self.best_segment_end > self.duration_sec + 1e-3:
            raise ValueError("best_segment_end cannot exceed clip duration_sec")
        if self.best_segment_end > self.duration_sec:
            self.best_segment_end = round(self.duration_sec, 3)
        return self


class AudioBeatMap(BaseModel):
    """Validated local acoustic and beat analysis for an uploaded audio track."""

    model_config = ConfigDict(extra="forbid")

    audio_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    filename: str = Field(min_length=1, max_length=255)
    duration_sec: float = Field(gt=0.0)
    bpm: float | None = Field(default=None, gt=0.0)
    mood: str = Field(min_length=1, max_length=64)
    beat_timestamps: list[float] = Field(default_factory=list)
    cut_timestamps: list[float] = Field(default_factory=list)
    drop_timestamp: float | None = Field(default=None, ge=0.0)

    # Additional acoustic / cache metadata
    energy_profile: str = Field(default="moderate", min_length=1, max_length=32)
    warnings: list[str] = Field(default_factory=list)
    schema_version: int = Field(default=1, ge=1)
    analysis_version: int = Field(default=1, ge=1)
    provider: ProviderId = "offline_template"
    model: str | None = None
    created_at: datetime = Field(default_factory=utc_now)

    @field_validator("beat_timestamps", "cut_timestamps")
    @classmethod
    def check_timestamps_ordered(cls, values: list[float]) -> list[float]:
        for idx, ts in enumerate(values):
            if ts < 0.0:
                raise ValueError("Timestamps must be non-negative")
            if idx > 0 and ts < values[idx - 1]:
                raise ValueError("Timestamps must be chronologically ordered")
        return values

    @model_validator(mode="after")
    def check_timestamps_within_duration(self) -> AudioBeatMap:
        limit = self.duration_sec + 1e-3
        for ts in self.beat_timestamps:
            if ts > limit:
                raise ValueError("beat_timestamps cannot exceed audio duration_sec")
        for ts in self.cut_timestamps:
            if ts > limit:
                raise ValueError("cut_timestamps cannot exceed audio duration_sec")
        if self.drop_timestamp is not None and self.drop_timestamp > limit:
            raise ValueError("drop_timestamp cannot exceed audio duration_sec")
        return self


class EDLSegment(BaseModel):
    """Validated timeline segment inside an Edit Decision List."""

    model_config = ConfigDict(extra="forbid")

    segment_id: str = Field(min_length=1, max_length=64)
    clip_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    trim_start: float = Field(ge=0.0)
    trim_end: float = Field(gt=0.0)
    transition: TransitionType = "cut"
    vfx: SegmentVfx = "none"
    overlay_text: str = Field(default="", max_length=120)
    text_position: TextSafeZone = "center"

    @model_validator(mode="after")
    def validate_trim_range(self) -> EDLSegment:
        if self.trim_end <= self.trim_start:
            raise ValueError("trim_end must be greater than trim_start")
        return self


class KaraokeWord(BaseModel):
    """Word-level karaoke caption timing (seconds)."""

    model_config = ConfigDict(extra="forbid")

    start: float = Field(ge=0.0)
    end: float = Field(gt=0.0)
    text: str = Field(min_length=1, max_length=80)

    @model_validator(mode="after")
    def validate_span(self) -> KaraokeWord:
        if self.end <= self.start:
            raise ValueError("karaoke word end must be greater than start")
        return self


class SfxHit(BaseModel):
    """Beat-synced whoosh/impact layered under the music bed at render time."""

    model_config = ConfigDict(extra="forbid")

    at_sec: float = Field(ge=0.0, le=180.0)
    kind: Literal["whoosh", "impact"] = "impact"
    gain_db: float = Field(default=-8.0, ge=-40.0, le=0.0)


class EditDecisionList(BaseModel):
    """Validated, editable, and template-reusable Edit Decision List."""

    model_config = ConfigDict(extra="forbid")

    edl_id: str = Field(min_length=1, max_length=64)
    template_name: str = Field(min_length=1, max_length=120)
    target_vibe: str = Field(min_length=1, max_length=100)
    target_duration_sec: int = Field(ge=5, le=180)
    total_duration_sec: float = Field(gt=0.0)
    hook_caption: str = Field(default="", max_length=160)
    social_post_caption: str = Field(default="", max_length=1200)
    hashtags: list[str] = Field(default_factory=list, max_length=20)
    segments: list[EDLSegment] = Field(min_length=1)
    karaoke_enabled: bool = False
    karaoke_words: list[KaraokeWord] = Field(default_factory=list, max_length=2000)
    sfx_hits: list[SfxHit] = Field(default_factory=list, max_length=64)
    viral_cut: bool = False

    # Server / Template Metadata
    audio_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    audio_start_sec: float = Field(default=0.0, ge=0.0)
    is_saved_template: bool = False
    notes: list[str] = Field(default_factory=list)
    # Reference Tracking Metadata
    reference_profile_id: str | None = None
    reference_project_id: str | None = None
    schema_version: int = Field(default=1, ge=1)
    provider: ProviderId
    model: str | None = None
    created_at: datetime = Field(default_factory=utc_now)

    @field_validator("hashtags")
    @classmethod
    def normalize_hashtags(cls, tags: list[str]) -> list[str]:
        normalized: list[str] = []
        for tag in tags:
            cleaned = tag.strip().replace(" ", "")
            if not cleaned:
                continue
            if not cleaned.startswith("#"):
                cleaned = f"#{cleaned}"
            if cleaned not in normalized:
                normalized.append(cleaned)
        return normalized

    @model_validator(mode="after")
    def reconcile_total_duration(self) -> EditDecisionList:
        self.total_duration_sec = calculate_edl_duration(self.segments)
        if self.total_duration_sec <= 0.0:
            raise ValueError("total_duration_sec must be positive")
        return self


# ---------------------------------------------------------------------------
# API / Persistence Support Schemas
# ---------------------------------------------------------------------------


class LibraryClipEntry(BaseModel):
    """Display metadata & active filename mapping stored in library/index.json."""

    model_config = ConfigDict(extra="forbid")

    clip_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    latest_filename: str
    stored_path: str
    thumbnail_path: str | None = None
    uploaded_at: datetime = Field(default_factory=utc_now)
    last_seen_at: datetime = Field(default_factory=utc_now)


class LibraryAudioEntry(BaseModel):
    """Display metadata & active filename mapping for uploaded audio tracks."""

    model_config = ConfigDict(extra="forbid")

    audio_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    latest_filename: str
    stored_path: str
    uploaded_at: datetime = Field(default_factory=utc_now)
    last_seen_at: datetime = Field(default_factory=utc_now)


class LibraryIndex(BaseModel):
    """Persistent index of uploaded assets across restarts."""

    model_config = ConfigDict(extra="forbid")

    schema_version: int = 1
    clips: dict[str, LibraryClipEntry] = Field(default_factory=dict)
    audio: dict[str, LibraryAudioEntry] = Field(default_factory=dict)


class UsageStats(BaseModel):
    """Persisted cache and AI usage counters."""

    model_config = ConfigDict(extra="forbid")

    cache_hits: int = 0
    cache_misses: int = 0
    gemini_model_requests: int = 0
    gemini_file_uploads: int = 0
    ollama_requests: int = 0
    videos_rendered: int = 0


class MediaUsageEntry(BaseModel):
    """Per-asset reuse counters so EDL generation can prefer fresher media."""

    model_config = ConfigDict(extra="forbid")

    times_planned: int = Field(default=0, ge=0)
    times_rendered: int = Field(default=0, ge=0)
    last_used_at: datetime | None = None
    last_edl_id: str | None = None


class MediaUsageIndex(BaseModel):
    """Persisted map of clip/audio hashes → reuse stats."""

    model_config = ConfigDict(extra="forbid")

    schema_version: int = 1
    clips: dict[str, MediaUsageEntry] = Field(default_factory=dict)
    audio: dict[str, MediaUsageEntry] = Field(default_factory=dict)


class RenderJobRecord(BaseModel):
    """Persistent state for an asynchronous FFmpeg render job."""

    model_config = ConfigDict(extra="forbid")

    job_id: str
    edl_id: str
    status: JobStatus = "queued"
    progress_pct: int = Field(default=0, ge=0, le=100)
    message: str = "Queued for rendering"
    error: str | None = None
    output_filename: str | None = None
    output_url: str | None = None
    duration_sec: float | None = None
    file_size_bytes: int | None = None
    # Reference Tracking Metadata
    reference_profile_id: str | None = None
    reference_project_id: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


AiActivityKind = Literal["clip_analysis", "edl_generation", "file_upload", "other"]
AiActivityStatus = Literal["running", "completed", "failed"]


class AiCallSummary(BaseModel):
    """Per-call AI feedback (tokens for Gemini; duration/model for Ollama)."""

    model_config = ConfigDict(extra="forbid")

    provider: ProviderId
    model: str | None = None
    kind: AiActivityKind = "other"
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    total_tokens: int | None = Field(default=None, ge=0)
    estimated_cost_usd: float | None = None
    duration_ms: int | None = Field(default=None, ge=0)
    message: str = ""


class AiActivitySnapshot(BaseModel):
    """Live or recent AI operation for Studio/Library feedback banners."""

    model_config = ConfigDict(extra="forbid")

    operation_id: str
    kind: AiActivityKind
    status: AiActivityStatus = "running"
    provider: ProviderId
    model: str | None = None
    phase: str = "starting"
    message: str = "Starting…"
    progress_pct: int = Field(default=0, ge=0, le=100)
    asset_label: str | None = None
    asset_hashes: list[str] = Field(default_factory=list)
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    total_tokens: int | None = Field(default=None, ge=0)
    estimated_cost_usd: float | None = None
    duration_ms: int | None = Field(default=None, ge=0)
    error: str | None = None
    started_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class ClipUploadItem(BaseModel):
    """Response item for each uploaded video clip."""

    model_config = ConfigDict(extra="forbid")

    manifest: ClipManifest
    cache_hit: bool
    asset_url: str
    thumbnail_url: str | None = None
    warnings: list[str] = Field(default_factory=list)
    ai_summary: AiCallSummary | None = None


class GenerateReferenceEDLRequest(BaseModel):
    """Request payload for generating an EDL from a reference assignment project."""

    model_config = ConfigDict(extra="forbid")

    project_id: str
    target_duration_sec: int = Field(ge=5, le=180)
    target_aspect_ratio: str = "9:16"
    objective: str
    opening_text: str | None = None
    closing_message: str | None = None
    brand_id: str | None = None
    audio_hash: str | None = None


class GenerateEDLResponse(BaseModel):
    """EDL plus optional AI call feedback for the generate-edl endpoint."""

    model_config = ConfigDict(extra="forbid")

    edl: EditDecisionList
    ai_summary: AiCallSummary | None = None
    selected_clip_hashes: list[str] = Field(default_factory=list)


class HyperframesExportResponse(BaseModel):
    """Derived HyperFrames composition pointers (EDL remains canonical)."""

    model_config = ConfigDict(extra="forbid")

    edl_id: str
    project_url: str
    entry: str = "index.html"
    duration_sec: float
    segment_count: int
    message: str = "HyperFrames composition exported for Studio preview (FFmpeg remains production render)."


class AudioUploadResponse(BaseModel):
    """Response payload for uploaded audio track."""

    model_config = ConfigDict(extra="forbid")

    beat_map: AudioBeatMap
    cache_hit: bool
    asset_url: str
    warnings: list[str] = Field(default_factory=list)


class GenerateEDLRequest(BaseModel):
    """Request body for POST /api/generate-edl."""

    model_config = ConfigDict(extra="forbid")

    clip_hashes: list[str] = Field(default_factory=list)
    # Optional when auto_select_audio is true (picks least-used bed via audio_curator).
    audio_hash: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    audio_start_sec: float | None = None
    vibe: str = Field(min_length=1, max_length=120)
    target_duration: Literal[15, 30] = 15
    provider: ProviderId | None = None
    template_id: str | None = None
    brand_id: str | None = Field(default=None, max_length=64)
    # Clips already on the active timeline — prefer alternatives when regenerating
    avoid_clip_hashes: list[str] = Field(default_factory=list, max_length=200)
    # When true and clip_hashes is empty, server shortlists from the library cache
    auto_select_clips: bool = False
    # When true and audio_hash is omitted, server picks a fresh music bed
    auto_select_audio: bool = False
    # Dense jump cuts + flash/whoosh/impact SFX; keeps campaign story/overlays
    viral_cut: bool = False

    @model_validator(mode="after")
    def require_clips_or_auto_select(self) -> GenerateEDLRequest:
        if not self.clip_hashes and not self.auto_select_clips:
            raise ValueError("clip_hashes must be non-empty unless auto_select_clips is true")
        if not self.audio_hash and not self.auto_select_audio:
            raise ValueError("audio_hash is required unless auto_select_audio is true")
        return self


class ManualTagRequest(BaseModel):
    """Request body for manual scene tagging (especially in Offline Mode)."""

    model_config = ConfigDict(extra="forbid")

    scene_tag: str = Field(min_length=1, max_length=64)
    mood: str = Field(min_length=1, max_length=64)
    camera_motion: str = Field(default="unknown", min_length=1, max_length=32)
    hook_score: int = Field(default=7, ge=1, le=10)
    best_segment_start: float = Field(default=0.0, ge=0.0)
    best_segment_end: float | None = Field(default=None, gt=0.0)
    text_safe_zone: TextSafeZone = "center"
    visual_summary: str = Field(min_length=3, max_length=500)


class SaveTemplateRequest(BaseModel):
    """Request body for saving a user-modified EDL as a reusable template."""

    model_config = ConfigDict(extra="forbid")

    edl: EditDecisionList
    template_name: str | None = Field(default=None, min_length=1, max_length=120)


# ---------------------------------------------------------------------------
# Gemini Usage & Local Budget Tracking Schemas
# ---------------------------------------------------------------------------


class GeminiUsageRecord(BaseModel):
    """Single persisted Gemini API call record."""

    model_config = ConfigDict(extra="forbid")

    request_id: str
    timestamp_utc: datetime = Field(default_factory=utc_now)
    local_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    timezone: str = "Asia/Kathmandu"
    model: str
    request_type: Literal["clip_analysis", "edl_generation", "file_upload", "other"]
    asset_hashes: list[str] = Field(default_factory=list)
    success: bool
    error_message: str | None = None
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    total_tokens: int | None = Field(default=None, ge=0)
    usage_metadata: dict[str, int | float | str | bool | None] = Field(default_factory=dict)
    estimated_cost_usd: float | None = Field(default=None, ge=0.0)


class DailyGeminiUsageSummary(BaseModel):
    """Aggregated Gemini usage for one local calendar day."""

    model_config = ConfigDict(extra="forbid")

    local_date: str
    request_count: int = 0
    success_count: int = 0
    failure_count: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    tokens_available_requests: int = 0
    estimated_cost_usd: float | None = None
    estimation_status: Literal["accurate", "partial", "pricing_unconfigured", "tokens_unavailable", "no_requests"]
    estimation_note: str
    warning_active: bool = False
    stop_reached: bool = False


class GeminiBudgetConfigView(BaseModel):
    """Non-secret budget & pricing configuration exposed to the UI."""

    model_config = ConfigDict(extra="forbid")

    daily_budget_usd: float
    warning_threshold_usd: float
    stop_threshold_usd: float
    input_cost_per_1m_usd: float | None = None
    output_cost_per_1m_usd: float | None = None
    pricing_configured: bool


class GeminiUsageReport(BaseModel):
    """Full daily + historical Gemini usage and budget report."""

    model_config = ConfigDict(extra="forbid")

    timezone: str
    current_local_date: str
    budget: GeminiBudgetConfigView
    today: DailyGeminiUsageSummary
    history: list[DailyGeminiUsageSummary]
    recent_requests: list[GeminiUsageRecord]
    disclaimer: str = "Local estimate only — not an official Google Cloud / Gemini billing statement."


# ---------------------------------------------------------------------------
# Local media library (Phase 11)
# ---------------------------------------------------------------------------

MediaKind = Literal["video", "audio", "image"]
MediaSourceType = Literal["videos", "audio", "images", "mixed"]
AnalysisStatus = Literal[
    "not_analyzed",
    "cached",
    "analyzing",
    "analyzed",
    "failed",
    "manually_tagged",
    "unavailable",
]
ScanJobStatus = Literal["queued", "running", "completed", "failed", "cancelled"]

EDITORIAL_TAGS: tuple[str, ...] = (
    "day_visit",
    "coffee",
    "dining",
    "food",
    "nature",
    "mountain_view",
    "accommodation",
    "glamping",
    "room_view",
    "relaxation",
    "social_gathering",
    "hospitality",
    "event",
    "breakfast",
    "sunset",
    "architecture",
    "outdoor_experience",
)


class MediaAssetLocation(BaseModel):
    """One filesystem location for content-identical media."""

    model_config = ConfigDict(extra="forbid")

    source_id: str = Field(min_length=1, max_length=64)
    path: str = Field(min_length=1, max_length=1024)
    file_size_bytes: int = Field(ge=0)
    modified_at: datetime | None = None


class MediaSource(BaseModel):
    """Approved local directory registered for indexing."""

    model_config = ConfigDict(extra="forbid")

    source_id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=160)
    root_path: str = Field(min_length=1, max_length=1024)
    source_type: MediaSourceType = "mixed"
    enabled: bool = True
    created_at: datetime = Field(default_factory=utc_now)
    last_scanned_at: datetime | None = None
    last_scan_status: str | None = None
    asset_count: int = Field(default=0, ge=0)
    scan_errors: list[str] = Field(default_factory=list)


class MediaAsset(BaseModel):
    """Indexed media asset; identity is SHA-256 (asset_id)."""

    model_config = ConfigDict(extra="forbid")

    asset_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    media_type: MediaKind
    filename: str = Field(min_length=1, max_length=255)
    relative_path: str = Field(default="", max_length=1024)
    source_id: str = Field(min_length=1, max_length=64)
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    file_size_bytes: int = Field(ge=0)
    created_at: datetime = Field(default_factory=utc_now)
    modified_at: datetime | None = None
    indexed_at: datetime = Field(default_factory=utc_now)
    available: bool = True
    thumbnail_path: str | None = None
    analysis_status: AnalysisStatus = "not_analyzed"
    user_tags: list[str] = Field(default_factory=list, max_length=40)
    notes: str = Field(default="", max_length=2000)
    is_favorite: bool = False
    locations: list[MediaAssetLocation] = Field(default_factory=list, max_length=32)

    # Video / image technical
    duration_sec: float | None = Field(default=None, ge=0.0)
    width: int | None = Field(default=None, gt=0)
    height: int | None = Field(default=None, gt=0)
    aspect_ratio: float | None = Field(default=None, gt=0.0)
    fps: float | None = Field(default=None, gt=0.0)
    video_codec: str | None = None
    audio_present: bool | None = None
    image_format: str | None = None

    # Audio technical
    sample_rate: int | None = Field(default=None, gt=0)
    channels: int | None = Field(default=None, gt=0)
    audio_codec: str | None = None
    bpm: float | None = Field(default=None, gt=0.0)
    mood: str | None = Field(default=None, max_length=64)


class MediaSourceCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=160)
    root_path: str = Field(min_length=1, max_length=1024)
    source_type: MediaSourceType = "mixed"
    enabled: bool = True


class MediaSourceUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=160)
    enabled: bool | None = None


class MediaAssetUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_tags: list[str] | None = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=2000)
    is_favorite: bool | None = None


class BatchTagsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset_ids: list[str] = Field(min_length=1, max_length=500)
    add_tags: list[str] = Field(default_factory=list, max_length=40)
    remove_tags: list[str] = Field(default_factory=list, max_length=40)
    is_favorite: bool | None = None
    notes: str | None = Field(default=None, max_length=2000)


class BatchDeleteAssetsRequest(BaseModel):
    """Remove assets from the library index; optionally unlink source files."""

    model_config = ConfigDict(extra="forbid")

    asset_ids: list[str] = Field(min_length=1, max_length=500)
    delete_files: bool = False


class LibraryScanJob(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_id: str = Field(min_length=1, max_length=64)
    source_id: str | None = None
    status: ScanJobStatus = "queued"
    full_verify: bool = False
    total_candidates: int = 0
    processed: int = 0
    succeeded: int = 0
    failed: int = 0
    current_filename: str | None = None
    progress_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    error_summary: list[str] = Field(default_factory=list)
    message: str = ""
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class MediaCollection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    collection_id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=160)
    asset_ids: list[str] = Field(default_factory=list, max_length=5000)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class MediaCollectionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=160)
    asset_ids: list[str] = Field(default_factory=list, max_length=5000)


class MediaCollectionUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=160)
    add_asset_ids: list[str] = Field(default_factory=list, max_length=5000)
    remove_asset_ids: list[str] = Field(default_factory=list, max_length=5000)


class LibraryStats(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_videos: int = 0
    total_audio: int = 0
    total_images: int = 0
    analyzed_assets: int = 0
    unanalyzed_assets: int = 0
    unavailable_assets: int = 0
    favorites: int = 0
    source_count: int = 0
    indexed_bytes: int = 0
    active_scan_jobs: int = 0
    editorial_tags: list[str] = Field(default_factory=lambda: list(EDITORIAL_TAGS))

# ---------------------------------------------------------------------------
# Reference Reel Models
# ---------------------------------------------------------------------------

class ReferenceExtractedFrame(BaseModel):
    timestamp_sec: float = Field(ge=0.0)
    file_path: str

class ReferenceSceneSegment(BaseModel):
    start_seconds: float = Field(ge=0.0)
    end_seconds: float = Field(ge=0.0)
    duration_seconds: float = Field(ge=0.0)
    representative_frame: str | None = None
    detection_method: str = "ffmpeg_scene"
    confidence: float | None = None

class ReferenceAsset(BaseModel):
    reference_id: str
    original_filename: str
    stored_filename: str
    file_hash: str
    file_size: int
    duration_seconds: float
    width: int
    height: int
    frame_rate: float
    aspect_ratio: float
    video_codec: str
    audio_codec: str | None = None
    has_audio: bool
    import_timestamp: datetime = Field(default_factory=utc_now)
    analysis_status: Literal["pending", "analyzing", "complete", "failed"] = "pending"
    thumbnail_path: str | None = None
    extracted_frames: list[ReferenceExtractedFrame] = Field(default_factory=list)
    scene_timeline: list[ReferenceSceneSegment] = Field(default_factory=list)
    metadata_version: int = 1

class ReferenceShotProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    shot_index: int = Field(ge=0)
    start_seconds: float = Field(ge=0.0)
    end_seconds: float = Field(ge=0.0)
    duration_seconds: float = Field(gt=0.0)
    shot_type: str = Field(max_length=100)
    visual_description: str = Field(max_length=500)
    editorial_role: str = Field(max_length=200)
    transition_in: str = Field(max_length=64)
    transition_out: str = Field(max_length=64)
    estimated_motion: str | None = None
    text_overlay: bool = False
    confidence: float | None = None

class ReferenceTextOverlayProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start_time_sec: float = Field(ge=0.0)
    duration_sec: float = Field(gt=0.0)
    text_placement: str = Field(max_length=100)
    typography_characteristics: str = Field(max_length=200)
    content_purpose: str = Field(max_length=200)

class ProfileCreativeDirection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mood: str
    energy: str
    visual_style: str
    story_structure: str
    hook_type: str
    ending_type: str

class ProfileTechnical(BaseModel):
    model_config = ConfigDict(extra="forbid")
    duration_seconds: float
    width: int
    height: int
    frame_rate: float

class ProfilePacing(BaseModel):
    model_config = ConfigDict(extra="forbid")
    average_shot_duration: float
    minimum_shot_duration: float
    maximum_shot_duration: float
    cut_density: str

class ReferenceStyleProfile(BaseModel):
    """Reusable description of the editing language extracted from a reference reel."""
    model_config = ConfigDict(extra="forbid")
    profile_id: str = Field(min_length=1, max_length=64)
    reference_id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=160)
    version: int = 1
    summary: str
    creative_direction: ProfileCreativeDirection
    technical: ProfileTechnical
    pacing: ProfilePacing
    shot_sequence: list[ReferenceShotProfile] = Field(default_factory=list)
    transitions: list[str] = Field(default_factory=list)
    typography: dict = Field(default_factory=dict)
    colour_profile: dict = Field(default_factory=dict)
    audio_profile: dict = Field(default_factory=dict)
    confidence: dict = Field(default_factory=dict)
    limitations: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)


class ShotMatchScore(BaseModel):
    clip_hash: str
    score: float
    reasons: list[str]

class ShotAssignment(BaseModel):
    shot_index: int
    asset_hash: str | None = None
    source_start_seconds: float | None = None
    source_end_seconds: float | None = None
    crop_mode: str = "fill"
    user_selected: bool = False
    recommendation_score: float | None = None
    recommendation_reasons: list[str] = Field(default_factory=list)
    notes: str | None = None

class ReferenceAssignmentProject(BaseModel):
    project_id: str
    profile_id: str
    name: str
    assignments: list[ShotAssignment] = Field(default_factory=list)
    audio_hash: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


