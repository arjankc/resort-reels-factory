"""Gemini AI provider powered by the official google-genai SDK."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from pathlib import Path

from google import genai
from google.genai import types
from pydantic import ValidationError

from backend.audio_offline import analyze_audio_offline
from backend.cache_store import CacheStore
from backend.config import Settings, get_settings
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
from backend.services.usage_service import GeminiUsageService, extract_sdk_usage

logger = logging.getLogger(__name__)


def _state_name(file_obj: types.File) -> str:
    state = getattr(file_obj, "state", None)
    if state is None:
        return "STATE_UNSPECIFIED"
    return getattr(state, "name", str(state)).split(".")[-1]


def _gemini_friendly_schema(model_cls: type) -> dict:
    """Simplify Pydantic JSON Schema by removing numeric/length bounds that bloat Gemini CFG state space."""
    strip_keys = {"minLength", "maxLength", "minItems", "maxItems", "minimum", "maximum", "exclusiveMinimum"}

    def _clean(node):
        if isinstance(node, dict):
            return {k: _clean(v) for k, v in node.items() if k not in strip_keys}
        if isinstance(node, list):
            return [_clean(item) for item in node]
        return node

    return _clean(model_cls.model_json_schema())


class GeminiProvider(AIProvider):
    """Google Gen AI provider using Files API + structured Pydantic schemas."""

    provider_id = "gemini"

    def __init__(
        self,
        settings: Settings | None = None,
        cache_store: CacheStore | None = None,
        usage_service: GeminiUsageService | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.cache_store = cache_store or CacheStore(self.settings)
        self.usage_service = usage_service or GeminiUsageService(self.settings)

    def _require_client(self) -> genai.Client:
        api_key = self.settings.gemini_api_key.strip()
        if not api_key:
            raise ProviderError(
                "gemini",
                "GEMINI_API_KEY is not configured. Add it to .env or switch to Offline Template mode.",
                status_code=400,
            )
        return genai.Client(api_key=api_key)

    def _enforce_budget(self) -> None:
        try:
            self.usage_service.check_budget_allows_request()
        except PermissionError as exc:
            raise ProviderError("gemini", str(exc), status_code=429) from exc

    async def health_check(self) -> ProviderHealth:
        configured = bool(self.settings.gemini_api_key.strip())
        if not configured:
            return ProviderHealth(
                provider="gemini",
                available=False,
                configured=False,
                message="GEMINI_API_KEY is missing. Configure .env or switch providers.",
                models=[],
            )
        return ProviderHealth(
            provider="gemini",
            available=True,
            configured=True,
            message=f"Gemini configured ({self.settings.gemini_model})",
            models=[self.settings.gemini_model],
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
        self._enforce_budget()
        client = self._require_client()
        uploaded: types.File | None = None
        response = None
        try:
            if media_type == "image":
                import mimetypes
                mime_type = mimetypes.guess_type(str(video_path))[0] or "image/jpeg"
                with open(video_path, "rb") as f:
                    image_bytes = f.read()
                
                content_parts = [
                    types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
                    (
                        "Analyze this hospitality/resort image for short-form 9:16 video editing (Ken Burns effect).\n"
                        f"Virtual clip duration is {duration_sec:.2f} seconds.\n"
                        "Rules:\n"
                        "1. Describe ONLY what is visibly present. Never invent amenities or dish names.\n"
                        "2. Pick the closest scene_tag (routing label only).\n"
                        "3. mood: 3-8 word atmosphere phrase (lighting + energy + place feel). "
                        "Never a single word like serene/cozy/calm.\n"
                        "4. visual_summary: 2-3 factual sentences (120-320 chars) covering subject/materials, "
                        "setting/light, and people/activity if visible.\n"
                        "5. Rate hook_score 1-10 for OPENING power: faces/people, motion feel, contrast, "
                        "wow scenery, food close-ups score higher; flat empty rooms score lower.\n"
                        f"6. Choose best_segment_start >= 0 and best_segment_end <= {duration_sec:.2f} "
                        "with best_segment_end > best_segment_start (prefer a 1.5-3s punchiest crop).\n"
                        "7. Pick text_safe_zone ('top', 'center', or 'bottom') with clean negative space.\n"
                    )
                ]
                
                response = await asyncio.to_thread(
                    client.models.generate_content,
                    model=self.settings.gemini_model,
                    contents=content_parts,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_json_schema=_gemini_friendly_schema(ClipAnalysisDraft),
                        temperature=0.2,
                    ),
                )
                self.cache_store.record_usage(gemini_model_requests=1)
            else:
                uploaded = await asyncio.to_thread(client.files.upload, file=str(video_path))
                self.cache_store.record_usage(gemini_file_uploads=1)

                deadline = time.monotonic() + 120.0
                while _state_name(uploaded) in {"PROCESSING", "STATE_UNSPECIFIED"}:
                    if time.monotonic() > deadline:
                        raise ProviderError("gemini", "Timed out waiting for Gemini video processing", status_code=504)
                    await asyncio.sleep(1.5)
                    uploaded = await asyncio.to_thread(client.files.get, name=uploaded.name)

                if _state_name(uploaded) == "FAILED":
                    raise ProviderError("gemini", "Gemini rejected or failed to process the uploaded video", status_code=502)

                prompt = (
                    "Analyze this raw hospitality/resort B-roll video clip for short-form 9:16 Reels/TikTok editing.\n"
                    f"Clip duration is exactly {duration_sec:.2f} seconds.\n"
                    "Rules:\n"
                    "1. Describe ONLY what is visibly present. Never invent amenities, menu items, or locations "
                    "(e.g., do not call a pool an 'infinity pool' unless clearly visible).\n"
                    "2. Pick the closest scene_tag from the allowed enum (routing label only).\n"
                    "3. mood: 3-8 word atmosphere phrase combining lighting + energy + place feel "
                    "(e.g. 'soft morning mist over hillside decks'). NEVER a single word like serene/cozy/calm.\n"
                    "4. visual_summary: 2-3 factual sentences (120-320 chars) covering "
                    "(1) primary subject and materials, (2) setting and light, "
                    "(3) people/activity or camera motion if visible.\n"
                    "5. Rate hook_score 1-10 for FIRST-FRAME retention power: motion, faces/people, strong "
                    "contrast, unique angles, food close-ups, dramatic scenery = high; static empty rooms = low.\n"
                    f"6. Choose best_segment_start >= 0 and best_segment_end <= {duration_sec:.2f} "
                    "with best_segment_end > best_segment_start — pick the punchiest 1.5-3.5s window "
                    "(not the whole clip unless it is already short).\n"
                    "7. Pick text_safe_zone ('top', 'center', or 'bottom') where overlay text stays legible "
                    "over clean negative space (avoid busy faces/skylines when possible).\n"
                )

                response = await asyncio.to_thread(
                    client.models.generate_content,
                    model=self.settings.gemini_model,
                    contents=[uploaded, prompt],
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_json_schema=_gemini_friendly_schema(ClipAnalysisDraft),
                        temperature=0.2,
                    ),
                )
                self.cache_store.record_usage(gemini_model_requests=1)
            raw_text = response.text or ""
            if not raw_text and getattr(response, "parsed", None) is not None:
                draft = ClipAnalysisDraft.model_validate(response.parsed)
            else:
                draft = ClipAnalysisDraft.model_validate_json(raw_text)

            in_tok, out_tok, tot_tok, meta = extract_sdk_usage(response)
            self.usage_service.record_request(
                model=self.settings.gemini_model,
                request_type="clip_analysis",
                asset_hashes=[clip_hash],
                success=True,
                input_tokens=in_tok,
                output_tokens=out_tok,
                total_tokens=tot_tok,
                usage_metadata=meta,
            )

        except ProviderError as exc:
            in_tok, out_tok, tot_tok, meta = extract_sdk_usage(response)
            self.usage_service.record_request(
                model=self.settings.gemini_model,
                request_type="clip_analysis",
                asset_hashes=[clip_hash],
                success=False,
                error_message=str(exc),
                input_tokens=in_tok,
                output_tokens=out_tok,
                total_tokens=tot_tok,
                usage_metadata=meta,
            )
            raise
        except (ValidationError, json.JSONDecodeError) as exc:
            in_tok, out_tok, tot_tok, meta = extract_sdk_usage(response)
            self.usage_service.record_request(
                model=self.settings.gemini_model,
                request_type="clip_analysis",
                asset_hashes=[clip_hash],
                success=False,
                error_message=f"Invalid clip analysis JSON: {exc}",
                input_tokens=in_tok,
                output_tokens=out_tok,
                total_tokens=tot_tok,
                usage_metadata=meta,
            )
            raise ProviderError("gemini", f"Gemini returned invalid clip analysis JSON: {exc}", status_code=502) from exc
        except Exception as exc:
            in_tok, out_tok, tot_tok, meta = extract_sdk_usage(response)
            self.usage_service.record_request(
                model=self.settings.gemini_model,
                request_type="clip_analysis",
                asset_hashes=[clip_hash],
                success=False,
                error_message=str(exc),
                input_tokens=in_tok,
                output_tokens=out_tok,
                total_tokens=tot_tok,
                usage_metadata=meta,
            )
            raise ProviderError("gemini", f"Gemini clip analysis failed: {exc}", status_code=502) from exc
        finally:
            if uploaded is not None and getattr(uploaded, "name", None):
                try:
                    await asyncio.to_thread(client.files.delete, name=uploaded.name)
                except Exception as cleanup_exc:
                    logger.debug("Ignoring Gemini remote file delete failure: %s", cleanup_exc)

        start = round(max(0.0, min(draft.best_segment_start, max(0.0, duration_sec - 0.5))), 3)
        end = round(min(duration_sec, max(start + 0.5, draft.best_segment_end)), 3)
        if end > duration_sec:
            end = round(duration_sec, 3)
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
            provider="gemini",
            model=self.settings.gemini_model,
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
            provider="gemini",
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
        del audio_start_sec
        self._enforce_budget()
        client = self._require_client()
        norm_vibe, vibe_cfg, brand = resolve_creative_direction(
            vibe, brand_id=brand_id, settings=self.settings
        )
        brand_section = format_brand_context(brand)
        asset_hashes = [c.clip_hash for c in clips] + [audio.audio_hash]

        clips_payload = [
            {
                "clip_hash": c.clip_hash,
                "filename": c.filename,
                "duration_sec": c.duration_sec,
                "scene_tag": c.scene_tag,
                "mood": c.mood,
                "camera_motion": c.camera_motion,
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
            f"You are an expert short-form hospitality editor making a VIRAL {target_duration}s 9:16 Reel "
            f"(TikTok/Instagram Reels pacing).\n"
            f"Selected Vibe: {norm_vibe}\n"
            f"Creative Direction: {vibe_cfg['guidance']}\n"
            f"{brand_section}"
            f"Audio Track: bpm={audio.bpm}, mood={audio.mood}, energy={audio.energy_profile}, "
            f"drop_timestamp={audio.drop_timestamp}, candidate_cut_timestamps={cuts_in_window}\n\n"
            f"Available Clips (use exact clip_hash values):\n{json.dumps(clips_payload, indent=2)}\n\n"
            "Story structure (required):\n"
            "A. HOOK (first 1.5-2.5s): absolute highest hook_score clip, transition=cut, punchy overlay (2-5 words).\n"
            "B. PROOF: 2-4 amenity/atmosphere beats aligned to cut_timestamps; vary transitions.\n"
            "C. DROP/PEAK: strongest emotional or scenic beat near drop_timestamp when available.\n"
            "D. CTA close: short invitation overlay (e.g. 'SAVE THIS SPOT') — factual, no fake offers.\n\n"
            "Constraints:\n"
            f"1. Total duration ~{target_duration}s (overlap ~0.25s on fade; ~0.35s on slide/wipe).\n"
            "2. Align segment lengths with candidate_cut_timestamps where available.\n"
            "3. Respect each clip's duration_sec: 0 <= trim_start < trim_end <= duration_sec; "
            "prefer each clip's best_segment window.\n"
            "4. Never open with a low hook_score clip. No consecutive duplicate clip_hash if alternatives exist.\n"
            "5. Stay factual to visual_summary; never invent amenities or dishes.\n"
            "6. overlay_text: 2-5 words, high-contrast social style; empty string on rapid filler cuts; "
            "respect text_safe_zone / text_position.\n"
            "7. Transitions: cut | fade | zoom_in | slide | wipe — first segment MUST be cut; "
            "use zoom_in for punch-ins; slide/wipe for variety; avoid fade on every cut.\n"
            "8. hook_caption / social_post_caption / hashtags: scroll-stopping, hospitality-native, factual.\n"
        )

        response = None
        try:
            response = await asyncio.to_thread(
                client.models.generate_content,
                model=self.settings.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_json_schema=_gemini_friendly_schema(EDLDraft),
                    temperature=0.35,
                ),
            )
            raw_text = response.text or ""
            if not raw_text and getattr(response, "parsed", None) is not None:
                draft = EDLDraft.model_validate(response.parsed)
            else:
                draft = EDLDraft.model_validate_json(raw_text)

            in_tok, out_tok, tot_tok, meta = extract_sdk_usage(response)
            self.usage_service.record_request(
                model=self.settings.gemini_model,
                request_type="edl_generation",
                asset_hashes=asset_hashes,
                success=True,
                input_tokens=in_tok,
                output_tokens=out_tok,
                total_tokens=tot_tok,
                usage_metadata=meta,
            )
        except ProviderError as exc:
            in_tok, out_tok, tot_tok, meta = extract_sdk_usage(response)
            self.usage_service.record_request(
                model=self.settings.gemini_model,
                request_type="edl_generation",
                asset_hashes=asset_hashes,
                success=False,
                error_message=str(exc),
                input_tokens=in_tok,
                output_tokens=out_tok,
                total_tokens=tot_tok,
                usage_metadata=meta,
            )
            raise
        except (ValidationError, json.JSONDecodeError) as exc:
            in_tok, out_tok, tot_tok, meta = extract_sdk_usage(response)
            self.usage_service.record_request(
                model=self.settings.gemini_model,
                request_type="edl_generation",
                asset_hashes=asset_hashes,
                success=False,
                error_message=f"Invalid EDL JSON: {exc}",
                input_tokens=in_tok,
                output_tokens=out_tok,
                total_tokens=tot_tok,
                usage_metadata=meta,
            )
            raise ProviderError("gemini", f"Gemini returned invalid EDL JSON: {exc}", status_code=502) from exc
        except Exception as exc:
            in_tok, out_tok, tot_tok, meta = extract_sdk_usage(response)
            self.usage_service.record_request(
                model=self.settings.gemini_model,
                request_type="edl_generation",
                asset_hashes=asset_hashes,
                success=False,
                error_message=str(exc),
                input_tokens=in_tok,
                output_tokens=out_tok,
                total_tokens=tot_tok,
                usage_metadata=meta,
            )
            raise ProviderError("gemini", f"Gemini EDL generation failed: {exc}", status_code=502) from exc

        return reconcile_edl_draft(
            draft,
            clips=clips,
            audio=audio,
            vibe=norm_vibe,
            target_duration=target_duration,
            provider="gemini",
            model=self.settings.gemini_model,
            settings=self.settings,
            brand_id=brand_id,
        )
