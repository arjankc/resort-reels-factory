import { useState } from 'react';
import { Plus, X } from 'lucide-react';

interface TagEditorProps {
  tags: string[];
  suggestions?: string[];
  disabled?: boolean;
  onChange: (tags: string[]) => void;
}

export function TagEditor({ tags, suggestions = [], disabled, onChange }: TagEditorProps) {
  const [draft, setDraft] = useState('');

  const addTag = (raw: string) => {
    const normalized = raw.trim().toLowerCase().replace(/\s+/g, '_');
    if (!normalized || tags.includes(normalized)) return;
    onChange([...tags, normalized]);
    setDraft('');
  };

  const unusedSuggestions = suggestions.filter((s) => !tags.includes(s));

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-1.5">
        {tags.map((tag) => (
          <span
            key={tag}
            className="inline-flex items-center gap-1 rounded border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[11px] font-medium text-amber-200"
          >
            {tag}
            {!disabled && (
              <button
                type="button"
                onClick={() => onChange(tags.filter((t) => t !== tag))}
                className="text-amber-300/80 hover:text-amber-100"
                aria-label={`Remove tag ${tag}`}
              >
                <X className="h-3 w-3" />
              </button>
            )}
          </span>
        ))}
        {tags.length === 0 && (
          <span className="text-[11px] text-zinc-500">No user tags yet — add editorial labels below.</span>
        )}
      </div>

      {!disabled && (
        <div className="flex gap-1.5">
          <input
            type="text"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                e.preventDefault();
                addTag(draft);
              }
            }}
            placeholder="Add tag…"
            className="min-w-0 flex-1 rounded border border-zinc-700 bg-zinc-950 px-2 py-1 text-xs text-zinc-100 outline-none focus:border-amber-500/50"
          />
          <button
            type="button"
            onClick={() => addTag(draft)}
            className="inline-flex items-center gap-1 rounded border border-zinc-700 bg-zinc-800 px-2 py-1 text-[11px] font-medium text-zinc-200 hover:bg-zinc-700"
          >
            <Plus className="h-3 w-3" />
            Add
          </button>
        </div>
      )}

      {!disabled && unusedSuggestions.length > 0 && (
        <div className="flex flex-wrap gap-1">
          <span className="w-full text-[10px] font-medium uppercase tracking-wide text-zinc-500">Suggestions</span>
          {unusedSuggestions.slice(0, 12).map((s) => (
            <button
              key={s}
              type="button"
              onClick={() => addTag(s)}
              className="rounded border border-zinc-800 bg-zinc-950 px-1.5 py-0.5 text-[10px] text-zinc-400 hover:border-zinc-600 hover:text-zinc-200"
            >
              + {s.replace(/_/g, ' ')}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}