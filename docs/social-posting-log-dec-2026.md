# Social posting log — Dec 2026 batch (Treebones)

Record of the first multi-platform schedule for the post-queue reels. Operator uploaded media; agent scheduled in Meta Business Suite and TikTok Studio (Asia/Kathmandu, GMT+5:45).

**Accounts:** Facebook Page *Treebones Resort Nepal* · Instagram *treebonesnepal* · TikTok *@treebonesnepal*

**Queue folder:** `data/tool_sandbox/post_queue/`

**Brand footer (all captions):**

```
📍 Lakuri Phedi, Lalitpur
📞 01-591-7063
🌐 www.treebonesnepal.com
```

---

## Assets

| # | File | Caption file | Cover | Length |
|---|------|--------------|-------|--------|
| 1 | `01_coffee_outside.mp4` | `01_coffee_outside_caption.txt` | `01_coffee_outside_cover.jpg` | 15s · 1080×1920 |
| 2 | `02_take_a_break.mp4` | `02_take_a_break_caption.txt` | `02_take_a_break_cover.jpg` | 15s · 1080×1920 |
| 3 | `03_day_at_your_pace.mp4` | `03_day_at_your_pace_caption.txt` | — | 15s · 1080×1920 |

Captions are **scene-matched** (not the generic `00_brand_caption.txt`). Music beds for this queue: **cleared for commercial use** (operator confirmed).

---

## Schedule (Kathmandu)

Avoided colliding with existing Planner slots (notably Wed 11:00 AM / Thu 9:00 PM style holds already on the Meta calendar).

### Meta — Facebook + Instagram Reels

Scheduled earlier in the same campaign via Meta Business Suite **Create reel** → Share to both Page + IG. (Exact reel clock times live on the Meta Planner; stories below were aligned to leave gaps.)

### Meta — Facebook + Instagram Stories

| Video | Scheduled | Destinations | Notes |
|-------|-----------|--------------|-------|
| Coffee Outside | **Wed 16 Dec 2026 · 8:45 PM** | FB + IG | “Share story as reel” **off** (reels already scheduled) |
| Take a Break | **Fri 18 Dec 2026 · 8:00 PM** | FB + IG | Same |
| Day at Your Pace | **Sat 19 Dec 2026 · 11:00 AM** | FB + IG | Same |

### TikTok

| Video | Scheduled | Notes |
|-------|-----------|-------|
| Coffee Outside | **Wed 16 Dec 2026 · 8:45 PM** | Caption + footer OK |
| Take a Break | **Fri 18 Dec 2026 · 8:00 PM** | Caption OK but Studio kept a leftover `02_take_a_break` filename prefix — optional cleanup if edit opens later |
| Day at Your Pace | **Sat 19 Dec 2026 · 11:00 AM** | Caption OK (operator pasted; agent set schedule only) |

Privacy: Everyone · High-quality / HD upload on.

---

## Second-pass queue — QA gate + replacements

Frame QA: `data/tool_sandbox/clean_build_v2/QA_VERDICT.md`.

Raw `edl_v2_*` imperfect cuts quarantined → `post_queue/_quarantine_v2_failed/`.

### Ready to schedule (playable TV/48 kHz)

| Queue | Campaign | Source |
|-------|----------|--------|
| `04` | Day at Your Pace | day re-render `edl_5531c8578700` |
| `05` | Coffee Outside | curated cup-evidence `edl_afe114426105` |
| `06` | Food Worth Slowing | campaign sample `edl_food_slow_v1` (remux) |
| `07` | Nature and Atmosphere | nature re-render `edl_9906602bb8ee` |
| `08` | Friends and Time | campaign sample `edl_friends_together_v1` (soft) |
| `09` | Take a Break | v2 keep |
| `10` | Weekend on the Hillside | campaign sample `edl_weekend_hillside_v1` (remux) |
| `11` | Golden Hour | v2 keep |
| `12` | Stay a Little Longer | stay re-render `edl_fa2738cf561a` |

### Proposed slots (Kathmandu)

| Queue | Target |
|-------|--------|
| 04 / 05 | **Sun 20 Dec · 11:00 AM / 8:00 PM** |
| 06 / 07 | **Mon 21 Dec · 11:00 AM / 8:00 PM** |
| 08 / 09 | **Tue 22 Dec · 11:00 AM / 8:00 PM** |
| 10 | **Wed 23 Dec · 11:00 AM** |
| 11 | **Thu 24 Dec · 11:00 AM** |
| 12 | **Fri 25 Dec · 11:00 AM** |

## Second-pass Meta (Dec 16 evening)

