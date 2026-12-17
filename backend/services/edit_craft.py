"""Viral / hospitality edit craft — transitions, VFX, and hook-first pacing.

Encodes short-form rules that matter for Reels/TikTok without inventing footage:
- hard-cut opener (first 1–2s wins or loses the scroll)
- cut-heavy mid, one showcase xfade, soft close
- flash only near musical drops; warm_grade on amenity proof
- never stack too many overlaps (mushy hospitality edits)
- viral_cut: denser jump cuts + whoosh/impact SFX on hits
"""

from __future__ import annotations

from typing import Any, Literal

from backend.schemas import (
    ClipManifest,
    EDLSegment,
    SegmentVfx,
    SfxHit,
    TransitionType,
    is_overlap_transition,
    segment_timeline_starts,
)

SlotRole = Literal["opener", "proof", "drop", "bridge", "close"]

# Prefer these as the single "showcase" mid-reel move.
_SHOWCASE = ("wipe", "slide", "circleopen", "zoom_in")
_SOFT_CLOSE = ("fadeblack", "fade", "cut")
_ENERGY_MID = ("cut", "cut", "zoom_in", "wipe", "cut", "slide")
_SLOW_MID = ("cut", "fade", "slide", "fadeblack", "zoom_out", "slide")
_VIRAL_TRANSITIONS = ["cut", "cut", "zoom_in", "wipe", "cut", "slide", "cut", "zoom_in"]


def apply_viral_cut_overrides(vibe_cfg: dict[str, Any]) -> dict[str, Any]:
    """Force fast-montage densification while keeping campaign story/overlays."""
    cfg = dict(vibe_cfg)
    cfg["pacing"] = "fast_montage"
    cfg["min_seg_sec"] = 1.05
    cfg["max_seg_sec"] = 2.15
    cfg["default_transitions"] = list(_VIRAL_TRANSITIONS)
    cfg["viral_cut"] = True
    guidance = str(cfg.get("guidance") or "").rstrip()
    extra = (
        "Viral cut mode: dense beat-synced jump cuts, flash on the drop, "
        "whoosh into showcase transitions, impact on hard cuts — keep overlays sparse."
    )
    cfg["guidance"] = f"{guidance}\n{extra}".strip() if guidance else extra
    tmpl = str(cfg.get("template_name") or "").strip()
    if tmpl and "viral" not in tmpl.lower():
        cfg["template_name"] = f"{tmpl} · Viral Cut"
    return cfg


def plan_sfx_hits(
    segments: list[EDLSegment],
    *,
    pacing: str,
    drop_idx: int | None,
    viral_cut: bool = False,
) -> list[SfxHit]:
    """Place sparse whoosh/impact hits under music for viral / fast montage."""
    if not segments or (pacing != "fast_montage" and not viral_cut):
        return []

    starts = segment_timeline_starts(segments)
    hits: list[SfxHit] = []
    used_at: set[float] = set()

    def _add(at: float, kind: Literal["whoosh", "impact"], gain_db: float) -> None:
        t = round(max(0.0, at), 3)
        key = round(t, 2)
        if key in used_at or t < 0.05:
            return
        used_at.add(key)
        hits.append(SfxHit(at_sec=t, kind=kind, gain_db=gain_db))

    for idx, seg in enumerate(segments):
        if idx == 0:
            continue
        at = starts[idx] if idx < len(starts) else 0.0
        role = slot_role(idx, len(segments), drop_idx=drop_idx)
        if role == "drop" or (drop_idx is not None and idx == drop_idx):
            _add(at, "impact", -6.0)
            continue
        if seg.transition in _SHOWCASE or seg.vfx == "flash":
            # Whoosh slightly before the transition lands
            _add(max(0.05, at - 0.08), "whoosh", -10.0)
            _add(at, "impact", -9.0)
            continue
        if seg.transition == "cut" and role in {"proof", "bridge"}:
            # Every other hard cut gets a light impact so it isn't wall-to-wall SFX
            if idx % 2 == 1:
                _add(at, "impact", -12.0)

    return hits[:48]


