---
name: ffmpeg-quality-check
description: Inspect and QA Resort Reels Factory media with read-only FFmpeg/FFprobe tooling (probe, check, cropdetect). Use when verifying rendered MP4s, diagnosing encode issues, checking 9:16 aspect, or validating streams — never for replacing the app renderer.
---

# FFmpeg quality check (Resort Reels Factory)

## When to use

- Inspect a finished file under `data/outputs/`.
- Confirm 1080×1920 / 9:16 / 30 fps / H.264 / AAC / yuv420p.
- Diagnose encode failures after `POST /api/render`.
- Check crop / framing characteristics on uploads or outputs.

## When not to use

- Do **not** use external FFmpeg Skill edit/render tools as a second production renderer.
- Authoritative production path remains `backend/renderer.py` + EDL validation.
- Never overwrite originals under `data/uploads/`. Destructive experiments only on copies in `data/tool_sandbox/`.

## MCP tools (allowed surface)

Workspace MCP `ffmpeg-skill` exposes only:

| Tool | Use |
|------|-----|
| `probe` | Streams, duration, codec, resolution, fps |
| `check` | Platform / delivery expectations |
| `cropdetect` | Crop / letterbox hints |

`FFMPEG_SKILL_MCP_TOOLS` is a **capability reduction**, not a filesystem ACL. Prefer paths under `FFMPEG_SKILL_ROOTS`.

## Typical Reel verification

1. `probe` the output MP4.
2. Confirm width=1080, height=1920, fps≈30, video=h264, audio=aac, pix_fmt=yuv420p.
3. Optional `check` against a Reels-like expectation.
4. Optional `cropdetect` if framing looks wrong.
5. For visual QA (frames, storytelling, text-on-text stacking), use skill `reel-render-qa` — this skill is probe/check/cropdetect only.

## Local doctor

```bash
npx -y ffmpeg-skill@4.40.8 doctor --json
```

Upstream references: https://github.com/kajisho5/ffmpeg-skill (MIT). Prefer linking over pasting the full upstream `SKILL.md`.
