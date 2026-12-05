import type {
  AudioUploadResponse,
  ClipItem,
  ClipManifest,
  EditDecisionList,
  GeminiUsageReport,
  HealthResponse,
  LibraryResponse,
  ManualTagPayload,
  ProviderId,
  RenderJobRecord,
  SettingsResponse,
} from '../types/api';

async function handleJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      if (data && typeof data.detail === 'string') {
        detail = data.detail;
      }
    } catch {
      const text = await res.text();
      if (text) detail = text;
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  async getHealth(): Promise<HealthResponse> {
    return handleJson(await fetch('/api/health'));
  },

  async getSettings(): Promise<SettingsResponse> {
    return handleJson(await fetch('/api/settings'));
  },

  async getUsage(): Promise<GeminiUsageReport> {
    return handleJson(await fetch('/api/usage'));
  },

  async switchProvider(provider: ProviderId): Promise<{ active_provider: ProviderId }> {
    return handleJson(
      await fetch('/api/settings/provider', {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ provider }),
      }),
    );
  },

  async getLibrary(filters?: { vibe?: string; scene_tag?: string }): Promise<LibraryResponse> {
    const params = new URLSearchParams();
    if (filters?.vibe) params.set('vibe', filters.vibe);
    if (filters?.scene_tag) params.set('scene_tag', filters.scene_tag);
    const qs = params.toString();
    return handleJson(await fetch(`/api/library${qs ? `?${qs}` : ''}`));
  },

  async uploadClips(files: File[], provider?: ProviderId, forceReanalyze = false): Promise<{ items: ClipItem[] }> {
    const form = new FormData();
    files.forEach((f) => form.append('files', f));
    if (provider) form.append('provider', provider);
    if (forceReanalyze) form.append('force_reanalyze', 'true');
    return handleJson(await fetch('/api/upload/clips', { method: 'POST', body: form }));
  },

  async reanalyzeClip(clipHash: string, provider?: ProviderId): Promise<ClipItem> {
    const qs = provider ? `?provider=${encodeURIComponent(provider)}` : '';
    return handleJson(await fetch(`/api/clips/${clipHash}/analyze${qs}`, { method: 'POST' }));
  },

  async updateManualTags(clipHash: string, payload: ManualTagPayload): Promise<ClipManifest> {
    return handleJson(
      await fetch(`/api/clips/${clipHash}/tags`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      }),
    );
  },

  async uploadAudio(file: File, provider?: ProviderId): Promise<AudioUploadResponse> {
    const form = new FormData();
    form.append('file', file);
    if (provider) form.append('provider', provider);
    return handleJson(await fetch('/api/upload/audio', { method: 'POST', body: form }));
  },

  async generateEdl(payload: {
    clip_hashes: string[];
    audio_hash: string;
    vibe: string;
    target_duration: 15 | 30;
    provider?: ProviderId;
    template_id?: string;
    brand_id?: string | null;
  }): Promise<EditDecisionList> {
    return handleJson(
      await fetch('/api/generate-edl', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      }),
    );
  },

  async saveTemplate(edl: EditDecisionList, templateName?: string): Promise<EditDecisionList> {
    return handleJson(
      await fetch('/api/templates/save', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ edl, template_name: templateName }),
      }),
    );
  },

  async startRender(edl: EditDecisionList): Promise<RenderJobRecord> {
    return handleJson(
      await fetch('/api/render', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(edl),
      }),
    );
  },

  async getJob(jobId: string): Promise<RenderJobRecord> {
    return handleJson(await fetch(`/api/jobs/${jobId}`));
  },
};
