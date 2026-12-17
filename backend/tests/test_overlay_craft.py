"""Programmatic overlay craft — signage gaps, couple names, engagement beats."""

from __future__ import annotations

from backend.schemas import ClipManifest, EDLSegment
from backend.services.edl_service import is_weak_overlay_text, sanitize_story_copy
from backend.services.overlay_craft import (
    apply_overlay_craft,
    clip_has_on_frame_text,
    clip_is_foreign_venue,
    clip_is_publish_blocker,
    extract_named_subjects,
    is_literal_scene_label,
    library_looks_like_engagement,
)


def _clip(i: int, *, tag: str, summary: str, filename: str = "shot.jpg") -> ClipManifest:
    return ClipManifest(
        clip_hash=f"{i}" * 64,
        filename=filename,
        duration_sec=4.0,
        scene_tag=tag,
        mood="warm",
        camera_motion="static",
        hook_score=7,
        best_segment_start=0.0,
        best_segment_end=2.5,
        text_safe_zone="top",
        visual_summary=summary,
        analyzed=True,
        provider="offline_template",
    )


def _seg(clip: ClipManifest, text: str) -> EDLSegment:
    return EDLSegment(
        segment_id="seg_01",
        clip_hash=clip.clip_hash,
        trim_start=0.0,
        trim_end=2.0,
        transition="cut",
        overlay_text=text,
        text_position="top",
    )


def test_capcut_and_foreign_venue_blockers() -> None:
    capcut = _clip(
        3,
        tag="nature",
        summary="Rooftop night view with CapCut logo overlay ID: jostu_hotplace.",
        filename="night.mp4",
    )
    hall = _clip(
        4,
        tag="architecture",
        summary="Doorway into CHISAPANI SEMINAR HALL decorated for an event.",
        filename="hall.mp4",
    )
    assert clip_has_on_frame_text(capcut)
    assert clip_is_publish_blocker(capcut)
    assert clip_is_foreign_venue(hall)
    assert clip_is_publish_blocker(hall)


def test_signage_and_literal_labels() -> None:
    board = _clip(
        1,
        tag="architecture",
        summary="Welcome board with calligraphy reading Shikha & Raunak among marigold garlands.",
        filename="welcome_board.jpeg",
    )
    assert clip_has_on_frame_text(board)
    burned = _clip(
        9,
        tag="mountain_view",
        summary=(
            "Night terrace overlooking city lights. The text 'BUT' is visible in the top left corner, "
            "suggesting a burned-in social caption."
        ),
        filename="snaptik_night.mp4",
    )
    branded = _clip(
        8,
        tag="spa",
        summary='Turquoise wall with the text "TREEBONES" and a circular window toward the pool.',
        filename="pool_entry.mp4",
    )
    titled = _clip(
        6,
        tag="activity",
        summary=(
            "Hikers on a forest trail. On-screen title text is burned in at the top: "
            '"Hike from Treebones Resort to Lakuri Bhanjyang (Part I)".'
        ),
        filename="hike.mp4",
    )
    assert clip_has_on_frame_text(burned)
    assert clip_has_on_frame_text(branded)
    assert clip_has_on_frame_text(titled)
    labeled = _clip(
        5,
        tag="architecture",
        summary="Entrance wall labeled 'TREEBONES' beside a circular window.",
        filename="43.png",
    )
    reading = _clip(
        4,
        tag="architecture",
        summary="Wooden sign reading Treebones Resort at the driveway.",
        filename="driveway.mp4",
    )
    assert clip_has_on_frame_text(labeled)
    assert clip_has_on_frame_text(reading)
    clean = _clip(7, tag="nature", summary="Hammock under trees in soft daylight.")
    assert not clip_has_on_frame_text(clean)
    assert is_literal_scene_label("Floral doorway")
    assert is_literal_scene_label("Stage glow")
    assert is_literal_scene_label("Hall is ready")
    assert not is_literal_scene_label("Step inside")
    assert is_weak_overlay_text("Floral doorway", forbidden=frozenset())


