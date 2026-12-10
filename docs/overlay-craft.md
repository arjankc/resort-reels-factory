# Programmatic overlay craft

Overlay quality is enforced in the backend on every `POST /api/generate-edl` path — Gemini, Ollama, and `offline_template`. Prefer fixing craft/sanitizer behavior over one-off sandbox scripts when overlays are systematically bad.

The EDL remains a **first draft**: storyboard polish of `overlay_text` before render is expected product behavior (see playbook). Do not invent amenities while polishing.

## What runs automatically

1. **Provider draft** — LLM or offline recipe fills `overlay_text` per segment.
2. **`sanitize_story_copy`** (`backend/services/edl_service.py`) — strips taxonomy / avoid-phrases, grounds coffee/food claims, applies campaign recipe slots.
3. **`apply_overlay_craft`** (`backend/services/overlay_craft.py`) — final pass:
   - Empty overlay when the frame already has readable signage (welcome board, name plaque, calligraphy).
   - Prefer `Name & Name` once when couple names appear in `visual_summary` / filename (engagement libraries).
   - Replace literal labels (`Floral doorway`, `Stage glow`, `Hall is ready`) with story beats.
   - Engagement campaigns / décor libraries get grounded beats (`Step inside`, `The hall waits`, `For the couple`, …).

Typography and motion stay in `backend/services/overlay_style.py` (fonts, wrap, fade/slide) and the FFmpeg / HyperFrames exporters.

## Day-visit overlay bar (Treebones)

Campaign: **Treebones: Day at Your Pace** (and siblings like Coffee Outside / Take a Break).

Reject label-y or repetitive drafts before share:

| Reject | Prefer |
|--------|--------|
| `Modern courtyard` | `Come for the day` |
| `Evening gatherings` | `Time well spent` |
| `Fresh cuisine` | `Good food nearby` (prefer per reel; unique across a batch) |
| Brand line on every other beat | Brand line **once**, then empty fillers |
| `Dining` / `Architecture` / mood alone | Feeling or invite tied to `visual_summary` / `scene_tag` |
| `Fresh air` on buffet / dining | Food bank (`Plate first`, `Worth the plate`, …) |

Working arc from the polished sample (`edl_trendy_copy_v2`):

1. Hook — `This kind of day`
2. Food — `Good food nearby`
3. Motion reprise — *(empty)*
4. Nature/water — `Breathe a little`
5. Social dining — `Time well spent`
6. Atmosphere — *(empty)*
7. Soft CTA — `Come for the day`

Smell test: if the overlay still works after removing the video, it is probably a label — rewrite.

**Burned-in source text:** Snaptik/Reels downloads, hike/vlog titles, and logo walls often already have captions (`GROWING WELL…`, `Hike from Treebones… (Part I)`, property name). Leave `overlay_text` empty on those beats — never stack Studio drawtext on top. Craft detects this when `visual_summary` mentions on-frame / title text; if analysis missed it, note the title in the manifest summary and clear the overlay before render.

## Engagement campaign

Brand pack: `data/brands/treebones/profile.json` → **Treebones: Engagement & Celebration Décor**.

```http
POST /api/generate-edl
{
  "brand_id": "treebones",
  "vibe": "Treebones: Engagement & Celebration Décor",
  "target_duration": 15,
  "provider": "offline_template",
  "auto_select_clips": true,
  "auto_select_audio": true
}
```

Omit `clip_hashes` / `audio_hash` when auto-select flags are true. Music uses `pick_audio_bed` (least-reused bed that covers the reel). Clip shortlist uses vibe preferred scenes + usage penalties.

## CLI (no agent)

```bash
python scripts/produce_reel.py \
  --brand treebones \
  --vibe "Treebones: Engagement & Celebration Décor" \
  --duration 15 \
  --provider offline_template \
  --auto-clips \
  --auto-audio \
  --render
```

Requires the API server (`uvicorn backend.main:app`) or pass `--base-url`. The script only calls documented HTTP endpoints.

## Manual tags when LLM is down

Unanalyzed stills still need truthful `visual_summary` / `scene_tag` via Studio or `POST /api/clips/{hash}/manual-tag`. Overlay craft reads those fields — inventing amenities in summaries will surface as bad copy.

## Related

- Production playbook: [`reel-production-playbook.md`](./reel-production-playbook.md)
- Batch decisions (unique clips/phrases, scene banks): [`reel-batch-decisions.md`](./reel-batch-decisions.md)
- Brand tone: `.agents/skills/resort-brand-style/SKILL.md`
- Architecture: `docs/architecture.md`
- Overlay style tests: `backend/tests/test_overlay_style.py`, `backend/tests/test_overlay_craft.py`
