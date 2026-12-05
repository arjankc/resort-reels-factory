# Resort Reels MCP — design (not implemented)

Adapter MCP around the existing FastAPI app. **No duplicated business logic.**

## Transport

- Local **stdio** first
- Bind only to localhost if HTTP is ever added

## Proposed tools

### Asset inspection

| Tool | Behavior |
|------|----------|
| `list_media_assets` | Wrap library index / list endpoints |
| `inspect_clip` | Return ClipManifest + probe metadata by SHA-256 |
| `get_audio_analysis` | Return AudioBeatMap by audio hash |
| `get_library_statistics` | Health/stats summary |

### Creative planning

| Tool | Behavior |
|------|----------|
| `generate_edit_plan` | `POST /api/generate-edl` — respects provider + Gemini budgets |
| `validate_edl` | Run `validate_edl_against_clips` without rendering |
| `inspect_template` | Load saved template by id |

### Rendering

| Tool | Behavior |
|------|----------|
| `create_render_job` | `POST /api/render` — **requires explicit approval** |
| `get_render_status` | `GET /api/jobs/{id}` |
| `inspect_render_output` | Probe completed output under `data/outputs/` |

## Hard rules

- No arbitrary filesystem or shell
- No unrestricted FFmpeg filter graphs
- No bypass of Pydantic, SHA-256 cache, or provider selection
- Asset references are hashes / job ids only
- Log tool calls with job identifiers
- Paid / destructive ops need approval

## Activation

Can ship later as `backend/mcp_server.py` (or sibling package) calling the same services as `backend/main.py` without changing the React frontend.
