import { useState } from 'react';
import { FolderSync, Loader2, Plus, Power } from 'lucide-react';
import type { MediaSource } from '../../types/api';

interface SourceManagerProps {
  sources: MediaSource[];
  isLoading: boolean;
  isRegistering: boolean;
  isScanning: boolean;
  onRegister: (payload: { name: string; root_path: string }) => Promise<void>;
  onToggleEnabled: (sourceId: string, enabled: boolean) => void;
  onScanSource: (sourceId: string) => void;
  onScanAll: () => void;
}

export function SourceManager({
  sources,
  isLoading,
  isRegistering,
  isScanning,
  onRegister,
  onToggleEnabled,
  onScanSource,
  onScanAll,
}: SourceManagerProps) {
  const [name, setName] = useState('');
  const [rootPath, setRootPath] = useState('');
  const [showForm, setShowForm] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const submitRegister = async () => {
    setFormError(null);
    if (!name.trim() || !rootPath.trim()) {
      setFormError('Name and folder path are required.');
      return;
    }
    try {
      await onRegister({ name: name.trim(), root_path: rootPath.trim() });
      setName('');
      setRootPath('');
      setShowForm(false);
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'Registration failed');
    }
  };

  return (
    <section className="rounded-xl border border-zinc-800/90 bg-zinc-900/50">
      <div className="flex items-center justify-between border-b border-zinc-800/80 px-4 py-3">
        <div>
          <h2 className="text-sm font-semibold text-zinc-100">Media sources</h2>
          <p className="text-[11px] text-zinc-500">Register local folders — scan indexes files only (no auto-analyze).</p>
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            disabled={isScanning || sources.length === 0}
            onClick={onScanAll}
            className="inline-flex items-center gap-1 rounded-md border border-zinc-700 bg-zinc-800 px-2 py-1 text-[11px] font-medium text-zinc-200 hover:bg-zinc-700 disabled:opacity-40"
          >
            {isScanning ? <Loader2 className="h-3 w-3 animate-spin" /> : <FolderSync className="h-3 w-3 text-amber-400" />}
            Scan all
          </button>
          <button
            type="button"
            onClick={() => setShowForm((v) => !v)}
            className="inline-flex items-center gap-1 rounded-md border border-amber-500/40 bg-amber-500/10 px-2 py-1 text-[11px] font-medium text-amber-200"
          >
            <Plus className="h-3 w-3" />
            Add source
          </button>
        </div>
      </div>

      {showForm && (
        <div className="space-y-2 border-b border-zinc-800/80 px-4 py-3">
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Display name"
            className="w-full rounded border border-zinc-700 bg-zinc-950 px-2 py-1.5 text-xs text-zinc-100"
          />
          <input
            value={rootPath}
            onChange={(e) => setRootPath(e.target.value)}
            placeholder="Absolute folder path"
            className="w-full rounded border border-zinc-700 bg-zinc-950 px-2 py-1.5 text-xs text-zinc-100"
          />
          {formError && <p className="text-[11px] text-rose-300">{formError}</p>}
          <button
            type="button"
            disabled={isRegistering}
            onClick={() => void submitRegister()}
            className="rounded bg-amber-500/90 px-3 py-1.5 text-xs font-semibold text-zinc-950 disabled:opacity-50"
          >
            {isRegistering ? 'Registering…' : 'Register path'}
          </button>
        </div>
      )}

      <div className="max-h-48 space-y-2 overflow-y-auto p-3">
        {isLoading ? (
          <p className="text-xs text-zinc-500">Loading sources…</p>
        ) : sources.length === 0 ? (
          <p className="text-xs text-zinc-500">No sources yet. Add a folder to begin indexing resort footage.</p>
        ) : (
          sources.map((src) => (
            <div key={src.source_id} className="rounded-lg border border-zinc-800 bg-zinc-950/60 px-3 py-2">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="truncate text-xs font-medium text-zinc-100">{src.name}</p>
                  <p className="truncate text-[10px] text-zinc-500" title={src.root_path}>
                    {src.root_path}
                  </p>
                  <p className="mt-1 text-[10px] text-zinc-400">
                    {src.asset_count} assets
                    {src.last_scanned_at && ` · scanned ${new Date(src.last_scanned_at).toLocaleDateString()}`}
                  </p>
                </div>
                <div className="flex shrink-0 flex-col gap-1">
                  <button
                    type="button"
                    onClick={() => onToggleEnabled(src.source_id, !src.enabled)}
                    title={src.enabled ? 'Disable source' : 'Enable source'}
                    className={`rounded p-1 ${src.enabled ? 'text-emerald-400' : 'text-zinc-500'}`}
                  >
                    <Power className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    disabled={!src.enabled || isScanning}
                    onClick={() => onScanSource(src.source_id)}
                    className="rounded p-1 text-zinc-400 hover:text-amber-300 disabled:opacity-30"
                    title="Scan this source"
                  >
                    <FolderSync className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            </div>
          ))
        )}
      </div>
    </section>
  );
}