def test_extract_couple_names_and_engagement_detect() -> None:
    clips = [
        _clip(1, tag="architecture", summary="Floral arch entrance with marigold garlands."),
        _clip(
            2,
            tag="architecture",
            summary="Welcome board showing Shikha & Raunak in gold lettering.",
        ),
        _clip(3, tag="activity", summary="Red carpet aisle toward the engagement stage."),
    ]
    assert extract_named_subjects(clips) == "Shikha & Raunak"
    assert library_looks_like_engagement(clips)


def test_apply_overlay_craft_empties_signage_and_names_opener() -> None:
    floral = _clip(1, tag="architecture", summary="Floral doorway garland at the hall entrance.")
    board = _clip(
        2,
        tag="architecture",
        summary="Welcome board with names Shikha & Raunak in calligraphy.",
    )
    stage = _clip(3, tag="activity", summary="Decorated engagement stage with soft lights.")
    aisle = _clip(4, tag="activity", summary="Red carpet aisle lined with flowers.")
    clips = [floral, board, stage, aisle]
    segments = [
        _seg(floral, "Floral doorway"),
        _seg(board, "Hall is ready"),
        _seg(stage, "Stage glow"),
        _seg(aisle, "Red carpet"),
    ]
    # Fix segment ids
    for i, seg in enumerate(segments, start=1):
        segments[i - 1] = seg.model_copy(update={"segment_id": f"seg_{i:02d}"})

    crafted = apply_overlay_craft(segments, clips, force_engagement=True)
    overlays = [s.overlay_text for s in crafted]
    assert overlays[0] == "Shikha & Raunak"
    assert overlays[1] == ""  # signage
    assert overlays[2]  # story beat
    assert "glow" not in overlays[2].lower()
    assert overlays[3]


def test_sanitize_engagement_campaign_recipe() -> None:
    floral = _clip(1, tag="architecture", summary="Marigold floral doorway into the celebration hall.")
    board = _clip(
        2,
        tag="architecture",
        summary="Welcome sign board with Shikha & Raunak lettering.",
    )
    stage = _clip(3, tag="activity", summary="Engagement stage backdrop with warm lamps.")
    clips = [floral, board, stage]
    vibe_cfg = {
        "template_name": "Treebones Engagement Celebration Decor",
        "guidance": "Engagement décor story. Empty overlay on signage frames.",
        "overlays": ["Celebrate here", "", "Step inside", "", "The hall waits"],
        "hook_caption": "For the couple",
        "social_caption": "Florals and light for the couple at Treebones.",
        "hashtags": ["#TreebonesResort", "#EngagementDecor", "#LakuriPhedi"],
        "avoid_phrases": ["escape to paradise"],
    }
    segments = [
        EDLSegment(
            segment_id=f"seg_{i:02d}",
            clip_hash=c.clip_hash,
            trim_start=0.0,
            trim_end=2.2,
            transition="cut",
            overlay_text=text,
            text_position="top",
        )
        for i, (c, text) in enumerate(
            zip(clips, ["Floral doorway", "Hall is ready", "Stage glow"], strict=True),
            start=1,
        )
    ]
    cleaned, hook, _social, tags = sanitize_story_copy(
        segments=segments,
        hook_caption="Escape",
        social_post_caption="Luxury",
        hashtags=["#Escape"],
        clips=clips,
        vibe_cfg=vibe_cfg,
        avoid_overlay_phrases=set(),
    )
    overlays = [s.overlay_text for s in cleaned]
    assert overlays[0] == "Shikha & Raunak"
    assert overlays[1] == ""
    assert overlays[2]
    assert "glow" not in overlays[2].lower()
    assert "Shikha" in hook or "couple" in hook.lower()
    assert len(tags) >= 2
