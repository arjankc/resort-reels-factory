# Third-party register

| Project | Repo / package | Version | License | Role | Local/remote | Runtime deps | Security notes | Copied into repo? |
|---------|----------------|---------|---------|------|--------------|--------------|----------------|-------------------|
| FFmpeg Skill | https://github.com/kajisho5/ffmpeg-skill · `ffmpeg-skill` | **4.40.8** (pinned) | MIT | MCP inspection + doctor | Local via `npx` | Node≥16, Python≥3.10, system FFmpeg | Tool allow-list is not an ACL; use `FFMPEG_SKILL_ROOTS`; no source overwrite | No (wrapper skill only) |
| System FFmpeg | gyan.dev full build on PATH | **8.1.2** | **GPL** (+ many libs) | App renderer + tooling | Local binary | N/A | Do **not** redistribute this binary with the app; `--enable-gpl` build | No |
| Playwright MCP | https://github.com/microsoft/playwright-mcp · `@playwright/mcp` | **0.0.86** (pinned) | Apache-2.0 | Browser smoke / UI QA | Local via `npx --isolated` | Node≥20, Chromium/Chrome | Localhost only; no public bind; artifacts under `data/test-artifacts/` | No |
| PySceneDetect | https://github.com/Breakthrough/PySceneDetect | Eval install in venv | BSD-3-Clause | Scene-cut evaluation only | Local | OpenCV optional extras | Deterministic cuts only — not semantic tagging | Eval script only |
| OpenTimelineIO | https://github.com/AcademySoftwareFoundation/OpenTimelineIO | n/a (not installed) | Apache-2.0 | Future EDL export idea | — | — | Optional adapter later | No |
| HyperFrames | https://github.com/heygen-com/hyperframes · `@hyperframes/player` | npm latest (frontend) | Apache-2.0 | Derived HTML composition + seekable Studio preview | Local player; HTML under `data/hyperframes/` | Vite/React | EDL remains canonical; FFmpeg remains production MP4 | No (player only) |
| Video Editing Kit | https://github.com/prathameshp107/video-editing | n/a | **No LICENSE file** | Ideas only | — | — | Do not copy skills/scripts | No |

## Notes

- Google Gen AI SDK / Ollama remain application AI providers (unchanged this phase).
- Brand profiles may live under `data/brands/` (ignored); no third-party brand pack shipped.
