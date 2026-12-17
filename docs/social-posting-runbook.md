# Social posting runbook (Treebones)

How to post QA-gated Resort Reels to Instagram / TikTok / Facebook. This is **not** the factory generate checklist — see [`reel-production-playbook.md`](./reel-production-playbook.md) for that.

**Batch log (what was scheduled):** [`social-posting-log-dec-2026.md`](./social-posting-log-dec-2026.md)

## Before you post (blockers)

1. **Music rights** — Confirm the bed is cleared for commercial use. Treebones beds in the Dec 2026 post queue are **cleared for use** (operator confirmed). New intake beds stay **intake-only** until cleared.
2. **Canonical file** — Use only paths in [`shippable-outputs.md`](./shippable-outputs.md) or playable copies under `data/tool_sandbox/post_queue/`. Ignore other `data/outputs/edl_*.mp4` drafts.
3. **Campaign honesty** — Do not post Coffee Outside until the cut shows cup/coffee-station evidence. Do not invent amenities in captions. Prefer **scene-matched** `*_caption.txt` over a generic brand paste.

## What to upload

| Platform | File | Caption | Cover |
|----------|------|---------|-------|
| Instagram Reels | Audible `*.mp4` (not `*_silent.mp4`) | Paste `*_caption.txt` | Prefer `*_cover.jpg` if present; else scrub to ~0.5s |
| Instagram / Facebook Stories | Same audible MP4 | Stories UI may not take a long caption — brand is in-video | Same cover / first clean frame |
| TikTok | Same audible MP4 | Same caption (trim if needed) | Same cover |
| Facebook Reels | Same | Same | Same |

Silent masters are for **in-app music attach** workflows only. If the factory bed is cleared, upload the audible MP4.

**Playable queue tip:** Prefer TV-range `yuv420p` + 48 kHz AAC copies in `post_queue/`. Avoid older still-heavy exports tagged `yuvj420p` / 96 kHz if VLC stalls.

## Export pack contents

After render, prefer `{edl_id}_export.zip` (also built under sandbox campaign folders):

- `{edl_id}.mp4` — 1080×1920 H.264 + AAC
- `{edl_id}_caption.txt` — hook, social caption, hashtags
- `{edl_id}_cover.jpg` — poster frame (~0.5s) when export pack ran with cover support
- `{edl_id}_silent.mp4` — optional remux without audio

API: `GET /api/media/outputs/{edl_id}/export-pack`  
Render jobs now build the zip automatically when possible.

## Preferred path: Meta Business Suite (IG + FB together)

Accounts: **Treebones Resort Nepal** (Facebook Page) + linked Instagram **treebonesnepal**. Timezone: **Asia/Kathmandu**.

### Reels (Create reel)

