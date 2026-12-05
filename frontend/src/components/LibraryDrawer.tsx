import { useState } from 'react';
import { Check, Download, Film, Music, Sparkles, X } from 'lucide-react';
import type { AudioBeatMap, ClipItem, EditDecisionList, LibraryResponse } from '../types/api';
import { SCENE_TAGS, VIBE_PRESETS } from '../utils/edl';

interface LibraryDrawerProps {
  open: boolean;
  library: LibraryResponse | undefined;
  selectedClipHashes: Set<string>;
  activeAudioHash: string | null;
  onClose: () => void;
  onToggleClip: (item: ClipItem) => void;
  onSelectAudio: (beatMap: AudioBeatMap, assetUrl: string) => void;
  onLoadTemplate: (template: EditDecisionList) => void;
}

export function LibraryDrawer({
  open,
  library,
  selectedClipHashes,
  activeAudioHash,
  onClose,
  onToggleClip,
  onSelectAudio,
  onLoadTemplate,
}: LibraryDrawerProps) {
  const [sceneFilter, setSceneFilter] = useState('');
  const [vibeFilter, setVibeFilter] = useState('');

  if (!open) return null;

  const clips = (library?.clips ?? []).filter(
    (c) => !sceneFilter || c.manifest.scene_tag.toLowerCase() === sceneFilter.toLowerCase(),
  );
  const templates = (library?.templates ?? []).filter(
    (t) => !vibeFilter || t.target_vibe.toLowerCase() === vibeFilter.toLowerCase(),
  );

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/70 backdrop-blur-sm">
      <div className="flex h-full w-full max-w-xl flex-col border-l border-zinc-800 bg-zinc-900 shadow-2xl">
        <div className="flex items-center justify-between border-b border-zinc-800 px-5 py-4">
          <div>
            <h3 className="text-sm font-semibold text-zinc-100">Persistent Asset & Template Library</h3>
            <p className="text-xs text-zinc-400">
              Reuse cached footage, music beat maps, saved EDL recipes, and rendered exports without re-uploading.
            </p>
          </div>
          <button type="button" onClick={onClose} className="rounded p-1 text-zinc-400 hover:bg-zinc-800">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-6 overflow-y-auto p-5">
          {/* Cached Clips */}
          <div>
            <div className="mb-2 flex items-center justify-between">
              <h4 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-zinc-300">
                <Film className="h-3.5 w-3.5 text-amber-400" />
                Cached Clips ({clips.length})
              </h4>
              <select
                value={sceneFilter}
                onChange={(e) => setSceneFilter(e.target.value)}
                className="rounded border border-zinc-700 bg-zinc-950 px-2 py-1 text-xs text-zinc-200"
              >
                <option value="">All Scenes</option>
                {SCENE_TAGS.map((tag) => (
                  <option key={tag} value={tag}>
                    {tag}
                  </option>
                ))}
              </select>
            </div>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              {clips.map((c) => {
                const selected = selectedClipHashes.has(c.manifest.clip_hash);
                return (
                  <button
                    key={c.manifest.clip_hash}
                    type="button"
                    onClick={() => onToggleClip(c)}
                    className={`flex items-center gap-2.5 rounded-lg border p-2 text-left transition ${
                      selected
                        ? 'border-amber-500/60 bg-amber-500/10'
                        : 'border-zinc-800 bg-zinc-950/60 hover:border-zinc-700'
                    }`}
                  >
                    {c.thumbnail_url && (
                      <img src={c.thumbnail_url} alt={c.manifest.filename} className="h-12 w-9 rounded object-cover" />
                    )}
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-xs font-medium text-zinc-100">{c.manifest.filename}</p>
                      <p className="text-[11px] text-zinc-400">
                        {c.manifest.scene_tag} · {c.manifest.duration_sec.toFixed(1)}s · Hook {c.manifest.hook_score}
                      </p>
                    </div>
                    {selected && <Check className="h-4 w-4 shrink-0 text-amber-400" />}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Cached Audio Tracks */}
          <div>
            <h4 className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-zinc-300">
              <Music className="h-3.5 w-3.5 text-amber-400" />
              Cached Audio Tracks ({library?.audio_tracks.length ?? 0})
            </h4>
            <div className="space-y-2">
              {(library?.audio_tracks ?? []).map((a) => {
                const isActive = a.beat_map.audio_hash === activeAudioHash;
                return (
                  <button
                    key={a.beat_map.audio_hash}
                    type="button"
                    onClick={() => {
                      onSelectAudio(a.beat_map, a.asset_url);
                      onClose();
                    }}
                    className={`flex w-full items-center justify-between rounded-lg border px-3 py-2 text-left text-xs ${
                      isActive
                        ? 'border-amber-500/60 bg-amber-500/10'
                        : 'border-zinc-800 bg-zinc-950/60 hover:border-zinc-700'
                    }`}
                  >
                    <div>
                      <div className="font-medium text-zinc-100">{a.beat_map.filename}</div>
                      <div className="text-[11px] text-zinc-400">
                        {a.beat_map.duration_sec.toFixed(1)}s ·{' '}
                        {a.beat_map.bpm ? `${Math.round(a.beat_map.bpm)} BPM` : 'No BPM'} · {a.beat_map.mood}
                      </div>
                    </div>
                    {isActive && <Check className="h-4 w-4 text-amber-400" />}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Saved EDL Templates */}
          <div>
            <div className="mb-2 flex items-center justify-between">
              <h4 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-zinc-300">
                <Sparkles className="h-3.5 w-3.5 text-amber-400" />
                Saved EDL Templates ({templates.length})
              </h4>
              <select
                value={vibeFilter}
                onChange={(e) => setVibeFilter(e.target.value)}
                className="rounded border border-zinc-700 bg-zinc-950 px-2 py-1 text-xs text-zinc-200"
              >
                <option value="">All Vibes</option>
                {VIBE_PRESETS.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-2">
              {templates.map((t) => (
                <div
                  key={t.edl_id}
                  className="flex items-center justify-between rounded-lg border border-zinc-800 bg-zinc-950/60 px-3 py-2 text-xs"
                >
                  <div>
                    <div className="font-medium text-zinc-100">
                      {t.template_name}{' '}
                      {t.is_saved_template && (
                        <span className="ml-1 rounded bg-emerald-500/20 px-1.5 py-0.5 text-[10px] text-emerald-300">
                          Saved
                        </span>
                      )}
                    </div>
                    <div className="text-[11px] text-zinc-400">
                      {t.target_vibe} · {t.total_duration_sec.toFixed(1)}s · {t.segments.length} segments ({t.provider})
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      onLoadTemplate(t);
                      onClose();
                    }}
                    className="rounded-md border border-zinc-700 bg-zinc-800 px-2.5 py-1 text-[11px] font-medium text-zinc-100 hover:bg-zinc-700"
                  >
                    Load
                  </button>
                </div>
              ))}
            </div>
          </div>

          {/* Rendered Outputs */}
          {(library?.outputs.length ?? 0) > 0 && (
            <div>
              <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-zinc-300">
                Rendered Exports ({library?.outputs.length ?? 0})
              </h4>
              <div className="space-y-1.5">
                {library?.outputs.map((out) => (
                  <div
                    key={out.edl_id}
                    className="flex items-center justify-between rounded-lg border border-zinc-800 bg-zinc-950/60 px-3 py-2 text-xs"
                  >
                    <span className="font-mono text-zinc-200">{out.filename}</span>
                    <a
                      href={`${out.url}?download=1`}
                      download={out.filename}
                      className="inline-flex items-center gap-1 text-amber-400 hover:text-amber-300"
                    >
                      <Download className="h-3.5 w-3.5" />
                      Download
                    </a>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
