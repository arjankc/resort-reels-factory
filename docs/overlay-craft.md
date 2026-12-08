# Programmatic overlay craft

Overlay quality is enforced in the backend on every `POST /api/generate-edl` path — Gemini, Ollama, and `offline_template`. Do not hand-edit EDL JSON or run agent sandbox scripts for production overlays.

## What runs automatically

1. **Provider draft** — LLM or offline recipe fills `overlay_text` per segment.
2. **`sanitize_story_copy`** (`backend/services/edl_service.py`) — strips taxonomy / avoid-phrases, grounds coffee/food claims, applies campaign recipe slots.
3. **`apply_overlay_craft`** (`backend/services/overlay_craft.py`) — final pass:
   - Empty overlay when the frame already has readable signage (welcome board, name plaque, calligraphy).
   - Prefer `Name & Name` once when couple names appear in `visual_summary` / filename (engagement libraries).
   - Replace literal labels (`Floral doorway`, `Stage glow`, `Hall is ready`) with story beats.
   - Engagement campaigns / décor libraries get grounded beats (`Step inside`, `The hall waits`, `For the couple`, …).

Typography and motion stay in `backend/services/overlay_style.py` (fonts, wrap, fade/slide) and the FFmpeg / HyperFrames exporters.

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

- Brand tone: `.agents/skills/resort-brand-style/SKILL.md`
- Architecture: `docs/architecture.md`
- Overlay style tests: `backend/tests/test_overlay_style.py`, `backend/tests/test_overlay_craft.py`
