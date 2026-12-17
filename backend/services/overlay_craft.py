"""Programmatic overlay craft — story hooks, empty signage beats, grounded copy.

Runs inside sanitize_story_copy / offline templates so generate-edl produces
publishable overlays without hand-edited EDLs or agent one-offs.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from backend.schemas import ClipManifest, EDLSegment

# Frames that already carry readable text — overlays fight the signage /
# burned-in social captions (Snaptik/Reels downloads, property logos, etc.).
_ON_FRAME_TEXT_CUES = (
    "welcome board",
    "welcome sign",
    "name board",
    "names board",
    "sign board",
    "signage",
    "calligraphy",
    "lettering",
    "printed names",
    "couple names",
    "names on the",
    "names written",
    "welcome to",
    "chalkboard",
    "name plaque",
    # Burned-in / source captions (common on snaptik / social downloads)
    "the text ",
    "text '",
    'text "',
    "visible text",
    "on-screen text",
    "onscreen text",
    "burned-in",
    "burnt-in",
    "watermark",
    "caption reads",
    "caption visible",
    "top left corner",
    "top-left corner",
    "in the top left",
    "in the upper",
    "logo text",
    "reads \"",
    "reads '",
    "on-screen title",
    "onscreen title",
    "title text",
    "burned in",
    "burnt in",
    "part i)",
    "part ii)",
    "part 1)",
    "part 2)",
    # Common analysis phrasings that previously missed detection
    "sign reading",
    "sign that reads",
    "labeled '",
    'labeled "',
    "labelled '",
    'labelled "',
    "reading 'treebones'",
    'reading "treebones"',
    "subtitle",
    "subtitles",
    "lower third",
    "overlaid text",
    "words on screen",
    "text on screen",
    "menu board",
    "neon sign",
    "property logo",
    "logo wall",
    "branded wall",
    " snaptik",
    "tiktok watermark",
    "instagram watermark",
    # Editor / social export watermarks (Dec 2026 QA — CapCut IDs ship as failed posts)
    "capcut",
    "jostu_",
    "sujal",
    "sujal_editz",
    "_editz",
    " - my day",
    "- my day",
)

# Clip hashes confirmed publish-blocked by frame QA (watermark / bad source).
_PUBLISH_BLOCK_HASHES = frozenset(
    {
        # Outdoor bathtub balcony — burned-in `sujal_editz` (viral batch QA Dec 17)
        "2b510c2bc349cb597bbf39816747f18767e44214dc23164db74fe3514a4dc815",
        "7c1af8b806669049c6c7db094b21ba77711eca168d009c97a82728d95fcf1e7c",
    }
)

# Other venues / halls that are not Treebones — hard-exclude from publish shortlists.
_FOREIGN_VENUE_CUES = (
    "chisapani",
    "seminar hall",
    "seminar-hall",
    "wedding hall exterior",
)

# Noun-phrase labels that describe the shot instead of telling a story beat.
_LITERAL_LABEL_RE = re.compile(
    r"^(?:"
    r"(?:floral|decorated|red|white|gold|stage|hall|aisle|carpet|doorway|entrance|"
    r"garland|mandap|backdrop|curtain|lantern|candle|balloon)\s+\w+"
    r"|"
    r"\w+\s+(?:glow|doorway|carpet|aisle|stage|decor|setup|ready)"
    r"|"
    r"(?:hall|stage|aisle|room|space)\s+is\s+ready"
    r")$",
    re.IGNORECASE,
)

# Couple / guest-of-honor names: "Shikha & Raunak", "Ada and Ben"
_COUPLE_NAME_RE = re.compile(
    r"\b([A-Z][a-z]{1,20})\s*(?:&|and)\s*([A-Z][a-z]{1,20})\b"
)

_ENGAGEMENT_CUES = (
    "engagement",
    "wedding",
    "couple",
    "mandap",
    "aisle",
    "stage decor",
    "floral arch",
    "red carpet",
    "welcome board",
    "ceremony",
    "reception hall",
)

_ENGAGEMENT_FALLBACKS: dict[str, str] = {
    "architecture": "Step inside",
    "people": "For the couple",
    "activity": "Celebrate here",
    "nature": "Fresh florals",
    "food": "Worth gathering",
    "dining": "Worth gathering",
    "room_view": "The hall waits",
    "other": "Celebrate here",
}


def _evidence_blob(clip: ClipManifest) -> str:
    return " ".join(
        [
            clip.scene_tag or "",
            clip.mood or "",
            clip.visual_summary or "",
            clip.filename or "",
        ]
    ).lower()


def clip_has_on_frame_text(clip: ClipManifest | None) -> bool:
    """True when the frame already shows readable signage / name boards."""
    if clip is None:
        return False
    blob = _evidence_blob(clip)
    return any(cue in blob for cue in _ON_FRAME_TEXT_CUES)


def clip_is_foreign_venue(clip: ClipManifest | None) -> bool:
    """True when analysis/filename points at a non-Treebones venue."""
    if clip is None:
        return False
    blob = _evidence_blob(clip)
    return any(cue in blob for cue in _FOREIGN_VENUE_CUES)


def clip_is_publish_blocker(clip: ClipManifest | None) -> bool:
    """Hard exclude: foreign venues or editor watermarks that survive polish."""
    if clip is None:
        return True
    if clip.clip_hash in _PUBLISH_BLOCK_HASHES:
        return True
    blob = _evidence_blob(clip)
    if clip_is_foreign_venue(clip):
        return True
    if any(tok in blob for tok in ("capcut", "jostu_", "sujal", "sujal_editz", "_editz")):
        return True
    # FBDownloader / third-party scrapes often carry burned-in handles
    if "fbdownloader" in blob:
        return True
    return False


def is_literal_scene_label(text: str) -> bool:
    """True for descriptive labels like 'Floral doorway' or 'Stage glow'."""
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned:
        return False
    if _LITERAL_LABEL_RE.match(cleaned):
        return True
    tokens = cleaned.lower().split()
    # Two-word noun stacks that only name the prop/space
    if len(tokens) == 2 and tokens[1] in {
        "glow",
        "doorway",
        "carpet",
        "aisle",
        "stage",
        "decor",
        "setup",
        "arch",
        "mandap",
        "board",
        "sign",
    }:
        return True
    return False


def library_looks_like_engagement(clips: Iterable[ClipManifest]) -> bool:
    """Heuristic: décor / couple / ceremony language across the shortlist."""
    hits = 0
    for clip in clips:
        blob = _evidence_blob(clip)
        if any(cue in blob for cue in _ENGAGEMENT_CUES):
            hits += 1
    return hits >= 2


def extract_named_subjects(clips: Iterable[ClipManifest]) -> str | None:
    """Pull 'Name & Name' from visual summaries when present in footage notes."""
    for clip in clips:
        for source in (clip.visual_summary or "", clip.filename or ""):
            match = _COUPLE_NAME_RE.search(source)
            if match:
                left, right = match.group(1), match.group(2)
                if left.lower() == right.lower():
                    continue
                return f"{left} & {right}"
    return None


def engagement_overlay_for_clip(clip: ClipManifest | None, *, fallback: str = "") -> str:
    """Grounded 2–5 word beat for engagement / event décor footage."""
    if clip is None:
        return fallback
    if clip_has_on_frame_text(clip):
        return ""
    blob = _evidence_blob(clip)
    tag = (clip.scene_tag or "other").lower()
    if "carpet" in blob or "aisle" in blob:
        return "For the couple"
    if "stage" in blob or "mandap" in blob or "backdrop" in blob:
        return "The hall waits"
    if "door" in blob or "entrance" in blob or "arch" in blob or "garland" in blob:
        return "Step inside"
    if "floral" in blob or "flower" in blob or "marigold" in blob:
        return "Fresh florals"
    if tag == "people" or "couple" in blob or "guest" in blob:
        return "Celebrate here"
    return _ENGAGEMENT_FALLBACKS.get(tag, fallback or "Celebrate here")


def apply_overlay_craft(
    segments: list[EDLSegment],
    clips: list[ClipManifest],
    *,
    phrase_pool: list[str] | None = None,
    force_engagement: bool | None = None,
) -> list[EDLSegment]:
    """Rewrite overlays: empty on signage, named opener when known, story beats elsewhere.

    Does not invent amenities — only uses visual_summary / filename evidence and
    the campaign phrase pool.
    """
    clips_by_hash = {c.clip_hash: c for c in clips}
    engagement = (
        force_engagement
        if force_engagement is not None
        else library_looks_like_engagement(clips)
    )
    names = extract_named_subjects(clips) if engagement else None
    pool = [p.strip() for p in (phrase_pool or []) if p and p.strip()]
    pool_idx = 0
    names_placed = False
    crafted: list[EDLSegment] = []

    def next_pool_phrase() -> str:
        nonlocal pool_idx
        if not pool:
            return "Celebrate here" if engagement else "Stay awhile"
        phrase = pool[pool_idx % len(pool)]
        pool_idx += 1
        return phrase

    for idx, seg in enumerate(segments):
        clip = clips_by_hash.get(seg.clip_hash)
        overlay = (seg.overlay_text or "").strip()

        # Signage already speaks — never stack drawtext on top.
        if clip_has_on_frame_text(clip):
            crafted.append(seg.model_copy(update={"overlay_text": ""}))
            continue

        # Prefer couple names once, on the first non-signage beat (often the opener).
        if names and not names_placed:
            crafted.append(seg.model_copy(update={"overlay_text": names}))
            names_placed = True
            continue

        # Replace literal shot labels only — keep intentional empty recipe slots.
        if is_literal_scene_label(overlay):
            if engagement:
                overlay = engagement_overlay_for_clip(clip, fallback=next_pool_phrase())
            else:
                overlay = next_pool_phrase() if (idx == 0 or idx % 2 == 0) else ""

        crafted.append(seg.model_copy(update={"overlay_text": overlay}))

    return crafted


def _vibe_blob(vibe_cfg: dict) -> str:
    return " ".join(
        [
            str(vibe_cfg.get("template_name") or ""),
            str(vibe_cfg.get("guidance") or ""),
            str(vibe_cfg.get("hook_caption") or ""),
            " ".join(str(x) for x in (vibe_cfg.get("overlays") or [])),
        ]
    ).lower()


def vibe_suggests_engagement(vibe_cfg: dict) -> bool:
    """True when campaign name/guidance points at engagement / celebration décor."""
    blob = _vibe_blob(vibe_cfg)
    return any(
        token in blob
        for token in ("engagement", "wedding", "celebration décor", "celebration decor", "for the couple")
    )


def vibe_suggests_coffee(vibe_cfg: dict) -> bool:
    """True when campaign/overlays point at coffee / outdoor sip beats."""
    blob = _vibe_blob(vibe_cfg)
    return any(
        token in blob
        for token in (
            "coffee outside",
            "coffee",
            "slow sip",
            "roastery",
            "espresso",
            "latte",
        )
    )


def vibe_suggests_food(vibe_cfg: dict) -> bool:
    """True when campaign points at dining / plate evidence."""
    blob = _vibe_blob(vibe_cfg)
    return any(
        token in blob
        for token in (
            "food worth",
            "slowing down for",
            "canopy restaurant",
            "stay for lunch",
            "plate first",
            "good food",
        )
    )


def vibe_suggests_friends(vibe_cfg: dict) -> bool:
    """True when campaign points at people / company beats."""
    blob = _vibe_blob(vibe_cfg)
    return any(
        token in blob
        for token in (
            "friends and time",
            "friends",
            "time together",
            "good company",
            "with people",
            "bring your people",
        )
    )


def vibe_suggests_nature(vibe_cfg: dict) -> bool:
    """True when campaign points at hillside / atmosphere nature."""
    blob = _vibe_blob(vibe_cfg)
    return any(
        token in blob
        for token in (
            "nature and atmosphere",
            "golden hour",
            "weekend on the hillside",
            "among the trees",
            "hillside",
            "fresh air",
        )
    )
