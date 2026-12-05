# Integration plan — Phase 10 agent tooling

**Repository state at discovery (2026-12-06):**

| Item | Value |
|------|-------|
| Branch | `main` |
| Commit | `e164958` |
| Workspace | `C:\repos\resort-reels-factory` |
| Prior uncommitted work | Storytelling overlay fixes (`edl_service`, `ollama_provider`, `media_utils`, `cache_store`) + runtime `data/` artifacts |
| Existing `.agents/` | None (created this phase) |
| Existing MCP config | None (created `.agents/mcp_config.json`) |

## Priority map

| Priority | Integration | Decision |
|----------|-------------|----------|
| P0 | FFmpeg Skill MCP | **Install** — inspection tools only (`probe`, `check`, `cropdetect`), pinned `ffmpeg-skill@4.40.8` |
| P0 | First-party skills | **Create** five skills under `.agents/skills/` |
| P1 | Playwright MCP | **Install** — pinned `@playwright/mcp@0.0.86`, `--isolated` |
| P1 | PySceneDetect | **Evaluate** on pilot clips; feature-flag only if clearly better |
| P2 | Resort Reels MCP | **Design only** — adapter around FastAPI |
| P2 | OpenTimelineIO | **Feasibility only** — no dependency |

## Non-goals

Do not replace `schemas.py`, `cache_store.py`, providers, `audio_offline.py`, `renderer.py`, `jobs.py`, or the EDL workflow. External FFmpeg tools are diagnostic aids, not a second renderer.

## Risks

| Risk | Mitigation |
|------|------------|
| MCP tool list is not a security boundary | Restrict env tools + `FFMPEG_SKILL_ROOTS`; never overwrite uploads |
| Unlicensed third-party skill kits | Evaluate ideas only; write original skills |
| Paid AI during tooling tests | Prefer `offline_template` / fixtures |
| Windows path / `python` vs `python3` | Use `npx ffmpeg-skill mcp` entrypoint |
| FFmpeg GPL build redistribution | Do not bundle FFmpeg binaries; record local build flags |

## Compatibility notes

- Host FFmpeg: **8.1.2** full build (gyan.dev), GPL-enabled — doctor reports `ok: true`
- Node 22 / npm available; `npx` on PATH
- Python 3.12+ for evaluation scripts (app venv remains authoritative for backend)
