# Shippable Treebones outputs (Dec 2026)

Canonical day-visit music-bed batch plus campaign samples. Prefer export zips (MP4 + caption + silent master).

## Day-visit clean batch (one reel per music bed)

| # | MP4 | Export |
|---|-----|--------|
| 01–09 | `data/outputs/edl_clean_0N_*.mp4` | `data/tool_sandbox/clean_build/export_packs/*.zip` |

QA: `data/tool_sandbox/clean_build/qa/REPORT.md` — **ready** after reel 01 opener polish.

Audit trail: `data/tool_sandbox/clean_build/` (`summary.json`, EDLs).

## Campaign samples

| Campaign | MP4 | Export / EDL |
|----------|-----|----------------|
| Engagement & Celebration Décor | `data/outputs/edl_engagement_decor_v1.mp4` | `data/tool_sandbox/engagement_clean/edl_engagement_decor_v1.zip` |
| Stay a Little Longer | `data/outputs/edl_stay_longer_v1.mp4` | `data/tool_sandbox/campaign_samples/stay_a_little_longer.zip` |
| Golden Hour on the Hill | `data/outputs/edl_6c41a3e15436.mp4` | `data/tool_sandbox/campaign_samples/golden_hour.zip` |
| Coffee Outside | `data/outputs/edl_coffee_outside_v1.mp4` | `data/tool_sandbox/campaign_samples/coffee_outside.zip` |
| Food Worth Slowing Down For | `data/outputs/edl_food_slow_v1.mp4` | `data/tool_sandbox/campaign_samples/food_worth_slowing.zip` |

## Ops notes

- Multi-bed uniqueness: `data/tool_sandbox/clean_build_reels.py`
- Single campaign: `scripts/produce_reel.py --brand treebones --vibe "…" --auto-clips --auto-audio --render`
- Engagement auto-select prefers `engagement_decor` evidence
- Playbook: [`reel-production-playbook.md`](./reel-production-playbook.md)
- Decisions: [`reel-batch-decisions.md`](./reel-batch-decisions.md)

## Still unused campaigns (optional later)

- Nature and Atmosphere  
- Friends and Time Together  
- Take a Break from the Everyday  
- Weekend on the Hillside  

(Day at Your Pace is covered by the clean batch.)
