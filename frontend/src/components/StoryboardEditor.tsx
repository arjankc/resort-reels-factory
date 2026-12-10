import { useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  BookmarkPlus,
  Dices,
  Plus,
  RefreshCw,
  Sparkles,
  Trash2,
  Wand2,
} from 'lucide-react';
import type {
  AudioBeatMap,
  BrandSummary,
  ClipItem,
  ClipManifest,
  EDLSegment,
  EditDecisionList,
  ProviderId,
  SegmentVfx,
  TextSafeZone,
  TransitionType,
} from '../types/api';
import { clipHasOnFrameText } from '../utils/onFrameText';
import {
  VIBE_PRESETS,
  calculateEdlDuration,
  pickVisibleVibes,
  validateEdlSegments,
  type VibePresetOption,
} from '../utils/edl';

const OVERLAP_TRANSITIONS = new Set(['fade', 'fadeblack', 'slide', 'wipe', 'circleopen']);
const SLIDE_LIKE_TRANSITIONS = new Set(['slide', 'wipe', 'circleopen']);

interface StoryboardEditorProps {
  clips: ClipItem[];
  selectedHashes: Set<string>;
  audio: AudioBeatMap | null;
  edl: EditDecisionList | null;
  templates: EditDecisionList[];
  vibe: string;
  brandId: string;
  availableBrands: BrandSummary[];
  targetDuration: 15 | 30;
  providerOverride: ProviderId | '';
  selectedTemplateId: string;
  isGenerating: boolean;
  isSavingTemplate: boolean;
  generateError: string | null;
  onChangeVibe: (vibe: string) => void;
  onChangeBrandId: (brandId: string) => void;
  onChangeDuration: (duration: 15 | 30) => void;
  onChangeProviderOverride: (provider: ProviderId | '') => void;
  onChangeTemplateId: (templateId: string) => void;
  onGenerateEdl: () => void;
  onUpdateEdl: (next: EditDecisionList) => void;
  onSaveTemplate: (name: string) => Promise<void>;
}

