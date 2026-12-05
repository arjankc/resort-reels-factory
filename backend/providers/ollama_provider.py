"""Local Ollama provider using httpx and FFmpeg-extracted keyframes."""

from __future__ import annotations

import asyncio
import base64
import json
import re
import tempfile
from pathlib import Path

import httpx
from pydantic import ValidationError

from backend.audio_offline import analyze_audio_offline
from backend.cache_store import CacheStore
from backend.config import Settings, get_settings
from backend.media_utils import extract_keyframes
from backend.providers.base import AIProvider, ProviderError, ProviderHealth
from backend.schemas import (
    AudioBeatMap,
    ClipAnalysisDraft,
    ClipManifest,
    EDLDraft,
    EditDecisionList,
    MediaType,
    utc_now,
)
from backend.brand_loader import format_brand_context
from backend.services.edl_service import reconcile_edl_draft, resolve_creative_direction


def _extract_json_text(raw: str) -> str:
    """Strip markdown code fences if a local model wraps JSON output."""
    cleaned = raw.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if fence_match:
        return fence_match.group(1).strip()
    return cleaned


def _model_is_installed(requested: str, installed: list[str]) -> bool:
    if requested in installed:
        return True
    if ":" not in requested and f"{requested}:latest" in installed:
        return True
    base = requested.split(":", 1)[0]
    return any(m == requested or (":" not in requested and m.split(":", 1)[0] == base) for m in installed)


