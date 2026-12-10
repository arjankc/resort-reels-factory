"""Local brand pack loading and creative-direction merge."""

from __future__ import annotations

import json
from pathlib import Path

from backend.brand_loader import format_brand_context, list_brands, load_brand
from backend.config import Settings
from backend.schemas import GenerateEDLRequest
from backend.services.edl_service import resolve_creative_direction


def _write_demo_brand(root: Path) -> None:
    pack = root / "brands" / "demo"
    pack.mkdir(parents=True)
    profile = {
        "slug": "demo",
        "resort_name": "Demo Hills",
        "brand_line": "Slow days here.",
        "positioning": "Nature + Comfort",
        "prompt_block": "BRAND: Demo Hills. Never invent amenities. Prefer day visits.",
        "avoid_phrases": ["hidden gem", "ultimate luxury"],
        "hashtag_preferences": ["#DemoHills"],
        "campaigns": [
            {
                "name": "Demo: Day Visit",
                "preferred_scenes": ["nature", "dining"],
                "pacing": "medium_cinematic",
                "min_seg_sec": 2.0,
                "max_seg_sec": 4.0,
                "default_transitions": ["cut", "fade"],
                "guidance": "Day visit arc for Demo Hills.",
                "template_name": "Demo Day",
                "hook_caption": "Slow days here",
                "social_caption": "Come for the afternoon.",
                "hashtags": ["#DemoHills", "#DayOut"],
                "overlays": ["Slow days", "", "Come by"],
            }
        ],
    }
    (pack / "profile.json").write_text(json.dumps(profile), encoding="utf-8")


def test_load_and_list_brands(tmp_path: Path) -> None:
    _write_demo_brand(tmp_path)
    settings = Settings(DATA_DIR=str(tmp_path))
    brand = load_brand("demo", settings)
    assert brand is not None
    assert brand.resort_name == "Demo Hills"
    listed = list_brands(settings)
    assert len(listed) == 1
    assert listed[0]["slug"] == "demo"
    assert listed[0]["campaigns"] == ["Demo: Day Visit"]
    assert load_brand("missing", settings) is None


def test_resolve_creative_direction_uses_campaign(tmp_path: Path) -> None:
    _write_demo_brand(tmp_path)
    settings = Settings(DATA_DIR=str(tmp_path))
    name, cfg, brand = resolve_creative_direction(
        "Demo: Day Visit",
        brand_id="demo",
        settings=settings,
    )
    assert brand is not None
    assert name == "Demo: Day Visit"
    assert "Day visit arc" in cfg["guidance"]
    assert "Demo Hills" in cfg["guidance"]
    assert cfg["hook_caption"] == "Slow days here"
    assert "#DemoHills" in cfg["hashtags"]
    ctx = format_brand_context(brand)
    assert "Never invent amenities" in ctx
    assert "hidden gem" in ctx.lower()


def test_generate_edl_request_accepts_brand_id() -> None:
    req = GenerateEDLRequest(
        clip_hashes=["a" * 64],
        audio_hash="b" * 64,
        vibe="Treebones: Day at Your Pace",
        target_duration=15,
        brand_id="treebones",
    )
    assert req.brand_id == "treebones"


def test_sanitize_replaces_brand_avoid_phrases(tmp_path: Path) -> None:
    from backend.schemas import ClipManifest, EDLSegment, utc_now
    from backend.services.edl_service import sanitize_story_copy

    _write_demo_brand(tmp_path)
    settings = Settings(DATA_DIR=str(tmp_path))
    _name, vibe_cfg, _brand = resolve_creative_direction(
        "Demo: Day Visit",
        brand_id="demo",
        settings=settings,
    )
    clip = ClipManifest(
        clip_hash="a" * 64,
        filename="yard.mp4",
        duration_sec=5.0,
        scene_tag="nature",
        mood="calm hillside light",
        camera_motion="static",
        hook_score=8,
        best_segment_start=0.0,
        best_segment_end=2.5,
        text_safe_zone="top",
        visual_summary="Trees and a wooden deck in soft morning light.",
        analyzed=True,
        provider="offline_template",
        created_at=utc_now(),
    )
    segments = [
        EDLSegment(
            segment_id="seg_01",
            clip_hash=clip.clip_hash,
            trim_start=0.0,
            trim_end=2.0,
            transition="cut",
            overlay_text="Hidden gem paradise",
            text_position="top",
        )
    ]
    cleaned, hook, social, tags = sanitize_story_copy(
        segments=segments,
        hook_caption="Visit our hidden gem today",
        social_post_caption="Ultimate luxury awaits on the hillside.",
        hashtags=["#x"],
        clips=[clip],
        vibe_cfg=vibe_cfg,
        avoid_overlay_phrases=set(),
    )
    assert "hidden gem" not in cleaned[0].overlay_text.lower()
    assert "hidden gem" not in hook.lower()
    assert "ultimate luxury" not in social.lower()
    assert hook == "Slow days here"
    assert social == "Come for the afternoon."
    assert "#DemoHills" in tags
