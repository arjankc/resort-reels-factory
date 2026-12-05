import asyncio
import tempfile
from pathlib import Path
from backend.config import Settings
from backend.cache_store import CacheStore

def test_concurrent_library_updates():
    with tempfile.TemporaryDirectory() as tmpdir:
        settings = Settings(data_dir=tmpdir)
        settings.ensure_data_dirs()
        cache = CacheStore(settings)
        
        def upsert_clip(i: int):
            cache.upsert_clip_entry(
                clip_hash=f"{i:064d}",
                latest_filename=f"clip_{i}.mp4",
                stored_path=f"uploads/clips/{i:064d}.mp4",
            )
            
        def upsert_audio(i: int):
            cache.upsert_audio_entry(
                audio_hash=f"{i:064d}",
                latest_filename=f"audio_{i}.mp3",
                stored_path=f"uploads/audio/{i:064d}.mp3",
            )
            
        async def run_tasks():
            tasks = []
            for i in range(50):
                tasks.append(asyncio.to_thread(upsert_clip, i))
                tasks.append(asyncio.to_thread(upsert_audio, i))
            await asyncio.gather(*tasks)
            
        asyncio.run(run_tasks())
        
        index = cache.get_library_index()
        assert len(index.clips) == 50
        assert len(index.audio) == 50

if __name__ == '__main__':
    test_concurrent_library_updates()
    print("SUCCESS")
