import { useEffect, useState } from 'react';
import { Loader2, Sparkles, Star, Trash2, X } from 'lucide-react';
import type { MediaAssetListItem, ProviderId } from '../../types/api';
import { TagEditor } from './TagEditor';

interface AssetInspectorProps {
  asset: MediaAssetListItem | null;
  editorialSuggestions: string[];
  isSaving: boolean;
  isAnalyzing: boolean;
  isDeleting?: boolean;
  onClose: () => void;
  onSave: (patch: { user_tags?: string[]; notes?: string; is_favorite?: boolean }) => void;
  onAnalyze?: (provider?: ProviderId) => void;
  onDelete?: () => void;
}

export function AssetInspector({
  asset,
  editorialSuggestions,
  isSaving,
  isAnalyzing,
  isDeleting = false,
  onClose,
  onSave,
  onAnalyze,
  onDelete,
}: AssetInspectorProps) {
  const [notes, setNotes] = useState('');
  const [tags, setTags] = useState<string[]>([]);
  const [favorite, setFavorite] = useState(false);

  useEffect(() => {
    if (!asset) return;
    setNotes(asset.notes);
    setTags(asset.user_tags);
    setFavorite(asset.is_favorite);
  }, [asset]);

  if (!asset) return null;

  const manifest = asset.clip_manifest;

  return (
    <aside className="flex h-full flex-col border-l border-zinc-800 bg-zinc-900/95">
      <div className="flex items-center justify-between border-b border-zinc-800 px-4 py-3">
        <h3 className="text-sm font-semibold text-zinc-100">Asset inspector</h3>
        <button type="button" onClick={onClose} className="rounded p-1 text-zinc-400 hover:bg-zinc-800">
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="flex-1 space-y-4 overflow-y-auto p-4">
        <div className="overflow-hidden rounded-lg border border-zinc-800 bg-zinc-950">
          {asset.media_type === 'audio' ? (
            <audio controls src={asset.preview_url} className="w-full" />
          ) : (
            <img src={asset.thumbnail_url} alt="" className="aspect-[9/16] w-full object-cover" />
          )}
        </div>

        <div>
          <p className="text-xs font-medium text-zinc-100">{asset.filename}</p>
          <p className="mt-0.5 text-[11px] text-zinc-500">
            {asset.media_type} · {asset.analysis_status.replace(/_/g, ' ')}
          </p>
        </div>

        {manifest && (
          <div className="rounded-lg border border-sky-500/20 bg-sky-500/5 p-3">
            <p className="mb-2 flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wide text-sky-300">
              <Sparkles className="h-3 w-3" />
              AI analysis (read-only)
            </p>
            <dl className="grid grid-cols-2 gap-x-2 gap-y-1 text-[11px]">
              <dt className="text-zinc-500">Scene</dt>
              <dd className="text-zinc-200">{manifest.scene_tag}</dd>
              <dt className="text-zinc-500">Mood</dt>
              <dd className="text-zinc-200">{manifest.mood}</dd>
              <dt className="text-zinc-500">Hook</dt>
              <dd className="text-zinc-200">{manifest.hook_score}/10</dd>
              <dt className="text-zinc-500">Motion</dt>
              <dd className="text-zinc-200">{manifest.camera_motion}</dd>
            </dl>
            {manifest.visual_summary && (
              <p className="mt-2 text-[11px] leading-snug text-zinc-400">{manifest.visual_summary}</p>
            )}
          </div>
        )}

        <div>
          <label className="mb-1 flex items-center gap-2 text-xs font-medium text-zinc-300">
            <button
              type="button"
              onClick={() => setFavorite((f) => !f)}
              className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-[11px] ${
                favorite ? 'bg-amber-500/20 text-amber-200' : 'bg-zinc-800 text-zinc-400'
              }`}
            >
              <Star className={`h-3 w-3 ${favorite ? 'fill-amber-400 text-amber-400' : ''}`} />
              Favorite
            </button>
          </label>
        </div>

        <div>
          <span className="mb-1 block text-[10px] font-semibold uppercase tracking-wide text-zinc-500">
            User tags
          </span>
          <TagEditor tags={tags} suggestions={editorialSuggestions} onChange={setTags} disabled={isSaving} />
        </div>

        <label className="block text-xs text-zinc-300">
          <span className="mb-1 block text-[10px] font-semibold uppercase tracking-wide text-zinc-500">Notes</span>
          <textarea
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            rows={4}
            className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-2 py-1.5 text-xs text-zinc-100 focus:border-amber-500/50 focus:outline-none"
          />
        </label>

        {onAnalyze && asset.media_type !== 'audio' && (
          <button
            type="button"
            disabled={isAnalyzing}
            onClick={() => onAnalyze()}
            className="w-full rounded-lg border border-sky-500/30 bg-sky-500/10 py-2 text-xs font-medium text-sky-200 hover:bg-sky-500/20 disabled:opacity-50"
          >
            {isAnalyzing ? (
              <span className="inline-flex items-center gap-2">
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                Analyzing…
              </span>
            ) : asset.analysis_status === 'analyzed' || asset.analysis_status === 'cached' ? (
              'Re-analyze with AI'
            ) : (
              'Analyze with AI'
            )}
          </button>
        )}
      </div>

      <div className="space-y-2 border-t border-zinc-800 p-4">
        <button
          type="button"
          disabled={isSaving || isDeleting}
          onClick={() => onSave({ user_tags: tags, notes, is_favorite: favorite })}
          className="w-full rounded-lg bg-amber-500/90 py-2 text-xs font-semibold text-zinc-950 hover:bg-amber-400 disabled:opacity-50"
        >
          {isSaving ? 'Saving…' : 'Save changes'}
        </button>
        {onDelete && (
          <button
            type="button"
            disabled={isDeleting || isSaving || isAnalyzing}
            onClick={onDelete}
            className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-500/10 py-2 text-xs font-semibold text-rose-200 hover:bg-rose-500/20 disabled:opacity-50"
          >
            {isDeleting ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                Deleting…
              </>
            ) : (
              <>
                <Trash2 className="h-3.5 w-3.5" />
                Delete from library
              </>
            )}
          </button>
        )}
      </div>
    </aside>
  );
}