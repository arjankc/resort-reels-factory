import {
  CheckSquare,
  Film,
  Heart,
  Image as ImageIcon,
  Loader2,
  Music,
  Sparkles,
  Square,
  Trash2,
} from 'lucide-react';
import type { LibraryAnalysisStatus, MediaAssetListItem } from '../../types/api';

interface AssetCardProps {
  asset: MediaAssetListItem;
  selected: boolean;
  isAnalyzing?: boolean;
  isDeleting?: boolean;
  onToggleSelect: () => void;
  onOpen: () => void;
  onAnalyze?: () => void;
  onDelete?: () => void;
}

const ANALYSIS_BADGE: Record<LibraryAnalysisStatus, string> = {
  not_analyzed: 'bg-zinc-800 text-zinc-400',
  cached: 'bg-emerald-500/15 text-emerald-300',
  analyzing: 'bg-amber-500/15 text-amber-300',
  analyzed: 'bg-sky-500/15 text-sky-300',
  failed: 'bg-rose-500/15 text-rose-300',
  manually_tagged: 'bg-violet-500/15 text-violet-300',
  unavailable: 'bg-zinc-800 text-zinc-500',
};

function formatLabel(status: LibraryAnalysisStatus): string {
  return status.replace(/_/g, ' ');
}

export function AssetCard({
  asset,
  selected,
  isAnalyzing = false,
  isDeleting = false,
  onToggleSelect,
  onOpen,
  onAnalyze,
  onDelete,
}: AssetCardProps) {
  const sceneTag = asset.clip_manifest?.scene_tag;
  const canAnalyze =
    Boolean(onAnalyze) &&
    asset.available &&
    asset.media_type !== 'audio' &&
    asset.analysis_status !== 'analyzing';
  const busy = isAnalyzing || isDeleting;

  return (
    <article
      className={`group relative flex flex-col overflow-hidden rounded-lg border transition ${
        selected
          ? 'border-amber-500/50 bg-zinc-950 ring-1 ring-amber-500/30'
          : 'border-zinc-800 bg-zinc-950/60 hover:border-zinc-700'
      } ${!asset.available ? 'opacity-60' : ''}`}
    >
      <button type="button" onClick={onOpen} className="relative aspect-[9/16] w-full overflow-hidden bg-zinc-900">
        {asset.media_type === 'audio' ? (
          <div className="flex h-full flex-col items-center justify-center gap-2 text-zinc-400">
            <Music className="h-8 w-8 text-amber-400/80" />
            <span className="text-[10px] font-mono">{asset.duration_sec?.toFixed(1) ?? '—'}s</span>
          </div>
        ) : asset.thumbnail_url ? (
          <img src={asset.thumbnail_url} alt="" className="h-full w-full object-cover" />
        ) : (
          <div className="flex h-full items-center justify-center text-zinc-600">
            {asset.media_type === 'image' ? <ImageIcon className="h-8 w-8" /> : <Film className="h-8 w-8" />}
          </div>
        )}
        {asset.is_favorite && (
          <Heart className="absolute left-1.5 top-1.5 h-3.5 w-3.5 fill-rose-400 text-rose-400" />
        )}
        {asset.media_type === 'image' && (
          <span className="absolute right-1 top-1 rounded bg-sky-500/90 px-1 text-[9px] font-bold text-white">
            PHOTO
          </span>
        )}
        {asset.duration_sec != null && asset.media_type !== 'audio' && (
          <span className="absolute bottom-1 right-1 rounded bg-black/75 px-1 text-[10px] font-mono text-zinc-200">
            {asset.duration_sec.toFixed(1)}s
          </span>
        )}
      </button>

      <div className="flex flex-1 flex-col gap-1 p-2">
        <div className="flex items-start justify-between gap-1">
          <button
            type="button"
            onClick={onOpen}
            className="min-w-0 flex-1 text-left text-[11px] font-medium leading-snug text-zinc-100 hover:text-amber-200"
            title={asset.filename}
          >
            <span className="line-clamp-2">{asset.filename}</span>
          </button>
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              onToggleSelect();
            }}
            className="shrink-0 text-zinc-400 hover:text-amber-400"
            aria-label={selected ? 'Deselect asset' : 'Select asset'}
          >
            {selected ? <CheckSquare className="h-4 w-4 text-amber-400" /> : <Square className="h-4 w-4" />}
          </button>
        </div>
        <div className="flex flex-wrap gap-1">
          <span
            className={`rounded px-1.5 py-0.5 text-[9px] font-semibold uppercase ${ANALYSIS_BADGE[asset.analysis_status]}`}
          >
            {formatLabel(asset.analysis_status)}
          </span>
          {sceneTag && (
            <span className="rounded bg-zinc-800 px-1.5 py-0.5 text-[9px] text-sky-300" title="AI scene (read-only)">
              AI: {sceneTag}
            </span>
          )}
        </div>
        <div className="mt-1 flex gap-1">
          {canAnalyze && (
            <button
              type="button"
              disabled={busy}
              onClick={(e) => {
                e.stopPropagation();
                onAnalyze?.();
              }}
              className="inline-flex flex-1 items-center justify-center gap-1 rounded-md border border-sky-500/35 bg-sky-500/10 px-2 py-1 text-[10px] font-semibold text-sky-200 hover:bg-sky-500/20 disabled:opacity-50"
            >
              {isAnalyzing ? (
                <>
                  <Loader2 className="h-3 w-3 animate-spin" />
                  …
                </>
              ) : (
                <>
                  <Sparkles className="h-3 w-3" />
                  {asset.analysis_status === 'analyzed' || asset.analysis_status === 'cached'
                    ? 'Re-analyze'
                    : 'Analyze'}
                </>
              )}
            </button>
          )}
          {onDelete && (
            <button
              type="button"
              disabled={busy}
              onClick={(e) => {
                e.stopPropagation();
                onDelete();
              }}
              aria-label={`Delete ${asset.filename}`}
              title="Remove from library"
              className="inline-flex items-center justify-center rounded-md border border-rose-500/35 bg-rose-500/10 px-2 py-1 text-rose-300 hover:bg-rose-500/20 disabled:opacity-50"
            >
              {isDeleting ? <Loader2 className="h-3 w-3 animate-spin" /> : <Trash2 className="h-3 w-3" />}
            </button>
          )}
        </div>
      </div>
    </article>
  );
}