| Queue | Meta slot (Kathmandu) | Notes |
|-------|----------------------|-------|
| 04 Day at Your Pace | **Sun 20 Dec · 11:00 AM** FB+IG | Caption pasted; Story/Threads off; auto CC off; toast confirmed |
| 05 Coffee Outside | **skipped** | Operator: not good → `post_queue/_skip_operator/` |
| 06 Food Worth Slowing | **Sun 20 Dec · 8:00 PM** FB+IG | Took 05’s evening slot; Story/Threads off; auto CC off |
| 07 Nature and Atmosphere | **Mon 21 Dec · 11:00 AM** FB+IG | Story/Threads off; auto CC off |
| 08 Friends and Time Together | **Tue 22 Dec · 11:00 AM** FB+IG | Story/Threads off; auto CC off |
| 09 Take a Break | **Tue 22 Dec · 8:00 PM** FB+IG | Story/Threads off; auto CC off |
| 11 Golden Hour | **Thu 24 Dec · 11:00 AM** FB+IG | Story/Threads off; auto CC off; same bed as 01/10 |
| 12 Stay a Little Longer | **Fri 25 Dec · 11:00 AM** FB+IG | Story/Threads off; auto CC off |

### Music note (duplicates)

Queue **05** and **06** carried the **same music bed** (loudness-envelope correlation ≈ 0.9996). Root cause: second-pass coffee remake + campaign-sample food remux were not on the same “one bed per reel” usage pass — `pick_audio_bed` uniqueness only applies within a single generate/clean_build batch. Skipping 05 removes that duplicate from the live schedule.

Separate cluster (corr ≈ 1.0): **01 Coffee Outside** (already posted) ↔ **10 Weekend on the Hillside** ↔ **11 Golden Hour**. Same bed reused across v1 post + later queue items. Operator flagged during Meta upload of 10; scheduling paused pending skip / remake / proceed.

## Second-pass TikTok (Dec 16 evening)

Operator bulk-uploaded 7 videos, pasted captions, committed with red up-arrow. Agent set schedules then **Post (7)**. Draft.js automation does not stick captions — human paste + up-arrow required. Started **tomorrow (Thu 17 Dec)** with AM↔PM offset vs Meta.

Upload order → schedule:

| Queue | TikTok slot (Kathmandu) | Caption check |
|-------|-------------------------|---------------|
| 06 Food Worth Slowing | **Thu 17 Dec · 11:00 AM** | OK on Posts |
| 04 Day at Your Pace | **Thu 17 Dec · 8:00 PM** | OK on Posts |
| 07 Nature and Atmosphere | **Fri 18 Dec · 11:00 AM** | OK on Posts |
| 08 Friends and Time Together | **Fri 18 Dec · 8:00 PM** | OK on Posts |
| 11 Golden Hour | **Sat 19 Dec · 11:00 AM** | OK on Posts |
| 09 Take a Break | **Sat 19 Dec · 8:00 PM** | OK on Posts (confirmed at submit) |
| 12 Stay a Little Longer | **Sun 20 Dec · 11:00 AM** | OK on Posts (confirmed at submit) |

Skipped on TikTok: **05** (operator skip), **10** (music pause). Privacy: Everyone.

## Follow-ups

- [ ] Meta **10** still paused (same bed as 01/11); then TikTok for 10 if remade / cleared.
- [x] Meta **04** scheduled Sun 20 Dec 11:00 AM.
- [x] Meta **05** skipped (operator).
- [x] Meta **06** scheduled Sun 20 Dec 8:00 PM.
- [x] Meta **07** scheduled Mon 21 Dec 11:00 AM.
- [x] Meta **08** scheduled Tue 22 Dec 11:00 AM.
- [x] Meta **09** scheduled Tue 22 Dec 8:00 PM.
- [ ] Meta **10** paused (music = 01 Coffee / 11 Golden Hour).
- [x] Meta **11** scheduled Thu 24 Dec 11:00 AM.
- [x] Meta **12** scheduled Fri 25 Dec 11:00 AM.
- [x] TikTok second-pass **04/06/07/08/09/11/12** posted as Scheduled (operator pasted captions + red up-arrow; agent set times). Started tomorrow (Thu 17 Dec) with AM↔PM offset vs Meta. See table above.
- [ ] Optional: fix TikTok Take a Break description (strip `02_take_a_break` prefix) if Studio allows edit on scheduled posts.
- [ ] After publish: spot-check live IG/FB/TikTok for cover frame, audio, and caption footer.
- [ ] Log any music-rights or policy flags from TikTok Content check lite when they finish.
- [ ] Keep uvicorn `--reload` (or restart after `renderer.py` edits) so still-heavy encodes inherit TV-range / 48 kHz without relying only on the packer.

---

## Related

- How-to + agent pitfalls: [`social-posting-runbook.md`](./social-posting-runbook.md)
- Shippable inventory: [`shippable-outputs.md`](./shippable-outputs.md)
