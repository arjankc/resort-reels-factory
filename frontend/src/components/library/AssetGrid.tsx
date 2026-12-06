import { AlertCircle, Loader2 } from 'lucide-react';
import type { MediaAssetListItem } from '../../types/api';
import { AssetCard } from './AssetCard';

interface AssetGridProps {
  items: MediaAssetListItem[];
  selectedIds: Set<string>;
  analyzingAssetId?: string | null;
  deletingAssetId?: string | null;
  isLoading: boolean;
  isError: boolean;
  errorMessage?: string;
  onToggleSelect: (assetId: string) => void;
  onOpenAsset: (assetId: string) => void;
  onAnalyzeAsset?: (assetId: string) => void;
  onDeleteAsset?: (assetId: string) => void;
}

export function AssetGrid({
  items,
  selectedIds,
  analyzingAssetId = null,
  deletingAssetId = null,
  isLoading,
  isError,
  errorMessage,
  onToggleSelect,
  onOpenAsset,
  onAnalyzeAsset,
  onDeleteAsset,
}: AssetGridProps) {
  if (isLoading) {
    return (
      <div className="flex flex-col items-center justify-center gap-2 py-16 text-sm text-zinc-400">
        <Loader2 className="h-6 w-6 animate-spin text-amber-400" />
        Loading media assets…
      </div>
    );
  }

  if (isError) {
    return (
      <div className="flex items-start gap-2 rounded-lg border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-200">
        <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
        <div>
          <p className="font-medium">Could not load assets</p>
          <p className="mt-1 text-xs text-rose-200/80">{errorMessage ?? 'Unknown error'}</p>
        </div>
      </div>
    );
  }

  if (items.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-zinc-800 bg-zinc-950/40 px-6 py-16 text-center">
        <p className="text-sm font-medium text-zinc-300">No assets match your filters</p>
        <p className="mt-1 text-xs text-zinc-500">
          Register a source folder and run a scan, or loosen filters to browse indexed media.
        </p>
      </div>
    );
  }

  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 2xl:grid-cols-6">
      {items.map((asset) => (
        <AssetCard
          key={asset.asset_id}
          asset={asset}
          selected={selectedIds.has(asset.asset_id)}
          isAnalyzing={analyzingAssetId === asset.asset_id}
          isDeleting={deletingAssetId === asset.asset_id}
          onToggleSelect={() => onToggleSelect(asset.asset_id)}
          onOpen={() => onOpenAsset(asset.asset_id)}
          onAnalyze={onAnalyzeAsset ? () => onAnalyzeAsset(asset.asset_id) : undefined}
          onDelete={onDeleteAsset ? () => onDeleteAsset(asset.asset_id) : undefined}
        />
      ))}
    </div>
  );
}