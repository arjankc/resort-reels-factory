# Video Editing Kit review

**Source:** https://github.com/prathameshp107/video-editing  
**Inspected:** 2026-12-06 (repository root listing + README)

## License finding

No `LICENSE` file is present in the repository root (GitHub license API returns 404). The README markets the kit as “free, open-source” but that is **not** an explicit OSI license grant.

**Decision:** Do **not** copy skill files, scripts, or substantial text. Use only high-level workflow ideas. First-party skills in `.agents/skills/` are original writing for Resort Reels Factory.

## Skills of interest (ideas only)

| Upstream skill | Useful idea | Our mapping |
|----------------|-------------|-------------|
| `story-editor` | Explicit story arc before cuts | `resort-reel-director` |
| `broll-curator` | Source-linked shortlist with roles | `resort-footage-curator` |
| `audio-finisher` | Measure/normalize finished mix | Partial via `ffmpeg-quality-check` + future loudness if needed |
| `render-review` | Export verification + contact sheet mindset | `reel-render-qa` |

Other kit skills (`motion-overlay`, `color-match`, `platform-package`, `style-memory`, etc.) overlap less with our EDL-first architecture and are deferred.

## Fit with Resort Reels Factory

The kit assumes project folders (`BRIEF.md`, `SHOT_LOG.csv`, …). Our app already has ClipManifest, AudioBeatMap, EDL, and a studio UI. We absorb **process ideas**, not their file formats or scripts.
