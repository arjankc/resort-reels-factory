import type { LibraryAnalysisStatus, MediaKind, MediaSource } from '../../types/api';

export interface LibraryFilterState {
  mediaType: MediaKind | '';
  sourceId: string;
  editorialTag: string;
  analysisStatus: LibraryAnalysisStatus | '';
  favoritesOnly: boolean;
  search: string;
  sort: string;
}

interface LibraryFiltersProps {
  filters: LibraryFilterState;
  sources: MediaSource[];
  editorialTags: string[];
  onChange: (next: LibraryFilterState) => void;
}

const ANALYSIS_OPTIONS: { value: LibraryAnalysisStatus | ''; label: string }[] = [
  { value: '', label: 'Any status' },
  { value: 'not_analyzed', label: 'Not analyzed' },
  { value: 'cached', label: 'Cached' },
  { value: 'analyzing', label: 'Analyzing' },
  { value: 'analyzed', label: 'Analyzed' },
  { value: 'failed', label: 'Failed' },
  { value: 'manually_tagged', label: 'Manually tagged' },
  { value: 'unavailable', label: 'Unavailable' },
];

export function LibraryFilters({ filters, sources, editorialTags, onChange }: LibraryFiltersProps) {
  const patch = (partial: Partial<LibraryFilterState>) => onChange({ ...filters, ...partial });

  return (
    <div className="space-y-3 rounded-xl border border-zinc-800/90 bg-zinc-900/50 p-3">
      <div className="flex flex-wrap items-center gap-2">
        <label className="text-[10px] font-semibold uppercase tracking-wide text-zinc-500">Type</label>
        {(['', 'video', 'image', 'audio'] as const).map((t) => (
          <button
            key={t || 'all'}
            type="button"
            onClick={() => patch({ mediaType: t })}
            className={`rounded-md px-2 py-1 text-[11px] font-medium transition ${
              filters.mediaType === t
                ? 'bg-amber-500/20 text-amber-200 ring-1 ring-amber-500/40'
                : 'bg-zinc-800 text-zinc-400 hover:bg-zinc-700'
            }`}
          >
            {t === '' ? 'All' : t}
          </button>
        ))}
      </div>

      <div className="grid gap-2 sm:grid-cols-2">
        <label className="block text-xs text-zinc-400">
          <span className="mb-1 block text-[10px] font-semibold uppercase tracking-wide text-zinc-500">Source</span>
          <select
            value={filters.sourceId}
            onChange={(e) => patch({ sourceId: e.target.value })}
            className="w-full rounded-md border border-zinc-700 bg-zinc-950 px-2 py-1.5 text-xs text-zinc-100"
          >
            <option value="">All sources</option>
            {sources.map((s) => (
              <option key={s.source_id} value={s.source_id}>
                {s.name}
              </option>
            ))}
          </select>
        </label>
        <label className="block text-xs text-zinc-400">
          <span className="mb-1 block text-[10px] font-semibold uppercase tracking-wide text-zinc-500">Analysis</span>
          <select
            value={filters.analysisStatus}
            onChange={(e) => patch({ analysisStatus: e.target.value as LibraryAnalysisStatus | '' })}
            className="w-full rounded-md border border-zinc-700 bg-zinc-950 px-2 py-1.5 text-xs text-zinc-100"
          >
            {ANALYSIS_OPTIONS.map((o) => (
              <option key={o.value || 'any'} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </label>
      </div>

      <div>
        <span className="mb-1.5 block text-[10px] font-semibold uppercase tracking-wide text-zinc-500">
          Editorial tags
        </span>
        <div className="flex max-h-24 flex-wrap gap-1.5 overflow-y-auto">
          <button
            type="button"
            onClick={() => patch({ editorialTag: '' })}
            className={`rounded-md px-2 py-0.5 text-[10px] ${
              !filters.editorialTag ? 'bg-amber-500/20 text-amber-200' : 'bg-zinc-800 text-zinc-400'
            }`}
          >
            Any
          </button>
          {editorialTags.map((tag) => (
            <button
              key={tag}
              type="button"
              onClick={() => patch({ editorialTag: filters.editorialTag === tag ? '' : tag })}
              className={`rounded-md px-2 py-0.5 text-[10px] ${
                filters.editorialTag === tag
                  ? 'bg-amber-500/20 text-amber-200 ring-1 ring-amber-500/40'
                  : 'bg-zinc-800 text-zinc-400 hover:bg-zinc-700'
              }`}
            >
              {tag.replace(/_/g, ' ')}
            </button>
          ))}
        </div>
      </div>

      <label className="flex items-center gap-2 text-xs text-zinc-300">
        <input
          type="checkbox"
          checked={filters.favoritesOnly}
          onChange={(e) => patch({ favoritesOnly: e.target.checked })}
          className="rounded border-zinc-600 bg-zinc-950 text-amber-500 focus:ring-amber-500/50"
        />
        Favorites only
      </label>
    </div>
  );
}