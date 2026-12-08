# HyperFrames integration

**Project:** https://github.com/heygen-com/hyperframes · `@hyperframes/player`  
**License:** Apache-2.0  
**Phase decision:** Phase 1 shipped — **composition export + Studio Player preview only**. FFmpeg (`ReelRenderer`) remains the authoritative production MP4 path.

## Role in Resort Reels Factory

| Concern | System of record |
|---------|------------------|
| Edit plan | `EditDecisionList` (JSON) |
| Publishable MP4 | FFmpeg via `POST /api/render` |
| Seekable HTML preview | Derived HyperFrames HTML under `data/hyperframes/<edl_id>/` |

Do **not** treat the HTML composition as a second silent production timeline. Re-export from the current EDL whenever the storyboard changes.

## Mapping (Phase 1)

| Our concept | HyperFrames |
|-------------|-------------|
| 9:16 reel | Root `data-width=1080` `data-height=1920` |
| Segment timeline | `<video>` / `<img>` `data-start` + `data-duration` |
| `trim_start` | `data-media-start` |
| `overlay_text` + `text_position` | Timed `.overlay` sections |
| `audio_hash` + `audio_start_sec` | `<audio data-has-audio>` + `data-media-start` |
| Transitions / VFX | Hard cuts; light `data-fade-*` for `fade`; CSS warm grade hint |

Hard cuts are intentional. Composition `data-duration` is the sum of segment slots (no xfade overlap), so it can differ slightly from FFmpeg’s overlap-aware `total_duration_sec`. Full xfade / zoompan / karaoke ASS parity is out of scope for Phase 1.

## API

- `POST /api/edl/hyperframes` — body: `EditDecisionList` → `{ project_url, entry, … }`
- `GET /api/media/hyperframes/{edl_id}/index.html` — serve the derived composition

Studio **Vertical Preview** offers a HyperFrames tab that loads `@hyperframes/player` against `project_url`.

## Later phases (not implemented)

- Optional Producer/CLI Chromium encode behind a settings flag (`ffmpeg` \| `hyperframes`)
- `@hyperframes/sdk` overlay timing edits with optional patch-back into EDL

## Validation

- Unit: `backend/tests/test_hyperframes_export.py`
- Manual: generate EDL → HyperFrames tab → scrub overlays/clips; FFmpeg render still produces the downloadable MP4
