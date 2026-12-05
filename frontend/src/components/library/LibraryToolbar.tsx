import { Clapperboard, Loader2, Music, Search } from 'lucide-react';
import type { LibraryFilterState } from './LibraryFilters';

interface LibraryToolbarProps {
  filters: LibraryFilterState;
  selectedCount: number;
  totalCount: number;
  isAddingToStudio: boolean;
  onChangeFilters: (next: LibraryFilterState) => void;
  onAddToStoryboard: () => void;
  onUseAsAudio: () => void;
  onClearSelection: () => void;
}

export function LibraryToolbar({
  filters,
  selectedCount,
  totalCount,
  isAddingToStudio,
  onChangeFilters,
  onAddToStoryboard,
  onUseAsAudio,
  onClearSelection,
}: LibraryToolbarProps) {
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
          <button
            type="button"
            disabled={selectedCount === 0 || isAddingToStudio}
            onClick={onAddToStoryboard}
            className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/40 bg-amber-500/15 px-3 py-1.5 text-xs font-semibold text-amber-100 transition hover:bg-amber-500/25 disabled:opacity-40"
          >
            {isAddingToStudio ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Clapperboard className="h-3.5 w-3.5" />}
            Add to Storyboard
          </button>
          <button
            type="button"
            disabled={selectedCount !== 1 || isAddingToStudio}
            onClick={onUseAsAudio}
            title={selectedCount !== 1 ? 'Select exactly one audio asset' : 'Load audio into studio'}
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