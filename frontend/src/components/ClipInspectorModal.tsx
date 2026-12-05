import { useState } from 'react';
import { RefreshCw, Save, X } from 'lucide-react';
import type { ClipItem, ManualTagPayload, TextSafeZone } from '../types/api';
import { SCENE_TAGS } from '../utils/edl';

interface ClipInspectorModalProps {
  item: ClipItem | null;
  isSaving: boolean;
  onClose: () => void;
  onSaveTags: (clipHash: string, payload: ManualTagPayload) => Promise<void>;
  onReanalyze: (clipHash: string) => Promise<void>;
}

export function ClipInspectorModal({
  item,
  isSaving,
  onClose,
  onSaveTags,
  onReanalyze,
}: ClipInspectorModalProps) {
  if (!item) return null;
  const { manifest } = item;

  const [sceneTag, setSceneTag] = useState(manifest.scene_tag === 'unanalyzed' ? 'pool' : manifest.scene_tag);
  const [mood, setMood] = useState(manifest.mood);
  const [cameraMotion, setCameraMotion] = useState(manifest.camera_motion);
  const [hookScore, setHookScore] = useState(manifest.hook_score);
  const [bestStart, setBestStart] = useState(manifest.best_segment_start);
  const [bestEnd, setBestEnd] = useState(manifest.best_segment_end);
  const [safeZone, setSafeZone] = useState<TextSafeZone>(manifest.text_safe_zone);
  const [summary, setSummary] = useState(manifest.visual_summary);
  const [error, setError] = useState<string | null>(null);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (bestEnd <= bestStart || bestEnd > manifest.duration_sec + 0.05) {
      setError(`Best segment must be within 0..${manifest.duration_sec.toFixed(2)}s`);
      return;
    }
    try {
      await onSaveTags(manifest.clip_hash, {
        scene_tag: sceneTag,
        mood,
        camera_motion: cameraMotion,
        hook_score: hookScore,
        best_segment_start: bestStart,
        best_segment_end: bestEnd,
        text_safe_zone: safeZone,
        visual_summary: summary,
      });
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save tags');
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-xl border border-zinc-800 bg-zinc-900 shadow-2xl">
        <div className="flex items-center justify-between border-b border-zinc-800 px-5 py-3.5">
          <div>
            <h3 className="text-sm font-semibold text-zinc-100">Clip Manifest Inspector & Manual Tagging</h3>
            <p className="text-xs text-zinc-400">
              {manifest.filename} · SHA-256: <span className="font-mono">{manifest.clip_hash.slice(0, 12)}…</span>
            </p>
          </div>
          <button type="button" onClick={onClose} className="rounded p-1 text-zinc-400 hover:bg-zinc-800 hover:text-zinc-100">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="grid gap-4 p-5 md:grid-cols-5">
          <div className="space-y-2 md:col-span-2">
            <video
              src={item.asset_url}
              controls
              className="aspect-[9/16] w-full rounded-lg border border-zinc-800 bg-black object-cover"
            />
            <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-2.5 text-[11px] text-zinc-400">
              <div>Duration: {manifest.duration_sec.toFixed(2)}s</div>
              <div>
                Resolution: {manifest.width ?? '?'}×{manifest.height ?? '?'} @ {manifest.fps ?? '?'}fps
              </div>
              <div>
                Provider: {manifest.provider} {manifest.model ? `(${manifest.model})` : ''}
              </div>
              <div>Schema v{manifest.schema_version} · Analysis v{manifest.analysis_version}</div>
            </div>
            <button
              type="button"
              disabled={isSaving}
              onClick={() => onReanalyze(manifest.clip_hash)}
              className="flex w-full items-center justify-center gap-1.5 rounded-lg border border-sky-500/40 bg-sky-500/10 px-3 py-2 text-xs font-medium text-sky-300 hover:bg-sky-500/20 disabled:opacity-50"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Re-analyze with Active Provider
            </button>
          </div>

          <form onSubmit={handleSave} className="space-y-3 md:col-span-3">
            {error && (
              <div className="rounded border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
                {error}
              </div>
            )}

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-[11px] font-medium text-zinc-400">Scene Tag</label>
                <select
                  value={sceneTag}
                  onChange={(e) => setSceneTag(e.target.value)}
                  className="w-full rounded-md border border-zinc-700 bg-zinc-950 px-2.5 py-1.5 text-xs text-zinc-100"
                >
                  {SCENE_TAGS.map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-[11px] font-medium text-zinc-400">Hook Score (1–10)</label>
                <input
                  type="number"
                  min={1}
                  max={10}
                  value={hookScore}
                  onChange={(e) => setHookScore(Number(e.target.value))}
                  className="w-full rounded-md border border-zinc-700 bg-zinc-950 px-2.5 py-1.5 text-xs text-zinc-100"
                />
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-[11px] font-medium text-zinc-400">Mood</label>
                <input
                  type="text"
                  value={mood}
                  onChange={(e) => setMood(e.target.value)}
                  className="w-full rounded-md border border-zinc-700 bg-zinc-950 px-2.5 py-1.5 text-xs text-zinc-100"
                />
              </div>
              <div>
                <label className="mb-1 block text-[11px] font-medium text-zinc-400">Camera Motion</label>
                <select
                  value={cameraMotion}
                  onChange={(e) => setCameraMotion(e.target.value)}
                  className="w-full rounded-md border border-zinc-700 bg-zinc-950 px-2.5 py-1.5 text-xs text-zinc-100"
                >
                  {['static', 'pan', 'tilt', 'tracking', 'handheld', 'drone', 'zoom', 'unknown'].map((m) => (
                    <option key={m} value={m}>
                      {m}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="grid grid-cols-3 gap-3">
              <div>
                <label className="mb-1 block text-[11px] font-medium text-zinc-400">Best Start (s)</label>
                <input
                  type="number"
                  step={0.1}
                  min={0}
                  max={manifest.duration_sec}
                  value={bestStart}
                  onChange={(e) => setBestStart(Number(e.target.value))}
                  className="w-full rounded-md border border-zinc-700 bg-zinc-950 px-2.5 py-1.5 text-xs text-zinc-100"
                />
              </div>
              <div>
                <label className="mb-1 block text-[11px] font-medium text-zinc-400">Best End (s)</label>
                <input
                  type="number"
                  step={0.1}
                  min={0.1}
                  max={manifest.duration_sec}
                  value={bestEnd}
                  onChange={(e) => setBestEnd(Number(e.target.value))}
                  className="w-full rounded-md border border-zinc-700 bg-zinc-950 px-2.5 py-1.5 text-xs text-zinc-100"
                />
              </div>
              <div>
                <label className="mb-1 block text-[11px] font-medium text-zinc-400">Safe Text Zone</label>
                <select
                  value={safeZone}
                  onChange={(e) => setSafeZone(e.target.value as TextSafeZone)}
                  className="w-full rounded-md border border-zinc-700 bg-zinc-950 px-2.5 py-1.5 text-xs text-zinc-100"
                >
                  <option value="top">top</option>
                  <option value="center">center</option>
                  <option value="bottom">bottom</option>
                </select>
              </div>
            </div>

            <div>
              <label className="mb-1 block text-[11px] font-medium text-zinc-400">Visual Summary (Factual)</label>
              <textarea
                rows={3}
                value={summary}
                onChange={(e) => setSummary(e.target.value)}
                className="w-full rounded-md border border-zinc-700 bg-zinc-950 px-2.5 py-1.5 text-xs text-zinc-100"
              />
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={onClose}
                className="rounded-lg border border-zinc-700 px-3 py-1.5 text-xs text-zinc-300 hover:bg-zinc-800"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={isSaving}
                className="inline-flex items-center gap-1.5 rounded-lg bg-amber-500 px-3.5 py-1.5 text-xs font-semibold text-zinc-950 hover:bg-amber-400 disabled:opacity-50"
              >
                <Save className="h-3.5 w-3.5" />
                Save Manual Tags
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}