export function StoryboardEditor({
  clips,
  selectedHashes,
  audio,
  edl,
  templates,
  vibe,
  brandId,
  availableBrands,
  targetDuration,
  providerOverride,
  selectedTemplateId,
  isGenerating,
  isSavingTemplate,
  generateError,
  onChangeVibe,
  onChangeBrandId,
  onChangeDuration,
  onChangeProviderOverride,
  onChangeTemplateId,
  onGenerateEdl,
  onUpdateEdl,
  onSaveTemplate,
}: StoryboardEditorProps) {
  const [saveName, setSaveName] = useState('');
  const [savedNotice, setSavedNotice] = useState<string | null>(null);
  const [storySeed, setStorySeed] = useState(() => Date.now() % 1_000_000);

  const activeBrand = availableBrands.find((b) => b.slug === brandId);
  const vibePool = useMemo<VibePresetOption[]>(() => {
    if (activeBrand?.campaigns?.length) {
      return activeBrand.campaigns.map((name) => ({
        id: name,
        label: name.replace(/^Treebones:\s*/i, ''),
        subtitle: activeBrand.brand_line || activeBrand.resort_name,
      }));
    }
    return VIBE_PRESETS.map((p) => ({ id: p.id, label: p.label, subtitle: p.subtitle }));
  }, [activeBrand]);

  const vibeOptions = useMemo(
    () => pickVisibleVibes(vibePool, storySeed, vibe, 5),
    [vibePool, storySeed, vibe],
  );

  const surpriseVibe = () => {
    if (vibePool.length === 0) return;
    const pick = vibePool[Math.floor(Math.random() * vibePool.length)];
    onChangeVibe(pick.id);
    setStorySeed((s) => s + 1 + Math.floor(Math.random() * 97));
  };

  const refreshStories = () => {
    setStorySeed((s) => s + 1 + Math.floor(Math.random() * 97));
  };

  const clipsByHash: Record<string, ClipManifest> = {};
  const thumbsByHash: Record<string, string | null> = {};
  for (const item of clips) {
    clipsByHash[item.manifest.clip_hash] = item.manifest;
    thumbsByHash[item.manifest.clip_hash] = item.thumbnail_url;
  }

  const segmentErrors = edl ? validateEdlSegments(edl.segments, clipsByHash) : {};
  // Empty bin / empty selection still allowed — Generate auto-picks from the media library cache.
  const canGenerate = audio !== null && !isGenerating;
  const savedTemplates = templates.filter(
    (t) => t.is_saved_template || (selectedTemplateId !== '' && t.edl_id === selectedTemplateId),
  );

  const updateSegments = (segments: EDLSegment[]) => {
    if (!edl) return;
    onUpdateEdl({
      ...edl,
      segments,
      total_duration_sec: calculateEdlDuration(segments),
    });
  };

  const handleMove = (idx: number, delta: -1 | 1) => {
    if (!edl) return;
    const target = idx + delta;
    if (target < 0 || target >= edl.segments.length) return;
    const copy = [...edl.segments];
    const [removed] = copy.splice(idx, 1);
    copy.splice(target, 0, removed);
    updateSegments(copy);
  };

  const handlePatchSegment = (idx: number, patch: Partial<EDLSegment>) => {
    if (!edl) return;
    const copy = edl.segments.map((seg, i) => (i === idx ? { ...seg, ...patch } : seg));
    updateSegments(copy);
  };

  const handleRemoveSegment = (idx: number) => {
    if (!edl || edl.segments.length <= 1) return;
    updateSegments(edl.segments.filter((_, i) => i !== idx));
  };

  const handleAddSegment = () => {
    if (!edl || clips.length === 0) return;
    const preferredPool = clips.filter((c) => selectedHashes.has(c.manifest.clip_hash));
    const source = (preferredPool.length > 0 ? preferredPool : clips)[0].manifest;
    const trimEnd = Math.min(source.duration_sec, Math.max(1.5, source.best_segment_end));
    const trimStart = Math.max(0, Math.min(source.best_segment_start, trimEnd - 0.5));
    const nextSeg: EDLSegment = {
      segment_id: `seg_${Date.now().toString(36)}`,
      clip_hash: source.clip_hash,
      trim_start: Number(trimStart.toFixed(2)),
      trim_end: Number(trimEnd.toFixed(2)),
      transition: 'cut',
      vfx: 'none',
      overlay_text: '',
      text_position: source.text_safe_zone,
    };
    updateSegments([...edl.segments, nextSeg]);
  };

  const handleSaveRecipe = async () => {
    if (!edl) return;
    const name = saveName.trim() || `${edl.target_vibe} Recipe`;
    await onSaveTemplate(name);
    setSavedNotice(`Saved "${name}" to templates`);
    setTimeout(() => setSavedNotice(null), 3000);
  };

  // Cumulative segment positions for beat alignment bar
  const segmentTimelineBlocks: Array<{ id: string; start: number; end: number; transition: TransitionType }> = [];
  if (edl) {
    let cursor = 0;
    for (let i = 0; i < edl.segments.length; i++) {
      const seg = edl.segments[i];
      const dur = Math.max(0.1, seg.trim_end - seg.trim_start);
      const overlap =
        i > 0 && OVERLAP_TRANSITIONS.has(seg.transition)
          ? Math.min(
              SLIDE_LIKE_TRANSITIONS.has(seg.transition) ? 0.35 : 0.25,
              dur * (SLIDE_LIKE_TRANSITIONS.has(seg.transition) ? 0.45 : 0.4),
            )
          : 0;
      const start = Math.max(0, cursor - overlap);
      const end = start + dur;
      segmentTimelineBlocks.push({ id: seg.segment_id, start, end, transition: seg.transition });
      cursor = end;
    }
  }

  return (
    <section className="flex flex-col rounded-xl border border-zinc-800/90 bg-zinc-900/60">
      {/* Creative Controls */}
      <div className="border-b border-zinc-800/80 p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Wand2 className="h-4 w-4 text-amber-400" />
            <h2 className="text-sm font-semibold text-zinc-100">Creative Direction & Storyboard</h2>
          </div>
          {edl && (
            <span className="rounded-md border border-zinc-700 bg-zinc-950 px-2 py-0.5 text-xs font-mono text-zinc-300">
              {edl.total_duration_sec.toFixed(2)}s / {edl.target_duration_sec}s target
            </span>
          )}
        </div>

        {availableBrands.length > 0 && (
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <label className="text-[11px] font-medium uppercase tracking-wide text-zinc-500" htmlFor="brand-select">
              Brand
            </label>
            <select
              id="brand-select"
              value={brandId}
              onChange={(e) => onChangeBrandId(e.target.value)}
              className="rounded-lg border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 text-xs text-zinc-200"
            >
              <option value="">Generic hospitality</option>
              {availableBrands.map((b) => (
                <option key={b.slug} value={b.slug}>
                  {b.resort_name}
                  {b.brand_line ? ` — ${b.brand_line}` : ''}
                </option>
              ))}
            </select>
          </div>
        )}

        {/* Campaign / vibe directions — show 5 at a time from the full pool */}
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <p className="text-[11px] text-zinc-500">
            {activeBrand
              ? `${activeBrand.resort_name} campaigns`
              : 'Creative directions'}{' '}
            · showing {vibeOptions.length} of {vibePool.length}
          </p>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={surpriseVibe}
              className="inline-flex items-center gap-1 rounded-md border border-zinc-700 bg-zinc-950 px-2 py-1 text-[11px] font-medium text-zinc-200 hover:border-amber-500/40 hover:text-amber-100"
              title="Pick a random campaign from the full pool"
            >
              <Dices className="h-3 w-3" />
              Surprise me
            </button>
            {vibePool.length > 5 && (
              <button
                type="button"
                onClick={refreshStories}
                className="inline-flex items-center gap-1 rounded-md border border-zinc-700 bg-zinc-950 px-2 py-1 text-[11px] font-medium text-zinc-200 hover:border-zinc-500"
                title="Show a different set of five"
              >
                <RefreshCw className="h-3 w-3" />
                Refresh 5
              </button>
            )}
          </div>
        </div>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          {vibeOptions.map((preset) => {
            const active = vibe === preset.id;
            return (
              <button
                key={preset.id}
                type="button"
                onClick={() => onChangeVibe(preset.id)}
                className={`rounded-lg border px-3 py-2 text-left transition ${
                  active
                    ? 'border-amber-500/70 bg-amber-500/10 text-zinc-100'
                    : 'border-zinc-800 bg-zinc-950/60 text-zinc-300 hover:border-zinc-700'
                }`}
              >
                <div className="text-xs font-semibold">{preset.label}</div>
                <div className="mt-0.5 text-[11px] text-zinc-400">{preset.subtitle}</div>
              </button>
            );
          })}
        </div>

        {/* Duration, Optional Template/Provider Override & Generate CTA */}
        <div className="mt-3 flex flex-wrap items-center gap-2.5">
          <div className="flex rounded-lg border border-zinc-800 bg-zinc-950 p-0.5">
            {([15, 30] as const).map((sec) => (
              <button
                key={sec}
                type="button"
                onClick={() => onChangeDuration(sec)}
                className={`rounded-md px-3 py-1 text-xs font-semibold transition ${
                  targetDuration === sec
                    ? 'bg-amber-500 text-zinc-950'
                    : 'text-zinc-400 hover:text-zinc-100'
                }`}
              >
                {sec}s
              </button>
            ))}
          </div>

          <select
            aria-label="Override provider for this EDL"
            value={providerOverride}
            onChange={(e) => onChangeProviderOverride(e.target.value as ProviderId | '')}
            className="rounded-lg border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 text-xs text-zinc-200"
          >
            <option value="">Use Active Provider</option>
            <option value="gemini">Override: Gemini API</option>
            <option value="ollama">Override: Ollama (Colab/Local)</option>
            <option value="offline_template">Override: Offline Template</option>
          </select>

          {savedTemplates.length > 0 && (
            <select
              aria-label="Seed from saved template"
              value={selectedTemplateId}
              onChange={(e) => onChangeTemplateId(e.target.value)}
              className="max-w-[180px] rounded-lg border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 text-xs text-zinc-200"
            >
              <option value="">Fresh plan (no template seed)</option>
              {savedTemplates.map((t) => (
                <option key={t.edl_id} value={t.edl_id}>
                  {t.template_name}
                </option>
              ))}
            </select>
          )}

          <button
            type="button"
            disabled={!canGenerate}
            onClick={onGenerateEdl}
            className="ml-auto inline-flex items-center gap-1.5 rounded-lg bg-amber-500 px-4 py-1.5 text-xs font-semibold text-zinc-950 transition hover:bg-amber-400 disabled:cursor-not-allowed disabled:opacity-40"
          >
            <Sparkles className="h-3.5 w-3.5" />
            {isGenerating
              ? 'Directing Reel...'
              : edl
                ? 'Regenerate Edit Plan'
                : 'Generate Edit Plan'}
          </button>
        </div>

        <p className="mt-2 text-[11px] text-zinc-500">
          {selectedHashes.size === 0
            ? 'No clips selected — Generate will auto-pick from the media library.'
            : `Builds from ${selectedHashes.size} selected storyboard clip${
                selectedHashes.size === 1 ? '' : 's'
              }`}
          {edl
            ? ` · regenerating prefers media not already on this timeline (${
                new Set(edl.segments.map((s) => s.clip_hash)).size
              } to avoid)`
            : ''}
          {selectedHashes.size > 0 ? '. Select more Fresh clips in the left bin to widen the pool.' : ''}
        </p>

        {generateError && (
          <div className="mt-3 rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
            {generateError}
          </div>
        )}
      </div>

      {/* Storyboard Body */}
      <div className="flex-1 space-y-4 p-4">
        {!edl ? (
          <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-zinc-800 bg-zinc-950/50 px-6 py-14 text-center">
            <Wand2 className="mb-2 h-6 w-6 text-zinc-500" />
            <p className="text-sm font-medium text-zinc-200">No Edit Decision List generated yet</p>
            <p className="mt-1 max-w-md text-xs text-zinc-500">
              Choose a creative vibe (and music if needed). Leave clips unselected to auto-pick for this vibe, or
              checkbox a pool in the left bin, then click <span className="text-amber-300">Generate Edit Plan</span>.
            </p>
          </div>
        ) : (
          <>
            {/* Adaptation / Provider Notes */}
            {edl.notes.length > 0 && (
              <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
                {edl.notes.map((n, i) => (
                  <p key={i}>{n}</p>
                ))}
              </div>
            )}

            {/* Beat-Aligned Timeline Overview */}
            <div className="rounded-lg border border-zinc-800 bg-zinc-950/90 p-3">
              <div className="mb-1.5 flex items-center justify-between text-[11px] text-zinc-400">
                <span>Beat & Segment Alignment ({edl.segments.length} segments)</span>
                <span className="font-mono text-zinc-300">
                  Generated by {edl.provider}
                  {edl.model ? ` (${edl.model})` : ''}
                </span>
              </div>
              <div className="relative h-9 w-full overflow-hidden rounded border border-zinc-800 bg-zinc-900">
                {segmentTimelineBlocks.map((blk, i) => {
                  const total = Math.max(edl.total_duration_sec, 1);
                  const leftPct = (blk.start / total) * 100;
                  const widthPct = ((blk.end - blk.start) / total) * 100;
                  return (
                    <div
                      key={blk.id}
                      style={{ left: `${leftPct}%`, width: `${Math.max(2, widthPct)}%` }}
                      className={`absolute bottom-1 top-1 flex items-center justify-center rounded border px-1 text-[10px] font-semibold ${
                        i % 2 === 0
                          ? 'border-amber-500/40 bg-amber-500/20 text-amber-200'
                          : 'border-sky-500/40 bg-sky-500/20 text-sky-200'
                      }`}
                      title={`Seg ${i + 1}: ${blk.start.toFixed(2)}s - ${blk.end.toFixed(2)}s (${blk.transition})`}
                    >
                      #{i + 1}
                    </div>
                  );
                })}
                {audio?.cut_timestamps
                  .filter((c) => c <= edl.total_duration_sec)
                  .map((c, idx) => (
                    <div
                      key={`cut-${idx}`}
                      style={{ left: `${(c / Math.max(edl.total_duration_sec, 1)) * 100}%` }}
                      className="pointer-events-none absolute bottom-0 top-0 w-px bg-white/40"
                    />
                  ))}
                {audio?.drop_timestamp !== null &&
                  audio?.drop_timestamp !== undefined &&
                  audio.drop_timestamp <= edl.total_duration_sec && (
                    <div
                      style={{ left: `${(audio.drop_timestamp / Math.max(edl.total_duration_sec, 1)) * 100}%` }}
                      title={`Drop @ ${audio.drop_timestamp.toFixed(2)}s`}
                      className="pointer-events-none absolute bottom-0 top-0 w-0.5 bg-emerald-400"
                    />
                  )}
              </div>
            </div>

            {/* Editable Segment Cards */}
            <div className="space-y-2.5">
              {edl.segments.map((seg, idx) => {
                const clip = clipsByHash[seg.clip_hash];
                const thumb = thumbsByHash[seg.clip_hash];
                const segErr = segmentErrors[seg.segment_id];
                const segDur = Math.max(0, seg.trim_end - seg.trim_start);

                return (
                  <div
                    key={seg.segment_id}
                    className={`rounded-lg border p-3 ${
                      segErr ? 'border-rose-500/50 bg-rose-950/20' : 'border-zinc-800 bg-zinc-950/75'
                    }`}
                  >
                    <div className="flex flex-wrap items-start gap-3">
                      {/* Segment Number + Thumbnail */}
                      <div className="flex items-center gap-2">
                        <span className="flex h-6 w-6 items-center justify-center rounded-md bg-zinc-800 text-xs font-semibold text-zinc-200">
                          {idx + 1}
                        </span>
                        <div className="h-14 w-10 overflow-hidden rounded border border-zinc-800 bg-zinc-900 relative">
                          {thumb ? (
                            <img src={thumb} alt={clip?.filename ?? seg.clip_hash} className="h-full w-full object-cover" />
                          ) : null}
                          {clip?.media_type === "image" && (
                            <span className="absolute top-0.5 right-0.5 rounded bg-sky-500/80 px-[3px] text-[8px] font-bold text-white shadow-sm tracking-wide">
                              PHOTO
                            </span>
                          )}
                        </div>
                      </div>

                      {/* Controls Grid */}
                      <div className="min-w-0 flex-1 space-y-2">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <select
                            aria-label={`Clip for segment ${idx + 1}`}
                            value={seg.clip_hash}
                            onChange={(e) => {
                              const newClip = clipsByHash[e.target.value];
                              if (!newClip) return;
                              const maxEnd = Math.min(newClip.duration_sec, seg.trim_end - seg.trim_start);
                              handlePatchSegment(idx, {
                                clip_hash: newClip.clip_hash,
                                trim_start: 0,
                                trim_end: Number(Math.max(0.8, maxEnd).toFixed(2)),
                              });
                            }}
                            className="max-w-[230px] rounded border border-zinc-700 bg-zinc-900 px-2 py-1 text-xs font-medium text-zinc-100"
                          >
                            {clips.map((c) => (
                              <option key={c.manifest.clip_hash} value={c.manifest.clip_hash}>
                                {c.manifest.filename} ({c.manifest.scene_tag}, {c.manifest.duration_sec.toFixed(1)}s)
                              </option>
                            ))}
                          </select>

                          <div className="flex items-center gap-1">
                            <span className="mr-1 rounded bg-zinc-800 px-1.5 py-0.5 font-mono text-[11px] text-amber-300">
                              {segDur.toFixed(2)}s
                            </span>
                            <button
                              type="button"
                              aria-label={`Move segment ${idx + 1} up`}
                              disabled={idx === 0}
                              onClick={() => handleMove(idx, -1)}
                              className="rounded border border-zinc-800 p-1 text-zinc-400 hover:bg-zinc-800 hover:text-zinc-100 disabled:opacity-30"
                            >
                              <ArrowUp className="h-3.5 w-3.5" />
                            </button>
                            <button
                              type="button"
                              aria-label={`Move segment ${idx + 1} down`}
                              disabled={idx === edl.segments.length - 1}
                              onClick={() => handleMove(idx, 1)}
                              className="rounded border border-zinc-800 p-1 text-zinc-400 hover:bg-zinc-800 hover:text-zinc-100 disabled:opacity-30"
                            >
                              <ArrowDown className="h-3.5 w-3.5" />
                            </button>
                            <button
                              type="button"
                              aria-label={`Remove segment ${idx + 1}`}
                              disabled={edl.segments.length <= 1}
                              onClick={() => handleRemoveSegment(idx)}
                              className="rounded border border-zinc-800 p-1 text-zinc-400 hover:bg-rose-500/20 hover:text-rose-300 disabled:opacity-30"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          </div>
                        </div>

                        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                          <div>
                            <label className="mb-0.5 block text-[10px] text-zinc-500">Trim Start (s)</label>
                            <input
                              type="number"
                              step={0.1}
                              min={0}
                              max={clip?.duration_sec ?? 60}
                              aria-label={`Trim start segment ${idx + 1}`}
                              value={seg.trim_start}
                              onChange={(e) => handlePatchSegment(idx, { trim_start: Number(e.target.value) })}
                              className="w-full rounded border border-zinc-700 bg-zinc-900 px-2 py-1 font-mono text-xs text-zinc-100"
                            />
                          </div>
                          <div>
                            <label className="mb-0.5 block text-[10px] text-zinc-500">
                              Trim End (max {clip ? clip.duration_sec.toFixed(1) : '?'}s)
                            </label>
                            <input
                              type="number"
                              step={0.1}
                              min={0.1}
                              max={clip?.duration_sec ?? 60}
                              aria-label={`Trim end segment ${idx + 1}`}
                              value={seg.trim_end}
                              onChange={(e) => handlePatchSegment(idx, { trim_end: Number(e.target.value) })}
                              className="w-full rounded border border-zinc-700 bg-zinc-900 px-2 py-1 font-mono text-xs text-zinc-100"
                            />
                          </div>
                          <div>
                            <label className="mb-0.5 block text-[10px] text-zinc-500">Transition</label>
                            <select
                              aria-label={`Transition segment ${idx + 1}`}
                              value={seg.transition}
                              onChange={(e) =>
                                handlePatchSegment(idx, { transition: e.target.value as TransitionType })
                              }
                              className="w-full rounded border border-zinc-700 bg-zinc-900 px-2 py-1 text-xs text-zinc-100"
                            >
                              <option value="cut">Hard Cut</option>
                              <option value="fade">Crossfade (0.25s)</option>
                              <option value="fadeblack">Fade Black</option>
                              <option value="slide">Slide Left</option>
                              <option value="wipe">Wipe Left</option>
                              <option value="circleopen">Circle Open</option>
                              <option value="zoom_in">Zoom In</option>
                              <option value="zoom_out">Zoom Out</option>
                            </select>
                          </div>
                          <div>
                            <label className="mb-0.5 block text-[10px] text-zinc-500">VFX</label>
                            <select
                              aria-label={`VFX segment ${idx + 1}`}
                              value={seg.vfx ?? 'none'}
                              onChange={(e) =>
                                handlePatchSegment(idx, { vfx: e.target.value as SegmentVfx })
                              }
                              className="w-full rounded border border-zinc-700 bg-zinc-900 px-2 py-1 text-xs text-zinc-100"
                            >
                              <option value="none">None</option>
                              <option value="flash">Flash Hit</option>
                              <option value="warm_grade">Warm Grade</option>
                            </select>
                          </div>
                          <div>
                            <label className="mb-0.5 block text-[10px] text-zinc-500">Text Position</label>
                            <select
                              aria-label={`Text position segment ${idx + 1}`}
                              value={seg.text_position}
                              onChange={(e) =>
                                handlePatchSegment(idx, { text_position: e.target.value as TextSafeZone })
                              }
                              className="w-full rounded border border-zinc-700 bg-zinc-900 px-2 py-1 text-xs text-zinc-100"
                            >
                              <option value="top">Top</option>
                              <option value="center">Center</option>
                              <option value="bottom">Bottom</option>
                            </select>
                          </div>
                        </div>

                        <div>
                          <input
                            type="text"
                            placeholder="On-screen overlay text (leave blank for clean shot)..."
                            aria-label={`Overlay text segment ${idx + 1}`}
                            value={seg.overlay_text}
                            onChange={(e) => handlePatchSegment(idx, { overlay_text: e.target.value })}
                            className={`w-full rounded border bg-zinc-900 px-2.5 py-1 text-xs text-zinc-100 placeholder:text-zinc-600 ${
                              seg.overlay_text.trim() && clip && clipHasOnFrameText(clip)
                                ? 'border-rose-500/70'
                                : 'border-zinc-700'
                            }`}
                          />
                          {seg.overlay_text.trim() && clip && clipHasOnFrameText(clip) && (
                            <p className="mt-1 flex items-start gap-1 text-[10px] text-rose-300">
                              <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" />
                              Frame may already have burned-in text — clear overlay to avoid stacking.
                            </p>
                          )}
                        </div>

                        {segErr && (
                          <div className="flex items-center gap-1.5 text-[11px] text-rose-300">
                            <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                            <span>{segErr}</span>
                          </div>
                        )}
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Add Segment & Save Recipe Bar */}
            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-zinc-800 pt-3">
              <button
                type="button"
                onClick={handleAddSegment}
                disabled={clips.length === 0}
                className="inline-flex items-center gap-1 rounded-lg border border-zinc-700 bg-zinc-800 px-3 py-1.5 text-xs font-medium text-zinc-200 hover:bg-zinc-700"
              >
                <Plus className="h-3.5 w-3.5" />
                Add Segment
              </button>

              <div className="flex items-center gap-2">
                <input
                  type="text"
                  placeholder="Recipe name..."
                  value={saveName}
                  onChange={(e) => setSaveName(e.target.value)}
                  className="w-40 rounded-lg border border-zinc-700 bg-zinc-950 px-2.5 py-1.5 text-xs text-zinc-100 placeholder:text-zinc-600"
                />
                <button
                  type="button"
                  disabled={isSavingTemplate || Object.keys(segmentErrors).length > 0}
                  onClick={handleSaveRecipe}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-1.5 text-xs font-medium text-emerald-300 hover:bg-emerald-500/20 disabled:opacity-40"
                >
                  <BookmarkPlus className="h-3.5 w-3.5" />
                  {isSavingTemplate ? 'Saving...' : 'Save Recipe'}
                </button>
              </div>
            </div>
            {savedNotice && <p className="text-right text-xs text-emerald-400">{savedNotice}</p>}
          </>
        )}
      </div>
    </section>
  );
}
