import type {
  AddToStudioResponse,
  AiActivityFeed,
  AudioUploadResponse,
  BatchTagsRequest,
  ClipItem,
  ClipManifest,
  EditDecisionList,
  GeminiUsageReport,
  GenerateEDLResponse,
  HealthResponse,
  HyperframesExportResponse,
  LibraryResponse,
  LibraryScanJob,
  LibraryStats,
  ManualTagPayload,
  MediaAsset,
  MediaAssetListFilters,
  MediaAssetListResponse,
  MediaAssetUpdateRequest,
  MediaCollection,
  MediaCollectionCreateRequest,
  MediaCollectionUpdateRequest,
  MediaSource,
  MediaSourceCreateRequest,
  MediaSourceUpdateRequest,
  ProviderId,
  RenderJobRecord,
  SettingsResponse,
} from '../types/api';

function formatApiDetail(detail: unknown, fallback: string): string {
  if (typeof detail === 'string' && detail.trim()) return detail;
  if (Array.isArray(detail)) {
    const msgs = detail
      .map((item) => {
        if (typeof item === 'string') return item;
        if (item && typeof item === 'object' && 'msg' in item) {
          const loc = Array.isArray((item as { loc?: unknown }).loc)
            ? (item as { loc: unknown[] }).loc.filter((p) => p !== 'body').join('.')
            : '';
          const msg = String((item as { msg: unknown }).msg);
          return loc ? `${loc}: ${msg}` : msg;
        }
        return null;
      })
      .filter((m): m is string => Boolean(m));
    if (msgs.length) return msgs.slice(0, 2).join('; ');
  }
  if (detail && typeof detail === 'object') {
    try {
      return JSON.stringify(detail);
    } catch {
      /* ignore */
    }
  }
  return fallback;
}

