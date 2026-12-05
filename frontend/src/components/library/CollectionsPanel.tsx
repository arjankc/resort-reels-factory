import { useState } from 'react';
import { FolderHeart, Loader2, Pencil, Plus, Trash2 } from 'lucide-react';
import type { MediaCollection } from '../../types/api';

interface CollectionsPanelProps {
  collections: MediaCollection[];
  selectedAssetIds: Set<string>;
  isLoading: boolean;
  isMutating: boolean;
  onCreate: (name: string, assetIds: string[]) => Promise<void>;
  onRename: (collectionId: string, name: string) => Promise<void>;
  onAddSelected: (collectionId: string) => Promise<void>;
  onRemoveSelected: (collectionId: string) => Promise<void>;
  onDelete: (collectionId: string) => Promise<void>;
}

export function CollectionsPanel({
  collections,
  selectedAssetIds,
  isLoading,
  isMutating,
  onCreate,
  onRename,
  onAddSelected,
  onRemoveSelected,
  onDelete,
}: CollectionsPanelProps) {
  const [newName, setNewName] = useState('');
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editName, setEditName] = useState('');

  const create = async () => {
    const name = newName.trim();
    if (!name) return;
    await onCreate(name, Array.from(selectedAssetIds));
    setNewName('');
  };

  return (
    <section className="rounded-xl border border-zinc-800/90 bg-zinc-900/50">
      <div className="flex items-center gap-2 border-b border-zinc-800/80 px-4 py-3">
        <FolderHeart className="h-4 w-4 text-amber-400" />
        <h2 className="text-sm font-semibold text-zinc-100">Collections</h2>
      </div>

      <div className="space-y-2 p-3">
        <div className="flex gap-1.5">
          <input
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            placeholder="New collection name"
            className="min-w-0 flex-1 rounded border border-zinc-700 bg-zinc-950 px-2 py-1 text-xs text-zinc-100"
          />
          <button
            type="button"
            disabled={isMutating || !newName.trim()}
            onClick={() => void create()}
            className="inline-flex items-center gap-1 rounded border border-zinc-700 bg-zinc-800 px-2 py-1 text-[11px] text-zinc-200 disabled:opacity-40"
          >
            {isMutating ? <Loader2 className="h-3 w-3 animate-spin" /> : <Plus className="h-3 w-3" />}
            Create
          </button>
        </div>

        {isLoading ? (
          <p className="text-xs text-zinc-500">Loading collections…</p>
        ) : collections.length === 0 ? (
          <p className="text-xs text-zinc-500">Group shoots into named collections for faster storyboard picks.</p>
        ) : (
          <ul className="max-h-40 space-y-1.5 overflow-y-auto">
            {collections.map((c) => (
              <li key={c.collection_id} className="rounded-lg border border-zinc-800 bg-zinc-950/50 px-2.5 py-2">
                {editingId === c.collection_id ? (
                  <div className="flex gap-1">
                    <input
                      value={editName}
                      onChange={(e) => setEditName(e.target.value)}
                      className="min-w-0 flex-1 rounded border border-zinc-700 bg-zinc-950 px-2 py-0.5 text-xs"
                    />
                    <button
                      type="button"
                      className="text-[10px] text-amber-300"
                      onClick={() => {
                        void onRename(c.collection_id, editName.trim()).then(() => setEditingId(null));
                      }}
                    >
                      Save
                    </button>
                  </div>
                ) : (
                  <h3 className="flex items-center justify-between text-xs font-medium text-zinc-200">
                    <span>
                      {c.name}
                      <span className="ml-1 font-normal text-zinc-500">({c.asset_ids.length})</span>
                    </span>
                    <span className="flex gap-1">
                      <button
                        type="button"
                        onClick={() => {
                          setEditingId(c.collection_id);
                          setEditName(c.name);
                        }}
                        className="text-zinc-500 hover:text-zinc-300"
                        aria-label={`Rename ${c.name}`}
                      >
                        <Pencil className="h-3 w-3" />
                      </button>
                      <button
                        type="button"
                        onClick={() => void onDelete(c.collection_id)}
                        className="text-zinc-500 hover:text-rose-400"
                        aria-label={`Delete ${c.name}`}
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                    </span>
                  </h3>
                )}
                <div className="mt-1.5 flex gap-1">
                  <button
                    type="button"
                    disabled={selectedAssetIds.size === 0 || isMutating}
                    onClick={() => void onAddSelected(c.collection_id)}
                    className="rounded bg-zinc-800 px-2 py-0.5 text-[10px] text-zinc-300 hover:bg-zinc-700 disabled:opacity-40"
                  >
                    + Add selected
                  </button>
                  <button
                    type="button"
                    disabled={selectedAssetIds.size === 0 || isMutating}
                    onClick={() => void onRemoveSelected(c.collection_id)}
                    className="rounded bg-zinc-800 px-2 py-0.5 text-[10px] text-zinc-300 hover:bg-zinc-700 disabled:opacity-40"
                  >
                    − Remove selected
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}