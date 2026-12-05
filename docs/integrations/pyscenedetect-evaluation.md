# PySceneDetect evaluation

**Library:** [PySceneDetect](https://github.com/Breakthrough/PySceneDetect) 0.7.4 (BSD-3-Clause)  
**Harness:** `scripts/evaluate_pyscenedetect.py`  
**Raw run:** `data/test-artifacts/pyscenedetect/evaluation_run.json` (gitignored)

## Method

| Method | Description |
|--------|-------------|
| A | Existing fixed timestamps at ~10% / 50% / 90% of duration |
| B | `ContentDetector` scene midpoints, min spacing 0.75s, cap 5 frames |

Tested on 4 local MP4 uploads (5–10s resort B-roll). Semantic labeling remains the job of Gemini/Ollama — scene detect only proposes timestamps.

## Results (summary)

| Clip duration | Fixed frames | SceneDetect | Notes |
|---------------|--------------|-------------|-------|
| ~5.6s | 3 | 0 (`no_scenes`) | Continuous shot |
| ~10.3s | 3 | 0 (`no_scenes`) | Continuous shot |
| ~8.0s | 3 | 5 midpoints | Detector found content changes; may be camera motion / lighting |
| ~5.3s | 3 | 0 (`no_scenes`) | Continuous shot |

Processing: Method B ~1.5–3.1s per clip vs negligible for Method A.

## Recommendation

**Keep fixed keyframe extraction as the default.** Most pilot B-roll clips are single continuous takes; PySceneDetect often returns no cuts and adds latency.

Optional future flag only:

```env
SCENE_DETECTION_ENABLED=false
```

If enabled later:

- Keep a dedicated utility (not a hard fork of all of `media_utils.py`)
- Cap frame count sent to vision models
- Bump `ANALYSIS_VERSION` when cache semantics change
- Fall back to 10/50/90 when detector returns 0–1 scenes

**Do not** add PySceneDetect as a required production dependency in this phase.
