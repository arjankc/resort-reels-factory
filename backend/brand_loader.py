"""Load local hospitality brand packs from data/brands/<slug>/profile.json (gitignored)."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from backend.config import Settings, get_settings

logger = logging.getLogger(__name__)


class BrandCampaign(BaseModel):
    """Campaign vibe preset contributed by a local brand pack."""

    model_config = ConfigDict(extra="ignore")

    name: str = Field(min_length=1, max_length=120)
    preferred_scenes: list[str] = Field(default_factory=list)
    pacing: str = "medium_cinematic"
    min_seg_sec: float = 2.0
    max_seg_sec: float = 4.5
    default_transitions: list[str] = Field(default_factory=lambda: ["cut", "fade", "slide"])
    guidance: str = ""
    template_name: str = ""
    hook_caption: str = ""
    social_caption: str = ""
    hashtags: list[str] = Field(default_factory=list)
    overlays: list[str] = Field(default_factory=list)


class BrandProfile(BaseModel):
    """Compact brand profile used by EDL prompts and Studio."""

    model_config = ConfigDict(extra="ignore")

    slug: str = Field(min_length=1, max_length=64)
    resort_name: str = Field(min_length=1, max_length=160)
    website: str = ""
    location: str = ""
    brand_line: str = ""
    positioning: str = ""
    personality: list[str] = Field(default_factory=list)
    prefer_vocabulary: list[str] = Field(default_factory=list)
    avoid_phrases: list[str] = Field(default_factory=list)
    prompt_block: str = Field(min_length=1)
    day_visit_note: str = ""
    hashtag_preferences: list[str] = Field(default_factory=list)
    campaigns: list[BrandCampaign] = Field(default_factory=list)


def brands_root(settings: Settings | None = None) -> Path:
    cfg = settings or get_settings()
    return Path(cfg.data_path) / "brands"


def load_brand(slug: str | None, settings: Settings | None = None) -> BrandProfile | None:
    """Load and validate a brand profile by slug; return None if missing/invalid."""
    if not slug or not str(slug).strip():
        return None
    clean = str(slug).strip().lower()
    if not clean.replace("-", "").replace("_", "").isalnum():
        return None
    path = brands_root(settings) / clean / "profile.json"
    if not path.is_file():
        return None
    try:
        raw: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        if "slug" not in raw:
            raw["slug"] = clean
        return BrandProfile.model_validate(raw)
    except Exception as exc:  # noqa: BLE001 — local optional pack must not crash API
        logger.warning("Failed to load brand pack %s: %s", clean, exc)
        return None


def list_brands(settings: Settings | None = None) -> list[dict[str, Any]]:
    """Return lightweight brand summaries for Studio/health."""
    root = brands_root(settings)
    if not root.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for child in sorted(root.iterdir()):
        if not child.is_dir() or child.name.startswith("."):
            continue
        profile = load_brand(child.name, settings)
        if profile is None:
            continue
        out.append(
            {
                "slug": profile.slug,
                "resort_name": profile.resort_name,
                "brand_line": profile.brand_line,
                "positioning": profile.positioning,
                "campaigns": [c.name for c in profile.campaigns],
            }
        )
    return out


def format_brand_context(brand: BrandProfile | None) -> str:
    """LLM-ready brand section for EDL prompts."""
    if brand is None:
        return ""
    lines = [
        f"Brand: {brand.resort_name}",
        f"Brand line: {brand.brand_line}" if brand.brand_line else "",
        f"Positioning: {brand.positioning}" if brand.positioning else "",
        f"Location: {brand.location}" if brand.location else "",
        f"Day-visit policy: {brand.day_visit_note}" if brand.day_visit_note else "",
        "",
        brand.prompt_block.strip(),
    ]
    if brand.avoid_phrases:
        lines.append("Avoid phrases: " + "; ".join(brand.avoid_phrases[:20]))
    if brand.prefer_vocabulary:
        lines.append("Prefer vocabulary (when natural): " + ", ".join(brand.prefer_vocabulary[:16]))
    return "\n".join(line for line in lines if line is not None).strip() + "\n"


def campaign_as_vibe_cfg(campaign: BrandCampaign) -> dict[str, Any]:
    """Map a brand campaign onto the VIBE_DIRECTIONS dict shape."""
    return {
        "preferred_scenes": list(campaign.preferred_scenes),
        "pacing": campaign.pacing,
        "min_seg_sec": float(campaign.min_seg_sec),
        "max_seg_sec": float(campaign.max_seg_sec),
        "default_transitions": list(campaign.default_transitions),
        "guidance": campaign.guidance,
        "template_name": campaign.template_name or campaign.name,
        "hook_caption": campaign.hook_caption,
        "social_caption": campaign.social_caption,
        "hashtags": list(campaign.hashtags),
        "overlays": list(campaign.overlays),
    }
