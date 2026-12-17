# Reel batch decisions (Dec 2026)

Decisions from the Treebones “one reel per music bed” production run and the polish passes that followed.

## Goals

1. Every analyzed music bed gets **at least one** 15s reel.
2. **No shared footage** across that batch (unique `clip_hash` per segment across all reels; no within-reel clip repeats).
3. Overlays must be **on-brand**, **non-repetitive across the batch**, and **grounded to the frame**.
4. Never stack Studio drawtext on **burned-in** source captions/titles/logos.

## Pipeline choices

| Decision | Choice | Why |
|----------|--------|-----|
| Provider for batch EDL | `offline_template` | Ollama via Cloudflare quick tunnel often **HTTP 524** on long EDL prompts; offline is deterministic and still runs overlay craft |
| Brand | `brand_id=treebones` + rotating campaign vibes | Keeps voice local; campaigns diversify pacing/story without nine identical Day-at-Your-Pace cuts |
| Duration | 15s | Matches Reels default and music beds (~13–26s; Dilruba uses an in-point) |
| Clip count into generate-edl | 6–7 per reel | Enough diversity; stays under tunnel-risk size if Ollama is used later |
| Music resolve | `uploads/audio/<sha256>.<ext>` + beat map cache | Index paths under `library/resources/music` alone do not satisfy `resolve_audio_file` for uploads-style beds |

## Overlay rules (learned the hard way)

| Failure | Fix |
|---------|-----|
| Label-y AI copy (`Modern courtyard`, `Evening gatherings`) | Storyboard polish to invites/feelings; document reject/prefer table |
| Same mid-line on many reels (`Good food nearby` ×5) | **Unique phrase set across the batch**; rotate banks |
| `Fresh air` on a buffet frame | **Ground overlay bank to `scene_tag`** (food→food bank, nature→nature bank) |
| Snaptik/vlog title already on frame + our CTA | Empty overlay when `clip_has_on_frame_text`; note titles in `visual_summary` when analysis missed them |
| Within-reel duplicate clips from template | Post-pass replace dups with unused shortlist hashes before render |

Authoritative craft code: `backend/services/overlay_craft.py` + `overlay_conflicts_with_clip` in `edl_service.py` (coffee/food/nature claims).  
Product path also: within-reel overlay uniquify + soft avoid of recent template phrases via `collect_recent_overlay_phrases` in `sanitize_story_copy`.  
Full music-bed uniqueness (clips + banks) still uses `clean_build_reels.py`.  
Studio warns when overlay would stack on burned-in frames (`frontend/src/utils/onFrameText.ts`).  
Operational checklist: [`reel-production-playbook.md`](./reel-production-playbook.md).  
Single-reel CLI: `scripts/produce_reel.py`.

## Clean build (canonical)

Script: `data/tool_sandbox/clean_build_reels.py`

Produces:

- `data/tool_sandbox/clean_build/plan.json` — audio ↔ vibe ↔ shortlist
- `data/tool_sandbox/clean_build/edl_XX.json` — validated EDLs
- `data/tool_sandbox/clean_build/summary.json` — uniqueness stats
- `data/outputs/edl_clean_XX_<audio8>.mp4` — finals only (after a wiped `data/outputs`)

Pre-flight:

1. Wipe intermediate renders from `data/outputs` (and stale `data/jobs` if desired).
2. API up; audio resolvable; clips analyzed.
3. Run `PYTHONPATH=. backend/.venv/Scripts/python.exe data/tool_sandbox/clean_build_reels.py`.

Success criteria in `summary.json`:

- `completed == 9` (or == number of beat-mapped beds)
- `unique_clips == clip_slots`
- `unique_audio == audio bed count`
- `unique_phrases == phrase_slots`
- no overlay on `clip_has_on_frame_text` clips

## Second pass (Dec 2026)

Script flags: `--out clean_build_v2 --exclude-summary clean_build/summary.json --edl-prefix edl_v2 --include-images`.

| Decision | Choice | Why |
|----------|--------|-----|
| Exclude | Prior `used_clip_hashes` only | Unused shortlist leftovers are fair game |
| Stills | `--include-images` | Video-only pool was too thin after pass 1 (~32 unused videos); 155 unused stills |
| Encode | Renderer TV-range + 48 kHz **and** `scripts/pack_post_queue.py` | Still-heavy renders still need API process reload to pick up `renderer.py`; packer is the posting safety net |
| Queue | Replaced after QA — see `clean_build_v2/QA_VERDICT.md` | Raw v2 had wrong-campaign / CapCut / foreign-venue failures |

### Factory hardening (post-QA)

| Rule | Where |
|------|--------|
| Hard-exclude CapCut / `jostu_` / Chisapani seminar hall | `overlay_craft.clip_is_publish_blocker` → curator + clean_build pool |
| No on-frame-text fillers | `clean_build_reels.shortlist` |
| Coffee / food / friends evidence pin + demote off-campaign food | `clip_curator` + clean_build shortlist |
| Campaign overlay banks (coffee ≠ food lines) | `clean_build_reels.CAMPAIGN_BANK` |
| Template timeline scoring uses same curator modes | `template_provider._score_clip_for_vibe` |

### Viral edit craft (Dec 2026)

| Rule | Where |
|------|--------|
| Hard-cut opener; short first beat (~1.2–2.0s) | `edit_craft` + `build_beat_grid` reshape |
| Cut-heavy mid, one showcase wipe/slide, soft close | `pick_transition_for_slot` |
| No stacked xfades | skip overlap if previous was overlap |
| Flash on drop; warm_grade on amenity proof; never on opener | `pick_vfx_for_slot` |
| Stronger hook ranking for slot 0 / drop | `opener_hook_boost` |
| Treebones campaigns cut-first recipes + snappier min_seg | `data/brands/treebones/profile.json` |
| Opt-in `viral_cut` densifies to ~0.75–1.85s cuts + SFX | `GenerateEDLRequest.viral_cut`, `apply_viral_cut_overrides`, `plan_sfx_hits` |
| Whoosh/impact under bed (`adelay` + `amix`) | `sfx_pack` + `renderer` |
| Cleared SFX overrides | `data/library/resources/sfx/{whoosh,impact}.wav` |

Audit: `data/tool_sandbox/clean_build_v2/summary.json`.

## Housekeeping

- Intermediate names (`*_unique_txt*`, `*_u`, `*_v2`, old `edl_batch*_grounded`) are disposable once a clean build succeeds.
- Keep `data/tool_sandbox/clean_build/` as the audit trail for pass 1; `clean_build_v2/` for pass 2.
- Do not commit private media under `data/outputs` or `data/uploads`.
- After changing `backend/renderer.py`, restart uvicorn (or use `--reload`) before trusting new encodes.

## Related skills

- `.agents/skills/resort-reel-director/SKILL.md`
- `.agents/skills/resort-brand-style/SKILL.md`
- `.agents/skills/resort-footage-curator/SKILL.md`
- `.agents/skills/reel-render-qa/SKILL.md`
