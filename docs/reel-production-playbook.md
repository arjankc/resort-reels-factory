# Reel production playbook

Operational notes from shipping Treebones sample reels so the next cut starts strong.

## Ready checklist

1. **API + provider** — `GET /api/health` shows the intended provider available.
2. **Colab Ollama** (when using Ollama) — tunnel URL in `.env` as `OLLAMA_BASE_URL`, models pulled (`qwen2.5vl:7b` + `qwen2.5:7b`), monitor cell running. Cloudflare free tunnels often **524** around ~100s; keep EDL prompts lean (**~6–8 clips**, not 10+).
3. **Clips** — analyzed `ClipManifest`s only; shortlist by hook + scene diversity (avoid three near-identical shots).
4. **Audio** — beat map in `data/cache/audio/<sha256>.json` **and** a resolvable file. `resolve_audio_file` needs either:
   - `data/uploads/audio/<sha256>.<ext>`, or
   - a library asset path the cache store can resolve  
   Dropping a Snaptik MP4 into `uploads/audio/` with the original name is **not** enough until it is hashed, beat-analyzed, and indexed.
5. **Brand** — `brand_id=treebones` plus a campaign vibe from `data/brands/treebones/profile.json` (e.g. `Treebones: Day at Your Pace`).

## Proven day-visit recipe (15s) — single reel

| Lever | Choice that worked |
|-------|--------------------|
| Vibe | `Treebones: Day at Your Pace` |
| Duration | `15` |
| Music | Energetic bed (~130–145 BPM) with clear `cut_timestamps` |
| Clip mix | Lifestyle motion first: swing / balcony / food / pool / social dining / architecture |
| Provider | **Single reel:** Ollama for a creative first draft; `offline_template` for craft-heavy retries. **Full music-bed batch:** prefer `offline_template` (see Clean batch build). |

Reference EDL snapshot from the polished sample pass: `data/tool_sandbox/sample_trendy_edl_v2.json`. Latest ship set: `data/outputs/edl_clean_*.mp4` + `data/tool_sandbox/clean_build/`.

## Overlay bar (non-negotiable)

AI overlay text is a **first draft**. Do not render for share until overlays pass this smell test:

| Meh (reject) | Better (ship) |
|--------------|---------------|
| `Modern courtyard` | `Come for the day` |
| `Evening gatherings` | `Time well spent` |
| `Fresh cuisine` | `Good food nearby` (prefer **per reel**; unique across a batch) |
| Brand line repeated on every beat | Brand line **once**, then empty fillers |
| Scene tags / mood alone | Feeling or invite grounded in the frame / `scene_tag` |

Rules of thumb:

- 2–5 words; prefer brand vocabulary (`slow down`, `fresh air`, `day`, `together`).
- Empty overlay on rapid reprises and pure atmosphere cuts.
- Soft CTA on the close (`Come for the day`, `Save this spot`).
- Never invent amenities, dish names, or overnight claims for day-visit reels.
- **Across a batch:** do not reuse the same overlay phrase on multiple reels (`Good food nearby` ×5 is a smell). Rotate mid-line banks per scene.
- **Ground to the frame:** nature lines (`Fresh air`) only on nature/pool/mountain beats — never on buffet/dining. Match overlay bank to `scene_tag`.

Full craft pipeline: [`overlay-craft.md`](./overlay-craft.md). Tone: [`.agents/skills/resort-brand-style/SKILL.md`](../.agents/skills/resort-brand-style/SKILL.md).

## Generate → polish → render

```http
POST /api/generate-edl
{
  "clip_hashes": ["…6 to 8 hashes…"],
  "audio_hash": "…64-char sha256…",
  "vibe": "Treebones: Day at Your Pace",
  "target_duration": 15,
  "brand_id": "treebones",
  "provider": "ollama"
}
```