1. Open [Meta Business Suite](https://business.facebook.com/) → Planner / Content.
2. **Create reel**.
3. Under **Post to** / **Share to**, keep **both** Facebook Page and Instagram selected (requires professional IG linked to the Page).
4. Upload the audible MP4 from `data/tool_sandbox/post_queue/`.
5. Paste scene `*_caption.txt` (include location / phone / website footer).
6. Set cover from `*_cover.jpg` when the composer allows a cover frame.
7. **Schedule** into calendar gaps — do not collide with existing Planner holds (check Week view first).
8. Record campaign + datetime in the [batch log](./social-posting-log-dec-2026.md) (or a new dated log).

### Stories (Create story)

1. Planner → **Create story** (or Content → Stories).
2. **Share to** both Page + Instagram.
3. Upload the same audible MP4.
4. Under sharing options, turn **off** “Share your story as a Facebook reel” when the matching Reel is already scheduled — avoids duplicate Reel publishes.
5. Schedule FB + IG to the chosen datetime (set **both** date pickers; IG sometimes stays on “today” until clicked or the value is corrected).
6. Confirm toast: story successfully scheduled → appears on Planner.

### Meta agent / UI notes

- File pick is **operator-side**; agent cannot upload through the browser file chooser.
- Date/time spinbuttons are flaky under automation — prefer calendar day clicks + careful hour/minute/meridiem adjustments (or CDP keyboard on the spinbuttons).
- If a glass/overlay (`molten-glass-overlay`) blocks clicks, remove it or click through after dismiss.
- Accidental **Create post** (feed) flows should be cancelled; use **Create reel** / **Create story** only for this campaign.

## TikTok Studio

1. Open [TikTok Studio Upload](https://www.tiktok.com/tiktokstudio/upload) while logged into the Treebones account.
2. Upload the same audible MP4 (operator file pick).
3. **Paste** `*_caption.txt` into Description (recommended — see pitfalls below).
4. Settings → **Schedule** → date + time (24h picker; minutes in 5-minute steps). Timezone: local Kathmandu (GMT+5:45).
5. Privacy **Everyone**; leave HD / high-quality on.
6. Music copyright / Content check lite may still be running — continue via **Post now** on the “Continue to post?” dialog when scheduling; the scheduled time still applies.
7. Confirm on **Posts**: scheduled row shows blue clock + datetime + caption (not “No description”).

### TikTok agent pitfalls (Dec 2026)

TikTok Studio’s web uploader is **fragile under caption automation**:

| Do | Don’t |
|----|-------|
| Operator pastes caption; agent only sets Schedule + datetime + submit | Inject caption via `document.execCommand('insertText')` / paste hacks then click Schedule |
| Escape hashtag suggestion popovers before Schedule | Leave `#hashtag` suggestion overlays open |
| Verify Posts list after submit (caption + datetime) | Trust upload toast alone |
| Open a **fresh** Studio tab if you see “Something went wrong” | Hammer Retry on a dead upload session |

Injecting into the Draft.js description field often works once, then the SPA crashes on the next Schedule click. Recovery usually requires a new tab + re-upload. **Schedule-only automation after a human paste is the reliable path.**

Scheduled posts often show Edit/Analytics icons as **not-allowed**; overflow menu may only offer **Delete**. Fix bad captions by delete + re-schedule, or wait until edit is allowed.

Filename leftovers (e.g. `02_take_a_break` prepended to the description) can stick if the default title wasn’t fully cleared before paste — clear Description before pasting.

## Alternate (single-app)

1. Unzip the canonical pack for the campaign.
2. Open the MP4 once; confirm opener hook, no stacked text on signage, end CTA.
3. Upload audible MP4 → set cover from `*_cover.jpg` or first clean frame.
4. Paste caption; keep brand line once; no price/award claims unless verified current.
5. Location: Treebones / Lakuri only if accurate for the footage.
6. Record in a simple sheet: campaign, zip name, platform, post date, music clearance (Y/N).

## Ready vs hold

| Set | Status | Notes |
|-----|--------|-------|
| Post queue `01` Coffee Outside / `02` Take a Break / `03` Day at Your Pace | **Scheduled** Dec 2026 on Meta (Reels + Stories) + TikTok | See [batch log](./social-posting-log-dec-2026.md) |
| Clean batch `edl_clean_01`–`09` | Post when music cleared | Day-visit arc; QA ready in clean_build report |
| Engagement décor | Post when music cleared | Décor shortlist |
| Stay Longer / Golden Hour / Food / Nature / Friends / Weekend | Post when music cleared | Campaign samples |
| Coffee Outside **v2** / Take a Break **v2** masters | Prefer queue copies above for this drop | Queue files are the playable uploads used |

## Related

- [`social-posting-log-dec-2026.md`](./social-posting-log-dec-2026.md) — scheduled datetimes + follow-ups
- [`shippable-outputs.md`](./shippable-outputs.md)
- [`reel-production-playbook.md`](./reel-production-playbook.md)
- Skill: `.agents/skills/reel-render-qa/SKILL.md`