async function handleJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      if (data && 'detail' in data) {
        detail = formatApiDetail(data.detail, detail);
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

  async getAiActivity(): Promise<AiActivityFeed> {
    return handleJson(await fetch('/api/ai-activity'));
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

  async generateReferenceEdl(project_id: string, payload: {
    project_id: string;
    target_duration_sec: number;
    target_aspect_ratio?: string;
    objective: string;
    opening_text?: string | null;
    closing_message?: string | null;
    brand_id?: string | null;
    audio_hash?: string | null;
  }): Promise<GenerateEDLResponse> {
    return handleJson(
      await fetch(`/api/references/projects/${project_id}/generate-edl`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
    );
  },
  async generateEdl(payload: {
    clip_hashes?: string[];
    audio_hash?: string | null;
    vibe: string;
    target_duration: 15 | 30;
    provider?: ProviderId;
    template_id?: string;
    brand_id?: string | null;
    avoid_clip_hashes?: string[];
    auto_select_clips?: boolean;
    auto_select_audio?: boolean;
  }): Promise<GenerateEDLResponse> {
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

  async exportHyperframes(edl: EditDecisionList): Promise<HyperframesExportResponse> {
    return handleJson(
      await fetch('/api/edl/hyperframes', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(edl),
      }),
    );
  },

  async getJob(jobId: string): Promise<RenderJobRecord> {
    return handleJson(await fetch(`/api/jobs/${jobId}`));
  },

  exportPackUrl(edlId: string, silent = true): string {
    return `/api/media/outputs/${edlId}/export-pack?silent=${silent ? 1 : 0}`;
  },

  async getMediaUsage() {
    return handleJson(await fetch('/api/media-usage'));
  },

  async resetMediaUsage(clipHashes?: string[]) {
    return handleJson(
      await fetch('/api/media-usage/reset', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ clip_hashes: clipHashes ?? null }),
      }),
    );
  },

  async captionsStatus(): Promise<{ whisper_available: boolean; note: string }> {
    return handleJson(await fetch('/api/captions/status'));
  },

  async transcribeCaptions(audioHash: string, language: string | null = 'en') {
    return handleJson(
      await fetch('/api/captions/transcribe', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ audio_hash: audioHash, language }),
      }),
    );
  },

  // Phase 11 media library
  async listMediaSources(): Promise<MediaSource[]> {
    return handleJson(await fetch('/api/library/sources'));
  },

  async createMediaSource(payload: MediaSourceCreateRequest): Promise<MediaSource> {
    return handleJson(
      await fetch('/api/library/sources', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      }),
    );
  },

  async updateMediaSource(sourceId: string, payload: MediaSourceUpdateRequest): Promise<MediaSource> {
    return handleJson(
      await fetch(`/api/library/sources/${sourceId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      }),
    );
  },

  async scanMediaSource(sourceId: string, fullVerify = false): Promise<LibraryScanJob> {
    const params = fullVerify ? '?full_verify=true' : '';
    return handleJson(await fetch(`/api/library/sources/${sourceId}/scan${params}`, { method: 'POST' }));
  },

  async scanAllMediaSources(fullVerify = false): Promise<LibraryScanJob> {
    const params = fullVerify ? '?full_verify=true' : '';
    return handleJson(await fetch(`/api/library/scan${params}`, { method: 'POST' }));
  },

  async getLibraryScanJob(jobId: string): Promise<LibraryScanJob> {
    return handleJson(await fetch(`/api/library/scan-jobs/${jobId}`));
  },

  async listLibraryAssets(filters?: MediaAssetListFilters): Promise<MediaAssetListResponse> {
    const params = new URLSearchParams();
    if (filters?.media_type) params.set('media_type', filters.media_type);
    if (filters?.source_id) params.set('source_id', filters.source_id);
    if (filters?.scene_tag) params.set('scene_tag', filters.scene_tag);
    if (filters?.editorial_tag) params.set('editorial_tag', filters.editorial_tag);
    if (filters?.analysis_status) params.set('analysis_status', filters.analysis_status);
    if (filters?.favorite !== undefined) params.set('favorite', String(filters.favorite));
    if (filters?.q) params.set('q', filters.q);
    if (filters?.available !== undefined) params.set('available', String(filters.available));
    if (filters?.offset !== undefined) params.set('offset', String(filters.offset));
    if (filters?.limit !== undefined) params.set('limit', String(filters.limit));
    if (filters?.sort) params.set('sort', filters.sort);
    const qs = params.toString();
    return handleJson(await fetch(`/api/library/assets${qs ? `?${qs}` : ''}`));
  },

  async getLibraryAsset(assetId: string): Promise<MediaAsset> {
    return handleJson(await fetch(`/api/library/assets/${assetId}`));
  },

  async updateLibraryAsset(assetId: string, payload: MediaAssetUpdateRequest): Promise<MediaAsset> {
    return handleJson(
      await fetch(`/api/library/assets/${assetId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      }),
    );
  },

  async batchTagLibraryAssets(payload: BatchTagsRequest): Promise<MediaAsset[]> {
    return handleJson(
      await fetch('/api/library/assets/batch-tags', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      }),
    );
  },

  async deleteLibraryAsset(
    assetId: string,
    deleteFiles = false,
  ): Promise<{
    asset_id: string;
    removed_from_library: boolean;
    delete_files: boolean;
    deleted_files: string[];
    file_errors: string[];
  }> {
    return handleJson(
      await fetch(`/api/library/assets/${assetId}?delete_files=${deleteFiles ? 1 : 0}`, {
        method: 'DELETE',
      }),
    );
  },

  async batchDeleteLibraryAssets(assetIds: string[], deleteFiles = false) {
    return handleJson(
      await fetch('/api/library/assets/batch-delete', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ asset_ids: assetIds, delete_files: deleteFiles }),
      }),
    );
  },

  async analyzeLibraryAsset(assetId: string, provider?: ProviderId): Promise<ClipItem> {
    const qs = provider ? `?provider=${encodeURIComponent(provider)}` : '';
    return handleJson(await fetch(`/api/library/assets/${assetId}/analyze${qs}`, { method: 'POST' }));
  },

  async addLibraryAssetToStudio(assetId: string): Promise<AddToStudioResponse> {
    return handleJson(await fetch(`/api/library/assets/${assetId}/add-to-studio`, { method: 'POST' }));
  },

  async getLibraryStats(): Promise<LibraryStats> {
    return handleJson(await fetch('/api/library/stats'));
  },

  async listCollections(): Promise<MediaCollection[]> {
    return handleJson(await fetch('/api/library/collections'));
  },

  async createCollection(payload: MediaCollectionCreateRequest): Promise<MediaCollection> {
    return handleJson(
      await fetch('/api/library/collections', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      }),
    );
  },

  async updateCollection(
    collectionId: string,
    payload: MediaCollectionUpdateRequest,
  ): Promise<MediaCollection> {
    return handleJson(
      await fetch(`/api/library/collections/${collectionId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      }),
    );
  },

  async deleteCollection(collectionId: string): Promise<void> {
    const res = await fetch(`/api/library/collections/${collectionId}`, { method: 'DELETE' });
    if (!res.ok) {
      let detail = `HTTP ${res.status}`;
      try {
        const data = await res.json();
        if (data?.detail) detail = String(data.detail);
      } catch {
        /* ignore */
      }
      throw new Error(detail);
    }
  },

  async importReference(file: File): Promise<any> {
    const formData = new FormData();
    formData.append('file', file);
    const res = await fetch('/api/references/import', {
      method: 'POST',
      body: formData,
    });
    return handleJson(res);
  },

  async listReferences(): Promise<any[]> {
    return handleJson(await fetch('/api/references'));
  },

  async getReference(refId: string): Promise<any> {
    return handleJson(await fetch(`/api/references/${refId}`));
  },

  async deleteReference(refId: string): Promise<void> {
    const res = await fetch(`/api/references/${refId}`, { method: 'DELETE' });
    if (!res.ok) {
      throw new Error(`Failed to delete reference: ${res.statusText}`);
    }
  },

  async analyzeReference(refId: string): Promise<any> {
    const res = await fetch(`/api/references/${refId}/analyze`, { method: 'POST' });
    return handleJson(res);
  },

  async listReferenceProfiles(refId: string): Promise<any[]> {
    return handleJson(await fetch(`/api/references/${refId}/profiles`));
  },

  async updateReferenceProfile(refId: string, profileId: string, profile: any): Promise<any> {
    const res = await fetch(`/api/references/${refId}/profiles/${profileId}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(profile),
    });
    return handleJson(res);
  },

  async matchReferenceProfile(profileId: string): Promise<Record<number, any[]>> {
    const res = await fetch(`/api/references/profiles/${profileId}/match`, { method: 'POST' });
    return handleJson(res);
  },

  async listReferenceProjects(): Promise<any[]> {
    return handleJson(await fetch(`/api/references/projects`));
  },

  async getReferenceProject(projectId: string): Promise<any> {
    return handleJson(await fetch(`/api/references/projects/${projectId}`));
  },

  async createReferenceProject(project: any): Promise<any> {
    const res = await fetch(`/api/references/projects`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(project),
    });
    return handleJson(res);
  },

  async updateReferenceProject(projectId: string, project: any): Promise<any> {
    const res = await fetch(`/api/references/projects/${projectId}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(project),
    });
    return handleJson(res);
  },

  async deleteReferenceProject(projectId: string): Promise<void> {
    const res = await fetch(`/api/references/projects/${projectId}`, { method: 'DELETE' });
    if (!res.ok) {
      throw new Error(`Failed to delete project: ${res.statusText}`);
    }
  }
};

