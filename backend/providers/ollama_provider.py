"""Local Ollama provider using httpx and FFmpeg-extracted keyframes."""

from __future__ import annotations

import asyncio
import base64
import json
import re
import tempfile
from pathlib import Path
from typing import Any

import httpx
from pydantic import ValidationError

from backend.ai_activity import get_ai_activity_tracker
from backend.audio_offline import analyze_audio_offline
from backend.brand_loader import format_brand_context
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
    ReferenceStyleProfile,
    ReferenceAsset,
)
from backend.services.edl_service import reconcile_edl_draft, resolve_creative_direction


def _activity(**kwargs) -> None:
    try:
        get_ai_activity_tracker().update(**kwargs)
    except Exception:
        pass


def _extract_json_text(raw: str) -> str:
    """Strip markdown code fences if a local model wraps JSON output."""
    cleaned = raw.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if fence_match:
        return fence_match.group(1).strip()
    return cleaned


# Warm window for sequential same-pass calls (e.g. Analyze-all). Cross-pass swaps use unload.
PASS_KEEP_ALIVE = "5m"


def _model_is_installed(requested: str, installed: list[str]) -> bool:
    if requested in installed:
        return True
    if ":" not in requested and f"{requested}:latest" in installed:
        return True
    base = requested.split(":", 1)[0]
    return any(m == requested or (":" not in requested and m.split(":", 1)[0] == base) for m in installed)


def _models_match(a: str, b: str) -> bool:
    """True when two Ollama model tags refer to the same installed weight."""
    if a == b:
        return True
    a_base, _, a_tag = a.partition(":")
    b_base, _, b_tag = b.partition(":")
    if a_base != b_base:
        return False
    a_tag = a_tag or "latest"
    b_tag = b_tag or "latest"
    return a_tag == b_tag


