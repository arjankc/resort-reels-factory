import { useEffect, useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../api/client';
import { EDITORIAL_TAGS } from '../../types/api';
import type { AiCallSummary, AudioBeatMap, ClipItem, MediaAssetListItem } from '../../types/api';
import { AssetGrid } from './AssetGrid';
import { AssetInspector } from './AssetInspector';
import { CollectionsPanel } from './CollectionsPanel';
import { LibraryFilters, type LibraryFilterState } from './LibraryFilters';
import { LibraryToolbar } from './LibraryToolbar';
import { ScanProgress } from './ScanProgress';
import { SourceManager } from './SourceManager';

interface MediaLibraryPageProps {
  onAddClips: (items: ClipItem[]) => void;
  onAddAudio: (beatMap: AudioBeatMap, assetUrl: string) => void;
  onGoToStudio: () => void;
  onAiBusyChange?: (busy: boolean) => void;
  onAiSummary?: (summary: AiCallSummary | null) => void;
}

const DEFAULT_FILTERS: LibraryFilterState = {
  mediaType: '',
  sourceId: '',
  editorialTag: '',
  analysisStatus: '',
  favoritesOnly: false,
  search: '',
  sort: 'filename',
};

export function MediaLibraryPage({
  onAddClips,
  onAddAudio,
  onGoToStudio,
  onAiBusyChange,
  onAiSummary,
}: MediaLibraryPageProps) {
  const queryClient = useQueryClient();
  const [filters, setFilters] = useState<LibraryFilterState>(DEFAULT_FILTERS);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [inspectorId, setInspectorId] = useState<string | null>(null);
  const [activeScanJobId, setActiveScanJobId] = useState<string | null>(null);
  const [analyzingAssetId, setAnalyzingAssetId] = useState<string | null>(null);
  const [deletingAssetId, setDeletingAssetId] = useState<string | null>(null);
  const [analyzeProgress, setAnalyzeProgress] = useState<{ done: number; total: number } | null>(null);
  const [debouncedSearch, setDebouncedSearch] = useState('');
  const [studioActionError, setStudioActionError] = useState<string | null>(null);

  const bumpAiActivity = () => {
    void queryClient.invalidateQueries({ queryKey: ['ai-activity'] });
  };

  const pushSummary = (summary: AiCallSummary | null | undefined) => {
    if (summary) onAiSummary?.(summary);
  };

  const collectUnanalyzedAssetIds = async (): Promise<string[]> => {
    const ids: string[] = [];
    for (const status of ['not_analyzed', 'failed'] as const) {
      let offset = 0;
      const limit = 200;
      for (;;) {
        const page = await api.listLibraryAssets({
          analysis_status: status,
          available: true,
          offset,
          limit,
          sort: 'filename',
        });
        for (const a of page.items) {
          if (a.media_type === 'video' || a.media_type === 'image') {
            ids.push(a.asset_id);
          }
        }
        offset += page.items.length;
        if (offset >= page.total || page.items.length === 0) break;
      }
    }
    return Array.from(new Set(ids));
  };

  const confirmDelete = (count: number): { proceed: boolean; deleteFiles: boolean } => {
    const proceed = window.confirm(
      count === 1
        ? 'Remove this asset from the Media Library index?\n\nSource files on disk are kept unless you choose OK on the next prompt.'
        : `Remove ${count} assets from the Media Library index?\n\nSource files on disk are kept unless you choose OK on the next prompt.`,
    );
    if (!proceed) return { proceed: false, deleteFiles: false };
    const deleteFiles = window.confirm(
      'Also permanently delete the source file(s) from disk?\n\nChoose Cancel to only unregister from the library (recommended).',
    );
    return { proceed: true, deleteFiles };
  };

  useEffect(() => {
    const t = window.setTimeout(() => setDebouncedSearch(filters.search.trim()), 300);
    return () => window.clearTimeout(t);
  }, [filters.search]);

  const sourcesQuery = useQuery({
    queryKey: ['media-library', 'sources'],
    queryFn: api.listMediaSources,
  });

  const statsQuery = useQuery({
    queryKey: ['media-library', 'stats'],
    queryFn: api.getLibraryStats,
  });

  const collectionsQuery = useQuery({
    queryKey: ['media-library', 'collections'],
    queryFn: api.listCollections,
  });

  const assetFilters = useMemo(
    () => ({
      media_type: filters.mediaType || undefined,
      source_id: filters.sourceId || undefined,
      editorial_tag: filters.editorialTag || undefined,
      analysis_status: filters.analysisStatus || undefined,
      favorite: filters.favoritesOnly ? true : undefined,
      q: debouncedSearch || undefined,
      sort: filters.sort,
      limit: 200,
    }),
    [filters, debouncedSearch],
  );

  const assetsQuery = useQuery({
    queryKey: ['media-library', 'assets', assetFilters],
    queryFn: () => api.listLibraryAssets(assetFilters),
  });

  const scanJobQuery = useQuery({
    queryKey: ['media-library', 'scan-job', activeScanJobId],
    queryFn: () => api.getLibraryScanJob(activeScanJobId!),
    enabled: Boolean(activeScanJobId),
    refetchInterval: (q) => {
      const st = q.state.data?.status;
      if (st === 'completed' || st === 'failed' || st === 'cancelled') return false;
      return 800;
    },
  });

  useEffect(() => {
    const job = scanJobQuery.data;
    if (!job) return;
    if (job.status === 'completed') {
      void queryClient.invalidateQueries({ queryKey: ['media-library'] });
    }
  }, [scanJobQuery.data?.status, queryClient, scanJobQuery.data]);

  const refreshLibrary = () => {
    void queryClient.invalidateQueries({ queryKey: ['media-library'] });
  };

  const registerMutation = useMutation({
    mutationFn: api.createMediaSource,
    onSuccess: refreshLibrary,
  });

  const updateSourceMutation = useMutation({
    mutationFn: ({ id, enabled }: { id: string; enabled: boolean }) =>
      api.updateMediaSource(id, { enabled }),
    onSuccess: refreshLibrary,
  });

  const scanMutation = useMutation({
    mutationFn: (sourceId: string | null) =>
      sourceId ? api.scanMediaSource(sourceId) : api.scanAllMediaSources(),
    onSuccess: (job) => setActiveScanJobId(job.job_id),
  });

  const updateAssetMutation = useMutation({
    mutationFn: ({
      assetId,
      patch,
    }: {
      assetId: string;
      patch: { user_tags?: string[]; notes?: string; is_favorite?: boolean };
    }) => api.updateLibraryAsset(assetId, patch),
    onSuccess: refreshLibrary,
  });

  const analyzeMutation = useMutation({
    mutationFn: async (assetId: string) => {
      setAnalyzingAssetId(assetId);
      onAiSummary?.(null);
      bumpAiActivity();
      try {
        return await api.analyzeLibraryAsset(assetId);
      } finally {
        setAnalyzingAssetId((cur) => (cur === assetId ? null : cur));
      }
    },
    onSuccess: (item) => {
      pushSummary(item.ai_summary);
      bumpAiActivity();
      refreshLibrary();
    },
  });

  const runAnalyzeQueue = async (assetIds: string[]) => {
    const results = [];
    onAiSummary?.(null);
    setAnalyzeProgress({ done: 0, total: assetIds.length });
    for (let i = 0; i < assetIds.length; i += 1) {
      const id = assetIds[i];
      setAnalyzingAssetId(id);
      bumpAiActivity();
      try {
        const item = await api.analyzeLibraryAsset(id);
        results.push(item);
        pushSummary(item.ai_summary);
      } catch {
        // Continue remaining; failures show via analysis_status refresh
      }
      setAnalyzeProgress({ done: i + 1, total: assetIds.length });
      // Refresh mid-queue so badges update as each finishes
      if ((i + 1) % 3 === 0) refreshLibrary();
    }
    setAnalyzingAssetId(null);
    setAnalyzeProgress(null);
    bumpAiActivity();
    return results;
  };

  const analyzeQueueMutation = useMutation({
    mutationFn: (assetIds: string[]) => runAnalyzeQueue(assetIds),
    onSuccess: refreshLibrary,
    onError: () => {
      setAnalyzingAssetId(null);
      setAnalyzeProgress(null);
    },
  });

  const analyzeAllMutation = useMutation({
    mutationFn: async () => {
      const ids = await collectUnanalyzedAssetIds();
      if (ids.length === 0) return [];
      return runAnalyzeQueue(ids);
    },
    onSuccess: refreshLibrary,
    onError: () => {
      setAnalyzingAssetId(null);
      setAnalyzeProgress(null);
    },
  });

  const analyzeBusy =
    Boolean(analyzingAssetId) ||
    analyzeMutation.isPending ||
    analyzeQueueMutation.isPending ||
    analyzeAllMutation.isPending;

  useEffect(() => {
    onAiBusyChange?.(analyzeBusy);
  }, [analyzeBusy, onAiBusyChange]);

  const deleteMutation = useMutation({
    mutationFn: async ({ assetId, deleteFiles }: { assetId: string; deleteFiles: boolean }) => {
      setDeletingAssetId(assetId);
      try {
        return await api.deleteLibraryAsset(assetId, deleteFiles);
      } finally {
        setDeletingAssetId((cur) => (cur === assetId ? null : cur));
      }
    },
    onSuccess: (_res, vars) => {
      setSelectedIds((prev) => {
        const next = new Set(prev);
        next.delete(vars.assetId);
        return next;
      });
      setInspectorId((cur) => (cur === vars.assetId ? null : cur));
      refreshLibrary();
    },
  });

  const deleteSelectedMutation = useMutation({
    mutationFn: async ({ assetIds, deleteFiles }: { assetIds: string[]; deleteFiles: boolean }) => {
      return api.batchDeleteLibraryAssets(assetIds, deleteFiles);
    },
    onSuccess: (_res, vars) => {
      setSelectedIds((prev) => {
        const next = new Set(prev);
        for (const id of vars.assetIds) next.delete(id);
        return next;
      });
      setInspectorId((cur) => (cur && vars.assetIds.includes(cur) ? null : cur));
      refreshLibrary();
    },
  });

  const requestDeleteAsset = (assetId: string) => {
    const { proceed, deleteFiles } = confirmDelete(1);
    if (!proceed) return;
    deleteMutation.mutate({ assetId, deleteFiles });
  };

  const requestDeleteSelected = () => {
    const ids = Array.from(selectedIds);
    if (ids.length === 0) return;
    const { proceed, deleteFiles } = confirmDelete(ids.length);
    if (!proceed) return;
    deleteSelectedMutation.mutate({ assetIds: ids, deleteFiles });
  };

  const addToStudioMutation = useMutation({
    mutationFn: async (assetIds: string[]) => {
      const results = [];
      for (const id of assetIds) {
        results.push(await api.addLibraryAssetToStudio(id));
      }
      return results;
    },
    onMutate: () => setStudioActionError(null),
    onSuccess: (results, assetIds) => {
      const clips: ClipItem[] = [];
      let addedAudio = false;
      for (const r of results) {
        if (r.kind === 'clip') clips.push(r.item);
        else if (r.kind === 'audio') {
          onAddAudio(r.beat_map, r.asset_url);
          addedAudio = true;
        }
      }
      // Use-as-audio path: single id expected to materialize as audio
      if (assetIds.length === 1 && !addedAudio && clips.length > 0) {
        setStudioActionError('Selected library asset is not an audio track');
        return;
      }
      if (clips.length > 0) onAddClips(clips);
      if (clips.length > 0 || addedAudio) onGoToStudio();
    },
    onError: (err: Error) => setStudioActionError(err.message),
  });

  const collectionMut = useMutation({
    mutationFn: async (
      action:
        | { type: 'create'; name: string; assetIds: string[] }
        | { type: 'rename'; id: string; name: string }
        | { type: 'add'; id: string; assetIds: string[] }
        | { type: 'remove'; id: string; assetIds: string[] }
        | { type: 'delete'; id: string },
    ) => {
      switch (action.type) {
        case 'create':
          return api.createCollection({ name: action.name, asset_ids: action.assetIds });
        case 'rename':
          return api.updateCollection(action.id, { name: action.name });
        case 'add':
          return api.updateCollection(action.id, { add_asset_ids: action.assetIds });
        case 'remove':
          return api.updateCollection(action.id, { remove_asset_ids: action.assetIds });
        case 'delete':
          await api.deleteCollection(action.id);
          return null;
      }
    },
    onSuccess: refreshLibrary,
  });

  const items = assetsQuery.data?.items ?? [];
  const inspectorAsset: MediaAssetListItem | null =
    inspectorId != null ? (items.find((a) => a.asset_id === inspectorId) ?? null) : null;

  const editorialTags = statsQuery.data?.editorial_tags ?? [...EDITORIAL_TAGS];

  const toggleSelect = (assetId: string) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(assetId)) next.delete(assetId);
      else next.add(assetId);
      return next;
    });
  };

  const selectedList = items.filter((a) => selectedIds.has(a.asset_id));

  const addClipsToStoryboard = () => {
    const visual = selectedList.filter((a) => a.media_type === 'video' || a.media_type === 'image');
    if (visual.length === 0) return;
    addToStudioMutation.mutate(visual.map((a) => a.asset_id));
  };

  const canUseAsAudio =
    selectedList.length === 1 && selectedList[0]?.media_type === 'audio';

  const useSelectedAsAudio = () => {
    const audio = selectedList.find((a) => a.media_type === 'audio');
    if (!audio) {
      setStudioActionError('Select exactly one audio asset to load into Studio');
      return;
    }
    addToStudioMutation.mutate([audio.asset_id]);
  };

  const summary = statsQuery.data;

  return (
    <div className="mx-auto grid max-w-[1680px] grid-cols-1 gap-4 p-4 xl:grid-cols-12">
      <div className="space-y-4 xl:col-span-3">
        <div className="rounded-xl border border-zinc-800/90 bg-zinc-900/40 p-3 text-xs text-zinc-400">
          {summary ? (
            <dl className="grid grid-cols-2 gap-x-3 gap-y-1">
              <dt>Videos</dt>
              <dd className="text-zinc-200">{summary.total_videos}</dd>
              <dt>Images</dt>
              <dd className="text-zinc-200">{summary.total_images}</dd>
              <dt>Audio</dt>
              <dd className="text-zinc-200">{summary.total_audio}</dd>
              <dt>Analyzed</dt>
              <dd className="text-zinc-200">{summary.analyzed_assets}</dd>
            </dl>
          ) : (
            <p>Loading library stats…</p>
          )}
        </div>
        <SourceManager
          sources={sourcesQuery.data ?? []}
          isLoading={sourcesQuery.isLoading}
          isRegistering={registerMutation.isPending}
          isScanning={scanMutation.isPending}
          onRegister={async (payload) => {
            await registerMutation.mutateAsync(payload);
          }}
          onToggleEnabled={(id, enabled) => updateSourceMutation.mutate({ id, enabled })}
          onScanSource={(id) => scanMutation.mutate(id)}
          onScanAll={() => scanMutation.mutate(null)}
        />
        <ScanProgress
          job={scanJobQuery.data}
          onDismiss={() => setActiveScanJobId(null)}
        />
        <CollectionsPanel
          collections={collectionsQuery.data ?? []}
          selectedAssetIds={selectedIds}
          isLoading={collectionsQuery.isLoading}
          isMutating={collectionMut.isPending}
          onCreate={async (name, assetIds) => {
            await collectionMut.mutateAsync({ type: 'create', name, assetIds });
          }}
          onRename={async (id, name) => {
            await collectionMut.mutateAsync({ type: 'rename', id, name });
          }}
          onAddSelected={async (id) => {
            await collectionMut.mutateAsync({ type: 'add', id, assetIds: Array.from(selectedIds) });
          }}
          onRemoveSelected={async (id) => {
            await collectionMut.mutateAsync({ type: 'remove', id, assetIds: Array.from(selectedIds) });
          }}
          onDelete={async (id) => {
            await collectionMut.mutateAsync({ type: 'delete', id });
          }}
        />
        <LibraryFilters
          filters={filters}
          sources={sourcesQuery.data ?? []}
          editorialTags={editorialTags}
          onChange={setFilters}
        />
      </div>

      <div className={`space-y-4 ${inspectorAsset ? 'xl:col-span-6' : 'xl:col-span-9'}`}>
        <LibraryToolbar
          filters={filters}
          selectedCount={selectedIds.size}
          totalCount={assetsQuery.data?.total ?? 0}
          unanalyzedCount={statsQuery.data?.unanalyzed_assets ?? 0}
          canUseAsAudio={canUseAsAudio}
          isAddingToStudio={addToStudioMutation.isPending}
          isAnalyzingSelected={analyzeQueueMutation.isPending}
          isAnalyzingAll={analyzeAllMutation.isPending}
          analyzeProgress={analyzeProgress}
          isDeletingSelected={deleteSelectedMutation.isPending}
          onChangeFilters={setFilters}
          onAddToStoryboard={addClipsToStoryboard}
          onUseAsAudio={useSelectedAsAudio}
          onAnalyzeAll={() => {
            const n = statsQuery.data?.unanalyzed_assets ?? 0;
            const ok = window.confirm(
              n > 0
                ? `Analyze all unscanned video/image assets (~${n})?\n\nThis runs one-by-one with the active AI provider and may take a while.`
                : 'No unscanned assets reported. Retry failed/unanalyzed clips anyway?',
            );
            if (ok) analyzeAllMutation.mutate();
          }}
          onAnalyzeSelected={() => {
            const ids = items
              .filter(
                (a) =>
                  selectedIds.has(a.asset_id) &&
                  a.available &&
                  a.media_type !== 'audio',
              )
              .map((a) => a.asset_id);
            if (ids.length > 0) analyzeQueueMutation.mutate(ids);
          }}
          onDeleteSelected={requestDeleteSelected}
          onClearSelection={() => setSelectedIds(new Set())}
        />
        {studioActionError && (
          <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
            {studioActionError}
          </div>
        )}
        <AssetGrid
          items={items}
          selectedIds={selectedIds}
          analyzingAssetId={analyzingAssetId}
          deletingAssetId={deletingAssetId}
          isLoading={assetsQuery.isLoading}
          isError={assetsQuery.isError}
          errorMessage={assetsQuery.error instanceof Error ? assetsQuery.error.message : undefined}
          onToggleSelect={toggleSelect}
          onOpenAsset={setInspectorId}
          onAnalyzeAsset={(assetId) => analyzeMutation.mutate(assetId)}
          onDeleteAsset={requestDeleteAsset}
        />
      </div>

      {inspectorAsset && (
        <div className="xl:col-span-3 xl:sticky xl:top-20 xl:self-start xl:max-h-[calc(100vh-6rem)]">
          <AssetInspector
            asset={inspectorAsset}
            editorialSuggestions={editorialTags}
            isSaving={updateAssetMutation.isPending}
            isAnalyzing={analyzeMutation.isPending}
            isDeleting={deletingAssetId === inspectorAsset.asset_id || deleteMutation.isPending}
            onClose={() => setInspectorId(null)}
            onSave={(patch) =>
              updateAssetMutation.mutate({ assetId: inspectorAsset.asset_id, patch })
            }
            onAnalyze={() => analyzeMutation.mutate(inspectorAsset.asset_id)}
            onDelete={() => requestDeleteAsset(inspectorAsset.asset_id)}
          />
        </div>
      )}
    </div>
  );
}