1. Review segments against each clip’s `visual_summary`.
2. Rewrite meh overlays in Studio (or a validated EDL update) **before** render.
3. `POST /api/render` → confirm `1080×1920`, H.264, AAC, ~target duration.
4. Spot-check frames at hook / mid / close (see `reel-render-qa` skill).

## New music intake

**Drop new beds here first:** `data/library/resources/music/`  
(`.mp3`, `.wav`, or soundtrack `.mp4`/`.mov` — then **Scan → Treebones Music** in Media Library, or `POST /api/library/sources/treebones-music/scan?full_verify=true`.)

For hashed upload-style beds (`resolve_audio_file` path):

1. File lands in `data/uploads/audio/` (or is copied there after scan).
2. SHA-256 the file.
3. Run offline beat detection (`analyze_audio_offline`) and save `AudioBeatMap`.
4. Ensure `uploads/audio/<hash>.<ext>` exists (copy/rename) and upsert the library audio index entry.
5. Confirm `CacheStore.resolve_audio_file(hash)` returns a path before generate-edl.

## Viral cut mode

Opt-in denser jump cuts + whoosh/impact SFX under the music bed (calm Treebones campaigns stay default).

```http
POST /api/generate-edl
{
  "vibe": "Treebones: Day at Your Pace",
  "brand_id": "treebones",
  "provider": "offline_template",
  "viral_cut": true,
  ...
}
```

Batch: `clean_build_reels.py --viral-cut`

SFX overrides (optional cleared WAVs): `data/library/resources/sfx/whoosh.wav` and `impact.wav`. Procedural defaults generate on first render if missing.

## Clean batch build (one reel per bed)

When shipping a full set for all analyzed music beds:

1. Wipe stale renders: clear `data/outputs` (and optionally `data/jobs`).
2. Confirm health + audio resolve + analyzed clips.
3. Run `PYTHONPATH=. backend/.venv/Scripts/python.exe data/tool_sandbox/clean_build_reels.py`.
4. Check `data/tool_sandbox/clean_build/summary.json`:
   - `unique_clips == clip_slots` (no reuse)
   - `unique_audio ==` bed count
   - `unique_phrases == phrase_slots`
5. Finals land as `data/outputs/edl_clean_XX_<audio8>.mp4`.

Prefer `offline_template` for the batch generate step (Cloudflare tunnels often 524 on long Ollama EDL prompts). Decision log: [`reel-batch-decisions.md`](./reel-batch-decisions.md).

### Second pass (new unique clips)

```text
PYTHONPATH=. backend/.venv/Scripts/python.exe data/tool_sandbox/clean_build_reels.py ^
  --out data/tool_sandbox/clean_build_v2 ^
  --exclude-summary data/tool_sandbox/clean_build/summary.json ^
  --edl-prefix edl_v2 ^
  --include-images ^
  --note "clean_build_v2 second pass Dec 2026"
```

Excludes first-pass `used_clip_hashes` only. `--include-images` fills headroom with analyzed stills (safe after renderer TV-range / 48 kHz fix). Finals: `data/outputs/edl_v2_XX_<audio8>.mp4`.

### Pack for Meta / TikTok

Re-encodes to TV-range `yuv420p` + 48 kHz AAC, writes captions + covers into `post_queue/`:

```text
PYTHONPATH=. backend/.venv/Scripts/python.exe scripts/pack_post_queue.py ^
  --from-summary data/tool_sandbox/clean_build_v2/summary.json --start-index 4
```

Still-image / full-range encode fix lives in `backend/renderer.py` (force `colorspace=…:range=tv`, `aresample=48000`, explicit bt709/tv tags).

## Related

- Director skill: `.agents/skills/resort-reel-director/SKILL.md`
- Footage curator: `.agents/skills/resort-footage-curator/SKILL.md`
- Colab tunnel: `notebooks/README.md`
- Reference mode: `docs/reference_reel_mode.md`
- Batch decisions: `docs/reel-batch-decisions.md`
- **Social posting:** [`social-posting-runbook.md`](./social-posting-runbook.md)
