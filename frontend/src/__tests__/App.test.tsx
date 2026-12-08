import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { StudioApp } from '../App';

const CLIP_HASH_1 = '1'.repeat(64);
const CLIP_HASH_2 = '2'.repeat(64);
const AUDIO_HASH = 'a'.repeat(64);

const mockManifest1 = {
  clip_hash: CLIP_HASH_1,
  filename: 'pool_morning.mp4',
  duration_sec: 8.0,
  scene_tag: 'pool',
  mood: 'serene',
  camera_motion: 'pan',
  hook_score: 9,
  best_segment_start: 0.5,
  best_segment_end: 4.5,
  text_safe_zone: 'top' as const,
  visual_summary: 'Calm pool deck in morning sunlight.',
  analyzed: true,
  manually_tagged: false,
  width: 1080,
  height: 1920,
  fps: 30,
  schema_version: 1,
  analysis_version: 1,
  provider: 'gemini' as const,
  model: 'gemini-4-hydrogen',
  created_at: '2026-12-05T06:00:00Z',
};

const mockAudio = {
  audio_hash: AUDIO_HASH,
  filename: 'tropical_pulse.mp3',
  duration_sec: 22.0,
  bpm: 118,
  mood: 'upbeat',
  beat_timestamps: [0.5, 1.0, 1.5, 2.0, 2.5],
  cut_timestamps: [1.0, 3.0, 5.0, 7.0],
  drop_timestamp: 7.0,
  energy_profile: 'moderate',
  warnings: [],
  schema_version: 1,
  analysis_version: 1,
  provider: 'offline_template' as const,
  model: null,
  created_at: '2026-12-05T06:00:00Z',
};

const mockEdl = {
  edl_id: 'edl_test_ui_1',
  template_name: 'Luxury Escape Seed',
  target_vibe: 'POV: Hidden Luxury Escape',
  target_duration_sec: 15,
  total_duration_sec: 15.0,
  hook_caption: 'Hidden retreat',
  social_post_caption: 'Morning light by the water.',
  hashtags: ['#ResortEscape', '#Travel'],
  segments: [
    {
      segment_id: 'seg_01',
      clip_hash: CLIP_HASH_1,
      trim_start: 0.0,
      trim_end: 7.5,
      transition: 'cut' as const,
      overlay_text: 'POV: Hidden escape',
      text_position: 'top' as const,
    },
    {
      segment_id: 'seg_02',
      clip_hash: CLIP_HASH_1,
      trim_start: 0.5,
      trim_end: 8.0,
      transition: 'zoom_in' as const,
      overlay_text: 'Slow down here',
      text_position: 'bottom' as const,
    },
  ],
  audio_hash: AUDIO_HASH,
  is_saved_template: false,
  notes: [],
  schema_version: 1,
  provider: 'offline_template' as const,
  model: null,
  created_at: '2026-12-05T06:00:00Z',
};

function renderWithQuery() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <StudioApp />
    </QueryClientProvider>,
  );
}

