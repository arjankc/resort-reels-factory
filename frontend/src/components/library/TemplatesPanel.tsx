import { Download, Sparkles } from 'lucide-react';
import type { EditDecisionList, LibraryResponse } from '../../types/api';
import { VIBE_PRESETS } from '../../utils/edl';

interface TemplatesPanelProps {
  library: LibraryResponse | undefined;
  isLoading: boolean;
  onLoadTemplate: (template: EditDecisionList) => void;
  onGoToStudio: () => void;
}

export function TemplatesPanel({ library, isLoading, onLoadTemplate, onGoToStudio }: TemplatesPanelProps) {
  // Auto-persisted generate drafts stay on disk; only user-saved recipes appear here.
  const templates = (library?.templates ?? []).filter((t) => t.is_saved_template);

  return (
    <div className="mx-auto max-w-4xl space-y-4 p-4">
      <header>
        <h2 className="text-lg font-semibold text-zinc-100">Saved templates</h2>
        <p className="text-sm text-zinc-400">
          Reuse saved EDL recipes from the studio cache. Loading a template switches you to Studio when clips are present.
        </p>
      </header>

      {isLoading ? (
        <p className="text-sm text-zinc-500">Loading templates…</p>
      ) : templates.length === 0 ? (
        <div className="rounded-xl border border-dashed border-zinc-800 px-6 py-12 text-center text-sm text-zinc-500">
          No saved templates yet. Save Recipe from Studio to keep a template.
        </div>
      ) : (
        <ul className="space-y-2">
          {templates.map((tmpl) => (
            <li
              key={tmpl.edl_id}
              className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-zinc-800 bg-zinc-900/60 px-4 py-3"
            >
              <div>
                <p className="text-sm font-medium text-zinc-100">{tmpl.template_name || tmpl.edl_id}</p>
                <p className="text-xs text-zinc-400">
                  {tmpl.target_vibe} · {tmpl.segments.length} segments · {tmpl.target_duration_sec}s
                </p>
              </div>
              <button
                type="button"
                onClick={() => {
                  onLoadTemplate(tmpl);
                  onGoToStudio();
                }}
                className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/40 bg-amber-500/15 px-3 py-1.5 text-xs font-medium text-amber-100"
              >
                <Sparkles className="h-3.5 w-3.5" />
                Load in Studio
              </button>
            </li>
          ))}
        </ul>
      )}

      <p className="text-[11px] text-zinc-600">
        Vibe presets: {VIBE_PRESETS.slice(0, 3).map((v) => v.label).join(', ')}…
      </p>

      {(library?.outputs?.length ?? 0) > 0 && (
        <section className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-4">
          <h3 className="mb-2 flex items-center gap-2 text-sm font-semibold text-zinc-200">
            <Download className="h-4 w-4 text-emerald-400" />
            Recent exports (quick links)
          </h3>
          <ul className="space-y-1 text-xs">
            {library!.outputs.map((o) => (
              <li key={o.filename}>
                <a href={`${o.url}?download=1`} className="text-sky-300 hover:underline">
                  {o.filename}
                </a>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}