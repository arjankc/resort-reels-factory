import asyncio
import logging
from typing import Any

from mcp.server.mcpserver import MCPServer

from backend.config import get_settings
from backend.schemas import GenerateEDLRequest
from backend.services.asset_service import AssetService
from backend.services.media_library_service import MediaLibraryService
from backend.providers import get_provider

# Configure basic logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("resort-reels-mcp")

# Initialize MCP server
mcp = MCPServer("Resort Reels Factory")

def get_services():
    settings = get_settings()
    asset_svc = AssetService(settings)
    library_svc = MediaLibraryService(settings, asset_svc.cache_store)
    return asset_svc, library_svc

@mcp.tool()
def list_media_assets(limit: int = 50, media_type: str = None) -> dict[str, Any]:
    """List assets from the media library.
    
    Args:
        limit: Maximum number of assets to return.
        media_type: Optional filter (e.g. 'video', 'audio', 'image').
    """
    _, library_svc = get_services()
    assets = library_svc.list_assets(limit=limit, media_type=media_type)
    return {
        "total": assets.total,
        "offset": assets.offset,
        "limit": assets.limit,
        "items": [a.model_dump() for a in assets.items]
    }

@mcp.tool()
def inspect_clip(clip_hash: str) -> dict[str, Any]:
    """Get clip manifest and probe metadata for a given SHA-256 hash.
    
    Args:
        clip_hash: SHA-256 hash of the clip.
    """
    asset_svc, _ = get_services()
    try:
        manifest = asset_svc.cache_store.get_cached_clip(clip_hash)
        if not manifest:
            return {"error": f"Clip {clip_hash} not found or not analyzed"}
        return manifest.model_dump()
    except Exception as e:
        return {"error": str(e)}

@mcp.tool()
def get_audio_analysis(audio_hash: str) -> dict[str, Any]:
    """Get the audio beat map for a given audio SHA-256 hash.
    
    Args:
        audio_hash: SHA-256 hash of the audio track.
    """
    asset_svc, _ = get_services()
    try:
        beat_map = asset_svc.cache_store.get_cached_audio(audio_hash)
        if not beat_map:
            return {"error": f"Audio {audio_hash} not found or not analyzed"}
        return beat_map.model_dump()
    except Exception as e:
        return {"error": str(e)}

@mcp.tool()
def get_library_statistics() -> dict[str, Any]:
    """Get health and statistics summary of the media library."""
    _, library_svc = get_services()
    try:
        stats = library_svc.stats()
        return stats.model_dump()
    except Exception as e:
        return {"error": str(e)}

@mcp.tool()
async def generate_edit_plan(clip_hashes: list[str], audio_hash: str, vibe: str, target_duration: float = 15.0) -> dict[str, Any]:
    """Generate an Edit Decision List (EDL) plan using the current AI provider.
    
    Args:
        clip_hashes: List of clip SHA-256 hashes.
        audio_hash: Audio SHA-256 hash.
        vibe: Creative direction prompt.
        target_duration: Target duration in seconds (15 or 30).
    """
    asset_svc, _ = get_services()
    settings = asset_svc.settings
    cache_store = asset_svc.cache_store
    
    clips = []
    for clip_hash in clip_hashes:
        manifest = cache_store.get_cached_clip(clip_hash)
        if not manifest:
            return {"error": f"Clip manifest not found for hash {clip_hash}"}
        clips.append(manifest)
        
    audio = cache_store.get_cached_audio(audio_hash)
    if not audio:
        return {"error": f"Audio beat map not found for hash {audio_hash}"}
        
    provider = get_provider(settings.ai_provider, settings=settings, cache_store=cache_store)
    
    try:
        edl = await provider.direct_reel(
            clips=clips,
            audio=audio,
            vibe=vibe,
            target_duration=target_duration,
        )
        return {
            "edl": edl.model_dump()
        }
    except Exception as e:
        return {"error": str(e)}

@mcp.tool()
def validate_edl(edl_json: dict[str, Any]) -> dict[str, Any]:
    """Validate an EDL against local clips without rendering.
    
    Args:
        edl_json: The EDL dictionary to validate.
    """
    from backend.schemas import EditDecisionList
    from backend.services.edl_service import validate_edl_against_clips
    asset_svc, _ = get_services()
    
    try:
        edl_obj = EditDecisionList.model_validate(edl_json)
        clips_by_hash = {}
        for seg in edl_obj.segments:
            manifest = asset_svc.cache_store.get_cached_clip(seg.clip_hash)
            if manifest:
                clips_by_hash[seg.clip_hash] = manifest
                
        validate_edl_against_clips(edl_obj, clips_by_hash)
        return {"valid": True, "message": "EDL is valid"}
    except Exception as e:
        return {"valid": False, "error": str(e)}

@mcp.tool()
def inspect_template(template_id: str) -> dict[str, Any]:
    """Load a saved template by its ID.
    
    Args:
        template_id: The ID of the template.
    """
    asset_svc, _ = get_services()
    try:
        template = asset_svc.cache_store.get_template(template_id)
        if not template:
            return {"error": f"Template {template_id} not found"}
        return template.model_dump()
    except Exception as e:
        return {"error": str(e)}

def main():
    mcp.run()

if __name__ == "__main__":
    main()
