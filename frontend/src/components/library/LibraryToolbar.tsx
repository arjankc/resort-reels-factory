import { Clapperboard, Loader2, Music, Search, Sparkles, Trash2 } from 'lucide-react';
import type { LibraryFilterState } from './LibraryFilters';

interface LibraryToolbarProps {
  filters: LibraryFilterState;
  selectedCount: number;
  totalCount: number;
  unanalyzedCount?: number;
  canUseAsAudio: boolean;
  isAddingToStudio: boolean;
  isAnalyzingSelected?: boolean;
  isAnalyzingAll?: boolean;
  analyzeProgress?: { done: number; total: number } | null;
  isDeletingSelected?: boolean;
  onChangeFilters: (next: LibraryFilterState) => void;
  onAddToStoryboard: () => void;
  onUseAsAudio: () => void;
  onAnalyzeSelected?: () => void;
  onAnalyzeAll?: () => void;
  onDeleteSelected?: () => void;
  onClearSelection: () => void;
}

export function LibraryToolbar({
  filters,
  selectedCount,
  totalCount,
  unanalyzedCount = 0,
  canUseAsAudio,
  isAddingToStudio,
  isAnalyzingSelected = false,
  isAnalyzingAll = false,
  analyzeProgress = null,
  isDeletingSelected = false,
  onChangeFilters,
  onAddToStoryboard,
  onUseAsAudio,
  onAnalyzeSelected,
  onAnalyzeAll,
  onDeleteSelected,
  onClearSelection,
}: LibraryToolbarProps) {
  const analyzingBusy = isAnalyzingSelected || isAnalyzingAll;
  return (
    <div className="flex flex-col gap-3 rounded-xl border border-zinc-800/90 bg-zinc-900/60 p-3">
      <input
        type="search"
        value={filters.search}
        onChange={(e) => onChangeFilters({ ...filters, search: e.target.value })}
        placeholder="Search filenames, notes, tags…"
        className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 placeholder:text-zinc-500 focus:border-amber-500/50 focus:outline-none"
        aria-label="Search media library"
      />

      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2 text-xs text-zinc-400">
          <Search className="h-3.5 w-3.5 text-amber-400/80" />
          <span>
            <span className="font-medium text-zinc-200">{totalCount}</span> assets
            {selectedCount > 0 && (
              <>
                {' · '}
                <span className="text-amber-300">{selectedCount} selected</span>
                <button type="button" onClick={onClearSelection} className="ml-1 text-zinc-500 underline hover:text-zinc-300">
                  clear
                </button>
              </>
            )}
          </span>
          <select
            value={filters.sort}
            onChange={(e) => onChangeFilters({ ...filters, sort: e.target.value })}
            className="rounded border border-zinc-700 bg-zinc-950 px-2 py-1 text-[11px] text-zinc-200"
            aria-label="Sort assets"
          >
            <option value="filename">Filename</option>
            <option value="indexed_at">Date indexed</option>
            <option value="duration_sec">Duration</option>
          </select>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {onAnalyzeAll && (
            <button
              type="button"
              disabled={unanalyzedCount === 0 || analyzingBusy || isAddingToStudio || isDeletingSelected}
              onClick={onAnalyzeAll}
              title="Analyze all unscanned video/image assets in the library (skips audio)"
              className="inline-flex items-center gap-1.5 rounded-lg border border-sky-500/50 bg-sky-500/20 px-3 py-1.5 text-xs font-semibold text-sky-50 transition hover:bg-sky-500/30 disabled:opacity-40"
            >
              {isAnalyzingAll ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Sparkles className="h-3.5 w-3.5" />
              )}
              {isAnalyzingAll && analyzeProgress
                ? `Analyzing ${analyzeProgress.done}/${analyzeProgress.total}`
                : `Analyze all${unanalyzedCount > 0 ? ` (${unanalyzedCount})` : ''}`}
            </button>
          )}
          {onAnalyzeSelected && (
            <button
              type="button"
              disabled={selectedCount === 0 || analyzingBusy || isAddingToStudio || isDeletingSelected}
              onClick={onAnalyzeSelected}
              title="Run AI analysis on selected video/image assets"
              className="inline-flex items-center gap-1.5 rounded-lg border border-sky-500/40 bg-sky-500/15 px-3 py-1.5 text-xs font-semibold text-sky-100 transition hover:bg-sky-500/25 disabled:opacity-40"
            >
              {isAnalyzingSelected ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Sparkles className="h-3.5 w-3.5" />
              )}
              Analyze selected
            </button>
          )}
          {onDeleteSelected && (
            <button
              type="button"
              disabled={selectedCount === 0 || isDeletingSelected || isAddingToStudio || analyzingBusy}
              onClick={onDeleteSelected}
              title="Remove selected assets from the library"
              className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-500/15 px-3 py-1.5 text-xs font-semibold text-rose-100 transition hover:bg-rose-500/25 disabled:opacity-40"
            >
              {isDeletingSelected ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Trash2 className="h-3.5 w-3.5" />
              )}
              Delete selected
            </button>
          )}
          <button
            type="button"
            disabled={selectedCount === 0 || isAddingToStudio || isDeletingSelected || analyzingBusy}
            onClick={onAddToStoryboard}
            className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/40 bg-amber-500/15 px-3 py-1.5 text-xs font-semibold text-amber-100 transition hover:bg-amber-500/25 disabled:opacity-40"
          >
            {isAddingToStudio ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Clapperboard className="h-3.5 w-3.5" />}
            Add to Storyboard
          </button>
          <button
            type="button"
            disabled={!canUseAsAudio || isAddingToStudio}
            onClick={onUseAsAudio}
            title={
              canUseAsAudio
                ? 'Load audio into studio'
                : selectedCount !== 1
                  ? 'Select exactly one audio asset'
                  : 'Selected asset is not audio — pick an audio track'
            }
            className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 bg-zinc-800 px-3 py-1.5 text-xs font-medium text-zinc-200 transition hover:bg-zinc-700 disabled:opacity-40"
          >
            <Music className="h-3.5 w-3.5 text-sky-400" />
            Use as Audio
          </button>
        </div>
      </div>
    </div>
  );
}