def slot_role(
    idx: int,
    n_segments: int,
    *,
    drop_idx: int | None = None,
) -> SlotRole:
    if idx <= 0:
        return "opener"
    if drop_idx is not None and idx == drop_idx:
        return "drop"
    if idx >= max(1, n_segments - 1):
        return "close"
    # Second beat is proof; middle is bridge.
    if idx == 1:
        return "proof"
    return "bridge"


def _recipe_for_pacing(pacing: str, bpm: float | None) -> list[str]:
    energetic = pacing in {"fast_montage", "medium_warm"} or (bpm is not None and bpm >= 125)
    calm = pacing in {"slow_relaxed"} or (bpm is not None and bpm > 0 and bpm <= 105)
    if energetic:
        return list(_ENERGY_MID)
    if calm:
        return list(_SLOW_MID)
    # medium_cinematic / medium_warm default
    return ["cut", "slide", "cut", "wipe", "zoom_in", "fade", "cut"]


def pick_transition_for_slot(
    idx: int,
    n_segments: int,
    *,
    pacing: str,
    bpm: float | None = None,
    drop_idx: int | None = None,
    recipe: list[str] | None = None,
    prev_transition: str | None = None,
) -> TransitionType:
    """Choose a transition *into* segment idx (segment 0 is always cut)."""
    role = slot_role(idx, n_segments, drop_idx=drop_idx)
    if role == "opener":
        return "cut"

    pool = [t for t in (recipe or _recipe_for_pacing(pacing, bpm)) if t]
    if not pool:
        pool = ["cut", "slide", "wipe"]

    if role == "drop":
        for cand in ("wipe", "circleopen", "zoom_in", "slide"):
            if cand in pool:
                return cand  # type: ignore[return-value]
        return "wipe"

    if role == "close":
        if pacing in {"slow_relaxed", "medium_cinematic", "medium_warm"}:
            return "fadeblack" if pacing != "medium_warm" else "fade"
        return "cut"

    # proof / bridge — prefer hard cuts; inject one showcase if prior was cut
    pick = pool[(idx - 1) % len(pool)]
    if prev_transition and is_overlap_transition(prev_transition) and is_overlap_transition(pick):
        return "cut"
    if role == "proof" and pacing.startswith("slow"):
        return "fade" if "fade" in pool else "slide"
    if pick not in {"cut", "fade", "fadeblack", "zoom_in", "zoom_out", "slide", "wipe", "circleopen"}:
        return "cut"
    return pick  # type: ignore[return-value]


def pick_vfx_for_slot(
    idx: int,
    *,
    role: SlotRole,
    pacing: str,
    clip: ClipManifest | None,
) -> SegmentVfx:
    """Sparse VFX: flash on drop, warm_grade on amenity proof — never on opener."""
    if role == "opener":
        return "none"
    if role == "drop" and pacing in {"fast_montage", "medium_warm", "medium_cinematic"}:
        return "flash"
    tag = (clip.scene_tag if clip else "").lower()
    warm_scenes = {
        "food",
        "dining",
        "spa",
        "room_view",
        "sunset",
        "nature",
        "architecture",
        "pool",
        "mountain_view",
    }
    if role in {"proof", "bridge", "close"} and tag in warm_scenes:
        if pacing in {"slow_relaxed", "medium_warm", "medium_cinematic"} or idx % 2 == 1:
            return "warm_grade"
    return "none"


