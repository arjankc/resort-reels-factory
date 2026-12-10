---
name: resort-brand-style
description: Hospitality brand tone, overlay copy, captions, and visual consistency for Resort Reels Factory. Use when writing overlays/captions/hashtags or checking brand fit; never invent resort names, amenities, awards, or offers.
---

# Resort brand style

## Scope

Support **multiple** hospitality businesses. Do not hardcode one property into general creative logic.

## Brand profiles (local)

Directory: `data/brands/<slug>/` (Git-ignored contents; keep `data/brands/.gitkeep`).

| File | Role |
|------|------|
| `profile.json` | Identity, `prompt_block`, campaigns, avoid/prefer language |
| `MASTER_BRIEF.md` | Full brief for deep creative sessions |
| `README.md` | Load order and safeguards |

When the user names a property (e.g. Treebones / Lakuri), load that slug first. Default slug for this workspace when mentioned: `treebones`.

Runtime: Studio sends `brand_id` on `POST /api/generate-edl`. Backend merges brand campaigns into vibe resolution via `backend/brand_loader.py` + `resolve_creative_direction`.

If no profile exists, use **neutral hospitality defaults**.

## Copy rules

- Reflect footage only (`visual_summary` / visible frames)
- No invented amenities, prices, awards, or offers
- Concise, natural language — avoid generic AI promo fluff
- Moderate hashtags; match vibe / brand campaign tone
- Overlays: 2–5 words; never taxonomy tags alone; never literal scene labels (`Floral doorway`, `Stage glow`, `Modern courtyard`, `Evening gatherings`)
- Empty overlay when the frame already has readable text — welcome boards **and** burned-in Snaptik/vlog titles, property logos, watermark captions (enforced via `clip_has_on_frame_text` in `overlay_craft`)
- Ground phrase banks to `scene_tag` / frame: never `Fresh air` on buffet/`food`/`dining`; never food lines on pure landscape without food evidence
- Prefer brand `prefer_vocabulary`; never use `avoid_phrases`
- Engagement décor: use campaign **Treebones: Engagement & Celebration Décor**; couple names only when present in analysis notes — see `docs/overlay-craft.md`
- **Smell test:** if the line still “works” with the video removed, it is probably a label — rewrite into a feeling or invite

## Treebones (when pack present)

- Positioning: Nature + Relaxed Luxury · line: Nature, at your pace.
- Prioritize day-visit walk-in framing unless the campaign is overnight/glamping.
- Historical buffet prices/vouchers in the brief are **not current**.
- Day-visit overlay arc that shipped well: `This kind of day` → `Good food nearby` → *(empty)* → `Breathe a little` → `Time well spent` → *(empty)* → `Come for the day`
- Prefer phrases **per reel**; keep them **unique across a multi-reel batch** (no stamping `Good food nearby` / `Quiet corners` on every reel) — see `docs/reel-batch-decisions.md`
- Use the brand line **once** (hook or one mid beat), not on every text beat
- Prefer invites over nouns: `Come for the day`, `Time well spent`, `Breathe a little` — not `Architecture`, `Dining`, `Pool area`

## Visual consistency

Respect approved fonts/colors when provided; honor text safe zones and density; do not add logos the user did not supply.

App defaults today: hospitality editorial overlays (Segoe/Georgia-first, soft stroke, fade/slide-in) via `FONT_FILE` / `overlay_style` + renderer — brand profiles may recommend overrides later without forking the renderer.

## Output

- Recommended creative tone
- Overlay-text guidance for the current EDL
- Caption + hashtag direction
- Visual consistency checks against the brand profile or neutral defaults
