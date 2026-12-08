from __future__ import annotations

import hashlib
import json
import logging
import shutil
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path

from backend.config import Settings, get_settings
from backend.media_utils import MediaValidationError, probe_video, extract_thumbnail
from backend.renderer import escape_ffmpeg_filter_path
from backend.schemas import ReferenceAsset, ReferenceExtractedFrame, ReferenceSceneSegment

logger = logging.getLogger(__name__)

class ReferenceService:
    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.settings.ensure_data_dirs()

    def _generate_id(self) -> str:
        return f"ref_{uuid.uuid4().hex[:16]}"

    def _compute_sha256(self, path: Path) -> str:
        h = hashlib.sha256()
        with path.open("rb") as f:
            while chunk := f.read(8192):
                h.update(chunk)
        return h.hexdigest()

    def list_references(self) -> list[ReferenceAsset]:
        refs = []
        for p in self.settings.references_analyses_dir.glob("*.json"):
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                refs.append(ReferenceAsset(**data))
            except Exception as e:
                logger.warning(f"Failed to load reference asset from {p}: {e}")
        return sorted(refs, key=lambda r: r.import_timestamp, reverse=True)

    def get_reference(self, ref_id: str) -> ReferenceAsset | None:
        p = self.settings.references_analyses_dir / f"{ref_id}.json"
        if not p.exists():
            return None
        data = json.loads(p.read_text(encoding="utf-8"))
        return ReferenceAsset(**data)

    def delete_reference(self, ref_id: str) -> bool:
        ref = self.get_reference(ref_id)
        if not ref:
            return False

        # Delete from filesystem
        asset_path = self.settings.references_assets_dir / ref.stored_filename
        if asset_path.exists():
            asset_path.unlink()
        
        if ref.thumbnail_path:
            thumb_path = self.settings.references_thumbnails_dir / ref.thumbnail_path
            if thumb_path.exists():
                thumb_path.unlink()
                
        # Delete frames
        frames_dir = self.settings.references_frames_dir / ref_id
        if frames_dir.exists():
            shutil.rmtree(frames_dir)

        # Delete metadata
        meta_path = self.settings.references_analyses_dir / f"{ref_id}.json"
        if meta_path.exists():
            meta_path.unlink()

        return True

    def detect_scenes(self, video_path: Path, threshold: float = 0.3) -> list[float]:
        """Return a list of timestamps (seconds) where scenes change."""
        movie_path = escape_ffmpeg_filter_path(video_path.resolve())
        cmd = [
            self.settings.ffprobe_binary, "-v", "error",
            "-show_entries", "frame=pkt_pts_time",
            "-of", "default=noprint_wrappers=1:nokey=1",
            "-f", "lavfi", f"movie='{movie_path}',select=gt(scene\\,{threshold})"
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            logger.warning(f"Scene detection failed: {proc.stderr}")
            return []
        
        timestamps = []
        for line in proc.stdout.splitlines():
            line = line.strip()
            if line:
                try:
                    timestamps.append(float(line))
                except ValueError:
                    pass
        return timestamps

    def import_reference_video(self, source_path: Path, original_filename: str) -> ReferenceAsset:
        file_hash = self._compute_sha256(source_path)
        
        # Prevent duplicate imports
        existing = [r for r in self.list_references() if r.file_hash == file_hash]
        if existing:
            return existing[0]
            
        try:
            probe = probe_video(source_path, self.settings)
        except Exception as e:
            raise MediaValidationError(f"Invalid video file: {e}")

        ref_id = self._generate_id()
        ext = source_path.suffix.lower()
        if not ext:
            ext = ".mp4"
        stored_filename = f"{ref_id}{ext}"
        
        dest_path = self.settings.references_assets_dir / stored_filename
        shutil.copy2(source_path, dest_path)
        
        # Thumbnail
        thumb_filename = f"{ref_id}.jpg"
        thumb_path = self.settings.references_thumbnails_dir / thumb_filename
        extract_thumbnail(dest_path, thumb_path, probe.duration_sec, self.settings)
        
        # Scene detection
        scene_changes = self.detect_scenes(dest_path)
        scene_boundaries = [0.0] + scene_changes + [probe.duration_sec]
        scene_boundaries = sorted(list(set(scene_boundaries)))
        
        scenes = []
        for i in range(len(scene_boundaries) - 1):
            start = scene_boundaries[i]
            end = scene_boundaries[i+1]
            scenes.append(ReferenceSceneSegment(
                start_seconds=start,
                end_seconds=end,
                duration_seconds=end - start,
                detection_method="ffmpeg_scene"
            ))

        # Extract frames (1 per 2 seconds, plus scene starts)
        frames_dir = self.settings.references_frames_dir / ref_id
        frames_dir.mkdir(parents=True, exist_ok=True)
        
        target_timestamps = []
        for s in scenes:
            # Extract at start of scene + 0.5s (to avoid fade transitions)
            ts = min(s.start_seconds + 0.5, s.end_seconds - 0.1)
            if ts >= 0:
                target_timestamps.append(ts)
        
        current_ts = 0.0
        interval = 2.0
        while current_ts < probe.duration_sec:
            target_timestamps.append(current_ts)
            current_ts += interval
            
        target_timestamps = sorted(list(set(target_timestamps)))
        
        extracted_frames = []
        # Keep maximum to avoid huge extraction
        max_frames = 60 
        # Sample evenly if we have too many
        if len(target_timestamps) > max_frames:
            step = len(target_timestamps) / max_frames
            target_timestamps = [target_timestamps[int(i * step)] for i in range(max_frames)]
            
        for idx, ts in enumerate(target_timestamps):
            frame_name = f"frame_{idx:04d}_{ts:.2f}.jpg"
            out_path = frames_dir / frame_name
            # extract single frame at ts
            cmd = [
                self.settings.ffmpeg_binary, "-y",
                "-ss", str(ts),
                "-i", str(dest_path),
                "-frames:v", "1",
                "-q:v", "5",
                "-vf", "scale=-1:360", # Resize to reasonable analysis res
                str(out_path)
            ]
            subprocess.run(cmd, capture_output=True)
            if out_path.exists():
                extracted_frames.append(ReferenceExtractedFrame(
                    timestamp_sec=ts,
                    file_path=f"{ref_id}/{frame_name}"
                ))
        
        # Link representative frames to scenes
        for s in scenes:
            # Find the closest frame within the scene
            scene_frames = [f for f in extracted_frames if s.start_seconds <= f.timestamp_sec <= s.end_seconds]
            if scene_frames:
                s.representative_frame = scene_frames[0].file_path

        asset = ReferenceAsset(
            reference_id=ref_id,
            original_filename=original_filename,
            stored_filename=stored_filename,
            file_hash=file_hash,
            file_size=dest_path.stat().st_size,
            duration_seconds=probe.duration_sec,
            width=probe.width,
            height=probe.height,
            frame_rate=probe.fps,
            aspect_ratio=probe.width / probe.height if probe.height else 0,
            video_codec=probe.codec_name,
            has_audio=probe.has_audio,
            thumbnail_path=thumb_filename,
            extracted_frames=extracted_frames,
            scene_timeline=scenes,
            analysis_status="complete",
        )
        
        meta_path = self.settings.references_analyses_dir / f"{ref_id}.json"
        meta_path.write_text(asset.model_dump_json(indent=2), encoding="utf-8")
        
        return asset