describe('Resort Reels Factory Studio UI', () => {
  beforeEach(() => {
    const clipboardMock = { writeText: vi.fn().mockResolvedValue(undefined) };
    Object.defineProperty(navigator, 'clipboard', { value: clipboardMock, configurable: true });

    let currentProvider = 'offline_template';
    let jobCalls = 0;

    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = typeof input === 'string' ? input : input.toString();

        if (url === '/api/health') {
          return new Response(
            JSON.stringify({
              status: 'ok',
              active_provider: currentProvider,
              active_providers: ['gemini', 'ollama', 'offline_template'],
              ffmpeg_available: true,
              ffprobe_available: true,
              drawtext_available: true,
              font_resolved: true,
              rendering_available: true,
              warnings: [],
              cache_dir_ready: true,
              providers: {
                gemini: { available: true, configured: true, message: 'Configured', models: ['gemini-4-hydrogen'] },
                ollama: {
                  available: true,
                  configured: true,
                  message: 'Ollama ready (vision=qwen2.5vl:7b, text=qwen2.5:7b)',
                  models: ['qwen2.5vl:7b', 'qwen2.5:7b'],
                },
                offline_template: { available: true, configured: true, message: 'Offline ready', models: [] },
              },
              stats: {
                cached_clips: 1,
                cached_audio: 1,
                saved_templates: 0,
                rendered_outputs: 0,
                cache_hits: 2,
                cache_misses: 1,
                gemini_model_requests: 0,
                gemini_file_uploads: 0,
                ollama_requests: 0,
                videos_rendered: 0,
              },
              gemini_usage_today: {
                local_date: '2026-12-05',
                request_count: 1,
                success_count: 1,
                failure_count: 0,
                input_tokens: 1200,
                output_tokens: 180,
                total_tokens: 1380,
                tokens_available_requests: 1,
                estimated_cost_usd: null,
                estimation_status: 'pricing_unconfigured',
                estimation_note: 'Cost estimate unavailable: configure GEMINI_INPUT_COST_PER_1M_USD.',
                warning_active: false,
                stop_reached: false,
              },
            }),
            { status: 200 },
          );
        }

        if (url === '/api/usage') {
          return new Response(
            JSON.stringify({
              timezone: 'Asia/Kathmandu',
              current_local_date: '2026-12-05',
              budget: {
                daily_budget_usd: 5.0,
                warning_threshold_usd: 4.0,
                stop_threshold_usd: 5.0,
                input_cost_per_1m_usd: null,
                output_cost_per_1m_usd: null,
                pricing_configured: false,
              },
              today: {
                local_date: '2026-12-05',
                request_count: 1,
                success_count: 1,
                failure_count: 0,
                input_tokens: 1200,
                output_tokens: 180,
                total_tokens: 1380,
                tokens_available_requests: 1,
                estimated_cost_usd: null,
                estimation_status: 'pricing_unconfigured',
                estimation_note: 'Cost estimate unavailable: configure GEMINI_INPUT_COST_PER_1M_USD.',
                warning_active: false,
                stop_reached: false,
              },
              history: [],
              recent_requests: [],
              disclaimer: 'Local estimate only — not an official Google Cloud / Gemini billing statement.',
            }),
            { status: 200 },
          );
        }

        if (url === '/api/settings') {
          return new Response(
            JSON.stringify({
              active_provider: currentProvider,
              gemini_configured: true,
              gemini_model: 'gemini-4-hydrogen',
              ollama_base_url: 'http://localhost:11434',
              ollama_vision_model: 'qwen2.5vl:7b',
              ollama_text_model: 'qwen2.5:7b',
              output_width: 1080,
              output_height: 1920,
              output_fps: 30,
              max_upload_size_mb: 500,
              cache_schema_version: 1,
              analysis_version: 1,
              available_vibes: ['POV: Hidden Luxury Escape'],
              available_brands: [],
            }),
            { status: 200 },
          );
        }

        if (url === '/api/settings/provider' && init?.method === 'PATCH') {
          const body = JSON.parse(String(init.body));
          currentProvider = body.provider;
          return new Response(JSON.stringify({ active_provider: currentProvider }), { status: 200 });
        }

        if (url === '/api/library') {
          return new Response(
            JSON.stringify({
              clips: [
                {
                  manifest: mockManifest1,
                  asset_url: `/api/media/clips/${CLIP_HASH_1}`,
                  thumbnail_url: `/api/media/thumbnails/${CLIP_HASH_1}`,
                },
                {
                  manifest: { ...mockManifest1, clip_hash: CLIP_HASH_2, filename: 'sunset_dup.mp4' },
                  asset_url: `/api/media/clips/${CLIP_HASH_2}`,
                  thumbnail_url: `/api/media/thumbnails/${CLIP_HASH_2}`,
                },
              ],
              audio_tracks: [{ beat_map: mockAudio, asset_url: `/api/media/audio/${AUDIO_HASH}` }],
              templates: [],
              outputs: [],
              jobs: [],
              stats: {
                cached_clips: 2,
                cached_audio: 1,
                saved_templates: 0,
                rendered_outputs: 0,
                cache_hits: 2,
                cache_misses: 1,
                gemini_model_requests: 0,
                gemini_file_uploads: 0,
                ollama_requests: 0,
                videos_rendered: 0,
              },
            }),
            { status: 200 },
          );
        }

        if (url.startsWith('/api/library/assets')) {
          return new Response(
            JSON.stringify({
              total: 1,
              offset: 0,
              limit: 200,
              assets: [
                {
                  asset_id: AUDIO_HASH,
                  media_type: 'audio',
                  filename: 'tropical_pulse.mp3',
                  relative_path: 'tropical_pulse.mp3',
                  source_id: 'src1',
                  sha256: AUDIO_HASH,
                  file_size_bytes: 1024,
                  created_at: '2026-12-05T06:00:00Z',
                  modified_at: null,
                  indexed_at: '2026-12-05T06:00:00Z',
                  available: true,
                  thumbnail_path: null,
                  analysis_status: 'cached',
                  user_tags: [],
                  notes: '',
                  is_favorite: false,
                  locations: [],
                  duration_sec: 15.0,
                  width: null,
                  height: null,
                  aspect_ratio: null,
                  fps: null,
                  video_codec: null,
                  audio_present: true,
                  image_format: null,
                  sample_rate: 44100,
                  channels: 2,
                  audio_codec: 'mp3',
                  bpm: 118,
                  mood: 'uplifting',
                  thumbnail_url: '',
                  preview_url: `/api/media/audio/${AUDIO_HASH}`,
                  clip_manifest: null,
                },
              ],
            }),
            { status: 200 },
          );
        }

        if (url === '/api/upload/clips') {
          return new Response(
            JSON.stringify({
              items: [
                {
                  manifest: { ...mockManifest1, clip_hash: CLIP_HASH_2, filename: 'sunset_dup.mp4' },
                  cache_hit: true,
                  asset_url: `/api/media/clips/${CLIP_HASH_2}`,
                  thumbnail_url: `/api/media/thumbnails/${CLIP_HASH_2}`,
                  warnings: [],
                },
              ],
            }),
            { status: 200 },
          );
        }

        if (url === '/api/generate-edl') {
          return new Response(
            JSON.stringify({
              edl: mockEdl,
              selected_clip_hashes: [CLIP_HASH_1, CLIP_HASH_2],
              ai_summary: {
                provider: 'offline_template',
                model: null,
                kind: 'edl_generation',
                input_tokens: null,
                output_tokens: null,
                total_tokens: null,
                estimated_cost_usd: null,
                duration_ms: 12,
                message: 'Edit plan ready',
              },
            }),
            { status: 200 },
          );
        }

        if (url === '/api/ai-activity') {
          return new Response(JSON.stringify({ current: null, recent: [] }), { status: 200 });
        }

        if (url === '/api/render') {
          return new Response(
            JSON.stringify({
              job_id: 'job_ui_1',
              edl_id: mockEdl.edl_id,
              status: 'queued',
              progress_pct: 0,
              message: 'Queued for rendering',
              error: null,
              output_filename: null,
              output_url: null,
              duration_sec: null,
              file_size_bytes: null,
              created_at: '2026-12-05T06:00:00Z',
              updated_at: '2026-12-05T06:00:00Z',
            }),
            { status: 202 },
          );
        }

        if (url === '/api/jobs/job_ui_1') {
          jobCalls += 1;
          return new Response(
            JSON.stringify({
              job_id: 'job_ui_1',
              edl_id: mockEdl.edl_id,
              status: 'completed',
              progress_pct: 100,
              message: 'MP4 rendered and validated',
              error: null,
              output_filename: 'edl_test_ui_1.mp4',
              output_url: '/api/media/outputs/edl_test_ui_1',
              duration_sec: 15.0,
              file_size_bytes: 2_500_000,
              created_at: '2026-12-05T06:00:00Z',
              updated_at: '2026-12-05T06:00:05Z',
              calls: jobCalls,
            }),
            { status: 200 },
          );
        }

        return new Response(JSON.stringify({ detail: `Unhandled ${url}` }), { status: 404 });
      }),
    );
  });

  it('hydrates audio only, empty-bin generate, provider usage chip, upload CACHE HIT, edits/reorders EDL, renders', async () => {
    const user = userEvent.setup();
    const writeSpy = vi.spyOn(navigator.clipboard, 'writeText').mockResolvedValue(undefined);
    renderWithQuery();

    // Audio hydrates; full clip library does NOT flood the Asset Bin
    expect(await screen.findByText('tropical_pulse.mp3')).toBeInTheDocument();
    expect(screen.getByText('118 BPM')).toBeInTheDocument();
    expect(screen.queryByText('pool_morning.mp4')).not.toBeInTheDocument();
    expect(screen.getByText(/Generate to auto-pick from the library/i)).toBeInTheDocument();

    // Provider switch exposes Gemini, Ollama, and Offline Template
    const providerSelect = screen.getByLabelText('Active AI Provider') as HTMLSelectElement;
    const optionValues = Array.from(providerSelect.options).map((o) => o.value);
    expect(optionValues).toEqual(['gemini', 'ollama', 'offline_template']);
    await user.selectOptions(providerSelect, 'ollama');
    await waitFor(() => expect(providerSelect).toHaveValue('ollama'));
    expect(await screen.findByRole('button', { name: /Ollama \(0\)/i })).toBeInTheDocument();

    // Usage & Budget modal still opens (Gemini ledger detail)
    await user.click(screen.getByRole('button', { name: /Ollama \(0\)/i }));
    const disclaimers = await screen.findAllByText(/Local Estimate Only/i);
    expect(disclaimers.length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/1,200 \/ 180/i)).toBeInTheDocument();
    await user.click(screen.getByLabelText('Close Usage Modal'));

    // Empty bin + audio → Generate auto-select; shortlist merges into bin
    expect(screen.getByText(/auto-pick from the media library/i)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /generate edit plan/i }));
    expect(await screen.findByDisplayValue('POV: Hidden escape')).toBeInTheDocument();
    expect((await screen.findAllByText('pool_morning.mp4')).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/selected for reel \(2\)/i)).toBeInTheDocument();

    // Expand secondary upload, then upload duplicate clip -> CACHE HIT badge
    await user.click(screen.getByRole('button', { name: /direct upload/i }));
    const fileInput = screen.getByLabelText('Upload video clips') as HTMLInputElement;
    const dummyFile = new File(['video-bytes'], 'sunset_dup.mp4', { type: 'video/mp4' });
    await user.upload(fileInput, dummyFile);
    expect((await screen.findAllByText('sunset_dup.mp4')).length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText('CACHE HIT').length).toBeGreaterThanOrEqual(1);

    // Reorder segment 2 up
    await user.click(screen.getByLabelText('Move segment 2 up'));
    const overlayInputs = screen.getAllByPlaceholderText(/on-screen overlay text/i);
    expect((overlayInputs[0] as HTMLInputElement).value).toBe('Slow down here');

    // Copy caption
    await user.click(screen.getByRole('button', { name: /copy caption/i }));
    expect(writeSpy).toHaveBeenCalledWith('Morning light by the water.');

    // Render MP4 and observe completed download link
    await user.click(screen.getByRole('button', { name: /render 1080×1920 mp4/i }));
    const downloadLink = await screen.findByRole('link', { name: /download mp4/i });
    expect(downloadLink).toHaveAttribute('href', '/api/media/outputs/edl_test_ui_1?download=1');
  });

  it('displays actionable error messages when generation fails', async () => {
    const user = userEvent.setup();
    const origFetch = globalThis.fetch;
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = typeof input === 'string' ? input : input.toString();
        if (url === '/api/generate-edl') {
          return new Response(
            JSON.stringify({ detail: 'Ollama server is not reachable at http://localhost:11434.' }),
            { status: 503 },
          );
        }
        return (origFetch as typeof fetch)(input, init);
      }),
    );

    renderWithQuery();
    expect(await screen.findByText('tropical_pulse.mp3')).toBeInTheDocument();
    // Empty bin still enables Generate (auto-select from library)
    await user.click(screen.getByRole('button', { name: /generate edit plan/i }));
    expect(await screen.findByText(/Ollama server is not reachable/i)).toBeInTheDocument();
  });
});
