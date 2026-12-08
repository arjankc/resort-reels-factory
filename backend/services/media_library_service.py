"""Local media library: source registration, scanning, tagging, collections (no LLM on scan)."""

from __future__ import annotations

import json
import logging
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from pydantic import ValidationError

from backend.cache_store import (
    CacheStore,
    atomic_write_json,
    atomic_write_model,
    compute_sha256_file,
    validate_sha256,
)
from backend.config import PROJECT_ROOT, Settings, get_settings
from backend.media_utils import (
    ALLOWED_AUDIO_EXTENSIONS,
    ALLOWED_IMAGE_EXTENSIONS,
    ALLOWED_VIDEO_EXTENSIONS,
    MediaValidationError,
    extract_thumbnail,
    probe_audio,
    probe_image,
    probe_video,
)
from backend.schemas import (
    AnalysisStatus,
    AudioBeatMap,
    BatchTagsRequest,
    ClipManifest,
    ClipUploadItem,
    EDITORIAL_TAGS,
    LibraryScanJob,
    LibraryStats,
    MediaAsset,
    MediaAssetLocation,
    MediaAssetUpdateRequest,
    MediaCollection,
    MediaCollectionCreateRequest,
    MediaCollectionUpdateRequest,
    MediaKind,
    MediaSource,
    MediaSourceCreateRequest,
    MediaSourceType,
    MediaSourceUpdateRequest,
    utc_now,
)

logger = logging.getLogger(__name__)

SKIP_DIR_NAMES = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    "dist",
    ".pytest_cache",
    "cache",
    "outputs",
    "jobs",
    "thumbnails",
    "tool_sandbox",
    "test-artifacts",
}

SAFE_SOURCE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,62}$")

# Video containers that may hold music tracks under audio-typed sources (e.g. TikTok exports).
AUDIO_CONTAINER_EXTENSIONS = {".mp4", ".mov", ".m4v", ".webm"}


def _ext_kind(path: Path) -> MediaKind | None:
    """Extension-only kind (videos/images/mixed sources)."""
    ext = path.suffix.lower()
    if ext in ALLOWED_VIDEO_EXTENSIONS:
        return "video"
    if ext in ALLOWED_AUDIO_EXTENSIONS:
        return "audio"
    if ext in ALLOWED_IMAGE_EXTENSIONS:
        return "image"
    return None


def _kind_for_path(path: Path, source: MediaSource) -> MediaKind | None:
    """Classify media; audio sources treat video containers with music as audio."""
    ext = path.suffix.lower()
    if source.source_type == "audio":
        if ext in ALLOWED_AUDIO_EXTENSIONS or ext in AUDIO_CONTAINER_EXTENSIONS:
            return "audio"
        if ext in ALLOWED_IMAGE_EXTENSIONS:
            return None
        return None
    return _ext_kind(path)


