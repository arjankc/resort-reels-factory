"""Content-addressed cache store and atomic JSON persistence."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Literal, TypeVar

from pydantic import BaseModel, ValidationError

from backend.config import Settings, get_settings
from backend.schemas import (
    AudioBeatMap,
    ClipManifest,
    EditDecisionList,
    LibraryAudioEntry,
    LibraryClipEntry,
    LibraryIndex,
    MediaUsageEntry,
    MediaUsageIndex,
    ReferenceStyleProfile,
    UsageStats,
    utc_now,
)

logger = logging.getLogger(__name__)

TModel = TypeVar("TModel", bound=BaseModel)

SAFE_HASH_RE = re.compile(r"^[a-f0-9]{64}$")
SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def validate_sha256(value: str) -> str:
    """Validate that a string is a lowercase 64-character SHA-256 hex digest."""
    if not SAFE_HASH_RE.match(value):
        raise ValueError(f"Invalid SHA-256 identifier: {value!r}")
    return value


def validate_safe_id(value: str) -> str:
    """Validate an internal identifier (EDL ID, job ID) against path traversal."""
    if not SAFE_ID_RE.match(value):
        raise ValueError(f"Invalid identifier: {value!r}")
    return value


def compute_sha256_file(file_path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Compute SHA-256 incrementally without loading the entire file into RAM."""
    hasher = hashlib.sha256()
    with file_path.open("rb") as fh:
        while True:
            chunk = fh.read(chunk_size)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


