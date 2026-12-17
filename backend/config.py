"""Configuration management for Resort Reels Factory."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ProviderName = Literal["gemini", "ollama", "offline_template"]
ACTIVE_PROVIDERS: tuple[str, ...] = ("gemini", "ollama", "offline_template")

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Backend
    host: str = Field(default="127.0.0.1", alias="HOST")
    port: int = Field(default=8000, alias="PORT")
    debug: bool = Field(default=False, alias="DEBUG")
    cors_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173",
        alias="CORS_ORIGINS",
    )

    # AI Provider
    ai_provider: ProviderName = Field(default="gemini", alias="AI_PROVIDER")

    # Gemini
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-4-hydrogen", alias="GEMINI_MODEL")
    gemini_daily_budget_usd: float = Field(default=25.00, alias="GEMINI_DAILY_BUDGET_USD", ge=0.0)
    gemini_budget_warning_usd: float = Field(default=20.00, alias="GEMINI_BUDGET_WARNING_USD", ge=0.0)
    gemini_budget_stop_usd: float = Field(default=25.00, alias="GEMINI_BUDGET_STOP_USD", ge=0.0)
    gemini_input_cost_per_1m_usd: float | None = Field(default=None, alias="GEMINI_INPUT_COST_PER_1M_USD")
    gemini_output_cost_per_1m_usd: float | None = Field(default=None, alias="GEMINI_OUTPUT_COST_PER_1M_USD")
    app_timezone: str = Field(default="Asia/Kathmandu", alias="APP_TIMEZONE")

    @field_validator("gemini_input_cost_per_1m_usd", "gemini_output_cost_per_1m_usd", mode="before")
    @classmethod
    def _empty_str_to_none(cls, v):
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        return float(v)

    # Ollama
    ollama_base_url: str = Field(default="http://localhost:11434", alias="OLLAMA_BASE_URL")
    ollama_vision_model: str = Field(default="qwen2.5vl:7b", alias="OLLAMA_VISION_MODEL")
    ollama_text_model: str = Field(default="qwen2.5:7b", alias="OLLAMA_TEXT_MODEL")
    ollama_timeout_sec: int = Field(default=300, alias="OLLAMA_TIMEOUT_SEC")

    # Media / FFmpeg
    ffmpeg_binary: str = Field(default="ffmpeg", alias="FFMPEG_BINARY")
    ffprobe_binary: str = Field(default="ffprobe", alias="FFPROBE_BINARY")
    output_width: int = Field(default=1080, alias="OUTPUT_WIDTH")
    output_height: int = Field(default=1920, alias="OUTPUT_HEIGHT")
    output_fps: int = Field(default=30, alias="OUTPUT_FPS")
    video_crf: int = Field(default=20, alias="VIDEO_CRF")
    font_file: str = Field(default="", alias="FONT_FILE")

    # Application & Cache
    max_upload_size_mb: int = Field(default=500, alias="MAX_UPLOAD_SIZE_MB")
    cache_schema_version: int = Field(default=1, alias="CACHE_SCHEMA_VERSION")
    analysis_version: int = Field(default=2, alias="ANALYSIS_VERSION")
    data_dir: str = Field(default="data", alias="DATA_DIR")
    # Comma-separated absolute roots allowed for media library sources (empty = project root only)
    media_allowed_roots: str = Field(default="", alias="MEDIA_ALLOWED_ROOTS")

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def data_path(self) -> Path:
        raw = Path(self.data_dir)
        return raw if raw.is_absolute() else (PROJECT_ROOT / raw)

    @property
    def uploads_clips_dir(self) -> Path:
        return self.data_path / "uploads" / "clips"

    @property
    def uploads_audio_dir(self) -> Path:
        return self.data_path / "uploads" / "audio"

    @property
    def cache_clips_dir(self) -> Path:
        return self.data_path / "cache" / "clips"

    @property
    def cache_audio_dir(self) -> Path:
        return self.data_path / "cache" / "audio"

    @property
    def cache_templates_dir(self) -> Path:
        return self.data_path / "cache" / "templates"

    @property
    def cache_archive_dir(self) -> Path:
        return self.data_path / "cache" / "archive"

    @property
    def library_dir(self) -> Path:
        return self.data_path / "library"

    @property
    def library_sfx_dir(self) -> Path:
        return self.data_path / "library" / "resources" / "sfx"

    @property
    def library_index_path(self) -> Path:
        return self.library_dir / "index.json"

    @property
    def library_sources_path(self) -> Path:
        return self.library_dir / "sources.json"

    @property
    def library_assets_dir(self) -> Path:
        return self.library_dir / "assets"

    @property
    def library_collections_path(self) -> Path:
        return self.library_dir / "collections.json"

    @property
    def library_scan_jobs_dir(self) -> Path:
        return self.library_dir / "scan_jobs"

    @property
    def library_analysis_dir(self) -> Path:
        return self.library_dir / "analysis"

    @property
    def media_allowed_root_paths(self) -> list[Path]:
        """Absolute directories that may host registered media sources."""
        roots: list[Path] = [PROJECT_ROOT.resolve()]
        for part in self.media_allowed_roots.split(","):
            raw = part.strip().strip('"')
            if not raw:
                continue
            roots.append(Path(raw).expanduser().resolve())
        # Dedupe while preserving order
        seen: set[str] = set()
        out: list[Path] = []
        for root in roots:
            key = str(root).lower()
            if key in seen:
                continue
            seen.add(key)
            out.append(root)
        return out

    @property
    def usage_stats_path(self) -> Path:
        return self.library_dir / "usage_stats.json"

    @property
    def media_usage_path(self) -> Path:
        return self.library_dir / "media_usage.json"

    @property
    def gemini_usage_log_path(self) -> Path:
        return self.library_dir / "gemini_usage.jsonl"

    @property
    def thumbnails_dir(self) -> Path:
        return self.data_path / "thumbnails"

    @property
    def jobs_dir(self) -> Path:
        return self.data_path / "jobs"

    @property
    def references_dir(self) -> Path:
        return self.data_path / "references"

    @property
    def references_assets_dir(self) -> Path:
        return self.references_dir / "assets"

    @property
    def references_thumbnails_dir(self) -> Path:
        return self.references_dir / "thumbnails"

    @property
    def references_frames_dir(self) -> Path:
        return self.references_dir / "frames"

    @property
    def references_analyses_dir(self) -> Path:
        return self.references_dir / "analyses"

    @property
    def references_profiles_dir(self) -> Path:
        return self.references_dir / "profiles"

    @property
    def references_projects_dir(self) -> Path:
        return self.references_dir / "projects"

    @property
    def outputs_dir(self) -> Path:
        return self.data_path / "outputs"

    @property
    def hyperframes_dir(self) -> Path:
        return self.data_path / "hyperframes"

    def ensure_data_dirs(self) -> None:
        """Create all required persistent local directories if missing."""
        for directory in (
            self.uploads_clips_dir,
            self.uploads_audio_dir,
            self.cache_clips_dir,
            self.cache_audio_dir,
            self.cache_templates_dir,
            self.cache_archive_dir,
            self.library_dir,
            self.library_sfx_dir,
            self.library_assets_dir,
            self.library_scan_jobs_dir,
            self.library_analysis_dir,
            self.thumbnails_dir,
            self.jobs_dir,
            self.outputs_dir,
            self.references_dir,
            self.references_assets_dir,
            self.references_thumbnails_dir,
            self.references_frames_dir,
            self.references_analyses_dir,
            self.references_profiles_dir,
            self.references_projects_dir,
            self.hyperframes_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)


_settings: Settings | None = None


def get_settings() -> Settings:
    """Return the singleton Settings instance, ensuring directories exist."""
    global _settings
    if _settings is None:
        _settings = Settings()
        _settings.ensure_data_dirs()
    return _settings


def reset_settings(overrides: dict | None = None) -> Settings:
    """Re-initialize settings (primarily for tests or isolated data dirs)."""
    global _settings
    _settings = Settings(**(overrides or {}))
    _settings.ensure_data_dirs()
    return _settings
