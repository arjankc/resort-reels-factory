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
- Overlays: 2–5 words; never taxonomy tags alone; never literal scene labels (`Floral doorway`, `Stage glow`)
- Empty overlay when the frame already has readable signage / welcome boards (enforced in `overlay_craft`)
- Prefer brand `prefer_vocabulary`; never use `avoid_phrases`
- Engagement décor: use campaign **Treebones: Engagement & Celebration Décor**; couple names only when present in analysis notes — see `docs/overlay-craft.md`

## Treebones (when pack present)

- Positioning: Nature + Relaxed Luxury · line: Nature, at your pace.
- Prioritize day-visit walk-in framing unless the campaign is overnight/glamping.
- Historical buffet prices/vouchers in the brief are **not current**.

## Visual consistency

Respect approved fonts/colors when provided; honor text safe zones and density; do not add logos the user did not supply.

App defaults today: hospitality editorial overlays (Segoe/Georgia-first, soft stroke, fade/slide-in) via `FONT_FILE` / `overlay_style` + renderer — brand profiles may recommend overrides later without forking the renderer.

## Output

- Recommended creative tone
- Overlay-text guidance for the current EDL
- Caption + hashtag direction
- Visual consistency checks against the brand profile or neutral defaults