def atomic_write_text(dest: Path, content: str) -> None:
    """Write text atomically using a temporary file, fsync, and os.replace."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    last_exc: Exception | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=dest.parent,
            prefix=f".{dest.name}.",
            suffix=".tmp",
            delete=False,
        ) as tmp:
            tmp_path = Path(tmp.name)
            tmp.write(content)
            tmp.flush()
            os.fsync(tmp.fileno())
        # Windows can briefly deny replace while AV/indexers hold the destination.
        for attempt in range(8):
            try:
                os.replace(tmp_path, dest)
                return
            except PermissionError as exc:
                last_exc = exc
                time.sleep(0.05 * (attempt + 1))
        if last_exc is not None:
            raise last_exc
    except Exception:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise


def atomic_write_json(dest: Path, payload: Any) -> None:
    """Atomically write a JSON-serializable payload."""
    atomic_write_text(dest, json.dumps(payload, indent=2, ensure_ascii=False, default=str))


def atomic_write_model(dest: Path, model: BaseModel) -> None:
    """Validate/serialize a Pydantic model and atomically persist it as JSON."""
    payload = model.model_dump_json(indent=2)
    atomic_write_text(dest, payload)


class CacheStore:
    """Manages content-addressed clip/audio caches, templates, library index, and stats."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.settings.ensure_data_dirs()
        self._lock = threading.RLock()

    # ------------------------------------------------------------------
    # Archive helper for cache versioning
    # ------------------------------------------------------------------

    def _archive_if_present(self, cache_file: Path, prefix: str, identifier: str) -> None:
        """Preserve existing cache file in archive before replacing with a newer version."""
        if not cache_file.exists():
            return
        try:
            raw = json.loads(cache_file.read_text(encoding="utf-8"))
            sv = raw.get("schema_version", "unknown")
            av = raw.get("analysis_version", "unknown")
        except Exception:
            sv, av = "corrupt", "unknown"

        stamp = utc_now().strftime("%Y%m%dT%H%M%SZ")
        archive_name = f"{prefix}_{identifier}_s{sv}_a{av}_{stamp}.json"
        archive_dest = self.settings.cache_archive_dir / archive_name
        shutil.copy2(cache_file, archive_dest)

    # ------------------------------------------------------------------
    # Clip Manifest Cache
    # ------------------------------------------------------------------

    def clip_cache_path(self, clip_hash: str) -> Path:
        validate_sha256(clip_hash)
        return self.settings.cache_clips_dir / f"{clip_hash}.json"

    def get_cached_clip(
        self,
        clip_hash: str,
        current_filename: str | None = None,
    ) -> ClipManifest | None:
        """Return validated ClipManifest if present and version-compatible, else None."""
        path = self.clip_cache_path(clip_hash)
        if not path.exists():
            return None
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            manifest = ClipManifest.model_validate(raw)
        except (OSError, json.JSONDecodeError, ValidationError) as exc:
            logger.warning("Invalid cached clip manifest for %s: %s", clip_hash, exc)
            return None

        if (
            manifest.schema_version != self.settings.cache_schema_version
            or manifest.analysis_version != self.settings.analysis_version
        ):
            logger.info(
                "Clip cache version mismatch for %s (cached=%s/%s, current=%s/%s)",
                clip_hash,
                manifest.schema_version,
                manifest.analysis_version,
                self.settings.cache_schema_version,
                self.settings.analysis_version,
            )
            return None

        if manifest.clip_hash != clip_hash:
            logger.warning("Clip hash mismatch inside %s", path)
            return None

        if current_filename and current_filename != manifest.filename:
            manifest = manifest.model_copy(update={"filename": current_filename})
        return manifest

    def save_clip_manifest(self, manifest: ClipManifest, archive_old: bool = True) -> Path:
        """Atomically persist a validated ClipManifest."""
        dest = self.clip_cache_path(manifest.clip_hash)
        with self._lock:
            if archive_old and dest.exists():
                self._archive_if_present(dest, "clip", manifest.clip_hash)
            atomic_write_model(dest, manifest)
        return dest

    def list_cached_clips(self, scene_tag: str | None = None) -> list[ClipManifest]:
        """Reconstruct all valid current-version ClipManifests from disk."""
        index = self.get_library_index()
        results: list[ClipManifest] = []
        for path in sorted(self.settings.cache_clips_dir.glob("*.json")):
            clip_hash = path.stem
            if not SAFE_HASH_RE.match(clip_hash):
                continue
            entry = index.clips.get(clip_hash)
            filename = entry.latest_filename if entry else None
            manifest = self.get_cached_clip(clip_hash, current_filename=filename)
            if manifest is None:
                continue
            if scene_tag and manifest.scene_tag.lower() != scene_tag.lower():
                continue
            results.append(manifest)
        results.sort(key=lambda m: m.created_at, reverse=True)
        return results

    # ------------------------------------------------------------------
    # Audio BeatMap Cache
    # ------------------------------------------------------------------

    def audio_cache_path(self, audio_hash: str) -> Path:
        validate_sha256(audio_hash)
        return self.settings.cache_audio_dir / f"{audio_hash}.json"

    def get_cached_audio(
        self,
        audio_hash: str,
        current_filename: str | None = None,
    ) -> AudioBeatMap | None:
        """Return validated AudioBeatMap if present and version-compatible, else None."""
        path = self.audio_cache_path(audio_hash)
        if not path.exists():
            return None
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            beat_map = AudioBeatMap.model_validate(raw)
        except (OSError, json.JSONDecodeError, ValidationError) as exc:
            logger.warning("Invalid cached audio beat map for %s: %s", audio_hash, exc)
            return None

        if (
            beat_map.schema_version != self.settings.cache_schema_version
            or beat_map.analysis_version != self.settings.analysis_version
        ):
            logger.info("Audio cache version mismatch for %s", audio_hash)
            return None

        if beat_map.audio_hash != audio_hash:
            logger.warning("Audio hash mismatch inside %s", path)
            return None

        if current_filename and current_filename != beat_map.filename:
            beat_map = beat_map.model_copy(update={"filename": current_filename})
        return beat_map

    def save_audio_beat_map(self, beat_map: AudioBeatMap, archive_old: bool = True) -> Path:
        """Atomically persist a validated AudioBeatMap."""
        dest = self.audio_cache_path(beat_map.audio_hash)
        with self._lock:
            if archive_old and dest.exists():
                self._archive_if_present(dest, "audio", beat_map.audio_hash)
            atomic_write_model(dest, beat_map)
        return dest

    def list_cached_audio(self) -> list[AudioBeatMap]:
        """Reconstruct all valid current-version AudioBeatMaps from disk."""
        index = self.get_library_index()
        results: list[AudioBeatMap] = []
        for path in sorted(self.settings.cache_audio_dir.glob("*.json")):
            audio_hash = path.stem
            if not SAFE_HASH_RE.match(audio_hash):
                continue
            entry = index.audio.get(audio_hash)
            filename = entry.latest_filename if entry else None
            beat_map = self.get_cached_audio(audio_hash, current_filename=filename)
            if beat_map is not None:
                results.append(beat_map)
        results.sort(key=lambda a: a.created_at, reverse=True)
        return results

    # ------------------------------------------------------------------
    # EDL Template Persistence
    # ------------------------------------------------------------------

    def template_path(self, edl_id: str) -> Path:
        validate_safe_id(edl_id)
        return self.settings.cache_templates_dir / f"{edl_id}.json"

    def save_template(self, edl: EditDecisionList) -> Path:
        """Atomically persist a validated EditDecisionList template."""
        dest = self.template_path(edl.edl_id)
        with self._lock:
            atomic_write_model(dest, edl)
        return dest

    def get_template(self, edl_id: str) -> EditDecisionList | None:
        """Load a saved EditDecisionList template by ID."""
        path = self.template_path(edl_id)
        if not path.exists():
            return None
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            return EditDecisionList.model_validate(raw)
        except (OSError, json.JSONDecodeError, ValidationError) as exc:
            logger.warning("Invalid template %s: %s", edl_id, exc)
            return None

    def list_templates(self, vibe: str | None = None) -> list[EditDecisionList]:
        """List all persisted EDL templates, optionally filtered by vibe."""
        results: list[EditDecisionList] = []
        for path in sorted(self.settings.cache_templates_dir.glob("*.json")):
            edl_id = path.stem
            if not SAFE_ID_RE.match(edl_id):
                continue
            edl = self.get_template(edl_id)
            if edl is None:
                continue
            if vibe and edl.target_vibe.lower() != vibe.lower():
                continue
            results.append(edl)
        results.sort(key=lambda t: t.created_at, reverse=True)
        return results

    # ------------------------------------------------------------------
    # Library Index (filename display metadata & asset locations)
    # ------------------------------------------------------------------

    def get_library_index(self) -> LibraryIndex:
        """Load library/index.json or initialize an empty index."""
        path = self.settings.library_index_path
        with self._lock:
            if not path.exists():
                index = LibraryIndex()
                atomic_write_model(path, index)
                return index
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                return LibraryIndex.model_validate(raw)
            except (OSError, json.JSONDecodeError, ValidationError) as exc:
                logger.warning("Corrupted library index, rebuilding skeleton: %s", exc)
                index = LibraryIndex()
                atomic_write_model(path, index)
                return index

    def upsert_clip_entry(
        self,
        clip_hash: str,
        latest_filename: str,
        stored_path: str,
        thumbnail_path: str | None = None,
    ) -> LibraryClipEntry:
        """Update display filename & storage path for a clip hash."""
        validate_sha256(clip_hash)
        now = utc_now()
        with self._lock:
            index = self.get_library_index()
            existing = index.clips.get(clip_hash)
            entry = LibraryClipEntry(
                clip_hash=clip_hash,
                latest_filename=latest_filename,
                stored_path=stored_path,
                thumbnail_path=thumbnail_path or (existing.thumbnail_path if existing else None),
                uploaded_at=existing.uploaded_at if existing else now,
                last_seen_at=now,
            )
            index.clips[clip_hash] = entry
            atomic_write_model(self.settings.library_index_path, index)
            return entry

    def upsert_audio_entry(
        self,
        audio_hash: str,
        latest_filename: str,
        stored_path: str,
    ) -> LibraryAudioEntry:
        """Update display filename & storage path for an audio hash."""
        validate_sha256(audio_hash)
        now = utc_now()
        with self._lock:
            index = self.get_library_index()
            existing = index.audio.get(audio_hash)
            entry = LibraryAudioEntry(
                audio_hash=audio_hash,
                latest_filename=latest_filename,
                stored_path=stored_path,
                uploaded_at=existing.uploaded_at if existing else now,
                last_seen_at=now,
            )
            index.audio[audio_hash] = entry
            atomic_write_model(self.settings.library_index_path, index)
            return entry

    def resolve_clip_file(self, clip_hash: str) -> Path | None:
        """Safely resolve the stored clip media path from a verified SHA-256 hash."""
        validate_sha256(clip_hash)
        index = self.get_library_index()
        entry = index.clips.get(clip_hash)
        if entry:
            candidate = (self.settings.data_path / entry.stored_path).resolve()
            if self._is_within(candidate, self.settings.uploads_clips_dir.resolve()) and candidate.exists():
                return candidate
        for candidate in self.settings.uploads_clips_dir.glob(f"{clip_hash}.*"):
            resolved = candidate.resolve()
            if self._is_within(resolved, self.settings.uploads_clips_dir.resolve()) and resolved.is_file():
                return resolved
        return self._resolve_library_asset_file(clip_hash, media_kinds={"video", "image"})

    def resolve_audio_file(self, audio_hash: str) -> Path | None:
        """Safely resolve the stored audio path from a verified SHA-256 hash."""
        validate_sha256(audio_hash)
        index = self.get_library_index()
        entry = index.audio.get(audio_hash)
        if entry:
            candidate = (self.settings.data_path / entry.stored_path).resolve()
            if self._is_within(candidate, self.settings.uploads_audio_dir.resolve()) and candidate.exists():
                return candidate
        for candidate in self.settings.uploads_audio_dir.glob(f"{audio_hash}.*"):
            resolved = candidate.resolve()
            if self._is_within(resolved, self.settings.uploads_audio_dir.resolve()) and resolved.is_file():
                return resolved
        return self._resolve_library_asset_file(audio_hash, media_kinds={"audio"})

    def _resolve_library_asset_file(self, asset_id: str, *, media_kinds: set[str]) -> Path | None:
        """Resolve an indexed library asset path under MEDIA_ALLOWED_ROOTS (no copy)."""
        asset_json = self.settings.library_assets_dir / f"{asset_id}.json"
        if not asset_json.is_file():
            return None
        try:
            raw = json.loads(asset_json.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        if str(raw.get("media_type") or "") not in media_kinds:
            return None
        allowed = [p.resolve() for p in self.settings.media_allowed_root_paths]
        for loc in raw.get("locations") or []:
            try:
                candidate = Path(str(loc.get("path") or "")).resolve()
            except OSError:
                continue
            if not candidate.is_file():
                continue
            if any(self._is_within(candidate, root) for root in allowed):
                return candidate
        return None

    def resolve_thumbnail_file(self, clip_hash: str) -> Path | None:
        """Safely resolve the generated thumbnail path for a clip hash."""
        validate_sha256(clip_hash)
        thumbs_root = self.settings.thumbnails_dir.resolve()
        candidates = [
            thumbs_root / f"{clip_hash}.jpg",
            thumbs_root / "videos" / f"{clip_hash}.jpg",
            thumbs_root / "images" / f"{clip_hash}.jpg",
            thumbs_root / "audio" / f"{clip_hash}.jpg",
        ]
        asset_json = self.settings.library_assets_dir / f"{clip_hash}.json"
        if asset_json.is_file():
            try:
                raw = json.loads(asset_json.read_text(encoding="utf-8"))
                rel = raw.get("thumbnail_path")
                if rel:
                    candidates.insert(0, (self.settings.data_path / str(rel)).resolve())
            except (OSError, json.JSONDecodeError):
                pass
        for candidate in candidates:
            resolved = candidate.resolve()
            if self._is_within(resolved, thumbs_root) and resolved.is_file():
                return resolved
        return None

    def resolve_output_file(self, edl_id: str) -> Path | None:
        """Safely resolve a rendered MP4 path from a verified EDL ID."""
        validate_safe_id(edl_id)
        candidate = (self.settings.outputs_dir / f"{edl_id}.mp4").resolve()
        if self._is_within(candidate, self.settings.outputs_dir.resolve()) and candidate.is_file():
            return candidate
        return None

    @staticmethod
    def _is_within(path: Path, parent: Path) -> bool:
        try:
            path.relative_to(parent)
            return True
        except ValueError:
            return False

    # ------------------------------------------------------------------
    # Usage & Cache Statistics
    # ------------------------------------------------------------------

    def get_usage_stats(self) -> UsageStats:
        """Load persisted usage and cache statistics."""
        path = self.settings.usage_stats_path
        with self._lock:
            if not path.exists():
                stats = UsageStats()
                atomic_write_model(path, stats)
                return stats
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                return UsageStats.model_validate(raw)
            except (OSError, json.JSONDecodeError, ValidationError):
                stats = UsageStats()
                atomic_write_model(path, stats)
                return stats

    def record_usage(
        self,
        *,
        cache_hits: int = 0,
        cache_misses: int = 0,
        gemini_model_requests: int = 0,
        gemini_file_uploads: int = 0,
        ollama_requests: int = 0,
        videos_rendered: int = 0,
    ) -> UsageStats:
        """Atomically increment persisted usage counters."""
        with self._lock:
            current = self.get_usage_stats()
            updated = current.model_copy(
                update={
                    "cache_hits": current.cache_hits + cache_hits,
                    "cache_misses": current.cache_misses + cache_misses,
                    "gemini_model_requests": current.gemini_model_requests + gemini_model_requests,
                    "gemini_file_uploads": current.gemini_file_uploads + gemini_file_uploads,
                    "ollama_requests": current.ollama_requests + ollama_requests,
                    "videos_rendered": current.videos_rendered + videos_rendered,
                }
            )
            atomic_write_model(self.settings.usage_stats_path, updated)
            return updated

    def summary_counts(self) -> dict[str, Any]:
        """Return real counts derived from persistent storage."""
        clips_count = len(self.list_cached_clips())
        audio_count = len(self.list_cached_audio())
        templates_count = len(self.list_templates())
        outputs_count = len(list(self.settings.outputs_dir.glob("*.mp4")))
        stats = self.get_usage_stats()
        media = self.get_media_usage()
        return {
            "cached_clips": clips_count,
            "cached_audio": audio_count,
            "saved_templates": templates_count,
            "rendered_outputs": outputs_count,
            "clips_with_usage": sum(1 for e in media.clips.values() if e.times_rendered or e.times_planned),
            "audio_with_usage": sum(1 for e in media.audio.values() if e.times_rendered or e.times_planned),
            **stats.model_dump(),
        }

    # ------------------------------------------------------------------
    # Per-clip / per-audio reuse tracking
    # ------------------------------------------------------------------

    def get_media_usage(self) -> MediaUsageIndex:
        """Load clip/audio reuse index (creates empty file if missing)."""
        path = self.settings.media_usage_path
        with self._lock:
            if not path.exists():
                index = MediaUsageIndex()
                atomic_write_model(path, index)
                return index
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                return MediaUsageIndex.model_validate(raw)
            except (OSError, json.JSONDecodeError, ValidationError):
                index = MediaUsageIndex()
                atomic_write_model(path, index)
                return index

    def get_clip_usage(self, clip_hash: str) -> MediaUsageEntry:
        validate_sha256(clip_hash)
        return self.get_media_usage().clips.get(clip_hash, MediaUsageEntry())

    def get_audio_usage(self, audio_hash: str) -> MediaUsageEntry:
        validate_sha256(audio_hash)
        return self.get_media_usage().audio.get(audio_hash, MediaUsageEntry())

    def record_edl_media_usage(
        self,
        edl: EditDecisionList,
        *,
        event: Literal["generate", "render"] = "render",
    ) -> MediaUsageIndex:
        """Bump usage for every unique clip (+ audio) referenced by an EDL."""
        clip_hashes = {seg.clip_hash for seg in edl.segments}
        now = utc_now()
        with self._lock:
            index = self.get_media_usage()
            clips = dict(index.clips)
            audio = dict(index.audio)

            for h in clip_hashes:
                entry = clips.get(h, MediaUsageEntry())
                updates: dict[str, Any] = {
                    "last_used_at": now,
                    "last_edl_id": edl.edl_id,
                }
                if event == "render":
                    updates["times_rendered"] = entry.times_rendered + 1
                else:
                    updates["times_planned"] = entry.times_planned + 1
                clips[h] = entry.model_copy(update=updates)

            audio_entry = audio.get(edl.audio_hash, MediaUsageEntry())
            audio_updates: dict[str, Any] = {
                "last_used_at": now,
                "last_edl_id": edl.edl_id,
            }
            if event == "render":
                audio_updates["times_rendered"] = audio_entry.times_rendered + 1
            else:
                audio_updates["times_planned"] = audio_entry.times_planned + 1
            audio[edl.audio_hash] = audio_entry.model_copy(update=audio_updates)

            updated = MediaUsageIndex(schema_version=1, clips=clips, audio=audio)
            atomic_write_model(self.settings.media_usage_path, updated)
            return updated

    def reset_media_usage(self, *, clip_hashes: list[str] | None = None) -> MediaUsageIndex:
        """Clear all usage, or only the given clip hashes."""
        with self._lock:
            if clip_hashes is None:
                updated = MediaUsageIndex()
            else:
                index = self.get_media_usage()
                clips = dict(index.clips)
                for h in clip_hashes:
                    clips.pop(h, None)
                updated = index.model_copy(update={"clips": clips})
            atomic_write_model(self.settings.media_usage_path, updated)
            return updated

    # -----------------------------------------------------------------------
    # Reference Style Profiles
    # -----------------------------------------------------------------------

    def reference_profile_path(self, profile_id: str) -> Path:
        validate_safe_id(profile_id)
        return self.settings.references_dir / f"{profile_id}.json"

    def get_reference_profile(self, profile_id: str) -> ReferenceStyleProfile | None:
        path = self.reference_profile_path(profile_id)
        if not path.exists():
            return None
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            return ReferenceStyleProfile.model_validate(raw)
        except (OSError, json.JSONDecodeError, ValidationError) as exc:
            logger.warning("Failed to load reference profile %s: %s", profile_id, exc)
            return None

    def save_reference_profile(self, profile: ReferenceStyleProfile) -> Path:
        dest = self.reference_profile_path(profile.profile_id)
        atomic_write_model(dest, profile)
        return dest

    def list_reference_profiles(self) -> list[ReferenceStyleProfile]:
        profiles: list[ReferenceStyleProfile] = []
        for path in self.settings.references_dir.glob("*.json"):
            profile = self.get_reference_profile(path.stem)
            if profile is not None:
                profiles.append(profile)
        profiles.sort(key=lambda p: p.created_at, reverse=True)
        return profiles
