# Shippable Treebones outputs (Dec 2026)

Canonical day-visit music-bed batch plus one sample per brand campaign. Prefer export zips (MP4 + caption + silent master).

## Day-visit clean batch (one reel per music bed)

| # | MP4 | Export |
|---|-----|--------|
| 01–09 | `data/outputs/edl_clean_0N_*.mp4` | `data/tool_sandbox/clean_build/export_packs/*.zip` |

QA: `data/tool_sandbox/clean_build/qa/REPORT.md` — **ready** after reel 01 opener polish.

Audit trail: `data/tool_sandbox/clean_build/` (`summary.json`, EDLs).

## Campaign samples (all Treebones campaigns)

| Campaign | MP4 | Export |
|----------|-----|--------|
| Engagement & Celebration Décor | `data/outputs/edl_engagement_decor_v1.mp4` | `data/tool_sandbox/engagement_clean/edl_engagement_decor_v1.zip` |
| Stay a Little Longer | `data/outputs/edl_stay_longer_v1.mp4` | `data/tool_sandbox/campaign_samples/stay_a_little_longer.zip` |
| Golden Hour on the Hill | `data/outputs/edl_6c41a3e15436.mp4` | `data/tool_sandbox/campaign_samples/golden_hour.zip` |
| Coffee Outside | `data/outputs/edl_coffee_outside_v1.mp4` | `data/tool_sandbox/campaign_samples/coffee_outside.zip` |
| Food Worth Slowing Down For | `data/outputs/edl_food_slow_v1.mp4` | `data/tool_sandbox/campaign_samples/food_worth_slowing.zip` |
| Nature and Atmosphere | `data/outputs/edl_nature_atmosphere_v1.mp4` | `data/tool_sandbox/campaign_samples/nature_atmosphere.zip` |
| Friends and Time Together | `data/outputs/edl_friends_together_v1.mp4` | `data/tool_sandbox/campaign_samples/friends_together.zip` |
| Take a Break from the Everyday | `data/outputs/edl_take_a_break_v1.mp4` | `data/tool_sandbox/campaign_samples/take_a_break.zip` |
| Weekend on the Hillside | `data/outputs/edl_weekend_hillside_v1.mp4` | `data/tool_sandbox/campaign_samples/weekend_hillside.zip` |

Day at Your Pace is covered by the clean batch (`edl_clean_01_*` and siblings).

EDL JSON snapshots for campaign samples live beside the zips in `data/tool_sandbox/campaign_samples/` (and `engagement_clean/` for décor).

## Campaign QA (Dec 2026 gate)

All nine campaign samples: **1080×1920**, H.264/AAC, ~15s, no burned-in overlay stacks, no within-reel duplicate phrases.

| Soft note | Detail |
|-----------|--------|
| Coffee Outside | Auto shortlist lacked strong coffee-evidence clips; overlays are place/nature invites (`Take a break`, `Quiet corners`, `Among the trees`) rather than `Coffee outside` / `Slow sip`. |
| Take a Break | First two beats are on-frame TREEBONES/signage — overlays intentionally empty until first clean frame. |

Clean batch uniqueness (unchanged): `completed=9`, `unique_clips=51`, `unique_phrases=38`, `cross_reel_clip_reuse=0`.

## Ops notes

- Multi-bed uniqueness: `data/tool_sandbox/clean_build_reels.py`
- Single campaign: `scripts/produce_reel.py --brand treebones --vibe "…" --auto-clips --auto-audio --render`
- Engagement auto-select prefers `engagement_decor` evidence
- Playbook: [`reel-production-playbook.md`](./reel-production-playbook.md)
- Decisions: [`reel-batch-decisions.md`](./reel-batch-decisions.md)
