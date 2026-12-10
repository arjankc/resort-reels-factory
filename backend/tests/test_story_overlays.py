"""Storytelling overlay sanitization for weak LLM taxonomy copy."""

from __future__ import annotations

from pathlib import Path

import pytest

from backend.config import Settings
from backend.schemas import AudioBeatMap, ClipManifest, EDLDraft, EDLSegment, EDLSegmentDraft
from backend.services.edl_service import (
    _taxonomy_forbidden_keys,
    get_vibe_config,
    grounded_overlay_for_clip,
    is_weak_hook_caption,
    is_weak_overlay_text,
    overlay_conflicts_with_clip,
    reconcile_edl_draft,
    sanitize_story_copy,
    uniquify_overlays_within_edl,
)


@pytest.fixture
def isolated_settings(tmp_path: Path) -> Settings:
    cfg = Settings(
        DATA_DIR=str(tmp_path / "data"),
        AI_PROVIDER="offline_template",
        GEMINI_API_KEY="",
        OLLAMA_BASE_URL="http://127.0.0.1:59999",
    )
    cfg.ensure_data_dirs()
    return cfg


def _clip(i: int, tag: str, mood: str) -> ClipManifest:
    return ClipManifest(
        clip_hash=f"{i}" * 64,
        filename=f"{tag}.mp4",
        duration_sec=6.0,
        scene_tag=tag,
        mood=mood,
        camera_motion="static",
        hook_score=5 + i,
        best_segment_start=0.0,
        best_segment_end=3.0,
        text_safe_zone="top",
        visual_summary=f"A resort {tag.replace('_', ' ')} moment with soft light.",
        analyzed=True,
        provider="ollama",
    )


def test_uniquify_overlays_within_edl() -> None:
    a = _clip(1, "nature", "calm")
    b = _clip(2, "food", "warm")
    segs = [
        EDLSegment(
            segment_id="seg_01",
            clip_hash=a.clip_hash,
            trim_start=0.0,
            trim_end=2.0,
            transition="cut",
            overlay_text="Fresh air",
            text_position="top",
        ),
        EDLSegment(
            segment_id="seg_02",
            clip_hash=b.clip_hash,
            trim_start=0.0,
            trim_end=2.0,
            transition="cut",
            overlay_text="Fresh air",
            text_position="top",
        ),
    ]
    out = uniquify_overlays_within_edl(segs)
    assert out[0].overlay_text == "Fresh air"
    assert out[1].overlay_text == ""


def test_grounded_overlay_avoids_recent_phrases() -> None:
    nature = _clip(1, "nature", "calm")
    assert (
        grounded_overlay_for_clip(
            "Fresh air",
            nature,
            phrase_pool=["Fresh air", "Among the trees", "Quiet green"],
            allow_empty=False,
            avoid_phrases={"fresh air", "among the trees"},
        )
        == "Quiet green"
    )


def test_nature_overlay_conflicts_with_food_clip() -> None:
    buffet = _clip(1, "food", "warm").model_copy(
        update={
            "visual_summary": "Buffet spread with warm dishes under string lights.",
            "filename": "buffet.mp4",
        }
    )
    hillside = _clip(2, "nature", "calm").model_copy(
        update={
            "visual_summary": "Hillside trees and open sky above the resort.",
            "filename": "hillside.mp4",
        }
    )
    assert overlay_conflicts_with_clip("Fresh air", buffet)
    assert not overlay_conflicts_with_clip("Fresh air", hillside)
    assert grounded_overlay_for_clip(
        "Fresh air",
        buffet,
        phrase_pool=["Fresh air", "Plate first", "Worth the plate"],
        allow_empty=False,
    ) == "Plate first"


def test_coffee_overlay_conflicts_with_pizza_clip() -> None:
    pizza = _clip(3, "food", "warm")
    pizza = pizza.model_copy(
        update={
            "visual_summary": "Woman eating pizza at an outdoor terrace table with condiments.",
            "filename": "pizza-terrace.mp4",
        }
    )
    coffee = _clip(4, "dining", "cozy")
    coffee = coffee.model_copy(
        update={
            "visual_summary": "Latte cup on a wooden outdoor table among the trees.",
            "filename": "coffee-outside.mp4",
        }
    )
    assert overlay_conflicts_with_clip("Coffee outside", pizza)
    assert not overlay_conflicts_with_clip("Coffee outside", coffee)
    # Nature lines also conflict on food tags — fall through to food-grounded copy.
    assert grounded_overlay_for_clip(
        "Coffee outside",
        pizza,
        phrase_pool=["Coffee outside", "Slow sip", "Among the trees"],
        allow_empty=False,
    ) == "Worth slowing down"
    assert grounded_overlay_for_clip(
        "Coffee outside",
        pizza,
        phrase_pool=["Coffee outside", "Slow sip", "Plate first"],
        allow_empty=False,
    ) == "Plate first"


