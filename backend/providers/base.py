"""Model-agnostic AIProvider interface and diagnostic types."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from backend.schemas import AudioBeatMap, ClipManifest, EditDecisionList, MediaType, ProviderId, ReferenceStyleProfile, ReferenceAsset, ShotAssignment


class ProviderError(RuntimeError):
    """Actionable error raised when an AI provider fails or is misconfigured."""

    def __init__(self, provider: str, message: str, *, status_code: int = 502) -> None:
        self.provider = provider
        self.status_code = status_code
        super().__init__(message)


@dataclass
class ProviderHealth:
    """Non-secret health and availability report for a provider."""

    provider: ProviderId
    available: bool
    configured: bool
    message: str
    models: list[str] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)


class AIProvider(ABC):
    """Abstract interface implemented by Gemini, Ollama, and Offline Template providers."""

    provider_id: ProviderId

    @abstractmethod
    async def health_check(self) -> ProviderHealth:
        """Verify whether this provider is configured and ready."""

    @abstractmethod
    async def analyze_clip(
        self,
        video_path: Path,
        clip_hash: str,
        filename: str,
        duration_sec: float,
        width: int | None = None,
        height: int | None = None,
        fps: float | None = None,
        media_type: MediaType = "video",
    ) -> ClipManifest:
        """Analyze a visual clip (video or still image) and return a validated ClipManifest."""

    @abstractmethod
    async def analyze_audio(
        self,
        audio_path: Path,
        audio_hash: str,
        filename: str,
    ) -> AudioBeatMap:
        """Analyze an audio track (using shared local beat detection) and return AudioBeatMap."""

    @abstractmethod
    async def direct_reel(
        self,
        clips: list[ClipManifest],
        audio: AudioBeatMap,
        vibe: str,
        target_duration: int,
        *,
        audio_start_sec: float | None = None,
        template_id: str | None = None,
        brand_id: str | None = None,
        avoid_clip_hashes: list[str] | None = None,
        viral_cut: bool = False,
    ) -> EditDecisionList:
        """Generate a beat-aligned, validated EditDecisionList."""

    @abstractmethod
    async def analyze_reference_reel(
        self,
        asset: ReferenceAsset,
        frames: list[Path],
    ) -> ReferenceStyleProfile:
        """Analyze extracted frames and metadata from a reference reel to build a style profile."""

    @abstractmethod
    async def direct_reference_reel(
        self,
        profile: ReferenceStyleProfile,
        assignments: list[ShotAssignment],
        clips: list[ClipManifest],
        audio: AudioBeatMap | None,
        objective: str,
        target_duration: int,
        *,
        brand_id: str | None = None,
        opening_text: str | None = None,
        closing_message: str | None = None,
    ) -> EditDecisionList:
        """Generate a beat-aligned, validated EditDecisionList based on a reference style."""
