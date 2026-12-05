import pytest
import os
import tempfile
import asyncio
from pathlib import Path
from backend.config import Settings
from backend.cache_store import CacheStore
from backend.schemas import ClipManifest, EditDecisionList, EDLSegment
from backend.renderer import ReelRenderer
from backend.media_utils import probe_video
import subprocess

def create_synthetic_image(path: Path):
    subprocess.run(['ffmpeg', '-y', '-f', 'lavfi', '-i', 'color=c=red:s=1920x1080', '-frames:v', '1', str(path)], check=True, capture_output=True)

def create_synthetic_audio(path: Path):
    subprocess.run(['ffmpeg', '-y', '-f', 'lavfi', '-i', 'anoisesrc=d=5:c=pink:r=44100:a=0.1', str(path)], check=True, capture_output=True)

def test_image_pipeline():
    with tempfile.TemporaryDirectory() as tmpdir:
        settings = Settings(
            data_dir=tmpdir,
            ffmpeg_binary="ffmpeg",
            ffprobe_binary="ffprobe"
        )
        settings.ensure_data_dirs()
        cache = CacheStore(settings)
        
        img_path = Path(tmpdir) / "test.jpg"
        audio_path = Path(tmpdir) / "test.wav"
        
        create_synthetic_image(img_path)
        create_synthetic_audio(audio_path)
        
        from backend.services.asset_service import AssetService
        asset_svc = AssetService(settings=settings, cache_store=cache)
        
        # Test 1: Upload Image (simulate FastAPI UploadFile)
        class DummyUpload:
            def __init__(self, filename):
                self.filename = filename
                self.file = open(filename, "rb")
            async def read(self, size=-1):
                return self.file.read(size)
            def close(self):
                self.file.close()

        upload = DummyUpload(str(img_path))
        item = asyncio.run(asset_svc.process_clip_upload(upload, provider_override="offline_template", force_reanalyze=True))
        upload.close()
        
        manifest = item.manifest
        assert manifest.media_type == "image"
        assert manifest.duration_sec == 10.0
        
        # Fake AudioBeatMap in cache
        from backend.schemas import AudioBeatMap
        audio_beat_map = AudioBeatMap(
            audio_hash="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            filename="test.wav",
            duration_sec=5.0,
            bpm=120.0,
            beat_timestamps=[1.0, 2.0, 3.0, 4.0],
            cut_timestamps=[1.0, 2.0, 3.0, 4.0],
            energy_profile="high",
            drop_timestamp=2.0,
            mood="upbeat",
            provider="offline_template"
        )
        cache.save_audio_beat_map(audio_beat_map)
        
        # Store audio file in uploads
        audio_stored = settings.uploads_audio_dir / "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.wav"
        import shutil
        shutil.copy(str(audio_path), str(audio_stored))
        
        # Test 2: EDL Inclusion
        edl = EditDecisionList(
            edl_id="test_img_edl",
            audio_hash="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            template_name="Test",
            target_vibe="POV: Hidden Luxury Escape",
            target_duration_sec=5,
            total_duration_sec=3.0,
            provider="offline_template",
            segments=[
                EDLSegment(
                    segment_id="seg1",
                    clip_hash=manifest.clip_hash,
                    trim_start=1.0,
                    trim_end=6.0,
                    transition="cut",
                    overlay_text="Image Test",
                    text_position="center"
                )
            ]
        )
        
        # Test 3: Rendering
        renderer = ReelRenderer(settings=settings, cache_store=cache)
        out_path = renderer.render_edl(edl)
        
        assert out_path.exists()
        probe = probe_video(out_path, settings)
        assert probe.duration_sec >= 2.0
        assert probe.width == 1080
        assert probe.height == 1920

if __name__ == "__main__":
    test_image_pipeline()
    print("ALL TESTS PASSED")
