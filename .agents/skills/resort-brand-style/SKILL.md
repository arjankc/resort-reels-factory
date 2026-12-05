---
name: resort-brand-style
description: Hospitality brand tone, overlay copy, captions, and visual consistency for Resort Reels Factory. Use when writing overlays/captions/hashtags or checking brand fit; never invent resort names, amenities, awards, or offers.
---

# Resort brand style

## Scope

Support **multiple** hospitality businesses. Do not hardcode one property into general creative logic.

## Brand profiles (optional)

Suggested directory: `data/brands/<slug>.json` (Git-ignored contents; keep `.gitkeep`).

Optional fields:

- resort_name, location, target_audience
- positioning, personality
- approved_vocabulary / restricted_vocabulary
- colors, preferred fonts
- caption_tone, hashtag_preferences, cta_preferences
- text_overlay_guidelines
- logo / asset references (paths only — never invent logos)

If no profile exists, use **neutral hospitality defaults**.

## Copy rules

- Reflect footage only (`visual_summary` / visible frames)
- No invented amenities, prices, awards, or offers
- Concise, natural language — avoid generic AI promo fluff
- Moderate hashtags; match vibe tone
- Overlays: 2–5 words; never taxonomy tags alone

## Visual consistency

Respect approved fonts/colors when provided; honor text safe zones and density; do not add logos the user did not supply.

App defaults today: Impact-style viral overlays via `FONT_FILE` / renderer — brand profiles may recommend overrides later without forking the renderer.

## Output

- Recommended creative tone
- Overlay-text guidance for the current EDL
- Caption + hashtag direction
- Visual consistency checks against the brand profile or neutral defaults