class MediaLibraryService:
    """Indexes approved local folders without copying bytes into uploads."""

    def __init__(
        self,
        settings: Settings | None = None,
        cache_store: CacheStore | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.cache_store = cache_store or CacheStore(self.settings)
        self._lock = threading.RLock()
        self._active_source_scans: set[str] = set()
        self.settings.ensure_data_dirs()

    # ------------------------------------------------------------------
    # Path security
    # ------------------------------------------------------------------

    def allowed_roots(self) -> list[Path]:
        return list(self.settings.media_allowed_root_paths)

    def is_path_allowed(self, path: Path) -> bool:
        try:
            resolved = path.resolve()
        except OSError:
            return False
        for root in self.allowed_roots():
            try:
                resolved.relative_to(root)
            except ValueError:
                continue
            parts = {p.lower() for p in resolved.parts}
            if parts & {n.lower() for n in SKIP_DIR_NAMES if n.startswith(".")}:
                # still allow resources under data/library/resources
                pass
            # Block known generated/system segments anywhere under path relative to project
            rel_parts = set()
            try:
                rel_parts = {p.lower() for p in resolved.relative_to(PROJECT_ROOT.resolve()).parts}
            except ValueError:
                rel_parts = {p.lower() for p in resolved.parts}
            blocked = {
                ".git",
                ".venv",
                "venv",
                "node_modules",
                "__pycache__",
                "frontend\\dist".split("\\")[-1],
            }
            if rel_parts & blocked:
                return False
            # Disallow indexing generated data dirs as *roots* content walks still skip them
            return True
        return False

    def validate_source_root(self, root_path: str | Path) -> Path:
        raw = Path(str(root_path).strip().strip('"'))
        if not raw.is_absolute():
            raw = (PROJECT_ROOT / raw).resolve()
        else:
            raw = raw.resolve()
        if not raw.exists() or not raw.is_dir():
            raise ValueError(f"Source directory does not exist or is not a directory: {raw}")
        if not self.is_path_allowed(raw):
            raise ValueError(f"Source path is outside MEDIA_ALLOWED_ROOTS or blocked: {raw}")
        # Reject generated artifact directories as sources
        try:
            rel = raw.relative_to(self.settings.data_path.resolve())
            if rel.parts and rel.parts[0] in {"cache", "outputs", "jobs", "thumbnails", "uploads"}:
                raise ValueError(f"Cannot register generated data directory as a media source: {raw}")
        except ValueError as exc:
            if "Cannot register" in str(exc):
                raise
        return raw

    # ------------------------------------------------------------------
    # Sources persistence
    # ------------------------------------------------------------------

    def _load_sources(self) -> dict[str, MediaSource]:
        path = self.settings.library_sources_path
        if not path.exists():
            return {}
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            items = raw.get("sources", raw if isinstance(raw, list) else [])
            out: dict[str, MediaSource] = {}
            for item in items:
                src = MediaSource.model_validate(item)
                out[src.source_id] = src
            return out
        except (OSError, json.JSONDecodeError, ValidationError) as exc:
            logger.warning("Failed to load sources.json: %s", exc)
            return {}

    def _save_sources(self, sources: dict[str, MediaSource]) -> None:
        payload = {
            "schema_version": 1,
            "sources": [s.model_dump(mode="json") for s in sources.values()],
        }
        atomic_write_json(self.settings.library_sources_path, payload)

    def list_sources(self) -> list[MediaSource]:
        with self._lock:
            return sorted(self._load_sources().values(), key=lambda s: s.name.lower())

    def get_source(self, source_id: str) -> MediaSource | None:
        with self._lock:
            return self._load_sources().get(source_id)

    def register_source(self, req: MediaSourceCreateRequest) -> MediaSource:
        root = self.validate_source_root(req.root_path)
        with self._lock:
            sources = self._load_sources()
            for existing in sources.values():
                if Path(existing.root_path).resolve() == root:
                    raise ValueError(f"Source already registered as {existing.source_id}")
            base = re.sub(r"[^a-z0-9]+", "-", req.name.strip().lower()).strip("-") or "source"
            source_id = base[:48]
            n = 1
            while source_id in sources or not SAFE_SOURCE_ID_RE.match(source_id):
                source_id = f"{base[:40]}-{n}"
                n += 1
            src = MediaSource(
                source_id=source_id,
                name=req.name.strip(),
                root_path=str(root),
                source_type=req.source_type,
                enabled=req.enabled,
            )
            sources[source_id] = src
            self._save_sources(sources)
            return src

    def update_source(self, source_id: str, req: MediaSourceUpdateRequest) -> MediaSource:
        with self._lock:
            sources = self._load_sources()
            src = sources.get(source_id)
            if src is None:
                raise FileNotFoundError(f"Unknown source: {source_id}")
            data = src.model_dump()
            if req.name is not None:
                data["name"] = req.name.strip()
            if req.enabled is not None:
                data["enabled"] = req.enabled
            updated = MediaSource.model_validate(data)
            sources[source_id] = updated
            self._save_sources(sources)
            return updated

    def ensure_default_sources(self) -> list[MediaSource]:
        """Register data/library/resources/{videos,images,music} when present."""
        created: list[MediaSource] = []
        mapping: list[tuple[str, str, MediaSourceType]] = [
            ("Treebones Videos", "library/resources/videos", "videos"),
            ("Treebones Images", "library/resources/images", "images"),
            ("Treebones Music", "library/resources/music", "audio"),
        ]
        existing_paths = {Path(s.root_path).resolve() for s in self.list_sources()}
        for name, rel, stype in mapping:
            path = (self.settings.data_path / rel).resolve()
            if not path.is_dir() or path in existing_paths:
                continue
            try:
                created.append(
                    self.register_source(
                        MediaSourceCreateRequest(name=name, root_path=str(path), source_type=stype)
                    )
                )
            except ValueError as exc:
                logger.info("Skip default source %s: %s", name, exc)
        return created

    # ------------------------------------------------------------------
    # Assets persistence
    # ------------------------------------------------------------------

    def asset_path(self, asset_id: str) -> Path:
        validate_sha256(asset_id)
        return self.settings.library_assets_dir / f"{asset_id}.json"

    def get_asset(self, asset_id: str) -> MediaAsset | None:
        path = self.asset_path(asset_id)
        if not path.exists():
            return None
        try:
            return MediaAsset.model_validate_json(path.read_text(encoding="utf-8"))
        except (OSError, ValidationError) as exc:
            logger.warning("Bad asset record %s: %s", asset_id, exc)
            return None

    def save_asset(self, asset: MediaAsset) -> MediaAsset:
        with self._lock:
            atomic_write_model(self.asset_path(asset.asset_id), asset)
            return asset

    def _path_under_allowed_roots(self, path: Path) -> bool:
        resolved = path.resolve()
        for root in self.settings.media_allowed_root_paths:
            try:
                resolved.relative_to(root.resolve())
                return True
            except ValueError:
                continue
        return False

    def delete_asset(
        self,
        asset_id: str,
        *,
        delete_files: bool = False,
    ) -> dict:
        """
        Remove an asset from the library index (and optionally delete source files).

        Always: drop asset JSON, collection membership, library thumbnail under data/thumbnails.
        Optional delete_files: unlink originals only when each path is under MEDIA_ALLOWED_ROOTS.
        Does not delete analysis cache manifests (safe for other references).
        """
        validate_sha256(asset_id)
        with self._lock:
            asset = self.get_asset(asset_id)
            if asset is None:
                raise FileNotFoundError(f"Asset {asset_id} not found")

            deleted_files: list[str] = []
            file_errors: list[str] = []

            if delete_files:
                for loc in asset.locations:
                    try:
                        p = Path(loc.path).expanduser()
                        if not p.is_absolute():
                            p = (PROJECT_ROOT / p).resolve()
                        else:
                            p = p.resolve()
                        if not self._path_under_allowed_roots(p):
                            file_errors.append(f"Refused (outside allowlist): {p}")
                            continue
                        if p.is_file():
                            p.unlink()
                            deleted_files.append(str(p))
                        elif not p.exists():
                            deleted_files.append(str(p))  # already gone
                    except OSError as exc:
                        file_errors.append(f"{loc.path}: {exc}")

            # Thumbnail under app data/
            if asset.thumbnail_path:
                thumb = Path(asset.thumbnail_path)
                if not thumb.is_absolute():
                    thumb = (self.settings.data_path / thumb).resolve()
                try:
                    thumbs_root = self.settings.thumbnails_dir.resolve()
                    thumb.relative_to(thumbs_root)
                    if thumb.is_file():
                        thumb.unlink(missing_ok=True)
                except (ValueError, OSError):
                    pass

            # Drop from collections
            cols = self._load_collections()
            changed = False
            for cid, col in list(cols.items()):
                if asset_id in col.asset_ids:
                    cols[cid] = col.model_copy(
                        update={
                            "asset_ids": [a for a in col.asset_ids if a != asset_id],
                            "updated_at": utc_now(),
                        }
                    )
                    changed = True
            if changed:
                self._save_collections(cols)

            # Remove asset record
            record = self.asset_path(asset_id)
            record.unlink(missing_ok=True)

            # Clear reuse counters for this hash
            try:
                self.cache_store.reset_media_usage(clip_hashes=[asset_id])
            except Exception:
                logger.debug("Media usage reset skipped for %s", asset_id, exc_info=True)

            return {
                "asset_id": asset_id,
                "removed_from_library": True,
                "delete_files": delete_files,
                "deleted_files": deleted_files,
                "file_errors": file_errors,
            }

    def list_assets(
        self,
        *,
        media_type: MediaKind | None = None,
        source_id: str | None = None,
        scene_tag: str | None = None,
        editorial_tag: str | None = None,
        analysis_status: AnalysisStatus | None = None,
        favorite: bool | None = None,
        q: str | None = None,
        available: bool | None = True,
        offset: int = 0,
        limit: int = 100,
        sort: str = "filename",
    ) -> tuple[list[MediaAsset], int]:
        assets: list[MediaAsset] = []
        for path in self.settings.library_assets_dir.glob("*.json"):
            asset = self.get_asset(path.stem)
            if asset is None:
                continue
            # Keep badge in sync with clip/audio cache (batch analyze often writes manifests only).
            asset = self.sync_analysis_status(asset, persist=True)
            if media_type and asset.media_type != media_type:
                continue
            if source_id and asset.source_id != source_id and not any(
                loc.source_id == source_id for loc in asset.locations
            ):
                continue
            if analysis_status and asset.analysis_status != analysis_status:
                continue
            if favorite is True and not asset.is_favorite:
                continue
            if available is not None and asset.available != available:
                continue
            if editorial_tag:
                tag_l = editorial_tag.lower()
                if tag_l not in {t.lower() for t in asset.user_tags}:
                    continue
            if scene_tag:
                # Scene tag lives on ClipManifest cache, not asset — filter via cache
                manifest = self.cache_store.get_cached_clip(asset.sha256, current_filename=asset.filename)
                if manifest is None or manifest.scene_tag.lower() != scene_tag.lower():
                    continue
            if q:
                needle = q.lower()
                hay = f"{asset.filename} {asset.notes} {' '.join(asset.user_tags)}".lower()
                if needle not in hay:
                    continue
            assets.append(asset)

        reverse = sort.startswith("-")
        key = sort.lstrip("-") or "filename"

        def sort_key(a: MediaAsset):
            if key == "indexed_at":
                return a.indexed_at
            if key == "duration":
                return a.duration_sec or 0.0
            if key == "size":
                return a.file_size_bytes
            return a.filename.lower()

        assets.sort(key=sort_key, reverse=reverse)
        total = len(assets)
        return assets[offset : offset + max(1, min(limit, 500))], total

    def resolve_media_path(self, asset_id: str) -> Path | None:
        """Return first existing allowlisted location for an asset."""
        asset = self.get_asset(asset_id)
        if asset is None:
            return None
        for loc in asset.locations:
            try:
                path = Path(loc.path).resolve()
            except OSError:
                continue
            if path.is_file() and self.is_path_allowed(path):
                return path
        return None

    def refresh_analysis_status(self, asset: MediaAsset) -> MediaAsset:
        if not asset.available:
            status: AnalysisStatus = "unavailable"
        elif asset.media_type == "audio":
            beat = self.cache_store.get_cached_audio(asset.sha256, current_filename=asset.filename)
            if beat is not None:
                status = "analyzed"
                asset = asset.model_copy(
                    update={"bpm": beat.bpm, "mood": beat.mood, "analysis_status": status}
                )
                return asset
            status = "manually_tagged" if asset.user_tags else "not_analyzed"
        else:
            manifest = self.cache_store.get_cached_clip(asset.sha256, current_filename=asset.filename)
            if manifest is not None:
                if manifest.manually_tagged and not manifest.analyzed:
                    status = "manually_tagged"
                elif manifest.analyzed:
                    status = "analyzed"
                else:
                    status = "cached"
            else:
                status = "manually_tagged" if asset.user_tags else "not_analyzed"
        return asset.model_copy(update={"analysis_status": status})

    def sync_analysis_status(self, asset: MediaAsset, *, persist: bool = True) -> MediaAsset:
        """Reconcile library badge with ClipManifest / AudioBeatMap cache and optionally persist."""
        refreshed = self.refresh_analysis_status(asset)
        changed = (
            refreshed.analysis_status != asset.analysis_status
            or refreshed.bpm != asset.bpm
            or refreshed.mood != asset.mood
        )
        if persist and changed:
            return self.save_asset(refreshed)
        return refreshed

    def sync_analysis_status_for_hash(self, sha256: str) -> MediaAsset | None:
        """After clip/audio analyze, update the matching library asset badge if present."""
        asset = self.get_asset(sha256)
        if asset is None:
            return None
        return self.sync_analysis_status(asset, persist=True)

    # ------------------------------------------------------------------
    # Scanning
    # ------------------------------------------------------------------

    def _iter_media_files(self, root: Path, source: MediaSource) -> list[Path]:
        found: list[Path] = []
        for dirpath, dirnames, filenames in os_walk_skip(root):
            for name in filenames:
                path = Path(dirpath) / name
                if _kind_for_path(path, source) is not None:
                    found.append(path)
        return found

    def _thumbnail_dest(self, sha: str, kind: MediaKind) -> Path:
        sub = {"video": "videos", "image": "images", "audio": "audio"}[kind]
        dest_dir = self.settings.thumbnails_dir / sub
        dest_dir.mkdir(parents=True, exist_ok=True)
        return dest_dir / f"{sha}.jpg"

    def _index_file(
        self,
        path: Path,
        source: MediaSource,
        *,
        full_verify: bool,
        errors: list[str],
    ) -> MediaAsset | None:
        kind = _kind_for_path(path, source)
        if kind is None:
            return None
        try:
            st = path.stat()
        except OSError as exc:
            errors.append(f"{path.name}: {exc}")
            return None

        mtime = datetime.fromtimestamp(st.st_mtime, tz=timezone.utc)
        existing_by_path: MediaAsset | None = None
        # Fast path: find asset that already lists this path
        for asset_file in self.settings.library_assets_dir.glob("*.json"):
            cand = self.get_asset(asset_file.stem)
            if cand is None:
                continue
            for loc in cand.locations:
                if Path(loc.path).resolve() == path.resolve():
                    existing_by_path = cand
                    break
            if existing_by_path:
                break

        if (
            existing_by_path
            and existing_by_path.media_type == kind
            and not full_verify
            and any(
                Path(loc.path).resolve() == path.resolve()
                and loc.file_size_bytes == st.st_size
                and loc.modified_at
                and abs((loc.modified_at - mtime).total_seconds()) < 1.0
                for loc in existing_by_path.locations
            )
        ):
            refreshed = self.refresh_analysis_status(
                existing_by_path.model_copy(update={"available": True, "indexed_at": utc_now()})
            )
            return self.save_asset(refreshed)

        try:
            sha = compute_sha256_file(path)
        except OSError as exc:
            errors.append(f"{path.name}: hash failed: {exc}")
            return None

        duration = width = height = fps = None
        codec = None
        has_audio = None
        sample_rate = channels = None
        image_format = None
        aspect = None

        try:
            if kind == "video":
                probe = probe_video(path, self.settings)
                duration, width, height, fps = probe.duration_sec, probe.width, probe.height, probe.fps
                codec, has_audio = probe.codec_name, probe.has_audio
                aspect = round(width / height, 4) if height else None
                thumb = self._thumbnail_dest(sha, "video")
                if not thumb.exists():
                    extract_thumbnail(path, thumb, duration, self.settings, is_image=False)
            elif kind == "image":
                probe = probe_image(path, self.settings)
                width, height = probe.width, probe.height
                codec = probe.codec_name
                image_format = path.suffix.lower().lstrip(".")
                duration = probe.duration_sec
                aspect = round(width / height, 4) if height else None
                thumb = self._thumbnail_dest(sha, "image")
                if not thumb.exists():
                    extract_thumbnail(path, thumb, duration or 1.0, self.settings, is_image=True)
            else:
                probe = probe_audio(path, self.settings)
                duration = probe.duration_sec
                sample_rate, channels, codec = probe.sample_rate, probe.channels, probe.codec_name
                thumb = None
        except MediaValidationError as exc:
            errors.append(f"{path.name}: {exc}")
            return None

        loc = MediaAssetLocation(
            source_id=source.source_id,
            path=str(path.resolve()),
            file_size_bytes=st.st_size,
            modified_at=mtime,
        )
        existing = self.get_asset(sha)
        if existing:
            locations = [l for l in existing.locations if Path(l.path).resolve() != path.resolve()]
            locations.append(loc)
            # Prefer first available location's filename for display if current missing
            asset = existing.model_copy(
                update={
                    "media_type": kind,
                    "locations": locations,
                    "available": True,
                    "filename": path.name,
                    "relative_path": self._rel_display(path, source),
                    "source_id": source.source_id,
                    "file_size_bytes": st.st_size,
                    "modified_at": mtime,
                    "indexed_at": utc_now(),
                    "duration_sec": duration if duration is not None else existing.duration_sec,
                    "width": width if kind == "video" or kind == "image" else None,
                    "height": height if kind == "video" or kind == "image" else None,
                    "fps": fps if kind == "video" else None,
                    "aspect_ratio": aspect if kind in {"video", "image"} else None,
                    "video_codec": codec if kind == "video" else None,
                    "audio_present": has_audio if has_audio is not None else existing.audio_present,
                    "sample_rate": sample_rate or existing.sample_rate,
                    "channels": channels or existing.channels,
                    "audio_codec": codec if kind == "audio" else existing.audio_codec,
                    "image_format": image_format or existing.image_format,
                    "thumbnail_path": (
                        str(thumb.relative_to(self.settings.data_path))
                        if thumb and thumb.exists()
                        else (None if kind == "audio" else existing.thumbnail_path)
                    ),
                }
            )
        else:
            asset = MediaAsset(
                asset_id=sha,
                media_type=kind,
                filename=path.name,
                relative_path=self._rel_display(path, source),
                source_id=source.source_id,
                sha256=sha,
                file_size_bytes=st.st_size,
                modified_at=mtime,
                locations=[loc],
                duration_sec=duration,
                width=width,
                height=height,
                fps=fps,
                aspect_ratio=aspect,
                video_codec=codec if kind == "video" else None,
                audio_present=has_audio,
                sample_rate=sample_rate,
                channels=channels,
                audio_codec=codec if kind == "audio" else None,
                image_format=image_format,
                thumbnail_path=(
                    str(thumb.relative_to(self.settings.data_path)) if thumb and thumb.exists() else None
                ),
            )
        asset = self.refresh_analysis_status(asset)
        return self.save_asset(asset)

    def _rel_display(self, path: Path, source: MediaSource) -> str:
        try:
            return str(path.resolve().relative_to(Path(source.root_path).resolve()))
        except ValueError:
            return path.name

    def _mark_missing_for_source(self, source_id: str, seen_paths: set[str]) -> None:
        for path in self.settings.library_assets_dir.glob("*.json"):
            asset = self.get_asset(path.stem)
            if asset is None:
                continue
            changed = False
            new_locs: list[MediaAssetLocation] = []
            for loc in asset.locations:
                if loc.source_id != source_id:
                    new_locs.append(loc)
                    continue
                key = str(Path(loc.path).resolve()).lower()
                if key in seen_paths and Path(loc.path).is_file():
                    new_locs.append(loc)
                else:
                    changed = True
            if not changed and new_locs == asset.locations:
                # still check availability
                avail = any(Path(l.path).is_file() for l in asset.locations)
                if avail != asset.available:
                    self.save_asset(asset.model_copy(update={"available": avail}))
                continue
            avail = any(Path(l.path).is_file() for l in new_locs)
            self.save_asset(
                asset.model_copy(update={"locations": new_locs, "available": avail})
            )

    def run_scan(self, job: LibraryScanJob) -> LibraryScanJob:
        """Synchronous scan body (run in thread/async task)."""
        sources = self._load_sources()
        targets: list[MediaSource]
        if job.source_id:
            src = sources.get(job.source_id)
            if src is None:
                return self._update_scan_job(
                    job.job_id, status="failed", message=f"Unknown source {job.source_id}"
                )
            targets = [src]
        else:
            targets = [s for s in sources.values() if s.enabled]

        candidates: list[tuple[MediaSource, Path]] = []
        for src in targets:
            try:
                root = self.validate_source_root(src.root_path)
            except ValueError as exc:
                job.error_summary.append(str(exc))
                continue
            for f in self._iter_media_files(root, src):
                candidates.append((src, f))

        job = self._update_scan_job(
            job.job_id,
            status="running",
            total_candidates=len(candidates),
            message="Scanning…",
        )
        seen_by_source: dict[str, set[str]] = {s.source_id: set() for s in targets}
        succeeded = failed = 0
        for idx, (src, file_path) in enumerate(candidates, start=1):
            errors: list[str] = []
            asset = self._index_file(file_path, src, full_verify=job.full_verify, errors=errors)
            if asset:
                succeeded += 1
                seen_by_source.setdefault(src.source_id, set()).add(str(file_path.resolve()).lower())
            else:
                failed += 1
            if errors:
                job.error_summary.extend(errors[:5])
            pct = round(100.0 * idx / max(len(candidates), 1), 1)
            job = self._update_scan_job(
                job.job_id,
                processed=idx,
                succeeded=succeeded,
                failed=failed,
                current_filename=file_path.name,
                progress_pct=pct,
                error_summary=job.error_summary[-20:],
            )

        with self._lock:
            sources = self._load_sources()
            for src in targets:
                self._mark_missing_for_source(src.source_id, seen_by_source.get(src.source_id, set()))
                if src.source_id in sources:
                    count = sum(
                        1
                        for p in self.settings.library_assets_dir.glob("*.json")
                        if (a := self.get_asset(p.stem))
                        and any(l.source_id == src.source_id for l in a.locations)
                        and a.available
                    )
                    sources[src.source_id] = src.model_copy(
                        update={
                            "last_scanned_at": utc_now(),
                            "last_scan_status": "completed",
                            "asset_count": count,
                            "scan_errors": job.error_summary[-10:],
                        }
                    )
            self._save_sources(sources)

        return self._update_scan_job(
            job.job_id,
            status="completed",
            progress_pct=100.0,
            message=f"Done: {succeeded} ok, {failed} failed",
            current_filename=None,
        )

    # ------------------------------------------------------------------
    # Scan jobs
    # ------------------------------------------------------------------

    def _scan_job_path(self, job_id: str) -> Path:
        return self.settings.library_scan_jobs_dir / f"{job_id}.json"

    def get_scan_job(self, job_id: str) -> LibraryScanJob | None:
        path = self._scan_job_path(job_id)
        if not path.exists():
            return None
        try:
            return LibraryScanJob.model_validate_json(path.read_text(encoding="utf-8"))
        except (OSError, ValidationError):
            return None

    def _update_scan_job(self, job_id: str, **fields) -> LibraryScanJob:
        with self._lock:
            job = self.get_scan_job(job_id)
            if job is None:
                raise FileNotFoundError(job_id)
            data = job.model_dump()
            data.update(fields)
            data["updated_at"] = utc_now()
            updated = LibraryScanJob.model_validate(data)
            atomic_write_model(self._scan_job_path(job_id), updated)
            return updated

    def start_scan(self, *, source_id: str | None = None, full_verify: bool = False) -> LibraryScanJob:
        if source_id:
            if source_id in self._active_source_scans:
                raise ValueError(f"Scan already running for source {source_id}")
            if self.get_source(source_id) is None:
                raise FileNotFoundError(f"Unknown source: {source_id}")
        key = source_id or "__all__"
        if key in self._active_source_scans:
            raise ValueError("A library scan is already running")
        job_id = f"scan_{uuid4().hex[:12]}"
        job = LibraryScanJob(
            job_id=job_id,
            source_id=source_id,
            status="queued",
            full_verify=full_verify,
            message="Queued",
        )
        atomic_write_model(self._scan_job_path(job_id), job)

        def _thread_main() -> None:
            self._active_source_scans.add(key)
            try:
                self.run_scan(job)
            except Exception as exc:  # noqa: BLE001
                logger.exception("Scan job failed")
                try:
                    self._update_scan_job(job_id, status="failed", message=str(exc))
                except Exception:  # noqa: BLE001
                    pass
            finally:
                self._active_source_scans.discard(key)

        # Threaded so scans progress under FastAPI, TestClient, and sync pytest
        # (asyncio.create_task alone can stall when no loop is pumping).
        thread = threading.Thread(target=_thread_main, name=f"media-scan-{job_id}", daemon=True)
        thread.start()
        return job

    # ------------------------------------------------------------------
    # Tags / patch / batch
    # ------------------------------------------------------------------

    def update_asset(self, asset_id: str, req: MediaAssetUpdateRequest) -> MediaAsset:
        asset = self.get_asset(asset_id)
        if asset is None:
            raise FileNotFoundError(asset_id)
        data = asset.model_dump()
        if req.user_tags is not None:
            data["user_tags"] = _normalize_tags(req.user_tags)
        if req.notes is not None:
            data["notes"] = req.notes
        if req.is_favorite is not None:
            data["is_favorite"] = req.is_favorite
        updated = MediaAsset.model_validate(data)
        updated = self.refresh_analysis_status(updated)
        return self.save_asset(updated)

    def batch_tags(self, req: BatchTagsRequest) -> list[MediaAsset]:
        out: list[MediaAsset] = []
        add = _normalize_tags(req.add_tags)
        remove = {t.lower() for t in _normalize_tags(req.remove_tags)}
        for aid in req.asset_ids:
            validate_sha256(aid)
            asset = self.get_asset(aid)
            if asset is None:
                continue
            tags = [t for t in asset.user_tags if t.lower() not in remove]
            for t in add:
                if t.lower() not in {x.lower() for x in tags}:
                    tags.append(t)
            patch = MediaAssetUpdateRequest(
                user_tags=tags,
                notes=req.notes if req.notes is not None else asset.notes,
                is_favorite=req.is_favorite if req.is_favorite is not None else asset.is_favorite,
            )
            out.append(self.update_asset(aid, patch))
        return out

    # ------------------------------------------------------------------
    # Collections
    # ------------------------------------------------------------------

    def _load_collections(self) -> dict[str, MediaCollection]:
        path = self.settings.library_collections_path
        if not path.exists():
            return {}
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            items = raw.get("collections", [])
            return {c["collection_id"]: MediaCollection.model_validate(c) for c in items}
        except (OSError, json.JSONDecodeError, ValidationError, KeyError) as exc:
            logger.warning("collections load failed: %s", exc)
            return {}

    def _save_collections(self, cols: dict[str, MediaCollection]) -> None:
        payload = {
            "schema_version": 1,
            "collections": [c.model_dump(mode="json") for c in cols.values()],
        }
        atomic_write_json(self.settings.library_collections_path, payload)

    def list_collections(self) -> list[MediaCollection]:
        with self._lock:
            return sorted(self._load_collections().values(), key=lambda c: c.name.lower())

    def create_collection(self, req: MediaCollectionCreateRequest) -> MediaCollection:
        with self._lock:
            cols = self._load_collections()
            cid = f"col_{uuid4().hex[:10]}"
            col = MediaCollection(
                collection_id=cid,
                name=req.name.strip(),
                asset_ids=[validate_sha256(a) for a in req.asset_ids],
            )
            cols[cid] = col
            self._save_collections(cols)
            return col

    def update_collection(self, collection_id: str, req: MediaCollectionUpdateRequest) -> MediaCollection:
        with self._lock:
            cols = self._load_collections()
            col = cols.get(collection_id)
            if col is None:
                raise FileNotFoundError(collection_id)
            ids = list(col.asset_ids)
            for a in req.add_asset_ids:
                a = validate_sha256(a)
                if a not in ids:
                    ids.append(a)
            remove = {validate_sha256(a) for a in req.remove_asset_ids}
            ids = [a for a in ids if a not in remove]
            updated = col.model_copy(
                update={
                    "name": req.name.strip() if req.name else col.name,
                    "asset_ids": ids,
                    "updated_at": utc_now(),
                }
            )
            cols[collection_id] = updated
            self._save_collections(cols)
            return updated

    def delete_collection(self, collection_id: str) -> None:
        with self._lock:
            cols = self._load_collections()
            if collection_id not in cols:
                raise FileNotFoundError(collection_id)
            del cols[collection_id]
            self._save_collections(cols)

    # ------------------------------------------------------------------
    # Stats
    # ------------------------------------------------------------------

    def materialize_clip_for_studio(self, asset_id: str) -> ClipUploadItem:
        """Ensure ClipManifest + index entry so Studio/EDL can use a library video/image."""
        asset = self.get_asset(asset_id)
        if asset is None or asset.media_type not in {"video", "image"}:
            raise FileNotFoundError("Video/image asset not found")
        path = self.resolve_media_path(asset_id)
        if path is None:
            raise FileNotFoundError("Asset file unavailable")

        existing = self.cache_store.get_cached_clip(asset.sha256, current_filename=asset.filename)
        if existing is None:
            media_type = "image" if asset.media_type == "image" else "video"
            existing = ClipManifest(
                clip_hash=asset.sha256,
                filename=asset.filename,
                duration_sec=float(asset.duration_sec or (10.0 if media_type == "image" else 1.0)),
                media_type=media_type,
                scene_tag="unanalyzed",
                mood="neutral",
                camera_motion="unknown",
                hook_score=5,
                best_segment_start=0.0,
                best_segment_end=min(2.0, float(asset.duration_sec or 2.0)),
                text_safe_zone="center",
                visual_summary="Indexed from local media library; run Analyze for semantic tags.",
                analyzed=False,
                manually_tagged=False,
                width=asset.width,
                height=asset.height,
                fps=asset.fps,
                schema_version=self.settings.cache_schema_version,
                analysis_version=self.settings.analysis_version,
                provider="offline_template",
                model=None,
                created_at=utc_now(),
            )
            self.cache_store.save_clip_manifest(existing, archive_old=False)

        rel_thumb = asset.thumbnail_path
        self.cache_store.upsert_clip_entry(
            clip_hash=asset.sha256,
            latest_filename=asset.filename,
            stored_path=f"library/assets/{asset.sha256}",  # sentinel; resolve uses asset locations
            thumbnail_path=rel_thumb,
        )
        warnings: list[str] = []
        if not existing.analyzed and not existing.manually_tagged:
            warnings.append("Clip is indexed but not AI-analyzed. Use Analyze when ready.")
        return ClipUploadItem(
            manifest=existing,
            cache_hit=True,
            asset_url=f"/api/media/clips/{asset.sha256}",
            thumbnail_url=f"/api/media/thumbnails/{asset.sha256}",
            warnings=warnings,
        )

    def materialize_audio_for_studio(self, asset_id: str) -> AudioBeatMap:
        """Ensure AudioBeatMap exists for a library audio asset (offline analyze if needed)."""
        from backend.audio_offline import analyze_audio_offline

        asset = self.get_asset(asset_id)
        if asset is None or asset.media_type != "audio":
            raise FileNotFoundError("Audio asset not found")
        path = self.resolve_media_path(asset_id)
        if path is None:
            raise FileNotFoundError("Audio file unavailable")
        existing = self.cache_store.get_cached_audio(asset.sha256, current_filename=asset.filename)
        if existing is not None:
            return existing
        beat = analyze_audio_offline(path, asset.sha256, asset.filename, settings=self.settings)
        self.cache_store.save_audio_beat_map(beat, archive_old=False)
        self.cache_store.upsert_audio_entry(
            audio_hash=asset.sha256,
            latest_filename=asset.filename,
            stored_path=f"library/assets/{asset.sha256}",
        )
        self.save_asset(
            self.refresh_analysis_status(
                asset.model_copy(update={"bpm": beat.bpm, "mood": beat.mood})
            )
        )
        return beat

    def stats(self) -> LibraryStats:
        videos = audio = images = analyzed = unanalyzed = unavailable = favorites = 0
        indexed_bytes = 0
        for path in self.settings.library_assets_dir.glob("*.json"):
            asset = self.get_asset(path.stem)
            if asset is None:
                continue
            if asset.media_type == "video":
                videos += 1
            elif asset.media_type == "audio":
                audio += 1
            else:
                images += 1
            indexed_bytes += asset.file_size_bytes
            if not asset.available:
                unavailable += 1
            if asset.is_favorite:
                favorites += 1
            refreshed = self.refresh_analysis_status(asset)
            if refreshed.analysis_status in {"analyzed", "cached", "manually_tagged"}:
                analyzed += 1
            else:
                unanalyzed += 1
        active_scans = sum(
            1
            for p in self.settings.library_scan_jobs_dir.glob("*.json")
            if (j := self.get_scan_job(p.stem)) and j.status in {"queued", "running"}
        )
        return LibraryStats(
            total_videos=videos,
            total_audio=audio,
            total_images=images,
            analyzed_assets=analyzed,
            unanalyzed_assets=unanalyzed,
            unavailable_assets=unavailable,
            favorites=favorites,
            source_count=len(self.list_sources()),
            indexed_bytes=indexed_bytes,
            active_scan_jobs=active_scans,
            editorial_tags=list(EDITORIAL_TAGS),
        )


def _normalize_tags(tags: list[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for raw in tags:
        t = re.sub(r"\s+", "_", raw.strip().lower())
        t = re.sub(r"[^a-z0-9_\-]+", "", t)
        if not t or t in seen:
            continue
        seen.add(t)
        out.append(t[:48])
    return out[:40]


def os_walk_skip(root: Path):
    """os.walk that prunes blocked directory names."""
    import os

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d.lower() not in {n.lower() for n in SKIP_DIR_NAMES}]
        # Also skip data generated dirs if somehow nested
        yield dirpath, dirnames, filenames
