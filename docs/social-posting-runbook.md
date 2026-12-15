# Social posting runbook (Treebones)

How to post QA-gated Resort Reels to Instagram / TikTok / Facebook. This is **not** the factory generate checklist — see [`reel-production-playbook.md`](./reel-production-playbook.md) for that.

## Before you post (blockers)

1. **Music rights** — Confirm the bed in the export pack is cleared for commercial use on the target platform. Snaptik / TikTok-sourced beds are **intake-only** until replaced with licensed or original audio and the reel is re-rendered.
2. **Canonical file** — Use only paths in [`shippable-outputs.md`](./shippable-outputs.md). Ignore other `data/outputs/edl_*.mp4` drafts.
3. **Campaign honesty** — Do not post Coffee Outside until the cut shows cup/coffee-station evidence. Do not invent amenities in captions.

## What to upload

| Platform | File | Caption | Cover |
|----------|------|---------|-------|
| Instagram Reels | Audible `*.mp4` (not `*_silent.mp4`) | Paste `*_caption.txt` | Prefer `*_cover.jpg` if present; else scrub to ~0.5s |
| TikTok | Same audible MP4 | Same caption (trim if needed) | Same cover |
| Facebook Reels | Same | Same | Same |

Silent masters are for **in-app music attach** workflows only. If the factory bed is cleared, upload the audible MP4.

## Export pack contents

After render, prefer `{edl_id}_export.zip` (also built under sandbox campaign folders):

- `{edl_id}.mp4` — 1080×1920 H.264 + AAC
- `{edl_id}_caption.txt` — hook, social caption, hashtags
- `{edl_id}_cover.jpg` — poster frame (~0.5s) when export pack ran with cover support
- `{edl_id}_silent.mp4` — optional remux without audio

API: `GET /api/media/outputs/{edl_id}/export-pack`  
Render jobs now build the zip automatically when possible.

## Post steps (manual)

1. Unzip the canonical pack for the campaign.
2. Open the MP4 once; confirm opener hook, no stacked text on signage, end CTA.
3. Upload audible MP4 → set cover from `*_cover.jpg` or first clean frame.
4. Paste caption; keep brand line once; no price/award claims unless verified current.
5. Location: Treebones / Lakuri only if accurate for the footage.
6. Record in a simple sheet: campaign, zip name, platform, post date, music clearance (Y/N).

## Ready vs hold

| Set | Status | Notes |
|-----|--------|-------|
| Clean batch `edl_clean_01`–`09` | Post when music cleared | Day-visit arc; QA ready in clean_build report |
| Engagement décor | Post when music cleared | Décor shortlist |
| Stay Longer / Golden Hour / Food / Nature / Friends / Weekend | Post when music cleared | Campaign samples |
| Coffee Outside **v2** | Post when music cleared | Cup evidence + coffee overlays |
| Take a Break **v2** | Post when music cleared | Clean opener; prefer over v1 |

## Related

- [`shippable-outputs.md`](./shippable-outputs.md)
- [`reel-production-playbook.md`](./reel-production-playbook.md)
- Skill: `.agents/skills/reel-render-qa/SKILL.md`
