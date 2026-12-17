"""Unit tests for vibe-aware clip auto-shortlist."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone

from backend.schemas import ClipManifest, MediaUsageEntry, MediaUsageIndex
from backend.services.clip_curator import default_shortlist_limit, shortlist_clips_for_vibe
from backend.services.overlay_craft import clip_is_publish_blocker


def _hash(seed: str) -> str:
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()


def _clip(
    seed: str,
    *,
    scene: str,
    hook: int,
    analyzed: bool = True,
) -> ClipManifest:
    h = _hash(seed)
    return ClipManifest(
        clip_hash=h,
        filename=f"{seed}.mp4",
        duration_sec=8.0,
        scene_tag=scene,
        mood="serene",
        camera_motion="static",
        hook_score=hook,
        best_segment_start=0.0,
        best_segment_end=4.0,
        text_safe_zone="center",
        visual_summary=f"{scene} clip",
        analyzed=analyzed,
        provider="offline_template",
    )


def test_default_limits_by_duration() -> None:
    assert default_shortlist_limit(15) == 12
    assert default_shortlist_limit(30) == 20


def test_prefers_high_hook_preferred_scene_over_heavy_reuse() -> None:
    pool = _clip("pool-fresh", scene="pool", hook=9)
    nature_used = _clip("nature-used", scene="nature", hook=8)
    spa_weak = _clip("spa-weak", scene="spa", hook=4)

    usage = MediaUsageIndex(
        clips={
            nature_used.clip_hash: MediaUsageEntry(
                times_planned=8,
                times_rendered=5,
                last_used_at=datetime.now(timezone.utc),
            ),
        }
    )
    vibe_cfg = {"preferred_scenes": ["pool", "architecture", "nature"]}
    picked = shortlist_clips_for_vibe(
        [spa_weak, nature_used, pool],
        usage,
        vibe_cfg,
        target_duration=15,
        limit=2,
    )
    assert [c.clip_hash for c in picked][0] == pool.clip_hash
    assert spa_weak.clip_hash not in {c.clip_hash for c in picked} or picked[-1].clip_hash == spa_weak.clip_hash


def test_respects_avoid_hashes() -> None:
    a = _clip("a", scene="pool", hook=10)
    b = _clip("b", scene="nature", hook=9)
    vibe_cfg = {"preferred_scenes": ["pool", "nature"]}
    picked = shortlist_clips_for_vibe(
        [a, b],
        MediaUsageIndex(),
        vibe_cfg,
        avoid_hashes={a.clip_hash},
        limit=1,
    )
    assert len(picked) == 1
    assert picked[0].clip_hash == b.clip_hash


def test_engagement_vibe_prefers_decor_over_lifestyle() -> None:
    lifestyle = _clip("lifestyle-balcony", scene="nature", hook=9).model_copy(
        update={"visual_summary": "Guest smiling on a balcony among trees.", "filename": "balcony.jpg"}
    )
    decor = _clip("hall-decor", scene="dining", hook=8).model_copy(
        update={
            "visual_summary": "Center aisle toward floral arch loveseat stage with maroon-sashed chairs.",
            "filename": "engagement_decor (1).jpeg",
        }
    )
    vibe_cfg = {
        "template_name": "Treebones: Engagement & Celebration Décor",
        "preferred_scenes": ["architecture", "dining", "people"],
        "overlays": ["Celebrate here", "", "For the couple"],
        "hook_caption": "For the couple",
    }
    picked = shortlist_clips_for_vibe(
        [lifestyle, decor],
        MediaUsageIndex(),
        vibe_cfg,
        target_duration=15,
        limit=1,
    )
    assert picked[0].clip_hash == decor.clip_hash


def test_coffee_vibe_prefers_cup_evidence_over_generic_nature() -> None:
    nature = _clip("hillside", scene="nature", hook=9).model_copy(
        update={"visual_summary": "Green hillside and trees in soft daylight.", "filename": "hill.jpg"}
    )
    coffee = _clip("outdoor-cup", scene="dining", hook=7).model_copy(
        update={
            "visual_summary": "Person at outdoor table with a cup of coffee among the trees.",
            "filename": "30.png",
        }
    )
    vibe_cfg = {
        "template_name": "Treebones: Coffee Outside",
        "preferred_scenes": ["dining", "nature", "food"],
        "overlays": ["Coffee outside", "", "Slow sip", "", "Among the trees"],
        "hook_caption": "Coffee tastes better outside",
    }
    picked = shortlist_clips_for_vibe(
        [nature, coffee],
        MediaUsageIndex(),
        vibe_cfg,
        target_duration=15,
        limit=1,
    )
    assert picked[0].clip_hash == coffee.clip_hash


def test_demotes_on_frame_text_clips() -> None:
    clean = _clip("clean-nature", scene="nature", hook=8)
    burned = _clip("burned-sign", scene="nature", hook=9).model_copy(
        update={
            "visual_summary": "Wooden sign reading Treebones at the trailhead.",
        }
    )
    picked = shortlist_clips_for_vibe(
        [burned, clean],
        MediaUsageIndex(),
        {"preferred_scenes": ["nature"]},
        target_duration=15,
        limit=1,
    )
    assert len(picked) == 1
    assert picked[0].clip_hash == clean.clip_hash


def test_excludes_foreign_venue_and_capcut() -> None:
    clean = _clip("treebones-path", scene="nature", hook=7)
    foreign = _clip("other-hall", scene="architecture", hook=10).model_copy(
        update={"visual_summary": "Entrance to CHISAPANI SEMINAR HALL with floral arch."}
    )
    capcut = _clip("stolen-night", scene="nature", hook=10).model_copy(
        update={
            "visual_summary": "Night terrace with CapCut watermark ID: jostu_hotplace.",
            "filename": "capcut_export.mp4",
        }
    )
    assert clip_is_publish_blocker(foreign)
    assert clip_is_publish_blocker(capcut)
    picked = shortlist_clips_for_vibe(
        [foreign, capcut, clean],
        MediaUsageIndex(),
        {"preferred_scenes": ["nature", "architecture"]},
        target_duration=15,
        limit=2,
    )
    assert clean.clip_hash in {c.clip_hash for c in picked}
    assert foreign.clip_hash not in {c.clip_hash for c in picked}
    assert capcut.clip_hash not in {c.clip_hash for c in picked}


def test_coffee_demotes_food_without_cup() -> None:
    food = _clip("plate-only", scene="food", hook=9).model_copy(
        update={"visual_summary": "Top-down plated brunch omelet and potatoes."}
    )
    coffee = _clip("cup-table", scene="dining", hook=6).model_copy(
        update={"visual_summary": "Outdoor table with a cup of coffee and tissue box."}
    )
    vibe_cfg = {
        "template_name": "Treebones: Coffee Outside",
        "preferred_scenes": ["dining", "nature", "food"],
        "overlays": ["Coffee outside", "", "Slow sip"],
        "hook_caption": "Coffee tastes better outside",
    }
    picked = shortlist_clips_for_vibe(
        [food, coffee],
        MediaUsageIndex(),
        vibe_cfg,
        target_duration=15,
        limit=1,
    )
    assert picked[0].clip_hash == coffee.clip_hash


def test_friends_prefers_people_over_food_plate() -> None:
    food = _clip("shared-plate", scene="food", hook=9).model_copy(
        update={"visual_summary": "Gourmet plates on a granite table."}
    )
    people = _clip("guests-laugh", scene="people", hook=7).model_copy(
        update={"visual_summary": "Friends laughing together on the hillside deck."}
    )
    vibe_cfg = {
        "template_name": "Treebones: Friends and Time Together",
        "preferred_scenes": ["people", "dining", "food", "nature"],
        "overlays": ["Good company", "", "Time together"],
        "hook_caption": "Time well spent",
    }
    picked = shortlist_clips_for_vibe(
        [food, people],
        MediaUsageIndex(),
        vibe_cfg,
        target_duration=15,
        limit=1,
    )
    assert picked[0].clip_hash == people.clip_hash


def test_enforces_limit_and_scene_diversity() -> None:
    clips = [_clip(f"pool-{i}", scene="pool", hook=10 - i) for i in range(8)]
    clips += [_clip(f"food-{i}", scene="food", hook=9 - i) for i in range(4)]
    clips += [_clip(f"spa-{i}", scene="spa", hook=8 - i) for i in range(4)]

    picked = shortlist_clips_for_vibe(
        clips,
        MediaUsageIndex(),
        {"preferred_scenes": ["pool", "food", "spa"]},
        target_duration=15,
        limit=8,
        max_per_scene=3,
    )
    assert len(picked) == 8
    by_scene: dict[str, int] = {}
    for c in picked:
        by_scene[c.scene_tag] = by_scene.get(c.scene_tag, 0) + 1
    assert by_scene.get("pool", 0) <= 3
    assert len(by_scene) >= 2