def reshape_boundaries_for_hook(
    boundaries: list[float],
    target_duration: float,
    pacing: str,
    *,
    bpm: float | None = None,
) -> list[float]:
    """Force a short viral opener and a slightly longer close for CTA linger."""
    if not boundaries:
        return boundaries

    energetic = pacing == "fast_montage" or (bpm is not None and bpm >= 125)
    calm = pacing == "slow_relaxed"
    # Viral densification: sub-1.2s hook; still leave a readable CTA close.
    opener_target = 1.05 if pacing == "fast_montage" else (1.25 if energetic else (2.0 if calm else 1.6))
    close_min = 1.7 if pacing == "fast_montage" else (2.0 if energetic else (2.6 if calm else 2.3))

    out = [round(float(b), 3) for b in boundaries if b > 0]
    if not out:
        return [float(target_duration)]

    # Hook cut: pull first boundary earlier when the grid is sluggish.
    if out[0] > opener_target + 0.35:
        out[0] = round(opener_target, 3)
    elif out[0] < opener_target * 0.75 and len(out) > 1:
        # Avoid micro-openers under ~0.75s unless fast montage
        floor = 0.75 if pacing == "fast_montage" else (0.95 if energetic else 1.15)
        if out[0] < floor:
            out[0] = round(min(floor, out[1] * 0.45 if len(out) > 1 else floor), 3)

    # Ensure final boundary lands on target.
    out[-1] = float(target_duration)

    # Lengthen close: if last segment is tiny, pull previous boundary earlier.
    if len(out) >= 2:
        last_len = out[-1] - out[-2]
        if last_len < close_min:
            new_prev = round(max(out[-3] + 0.9 if len(out) >= 3 else opener_target, out[-1] - close_min), 3)
            if new_prev > out[0] + 0.5:
                out[-2] = new_prev

    # Drop duplicates / non-increasing (allow denser jumps in viral mode)
    min_gap = 0.28 if pacing == "fast_montage" else 0.45
    cleaned: list[float] = []
    last = 0.0
    for ts in out:
        if ts <= last + min_gap:
            continue
        cleaned.append(round(ts, 3))
        last = ts
    if not cleaned or cleaned[-1] < target_duration - 0.05:
        cleaned.append(float(target_duration))
    else:
        cleaned[-1] = float(target_duration)
    return cleaned


def estimate_drop_index(
    boundaries: list[float],
    drop_timestamp: float | None,
    audio_start_sec: float,
) -> int | None:
    """Map absolute audio drop time onto a segment index (skip opener)."""
    if drop_timestamp is None or not boundaries:
        return None
    rel = float(drop_timestamp) - float(audio_start_sec)
    if rel <= 0.8:
        return None
    # Segment i covers (prev, boundaries[i]]
    prev = 0.0
    best_i = 1
    best_dist = float("inf")
    for i, end in enumerate(boundaries):
        mid = (prev + end) / 2.0
        dist = abs(mid - rel)
        if i > 0 and dist < best_dist:
            best_dist = dist
            best_i = i
        prev = end
    return best_i if best_i > 0 else None


def opener_hook_boost(hook_score: int, idx: int, drop_idx: int | None) -> float:
    """Extra ranking weight so the scroll-stopping clip wins slot 0 (and the drop)."""
    if idx == 0:
        return float(hook_score) * 3.0 + 8.0
    if drop_idx is not None and idx == drop_idx:
        return float(hook_score) * 2.0 + 4.0
    return float(hook_score) * 0.35


def attach_viral_sfx(
    edl: Any,
    *,
    pacing: str,
    viral_cut: bool,
    drop_timestamp: float | None = None,
    audio_start_sec: float = 0.0,
) -> Any:
    """Stamp ``viral_cut`` + ``sfx_hits`` onto a reconciled EDL when appropriate."""
    from backend.schemas import EditDecisionList

    if not isinstance(edl, EditDecisionList):
        return edl
    is_viral = bool(viral_cut or pacing == "fast_montage" or edl.viral_cut)
    if not is_viral:
        return edl
    drop_idx = estimate_drop_index(
        # Approximate boundaries from segment ends on a linear clock (good enough for SFX).
        [round(sum(s.trim_end - s.trim_start for s in edl.segments[: i + 1]), 3) for i in range(len(edl.segments))],
        drop_timestamp,
        audio_start_sec,
    )
    hits = plan_sfx_hits(edl.segments, pacing=pacing, drop_idx=drop_idx, viral_cut=True)
    notes = list(edl.notes)
    if hits and not any("Viral cut" in n for n in notes):
        notes.append("Viral cut: denser beat grid + whoosh/impact SFX under the bed.")
    return edl.model_copy(update={"sfx_hits": hits, "viral_cut": True, "notes": notes})
