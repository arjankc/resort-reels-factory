# OpenTimelineIO feasibility

**Project:** https://github.com/AcademySoftwareFoundation/OpenTimelineIO  
**License:** Apache 2.0  
**Phase decision:** Document only — **do not** add as a mandatory backend dependency.

## Potential mapping

| Our concept | OTIO concept |
|-------------|--------------|
| `EDLSegment` | `Clip` on a video track with source range |
| `trim_start` / `trim_end` | Source range in media time |
| Timeline order + durations | `Gap` / stack timing |
| `transition` (`cut`/`fade`/`slide`/`wipe`) | Limited native transitions; may need metadata for xfade/slide/wipe |
| `overlay_text` | Metadata or separate title track (not perfect) |
| `audio_hash` + `audio_start_sec` | Audio clip referencing stored audio path |
| `clip_hash` | Custom metadata key for SHA-256 identity |

## Benefits

- Interchange with Resolve / Premiere / FCP via adapters
- Preserve structured timing outside our JSON EDL

## Costs / risks

- Transition model mismatch (our xfade overlaps vs OTIO transitions)
- Overlay burn-ins are renderer concerns, not pure timeline objects
- Media path portability vs content-addressed hashes
- Extra dependency and test surface

## Recommendation

Keep internal EDL as source of truth. If export demand appears, add an **optional** `export_otio(edl) -> .otio` adapter that never feeds the renderer.