class OllamaProvider(AIProvider):
    """Local Ollama inference provider (zero cloud calls)."""

    provider_id = "ollama"

    def __init__(
        self,
        settings: Settings | None = None,
        cache_store: CacheStore | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.cache_store = cache_store or CacheStore(self.settings)

    async def health_check(self) -> ProviderHealth:
        base_url = self.settings.ollama_base_url.rstrip("/")
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.get(f"{base_url}/api/tags")
                resp.raise_for_status()
                data = resp.json()
        except httpx.ConnectError:
            return ProviderHealth(
                provider="ollama",
                available=False,
                configured=True,
                message=f"Ollama server is not reachable at {base_url}. Start it with 'ollama serve'.",
                models=[],
            )
        except httpx.TimeoutException:
            return ProviderHealth(
                provider="ollama",
                available=False,
                configured=True,
                message=f"Timed out connecting to Ollama at {base_url}.",
                models=[],
            )
        except Exception as exc:
            return ProviderHealth(
                provider="ollama",
                available=False,
                configured=True,
                message=f"Ollama connection check failed: {exc}",
                models=[],
            )

        installed = [str(m.get("name", "")) for m in data.get("models", []) if m.get("name")]
        missing = []
        if not _model_is_installed(self.settings.ollama_vision_model, installed):
            missing.append(self.settings.ollama_vision_model)
        if not _model_is_installed(self.settings.ollama_text_model, installed):
            missing.append(self.settings.ollama_text_model)

        if missing:
            pull_cmds = " && ".join(f"ollama pull {m}" for m in missing)
            return ProviderHealth(
                provider="ollama",
                available=False,
                configured=True,
                message=f"Ollama is running, but missing configured model(s): {', '.join(missing)}. Run: {pull_cmds}",
                models=installed,
                details={"missing_models": missing},
            )

        return ProviderHealth(
            provider="ollama",
            available=True,
            configured=True,
            message=f"Ollama ready (vision={self.settings.ollama_vision_model}, text={self.settings.ollama_text_model})",
            models=installed,
        )

    async def _require_model(self, model_name: str) -> None:
        health = await self.health_check()
        if not health.models and not health.available:
            raise ProviderError("ollama", health.message, status_code=503)
        if not _model_is_installed(model_name, health.models):
            raise ProviderError(
                "ollama",
                f"Required Ollama model '{model_name}' is not installed. Run: ollama pull {model_name}",
                status_code=503,
            )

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
        await self._require_model(self.settings.ollama_vision_model)
        base_url = self.settings.ollama_base_url.rstrip("/")

        with tempfile.TemporaryDirectory(prefix="rrf_keyframes_") as tmp_dir:
            frames = await asyncio.to_thread(
                extract_keyframes,
                video_path,
                Path(tmp_dir),
                duration_sec,
                self.settings,
                media_type == "image",
            )
            images_b64 = [base64.b64encode(frame.read_bytes()).decode("ascii") for frame in frames]

        prompt = (
            "You are analyzing 3 keyframes (beginning, middle, end) from a hospitality/resort B-roll video clip.\n"
            f"Clip duration is {duration_sec:.2f} seconds.\n"
            "Respond ONLY with valid JSON matching the requested schema:\n"
            "- scene_tag: one of pool, mountain_view, dining, food, room_view, bonfire, nature, architecture, spa, activity, people, sunset, other "
            "(routing label only — pick the closest match)\n"
            "- mood: 3-8 word atmosphere phrase combining lighting + energy + place feel "
            "(e.g. 'warm dusk courtyard under string lights'). NEVER a single word like serene/cozy/calm.\n"
            "- camera_motion: one of static, pan, tilt, tracking, handheld, drone, zoom, unknown\n"
            "- hook_score: integer 1..10 for opening/retention power "
            "(faces, motion, contrast, wow scenery, food close-ups score higher; flat empty rooms lower)\n"
            f"- best_segment_start: float >= 0 and < best_segment_end <= {duration_sec:.2f} "
            "(prefer the punchiest 1.5-3.5s window)\n"
            "- text_safe_zone: top, center, or bottom (clean negative space for overlays)\n"
            "- visual_summary: 2-3 factual sentences (aim 120-320 chars) covering "
            "(1) primary subject and materials, (2) setting and light, "
            "(3) people/activity or camera motion if visible. "
            "Never invent amenities, dish names, or locations not clearly visible.\n"
        )

        payload = {
            "model": self.settings.ollama_vision_model,
            "messages": [
                {
                    "role": "user",
                    "content": prompt,
                    "images": images_b64,
                }
            ],
            "stream": False,
            "format": ClipAnalysisDraft.model_json_schema(),
            "options": {"temperature": 0.2},
        }

        try:
            async with httpx.AsyncClient(timeout=float(self.settings.ollama_timeout_sec)) as client:
                resp = await client.post(f"{base_url}/api/chat", json=payload)
                resp.raise_for_status()
                body = resp.json()
            self.cache_store.record_usage(ollama_requests=1)
        except httpx.TimeoutException as exc:
            raise ProviderError(
                "ollama",
                f"Ollama vision request timed out after {self.settings.ollama_timeout_sec}s while loading/running {self.settings.ollama_vision_model}.",
                status_code=504,
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise ProviderError(
                "ollama",
                f"Ollama returned HTTP {exc.response.status_code}: {exc.response.text[:300]}",
                status_code=502,
            ) from exc
        except httpx.RequestError as exc:
            raise ProviderError("ollama", f"Ollama request error: {exc}", status_code=503) from exc

        raw_content = str(body.get("message", {}).get("content", ""))
        try:
            draft = ClipAnalysisDraft.model_validate_json(_extract_json_text(raw_content))
        except (ValidationError, json.JSONDecodeError) as exc:
            raise ProviderError("ollama", f"Ollama vision model returned invalid schema JSON: {exc}", status_code=502) from exc

        start = round(max(0.0, min(draft.best_segment_start, max(0.0, duration_sec - 0.5))), 3)
        end = round(min(duration_sec, max(start + 0.5, draft.best_segment_end)), 3)
        if end <= start:
            start = 0.0
            end = round(duration_sec, 3)

        return ClipManifest(
            clip_hash=clip_hash,
            filename=filename,
            duration_sec=duration_sec,
            media_type=media_type,
            scene_tag=draft.scene_tag,
            mood=draft.mood.strip(),
            camera_motion=draft.camera_motion,
            hook_score=draft.hook_score,
            best_segment_start=start,
            best_segment_end=end,
            text_safe_zone=draft.text_safe_zone,
            visual_summary=draft.visual_summary.strip(),
            analyzed=True,
            manually_tagged=False,
            width=width,
            height=height,
            fps=fps,
            schema_version=self.settings.cache_schema_version,
            analysis_version=self.settings.analysis_version,
            provider="ollama",
            model=self.settings.ollama_vision_model,
            created_at=utc_now(),
        )

    async def analyze_audio(
        self,
        audio_path: Path,
        audio_hash: str,
        filename: str,
    ) -> AudioBeatMap:
        return await asyncio.to_thread(
            analyze_audio_offline,
            audio_path,
            audio_hash,
            filename,
            settings=self.settings,
            provider="ollama",
            model=None,
        )

    async def direct_reel(
        self,
        clips: list[ClipManifest],
        audio: AudioBeatMap,
        vibe: str,
        target_duration: int,
        *,
        template_id: str | None = None,
        brand_id: str | None = None,
        audio_start_sec: float | None = None,
    ) -> EditDecisionList:
        del audio_start_sec  # reserved for future timeline offsets
        await self._require_model(self.settings.ollama_text_model)
        base_url = self.settings.ollama_base_url.rstrip("/")
        norm_vibe, vibe_cfg, brand = resolve_creative_direction(
            vibe, brand_id=brand_id, settings=self.settings
        )
        brand_section = format_brand_context(brand)

        clips_payload = [
            {
                "clip_hash": c.clip_hash,
                "filename": c.filename,
                "duration_sec": c.duration_sec,
                "scene_tag": c.scene_tag,
                "mood": c.mood,
                "hook_score": c.hook_score,
                "best_segment_start": c.best_segment_start,
                "best_segment_end": c.best_segment_end,
                "text_safe_zone": c.text_safe_zone,
                "visual_summary": c.visual_summary,
            }
            for c in clips
        ]
        cuts_in_window = [round(c, 2) for c in audio.cut_timestamps if c <= target_duration + 0.5]

        prompt = (
            f"You are an expert short-form hospitality editor making a VIRAL {target_duration}s 9:16 Reel.\n"
            f"Selected Vibe: {norm_vibe}\n"
            f"Creative Direction: {vibe_cfg['guidance']}\n"
            f"{brand_section}"
            f"Audio Track: bpm={audio.bpm}, mood={audio.mood}, drop_timestamp={audio.drop_timestamp}, "
            f"candidate_cut_timestamps={cuts_in_window}\n\n"
            f"Available Clips (use exact clip_hash values):\n{json.dumps(clips_payload, indent=2)}\n\n"
            "scene_tag and mood are INTERNAL routing labels only — never copy them into overlay_text, "
            "hook_caption, or social_post_caption.\n\n"
            "Story structure (required):\n"
            "A. HOOK (first 1.5-2.5s): highest hook_score clip, transition=cut, punchy overlay (2-5 words).\n"
            "B. PROOF: 2-4 amenity/atmosphere beats aligned to cut timestamps; vary transitions.\n"
            "C. DROP/PEAK: strongest emotional or scenic beat near drop_timestamp when available.\n"
            "D. CTA close: short invitation overlay (e.g. 'SAVE THIS SPOT') — factual, no fake offers.\n\n"
            "Constraints:\n"
            f"1. Total duration ~{target_duration}s (overlap ~0.25s on fade; ~0.35s on slide/wipe).\n"
            "2. Align segment lengths with candidate_cut_timestamps where available.\n"
            "3. Respect each clip duration_sec: 0 <= trim_start < trim_end <= duration_sec; prefer best_segment window.\n"
            "4. Never open with a low hook_score clip. No consecutive duplicate clip_hash if alternatives exist.\n"
            "5. Stay factual to visual_summary; never invent amenities or dishes.\n"
            "6. overlay_text: 2-5 word social/hospitality hooks grounded in visual_summary "
            "(examples: 'POV: Hidden escape', 'Slow down here', 'Golden light', 'Save this spot'). "
            "Empty string on rapid filler cuts. NEVER use scene_tag/mood words alone "
            "(dining, cozy, architecture, spa, room, serene, etc.).\n"
            "7. Transitions: cut | fade | zoom_in | slide | wipe — first segment MUST be cut.\n"
            "8. hook_caption: scroll-stopping phrase (4+ words), not a single tag. "
            "social_post_caption and hashtags: hospitality-native and factual.\n"
        )

        payload = {
            "model": self.settings.ollama_text_model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "format": EDLDraft.model_json_schema(),
            "options": {"temperature": 0.35},
        }

        try:
            async with httpx.AsyncClient(timeout=float(self.settings.ollama_timeout_sec)) as client:
                resp = await client.post(f"{base_url}/api/chat", json=payload)
                resp.raise_for_status()
                body = resp.json()
            self.cache_store.record_usage(ollama_requests=1)
        except httpx.TimeoutException as exc:
            raise ProviderError(
                "ollama",
                f"Ollama EDL generation timed out after {self.settings.ollama_timeout_sec}s.",
                status_code=504,
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise ProviderError(
                "ollama",
                f"Ollama returned HTTP {exc.response.status_code}: {exc.response.text[:300]}",
                status_code=502,
            ) from exc
        except httpx.RequestError as exc:
            raise ProviderError("ollama", f"Ollama request error: {exc}", status_code=503) from exc

        raw_content = str(body.get("message", {}).get("content", ""))
        try:
            draft = EDLDraft.model_validate_json(_extract_json_text(raw_content))
        except (ValidationError, json.JSONDecodeError) as exc:
            raise ProviderError("ollama", f"Ollama text model returned invalid EDL JSON: {exc}", status_code=502) from exc

        return reconcile_edl_draft(
            draft,
            clips=clips,
            audio=audio,
            vibe=norm_vibe,
            target_duration=target_duration,
            provider="ollama",
            model=self.settings.ollama_text_model,
            settings=self.settings,
            brand_id=brand_id,
        )
