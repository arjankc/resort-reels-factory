import { useEffect, useMemo, useState } from 'react';
import { QueryClient, QueryClientProvider, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from './api/client';
import { AiActivityBanner } from './components/AiActivityBanner';
import { AssetBin } from './components/AssetBin';
import { AudioWorkspace } from './components/AudioWorkspace';
import { ClipInspectorModal } from './components/ClipInspectorModal';
import { MediaLibraryPage } from './components/library/MediaLibraryPage';
import { ReferenceReelsPage } from './components/references/ReferenceReelsPage';
import { RenderHistoryPanel } from './components/library/RenderHistoryPanel';
import { TemplatesPanel } from './components/library/TemplatesPanel';
import { PreviewPanel } from './components/PreviewPanel';
import { SettingsModal } from './components/SettingsModal';
import { StoryboardEditor } from './components/StoryboardEditor';
import { TopNav } from './components/TopNav';
import { UsageBudgetModal } from './components/UsageBudgetModal';
import type {
  AiCallSummary,
  AppView,
  AudioBeatMap,
  ClipItem,
  EditDecisionList,
  ManualTagPayload,
  ProviderId,
} from './types/api';

export function StudioApp() {
  const queryClient = useQueryClient();

  const [clips, setClips] = useState<ClipItem[]>([]);
  const [selectedClipHashes, setSelectedClipHashes] = useState<Set<string>>(new Set());
  const [activeAudio, setActiveAudio] = useState<AudioBeatMap | null>(null);
  const [activeAudioUrl, setActiveAudioUrl] = useState<string | null>(null);
  const [audioCacheHit, setAudioCacheHit] = useState(false);

  const [vibe, setVibe] = useState<string>('POV: Hidden Luxury Escape');
  const [brandId, setBrandId] = useState<string>('');
  const [targetDuration, setTargetDuration] = useState<15 | 30>(15);
  const [providerOverride, setProviderOverride] = useState<ProviderId | ''>('');
  const [selectedTemplateId, setSelectedTemplateId] = useState<string>('');
  const [activeEdl, setActiveEdl] = useState<EditDecisionList | null>(null);

  const [activeJobId, setActiveJobId] = useState<string | null>(null);
  const [inspectingClip, setInspectingClip] = useState<ClipItem | null>(null);
  const [activeView, setActiveView] = useState<AppView>('studio');
  const [usageOpen, setUsageOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);

  const [clipUploadError, setClipUploadError] = useState<string | null>(null);
  const [audioUploadError, setAudioUploadError] = useState<string | null>(null);
  const [generateError, setGenerateError] = useState<string | null>(null);
  const [renderError, setRenderError] = useState<string | null>(null);
  const [lastAiSummary, setLastAiSummary] = useState<AiCallSummary | null>(null);
  const [libraryAiBusy, setLibraryAiBusy] = useState(false);

  const healthQuery = useQuery({
    queryKey: ['health'],
    queryFn: api.getHealth,
    refetchInterval: 15000,
  });

  const settingsQuery = useQuery({
    queryKey: ['settings'],
    queryFn: api.getSettings,
  });

  const libraryQuery = useQuery({
    queryKey: ['library'],
    queryFn: () => api.getLibrary(),
  });

  const mediaAudioQuery = useQuery({
    queryKey: ['library-assets', 'audio'],
    queryFn: () =>
      api.listLibraryAssets({
        media_type: 'audio',
        available: true,
        limit: 200,
        sort: 'filename',
      }),
  });

  const usageQuery = useQuery({
    queryKey: ['usage'],
    queryFn: api.getUsage,
    enabled: usageOpen,
  });

  // Hydrate audio only — do not dump the entire clip library into the Asset Bin.
  // Clips enter via Media Library, upload, or post-generate auto-select merge.
  useEffect(() => {
    const lib = libraryQuery.data;
    if (!lib) return;
    if (!activeAudio && lib.audio_tracks.length > 0) {
      // Prefer a longer, less-reused bed — not always track[0] from 0:00.
      const ranked = [...lib.audio_tracks].sort((a, b) => {
        const ua = a.beat_map; // usage not always on library payload; rank by duration
        const ub = b.beat_map;
        const score = (t: typeof ua) =>
          (t.duration_sec >= 30 ? 10 : 0) + Math.min(t.duration_sec, 180) * 0.05;
        return score(ub) - score(ua);
      });
      const pick = ranked[0];
      setActiveAudio(pick.beat_map);
      setActiveAudioUrl(pick.asset_url);
      setAudioCacheHit(true);
    }
  }, [libraryQuery.data]); // eslint-disable-line react-hooks/exhaustive-deps

  // Poll active render job until completed or failed
  const jobQuery = useQuery({
    queryKey: ['job', activeJobId],
    queryFn: () => api.getJob(activeJobId!),
    enabled: Boolean(activeJobId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      if (status === 'completed' || status === 'failed') return false;
      return 700;
    },
  });

  useEffect(() => {
    if (jobQuery.data?.status === 'completed') {
      queryClient.invalidateQueries({ queryKey: ['library'] });
      queryClient.invalidateQueries({ queryKey: ['health'] });
    }
  }, [jobQuery.data?.status, queryClient]);

  // TopNav shows Connecting… until health loads; avoid treating missing health as Unavailable.
  const activeProvider: ProviderId =
    settingsQuery.data?.active_provider ?? healthQuery.data?.active_provider ?? 'gemini';

  const invalidateAll = () => {
    queryClient.invalidateQueries({ queryKey: ['health'] });
    queryClient.invalidateQueries({ queryKey: ['library'] });
    queryClient.invalidateQueries({ queryKey: ['settings'] });
    queryClient.invalidateQueries({ queryKey: ['usage'] });
  };

  const switchProviderMutation = useMutation({
    mutationFn: (provider: ProviderId) => api.switchProvider(provider),
    onSuccess: () => invalidateAll(),
  });

  const uploadClipsMutation = useMutation({
    mutationFn: (files: File[]) => api.uploadClips(files),
    onMutate: () => {
      setClipUploadError(null);
      setLastAiSummary(null);
    },
    onSuccess: (res) => {
      setClips((prev) => {
        const byHash = new Map(prev.map((c) => [c.manifest.clip_hash, c]));
        for (const item of res.items) {
          byHash.set(item.manifest.clip_hash, item);
        }
        return Array.from(byHash.values());
      });
      setSelectedClipHashes((prev) => {
        const next = new Set(prev);
        for (const item of res.items) next.add(item.manifest.clip_hash);
        return next;
      });
      const withSummary = [...res.items].reverse().find((i) => i.ai_summary);
      if (withSummary?.ai_summary) setLastAiSummary(withSummary.ai_summary);
      invalidateAll();
    },
    onError: (err: Error) => setClipUploadError(err.message),
  });

  const reanalyzeMutation = useMutation({
    mutationFn: (clipHash: string) => api.reanalyzeClip(clipHash),
    onMutate: (clipHash) => {
      setClipUploadError(null);
      setLastAiSummary(null);
      setClips((prev) =>
        prev.map((c) => (c.manifest.clip_hash === clipHash ? { ...c, ui_status: 'ANALYZING' } : c)),
      );
    },
    onSuccess: (updated) => {
      setClips((prev) =>
        prev.map((c) => (c.manifest.clip_hash === updated.manifest.clip_hash ? updated : c)),
      );
      if (inspectingClip?.manifest.clip_hash === updated.manifest.clip_hash) {
        setInspectingClip(updated);
      }
      if (updated.ai_summary) setLastAiSummary(updated.ai_summary);
      invalidateAll();
    },
    onError: (err: Error, clipHash) => {
      setClipUploadError(err.message);
      setClips((prev) =>
        prev.map((c) =>
          c.manifest.clip_hash === clipHash
            ? { ...c, ui_status: 'ANALYSIS FAILED', error_message: err.message }
            : c,
        ),
      );
    },
  });

  const manualTagMutation = useMutation({
    mutationFn: ({ clipHash, payload }: { clipHash: string; payload: ManualTagPayload }) =>
      api.updateManualTags(clipHash, payload),
    onSuccess: (manifest) => {
      setClips((prev) =>
        prev.map((c) =>
          c.manifest.clip_hash === manifest.clip_hash
            ? { ...c, manifest, cache_hit: false, ui_status: 'MANUALLY TAGGED' }
            : c,
        ),
      );
      invalidateAll();
    },
  });

  const uploadAudioMutation = useMutation({
    mutationFn: (file: File) => api.uploadAudio(file),
    onMutate: () => setAudioUploadError(null),
    onSuccess: (res) => {
      setActiveAudio(res.beat_map);
      setActiveAudioUrl(res.asset_url);
      setAudioCacheHit(res.cache_hit);
      invalidateAll();
      queryClient.invalidateQueries({ queryKey: ['library-assets', 'audio'] });
    },
    onError: (err: Error) => setAudioUploadError(err.message),
  });

  const selectMediaAudioMutation = useMutation({
    mutationFn: (assetId: string) => api.addLibraryAssetToStudio(assetId),
    onMutate: () => setAudioUploadError(null),
    onSuccess: (res) => {
      if (res.kind !== 'audio') {
        setAudioUploadError('Selected library asset is not an audio track');
        return;
      }
      setActiveAudio(res.beat_map);
      setActiveAudioUrl(res.asset_url);
      setAudioCacheHit(true);
      invalidateAll();
      queryClient.invalidateQueries({ queryKey: ['library-assets', 'audio'] });
    },
    onError: (err: Error) => setAudioUploadError(err.message),
  });

  const availableBrands = settingsQuery.data?.available_brands ?? [];

  useEffect(() => {
    if (brandId || availableBrands.length === 0) return;
    const treebones = availableBrands.find((b) => b.slug === 'treebones');
    if (treebones) {
      setBrandId(treebones.slug);
      if (treebones.campaigns.length > 0) {
        setVibe(treebones.campaigns[0]);
      }
    }
  }, [availableBrands, brandId]);

  const generateEdlMutation = useMutation({
    mutationFn: () => {
      if (!activeAudio) throw new Error('Upload or select an audio track first');
      // Prefer swapping away from clips already on the active storyboard when regenerating
      const avoid = activeEdl
        ? Array.from(new Set(activeEdl.segments.map((s) => s.clip_hash)))
        : [];
      const autoSelect = selectedClipHashes.size === 0;
      if (!autoSelect && clips.length === 0) {
        throw new Error('Add resort clips to the studio (or library) first');
      }
      return api.generateEdl({
        clip_hashes: autoSelect ? [] : Array.from(selectedClipHashes),
        audio_hash: activeAudio.audio_hash,
        vibe,
        target_duration: targetDuration,
        provider: providerOverride || undefined,
        template_id: selectedTemplateId || undefined,
        brand_id: brandId || null,
        avoid_clip_hashes: avoid,
        auto_select_clips: autoSelect,
      });
    },
    onMutate: () => {
      setGenerateError(null);
      setLastAiSummary(null);
      setActiveJobId(null);
    },
    onSuccess: (res) => {
      setActiveEdl(res.edl);
      if (res.ai_summary) setLastAiSummary(res.ai_summary);
      const shortlist =
        res.selected_clip_hashes && res.selected_clip_hashes.length > 0
          ? res.selected_clip_hashes
          : res.edl.segments.map((s) => s.clip_hash);
      const uniqueHashes = Array.from(new Set(shortlist));
      if (uniqueHashes.length > 0) {
        const libClips = libraryQuery.data?.clips ?? [];
        const toMerge = libClips.filter((c) => uniqueHashes.includes(c.manifest.clip_hash));
        if (toMerge.length > 0) {
          setClips((prev) => {
            const byHash = new Map(prev.map((c) => [c.manifest.clip_hash, c]));
            for (const item of toMerge) {
              byHash.set(item.manifest.clip_hash, item);
            }
            return Array.from(byHash.values());
          });
        }
        setSelectedClipHashes(new Set(uniqueHashes));
      }
      invalidateAll();
    },
    onError: (err: Error) => setGenerateError(err.message),
  });

  const saveTemplateMutation = useMutation({
    mutationFn: ({ edl, name }: { edl: EditDecisionList; name: string }) => api.saveTemplate(edl, name),
    onSuccess: (saved) => {
      setActiveEdl(saved);
      invalidateAll();
    },
  });

  const startRenderMutation = useMutation({
    mutationFn: (edl: EditDecisionList) => api.startRender(edl),
    onMutate: () => setRenderError(null),
    onSuccess: (job) => {
      setActiveJobId(job.job_id);
    },
    onError: (err: Error) => setRenderError(err.message),
  });

  const toggleClipSelection = (clipHash: string) => {
    setSelectedClipHashes((prev) => {
      const next = new Set(prev);
      if (next.has(clipHash)) next.delete(clipHash);
      else next.add(clipHash);
      return next;
    });
  };

  const mergeClipsIntoStudio = (items: ClipItem[]) => {
    setClips((prev) => {
      const byHash = new Map(prev.map((c) => [c.manifest.clip_hash, c]));
      for (const item of items) {
        byHash.set(item.manifest.clip_hash, item);
      }
      return Array.from(byHash.values());
    });
    setSelectedClipHashes((prev) => {
      const next = new Set(prev);
      for (const item of items) next.add(item.manifest.clip_hash);
      return next;
    });
  };

  const handleLoadTemplate = (tmpl: EditDecisionList) => {
    setVibe(tmpl.target_vibe);
    setTargetDuration(tmpl.target_duration_sec >= 25 ? 30 : 15);
    setSelectedTemplateId(tmpl.edl_id);
    // Load template directly into editor if its clips exist in current bin
    const loadedHashes = new Set(clips.map((c) => c.manifest.clip_hash));
    const allPresent = tmpl.segments.every((s) => loadedHashes.has(s.clip_hash));
    if (allPresent) {
      setActiveEdl(tmpl);
    }
  };

  const stats = useMemo(
    () => libraryQuery.data?.stats ?? healthQuery.data?.stats,
    [libraryQuery.data?.stats, healthQuery.data?.stats],
  );

  const changeView = (view: AppView) => {
    if (view === 'settings') {
      setSettingsOpen(true);
      return;
    }
    // Drop completed AI summary when leaving a view; keep live running activity.
    setLastAiSummary(null);
    setActiveView(view);
  };

  return (
    <div className="min-h-screen bg-zinc-950 text-zinc-100">
      <TopNav
        health={healthQuery.data}
        activeProvider={activeProvider}
        stats={stats}
        activeView={settingsOpen ? 'settings' : activeView}
        isSwitchingProvider={switchProviderMutation.isPending}
        onSwitchProvider={(provider) => switchProviderMutation.mutate(provider)}
        onChangeView={changeView}
        onOpenUsage={() => setUsageOpen(true)}
      />

      <AiActivityBanner
        active={
          generateEdlMutation.isPending ||
          reanalyzeMutation.isPending ||
          uploadClipsMutation.isPending ||
          libraryAiBusy
        }
        lastSummary={lastAiSummary}
        onDismissSummary={() => setLastAiSummary(null)}
      />

      {activeView === 'studio' && (
        <main className="mx-auto grid max-w-[1680px] grid-cols-1 gap-4 p-4 lg:grid-cols-12">
          <div className="space-y-4 lg:col-span-3">
            <AssetBin
              clips={clips}
              selectedHashes={selectedClipHashes}
              isUploading={uploadClipsMutation.isPending}
              uploadError={clipUploadError}
              onUploadFiles={(files) => uploadClipsMutation.mutate(files)}
              onToggleClip={toggleClipSelection}
              onSelectAllClips={() =>
                setSelectedClipHashes(new Set(clips.map((c) => c.manifest.clip_hash)))
              }
              onClearClipSelection={() => setSelectedClipHashes(new Set())}
              onInspectClip={(item) => setInspectingClip(item)}
              onReanalyzeClip={(hash) => reanalyzeMutation.mutate(hash)}
              onOpenMediaLibrary={() => setActiveView('media-library')}
            />

            <AudioWorkspace
              audio={activeAudio}
              audioUrl={activeAudioUrl}
              audioCacheHit={audioCacheHit}
              isUploading={uploadAudioMutation.isPending}
              isSelectingTrack={selectMediaAudioMutation.isPending}
              uploadError={audioUploadError}
              libraryTracks={libraryQuery.data?.audio_tracks ?? []}
              mediaAudioAssets={mediaAudioQuery.data?.items ?? []}
              onUploadAudio={(file) => uploadAudioMutation.mutate(file)}
              onSelectLibraryTrack={(beatMap, assetUrl) => {
                setActiveAudio(beatMap);
                setActiveAudioUrl(assetUrl);
                setAudioCacheHit(true);
              }}
              onSelectMediaAudio={(assetId) => selectMediaAudioMutation.mutate(assetId)}
            />
          </div>

          <div className="lg:col-span-6">
            <StoryboardEditor
              clips={clips}
              selectedHashes={selectedClipHashes}
              audio={activeAudio}
              edl={activeEdl}
              templates={libraryQuery.data?.templates ?? []}
              vibe={vibe}
              brandId={brandId}
              availableBrands={availableBrands}
              targetDuration={targetDuration}
              providerOverride={providerOverride}
              selectedTemplateId={selectedTemplateId}
              isGenerating={generateEdlMutation.isPending}
              isSavingTemplate={saveTemplateMutation.isPending}
              generateError={generateError}
              onChangeVibe={setVibe}
              onChangeBrandId={(next) => {
                setBrandId(next);
                const brand = availableBrands.find((b) => b.slug === next);
                if (brand?.campaigns?.length) {
                  setVibe(brand.campaigns[0]);
                } else if (!next) {
                  setVibe('POV: Hidden Luxury Escape');
                }
              }}
              onChangeDuration={setTargetDuration}
              onChangeProviderOverride={setProviderOverride}
              onChangeTemplateId={setSelectedTemplateId}
              onGenerateEdl={() => generateEdlMutation.mutate()}
              onUpdateEdl={(next) => {
                setActiveEdl(next);
                setActiveJobId(null);
              }}
              onSaveTemplate={async (name) => {
                if (activeEdl) {
                  await saveTemplateMutation.mutateAsync({ edl: activeEdl, name });
                }
              }}
            />
          </div>

          <div className="lg:col-span-3">
            <PreviewPanel
              edl={activeEdl}
              clips={clips}
              audioUrl={activeAudioUrl}
              renderJob={jobQuery.data ?? null}
              isStartingRender={startRenderMutation.isPending}
              renderError={renderError}
              renderingAvailable={healthQuery.data?.rendering_available ?? true}
              onStartRender={() => activeEdl && startRenderMutation.mutate(activeEdl)}
              onUpdateEdl={setActiveEdl}
            />
          </div>
        </main>
      )}

      {activeView === 'media-library' && (
        <MediaLibraryPage
          onAddClips={mergeClipsIntoStudio}
          onAddAudio={(beatMap, assetUrl) => {
            setActiveAudio(beatMap);
            setActiveAudioUrl(assetUrl);
            setAudioCacheHit(true);
          }}
          onGoToStudio={() => setActiveView('studio')}
          onAiBusyChange={setLibraryAiBusy}
          onAiSummary={(summary) => {
            if (summary) setLastAiSummary(summary);
          }}
        />
      )}

      {activeView === 'templates' && (
        <TemplatesPanel
          library={libraryQuery.data}
          isLoading={libraryQuery.isLoading}
          onLoadTemplate={handleLoadTemplate}
          onGoToStudio={() => setActiveView('studio')}
        />
      )}

      {activeView === 'reference-reels' && (
        <ReferenceReelsPage
          onEdlGenerated={(edl) => {
            setActiveEdl(edl);
            const hashes = Array.from(new Set(edl.segments.map((s) => s.clip_hash)));
            const libClips = libraryQuery.data?.clips ?? [];
            const toMerge = libClips.filter((c) => hashes.includes(c.manifest.clip_hash));
            if (toMerge.length > 0) {
              mergeClipsIntoStudio(toMerge);
            } else if (hashes.length > 0) {
              setSelectedClipHashes(new Set(hashes));
            }
            if (edl.audio_hash) {
              const track = (libraryQuery.data?.audio_tracks ?? []).find(
                (t) => t.beat_map.audio_hash === edl.audio_hash,
              );
              if (track) {
                setActiveAudio(track.beat_map);
                setActiveAudioUrl(track.asset_url);
                setAudioCacheHit(true);
              }
            }
            setActiveView('studio');
          }}
        />
      )}

      {activeView === 'render-history' && (
        <RenderHistoryPanel library={libraryQuery.data} isLoading={libraryQuery.isLoading} />
      )}

      <ClipInspectorModal
        item={inspectingClip}
        isSaving={manualTagMutation.isPending || reanalyzeMutation.isPending}
        onClose={() => setInspectingClip(null)}
        onSaveTags={async (clipHash, payload) => {
          await manualTagMutation.mutateAsync({ clipHash, payload });
        }}
        onReanalyze={async (clipHash) => {
          await reanalyzeMutation.mutateAsync(clipHash);
        }}
      />

      <UsageBudgetModal
        open={usageOpen}
        usage={usageQuery.data}
        isLoading={usageQuery.isLoading}
        onClose={() => setUsageOpen(false)}
      />

      <SettingsModal
        open={settingsOpen}
        settings={settingsQuery.data}
        health={healthQuery.data}
        onClose={() => {
          setSettingsOpen(false);
          if (activeView === 'settings') setActiveView('studio');
        }}
      />
    </div>
  );
}

const defaultQueryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

export default function App() {
  return (
    <QueryClientProvider client={defaultQueryClient}>
      <StudioApp />
    </QueryClientProvider>
  );
}