def test_sanitize_grounds_coffee_copy_on_food_clip() -> None:
    clips = [
        _clip(1, "food", "warm").model_copy(
            update={"visual_summary": "Close-up of pizza shared at an outdoor table."}
        ),
        _clip(2, "nature", "calm"),
        _clip(3, "people", "warm"),
    ]
    vibe_cfg = {
        "overlays": ["Coffee outside", "", "Slow sip", "", "Among the trees"],
        "hook_caption": "Coffee tastes better outside",
        "social_caption": "A quieter cup among the trees.",
        "hashtags": ["#CoffeeOutside"],
        "avoid_phrases": [],
    }
    segments = [
        EDLSegment(
            segment_id="seg_01",
            clip_hash=clips[0].clip_hash,
            trim_start=0.0,
            trim_end=2.5,
            transition="cut",
            overlay_text="Coffee outside",
            text_position="center",
        ),
        EDLSegment(
            segment_id="seg_02",
            clip_hash=clips[1].clip_hash,
            trim_start=0.0,
            trim_end=2.0,
            transition="fade",
            overlay_text="",
            text_position="top",
        ),
        EDLSegment(
            segment_id="seg_03",
            clip_hash=clips[2].clip_hash,
            trim_start=0.0,
            trim_end=2.0,
            transition="cut",
            overlay_text="Slow sip",
            text_position="center",
        ),
    ]
    cleaned, _, _, _ = sanitize_story_copy(
        segments=segments,
        hook_caption="Coffee tastes better outside",
        social_post_caption="A quieter cup among the trees.",
        hashtags=["#CoffeeOutside"],
        clips=clips,
        vibe_cfg=vibe_cfg,
        avoid_overlay_phrases=set(),
    )
    assert "coffee" not in cleaned[0].overlay_text.lower()
    assert "sip" not in cleaned[2].overlay_text.lower()


def test_taxonomy_overlays_are_weak() -> None:
    clips = [_clip(1, "dining", "cozy"), _clip(2, "architecture", "serene")]
    forbidden = _taxonomy_forbidden_keys(clips)
    assert is_weak_overlay_text("Dining", forbidden=forbidden)
    assert is_weak_overlay_text("Cozy", forbidden=forbidden)
    assert is_weak_overlay_text("Architecture", forbidden=forbidden)
    assert is_weak_overlay_text("Room", forbidden=forbidden)
    assert is_weak_overlay_text("Serene spa", forbidden=forbidden)
    assert is_weak_overlay_text("Cozy room", forbidden=forbidden)
    assert not is_weak_overlay_text("Slow down here", forbidden=forbidden)
    assert not is_weak_overlay_text("Natural beauty", forbidden=forbidden)
    assert is_weak_hook_caption("Escape", forbidden=forbidden)
    assert not is_weak_hook_caption("POV: You found your quiet escape", forbidden=forbidden)


def test_sanitize_story_copy_replaces_taxonomy() -> None:
    clips = [
        _clip(1, "dining", "cozy"),
        _clip(2, "architecture", "serene"),
        _clip(3, "spa", "relaxed"),
        _clip(4, "room_view", "cozy"),
        _clip(5, "nature", "calm"),
    ]
    _, vibe_cfg = get_vibe_config("POV: Hidden Luxury Escape")
    segments = [
        EDLSegment(
            segment_id=f"seg_{i:02d}",
            clip_hash=c.clip_hash,
            trim_start=0.0,
            trim_end=2.0,
            transition="cut",
            overlay_text=text,
            text_position="top",
        )
        for i, (c, text) in enumerate(
            zip(clips, ["Dining", "Cozy", "Architecture", "Spa", "Room"], strict=True),
            start=1,
        )
    ]
    cleaned, hook, social, tags = sanitize_story_copy(
        segments=segments,
        hook_caption="Escape",
        social_post_caption="Luxury",
        hashtags=["#Escape"],
        clips=clips,
        vibe_cfg=vibe_cfg,
        avoid_overlay_phrases=set(),
    )
    overlays = [s.overlay_text for s in cleaned]
    assert overlays[0] == "POV: Hidden escape"
    assert overlays[1] == ""
    assert overlays[2] == "Slow down here"
    assert overlays[3] == ""
    assert overlays[4] == "Save this spot"
    assert "Escape" not in hook
    assert len(hook.split()) >= 3
    assert len(social) > 10
    assert len(tags) >= 3


def test_reconcile_rejects_taxonomy_overlays(isolated_settings) -> None:
    clips = [
        _clip(1, "dining", "cozy"),
        _clip(2, "architecture", "serene"),
        _clip(3, "spa", "relaxed"),
    ]
    audio = AudioBeatMap(
        audio_hash="a" * 64,
        filename="track.mp3",
        duration_sec=20.0,
        bpm=100.0,
        beat_timestamps=[i * 0.6 for i in range(30)],
        cut_timestamps=[2.0, 4.0, 6.0, 8.0, 10.0, 12.0, 14.0],
        drop_timestamp=8.0,
        energy_profile="medium",
        mood="uplifting",
        provider="offline_template",
    )
    draft = EDLDraft(
        template_name="Weak Taxonomy Draft",
        hook_caption="Escape",
        social_post_caption="Luxury",
        hashtags=["#Escape"],
        segments=[
            EDLSegmentDraft(
                clip_hash=clips[0].clip_hash,
                trim_start=0.0,
                trim_end=2.5,
                transition="cut",
                overlay_text="Dining",
                text_position="top",
            ),
            EDLSegmentDraft(
                clip_hash=clips[1].clip_hash,
                trim_start=0.0,
                trim_end=2.5,
                transition="cut",
                overlay_text="Architecture",
                text_position="top",
            ),
            EDLSegmentDraft(
                clip_hash=clips[2].clip_hash,
                trim_start=0.0,
                trim_end=2.5,
                transition="cut",
                overlay_text="Spa",
                text_position="top",
            ),
        ],
    )
    edl = reconcile_edl_draft(
        draft,
        clips=clips,
        audio=audio,
        vibe="POV: Hidden Luxury Escape",
        target_duration=15,
        provider="ollama",
        model="qwen2.5:7b",
        settings=isolated_settings,
    )
    overlays = [s.overlay_text.lower() for s in edl.segments]
    for banned in ("dining", "architecture", "spa", "cozy", "serene"):
        assert banned not in overlays
    assert edl.segments[0].overlay_text
    assert " " in edl.segments[0].overlay_text or ":" in edl.segments[0].overlay_text
    assert len(edl.hook_caption.split()) >= 3