def _format_ollama_http_error(exc: httpx.HTTPStatusError) -> str:
    """Turn Cloudflare HTML timeouts into an actionable message."""
    status = exc.response.status_code
    body = (exc.response.text or "").strip()
    looks_like_cf = "<!DOCTYPE html>" in body[:80] or "cloudflare" in body[:400].lower()
    if status == 524 or (status in {502, 504} and looks_like_cf):
        return (
            f"Ollama tunnel timed out (HTTP {status}). Cloudflare free tunnels cut "
            "idle/long origins around ~100s — vision prompts on Colab often exceed that. "
            "Retry with fewer clips (1–2 at a time), wait for the Colab cell to finish, "
            "or refresh the trycloudflare URL and restart the API."
        )
    snippet = body[:300] if body else "(empty body)"
    return f"Ollama returned HTTP {status}: {snippet}"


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

        vision = self.settings.ollama_vision_model
        text = self.settings.ollama_text_model
        if _models_match(vision, text):
            msg = f"Ollama pass model ready ({vision}; one resident at a time)"
        else:
            msg = (
                f"Ollama pass models ready (vision={vision}, text={text}; "
                "one resident at a time)"
            )
        return ProviderHealth(
            provider="ollama",
            available=True,
            configured=True,
            message=msg,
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

    async def _list_loaded_models(self) -> list[str]:
        """Return model names currently resident per Ollama /api/ps (best-effort)."""
        base_url = self.settings.ollama_base_url.rstrip("/")
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.get(f"{base_url}/api/ps")
                resp.raise_for_status()
                data = resp.json()
        except Exception:
            return []
        models = data.get("models") or []
        names: list[str] = []
        for entry in models:
            if not isinstance(entry, dict):
                continue
            name = entry.get("name") or entry.get("model")
            if name:
                names.append(str(name))
        return names

    async def _unload_model(self, model_name: str) -> None:
        """Immediately free VRAM for a loaded model (Ollama keep_alive: 0)."""
        base_url = self.settings.ollama_base_url.rstrip("/")
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                await client.post(
                    f"{base_url}/api/generate",
                    json={"model": model_name, "keep_alive": 0, "prompt": ""},
                )
        except Exception:
            # Best-effort: next load may still queue until Ollama evicts idle weights.
            pass

    async def _ensure_only(self, model_name: str) -> None:
        """Unload any resident models that are not the upcoming pass target."""
        loaded = await self._list_loaded_models()
        others = [m for m in loaded if not _models_match(m, model_name)]
        if not others:
            return
        _activity(
            phase="unload",
            message=f"Unloading {', '.join(others)} so {model_name} can occupy VRAM…",
            progress_pct=18,
            model=model_name,
        )
        for other in others:
            await self._unload_model(other)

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
        vision_model = self.settings.ollama_vision_model
        await self._require_model(vision_model)
        # Evict a leftover text (or other) pass model before vision; keep vision warm across Analyze-all.
        await self._ensure_only(vision_model)
        base_url = self.settings.ollama_base_url.rstrip("/")

        # Cloudflare free tunnels ~100s; multi-frame VL prompts often 524 before Ollama finishes.
        tunnel_mode = "trycloudflare.com" in base_url.lower() or "cloudflare" in base_url.lower()
        max_frames = 1 if tunnel_mode else 3

        _activity(
            phase="keyframes",
            message=f"Extracting keyframes for Ollama ({vision_model})…",
            progress_pct=25,
            model=vision_model,
        )
        with tempfile.TemporaryDirectory(prefix="rrf_keyframes_") as tmp_dir:
            frames = await asyncio.to_thread(
                extract_keyframes,
                video_path,
                Path(tmp_dir),
                duration_sec,
                self.settings,
                media_type == "image",
                max_frames,
            )
            images_b64 = [base64.b64encode(frame.read_bytes()).decode("ascii") for frame in frames]

        frame_hint = (
            "1 mid-clip keyframe"
            if len(images_b64) == 1
            else f"{len(images_b64)} keyframes (beginning/middle/end)"
        )
        prompt = (
            f"You are analyzing {frame_hint} from a hospitality/resort B-roll video clip.\n"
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
            "model": vision_model,
            "messages": [
                {
                    "role": "user",
                    "content": prompt,
                    "images": images_b64,
                }
            ],
            "stream": False,
            "format": ClipAnalysisDraft.model_json_schema(),
            # Short warm window so Analyze-all reuses vision without pinning VRAM for hours.
            "keep_alive": PASS_KEEP_ALIVE,
            "options": {"temperature": 0.2, "num_predict": 400},
        }

        try:
            _activity(
                phase="vision",
                message=f"Running Ollama vision ({vision_model}, {len(images_b64)} frame(s))…",
                progress_pct=55,
            )
            async with httpx.AsyncClient(timeout=float(self.settings.ollama_timeout_sec)) as client:
                resp = await client.post(f"{base_url}/api/chat", json=payload)
                resp.raise_for_status()
                body = resp.json()
            self.cache_store.record_usage(ollama_requests=1)
            _activity(
                phase="done",
                message=f"Ollama vision finished ({vision_model})",
                progress_pct=90,
            )
        except httpx.TimeoutException as exc:
            raise ProviderError(
                "ollama",
                f"Ollama vision request timed out after {self.settings.ollama_timeout_sec}s while loading/running {vision_model}.",
                status_code=504,
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise ProviderError(
                "ollama",
                _format_ollama_http_error(exc),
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
            model=vision_model,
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

    async def analyze_reference_reel(
        self,
        asset: ReferenceAsset,
        frames: list[Path],
    ) -> ReferenceStyleProfile:
        # Check vision model first
        health = await self.health_check()
        if not health.available or self.settings.ollama_vision_model not in health.models:
            raise ProviderError("ollama", f"Vision model '{self.settings.ollama_vision_model}' not available.")
            
        images_b64 = []
        for f in frames[:10]: # Keep Ollama bounded strictly
            images_b64.append(base64.b64encode(f.read_bytes()).decode("utf-8"))

        prompt = f"""
        Analyze these sequential frames from a reference video.
        Title: {asset.original_filename}
        Duration: {asset.duration_seconds}s
        Resolution: {asset.width}x{asset.height}
        
        Based on these frames and their scene boundaries, output a detailed, structured JSON profile.
        Identify the core creative direction (mood, energy, visual style, hook type, ending type, and story structure).
        For pacing, estimate the cut density.
        For each major shot you can identify in the sequence, give it a shot type, visual description, editorial role, and expected transitions.
        Do not invent specifics you cannot see.
        """
        
        payload = {
            "model": self.settings.ollama_vision_model,
            "messages": [
                {
                    "role": "user",
                    "content": prompt,
                    "images": images_b64
                }
            ],
            "format": ReferenceStyleProfile.model_json_schema(),
            "stream": False,
            "options": {"temperature": 0.4}
        }
        
        try:
            async with httpx.AsyncClient(timeout=self.settings.ollama_timeout_sec) as client:
                resp = await client.post(f"{self.settings.ollama_base_url}/api/chat", json=payload)
                resp.raise_for_status()
                data = resp.json()
                
            raw_content = data.get("message", {}).get("content", "")
            if not raw_content:
                raise ProviderError("ollama", "Empty analysis response")
                
            profile = ReferenceStyleProfile.model_validate_json(raw_content)
            
            # Ensure the profile IDs are linked safely
            profile.reference_id = asset.reference_id
            if not profile.profile_id or profile.profile_id == "string":
                import uuid
                profile.profile_id = f"prof_{uuid.uuid4().hex[:16]}"
                
            return profile
            
        except httpx.HTTPError as e:
            raise ProviderError("ollama", f"Network error during reference analysis: {e}")
        except ValidationError as e:
            raise ProviderError("ollama", f"Invalid profile schema from Ollama: {e}")
        except Exception as e:
            raise ProviderError("ollama", f"Failed to analyze reference reel: {e}")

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
        avoid_clip_hashes: list[str] | None = None,
        viral_cut: bool = False,
    ) -> EditDecisionList:
        del template_id
        text_model = self.settings.ollama_text_model
        await self._require_model(text_model)
        # Swap off vision (or any other) weight before the EDL pass.
        await self._ensure_only(text_model)
        base_url = self.settings.ollama_base_url.rstrip("/")
        norm_vibe, vibe_cfg, brand = resolve_creative_direction(
            vibe, brand_id=brand_id, settings=self.settings, viral_cut=viral_cut
        )
        brand_section = format_brand_context(brand)
        avoid_set = {h for h in (avoid_clip_hashes or []) if h}

        usage_index = self.cache_store.get_media_usage()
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
                "times_rendered": usage_index.clips.get(c.clip_hash).times_rendered
                if c.clip_hash in usage_index.clips
                else 0,
                "times_planned": usage_index.clips.get(c.clip_hash).times_planned
                if c.clip_hash in usage_index.clips
                else 0,
                "on_current_timeline": c.clip_hash in avoid_set,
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
            f"1. Total duration ~{target_duration}s (overlap ~0.25s on fade/fadeblack; ~0.35s on slide/wipe/circleopen).\n"
            "2. Align segment lengths with candidate_cut_timestamps where available.\n"
            "3. Respect each clip duration_sec: 0 <= trim_start < trim_end <= duration_sec; prefer best_segment window.\n"
            "4. Never open with a low hook_score clip. No consecutive duplicate clip_hash if alternatives exist. "
            "Prefer lower times_rendered / times_planned when clips are equally suitable "
            "(rotate inventory across reels). Strongly prefer on_current_timeline=false so regenerates swap media.\n"
            "5. Stay factual to visual_summary; never invent amenities or dishes.\n"
            "6. overlay_text: 2-5 word social/hospitality hooks grounded in visual_summary "
            "(examples: 'POV: Hidden escape', 'Slow down here', 'Golden light', 'Save this spot'). "
            "Empty string on rapid filler cuts. NEVER use scene_tag/mood words alone "
            "(dining, cozy, architecture, spa, room, serene, etc.).\n"
            "7. Transitions: cut | fade | fadeblack | zoom_in | zoom_out | slide | wipe | circleopen — "
            "first segment MUST be cut; zoom_in/zoom_out for punch; fadeblack/circleopen for peak/mood.\n"
            "8. vfx per segment: none | flash | warm_grade. Use flash sparingly on drop/hit hard cuts; "
            "warm_grade on hospitality amenity/proof beats; default none.\n"
            "9. hook_caption: scroll-stopping phrase (4+ words), not a single tag. "
            "social_post_caption and hashtags: hospitality-native and factual.\n"
        )

        payload = {
            "model": text_model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "format": EDLDraft.model_json_schema(),
            "keep_alive": PASS_KEEP_ALIVE,
            "options": {"temperature": 0.35, "num_predict": 1200},
        }

        try:
            _activity(
                phase="edl",
                message=f"Ollama directing reel ({text_model}, {len(clips)} clips)…",
                progress_pct=45,
                model=text_model,
            )
            try:
                async with httpx.AsyncClient(timeout=float(self.settings.ollama_timeout_sec)) as client:
                    resp = await client.post(f"{base_url}/api/chat", json=payload)
                    resp.raise_for_status()
                    body = resp.json()
                self.cache_store.record_usage(ollama_requests=1)
                _activity(phase="reconcile", message="Ollama EDL draft ready · reconciling…", progress_pct=85)
            except httpx.TimeoutException as exc:
                raise ProviderError(
                    "ollama",
                    f"Ollama EDL generation timed out after {self.settings.ollama_timeout_sec}s.",
                    status_code=504,
                ) from exc
            except httpx.HTTPStatusError as exc:
                raise ProviderError(
                    "ollama",
                    _format_ollama_http_error(exc),
                    status_code=502,
                ) from exc
            except httpx.RequestError as exc:
                raise ProviderError("ollama", f"Ollama request error: {exc}", status_code=503) from exc

            raw_content = str(body.get("message", {}).get("content", ""))
            try:
                draft = EDLDraft.model_validate_json(_extract_json_text(raw_content))
            except (ValidationError, json.JSONDecodeError) as exc:
                raise ProviderError(
                    "ollama",
                    f"Ollama text model returned invalid EDL JSON: {exc}",
                    status_code=502,
                ) from exc

            from backend.services.edit_craft import attach_viral_sfx

            edl = reconcile_edl_draft(
                draft,
                clips=clips,
                audio=audio,
                vibe=norm_vibe,
                target_duration=target_duration,
                provider="ollama",
                model=text_model,
                settings=self.settings,
                brand_id=brand_id,
                avoid_clip_hashes=list(avoid_set),
                audio_start_sec=audio_start_sec,
            )
            return attach_viral_sfx(
                edl,
                pacing=str(vibe_cfg.get("pacing") or "medium_cinematic"),
                viral_cut=viral_cut or bool(vibe_cfg.get("viral_cut")),
                drop_timestamp=audio.drop_timestamp,
                audio_start_sec=float(audio_start_sec or 0.0),
            )
        finally:
            # Free the EDL pass model so the next vision batch can claim VRAM.
            _activity(
                phase="unload",
                message=f"Unloading EDL model ({text_model})…",
                progress_pct=95,
                model=text_model,
            )
            await self._unload_model(text_model)

    async def direct_reference_reel(
        self,
        profile: ReferenceStyleProfile,
        assignments: list[Any],
        clips: list[ClipManifest],
        audio: AudioBeatMap | None,
        objective: str,
        target_duration: int,
        *,
        brand_id: str | None = None,
        opening_text: str | None = None,
        closing_message: str | None = None,
    ) -> EditDecisionList:
        # Shared deterministic builder until an Ollama-native reference EDL prompt ships.
        from backend.services.reference_edl_builder import build_offline_reference_edl

        return build_offline_reference_edl(
            profile=profile,
            assignments=assignments,
            clips=clips,
            audio=audio,
            objective=objective,
            target_duration=target_duration,
            brand_id=brand_id,
            opening_text=opening_text,
            closing_message=closing_message,
            provider="ollama",
            model=self.settings.ollama_text_model,
            settings=self.settings,
        )
