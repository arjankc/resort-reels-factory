import { useRef, useState } from 'react';
import {
  CheckSquare,
  ChevronDown,
  ChevronUp,
  Eye,
  Film,
  FolderOpen,
  Loader2,
  RefreshCw,
  Square,
  Tag,
  Upload,
} from 'lucide-react';
import type { ClipAnalysisStatus, ClipItem } from '../types/api';
import { deriveClipStatus } from '../utils/edl';

interface AssetBinProps {
  clips: ClipItem[];
  selectedHashes: Set<string>;
  isUploading: boolean;
  uploadError: string | null;
  onUploadFiles: (files: File[]) => void;
  onToggleClip: (clipHash: string) => void;
  onSelectAllClips: () => void;
  onClearClipSelection: () => void;
  onInspectClip: (item: ClipItem) => void;
  onReanalyzeClip: (clipHash: string) => void;
  onOpenMediaLibrary: () => void;
}

const STATUS_BADGE_CLASS: Record<ClipAnalysisStatus, string> = {
  'CACHE HIT': 'border-emerald-500/30 bg-emerald-500/15 text-emerald-300',
  ANALYZED: 'border-sky-500/30 bg-sky-500/15 text-sky-300',
  ANALYZING: 'border-amber-500/30 bg-amber-500/15 text-amber-300',
  'ANALYSIS FAILED': 'border-rose-500/30 bg-rose-500/15 text-rose-300',
  'NEEDS ANALYSIS': 'border-zinc-700 bg-zinc-800 text-zinc-300',
  'MANUALLY TAGGED': 'border-violet-500/30 bg-violet-500/15 text-violet-300',
};

export function AssetBin({
  clips,
  selectedHashes,
  isUploading,
  uploadError,
  onUploadFiles,
  onToggleClip,
  onSelectAllClips,
  onClearClipSelection,
  onInspectClip,
  onReanalyzeClip,
  onOpenMediaLibrary,
}: AssetBinProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [uploadExpanded, setUploadExpanded] = useState(false);

  const handleFiles = (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    onUploadFiles(Array.from(fileList));
  };

  const selectedClips = clips.filter((c) => selectedHashes.has(c.manifest.clip_hash));
  const allSelected = clips.length > 0 && selectedHashes.size >= clips.length;

  return (
    <section className="flex flex-col rounded-xl border border-zinc-800/90 bg-zinc-900/60">
      <div className="border-b border-zinc-800/80 px-4 py-3">
        <div className="flex items-center gap-2">
          <Film className="h-4 w-4 text-amber-400" />
          <h2 className="text-sm font-semibold text-zinc-100">Storyboard clips</h2>
        </div>
        <p className="mt-1 text-[11px] text-zinc-500">
          Pull footage from the Media Library — uploads are optional for one-off files.
        </p>
        <button
          type="button"
          onClick={onOpenMediaLibrary}
          className="mt-3 flex w-full items-center justify-center gap-2 rounded-lg border border-amber-500/45 bg-amber-500/15 px-3 py-2 text-xs font-semibold text-amber-100 transition hover:bg-amber-500/25"
        >
          <FolderOpen className="h-4 w-4" />
          Open Media Library
        </button>
      </div>

      <div className="border-b border-zinc-800/80 px-3 py-2">
        <div className="mb-2 flex items-center justify-between gap-2">
          <span className="text-[11px] font-medium uppercase tracking-wide text-zinc-500">
            Selected for reel ({selectedClips.length})
          </span>
          {clips.length > 0 && (
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={onSelectAllClips}
                disabled={allSelected}
                className="rounded px-1.5 py-0.5 text-[10px] font-medium text-zinc-400 hover:bg-zinc-800 hover:text-zinc-200 disabled:opacity-40"
              >
                Select all
              </button>
              <button
                type="button"
                onClick={onClearClipSelection}
                disabled={selectedHashes.size === 0}
                className="rounded px-1.5 py-0.5 text-[10px] font-medium text-zinc-400 hover:bg-zinc-800 hover:text-zinc-200 disabled:opacity-40"
              >
                Clear
              </button>
            </div>
          )}
        </div>
        {selectedClips.length === 0 ? (
          <p className="rounded-lg border border-zinc-800/70 bg-zinc-950/50 px-3 py-2 text-center text-[11px] text-zinc-500">
            {clips.length === 0
              ? 'No clips in studio — add from Media Library, or Generate to auto-pick from the library.'
              : 'No clips selected — Generate will auto-pick from the media library.'}
          </p>
        ) : (
          <div className="max-h-36 space-y-1.5 overflow-y-auto">
            {selectedClips.map((item) => (
              <div
                key={item.manifest.clip_hash}
                className="flex items-center gap-2 rounded border border-zinc-800 bg-zinc-950/60 px-2 py-1.5"
              >
                <button type="button" onClick={() => onToggleClip(item.manifest.clip_hash)} className="text-amber-400">
                  <CheckSquare className="h-3.5 w-3.5" />
                </button>
                <span className="min-w-0 flex-1 truncate text-[11px] text-zinc-200">{item.manifest.filename}</span>
                {(item.usage?.times_rendered || item.usage?.times_planned) ? (
                  <span
                    className="shrink-0 rounded bg-zinc-800 px-1.5 py-0.5 text-[10px] text-zinc-400"
                    title="How often this clip appeared in generated/rendered reels"
                  >
                    {item.usage.times_rendered > 0
                      ? `Used ${item.usage.times_rendered}×`
                      : `Draft ${item.usage.times_planned}×`}
                  </span>
                ) : (
                  <span className="shrink-0 rounded bg-emerald-500/10 px-1.5 py-0.5 text-[10px] text-emerald-400/90">
                    Fresh
                  </span>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="px-3 pt-2">
        <button
          type="button"
          onClick={() => setUploadExpanded((v) => !v)}
          className="flex w-full items-center justify-between rounded-md px-1 py-1 text-[11px] font-medium text-zinc-400 hover:text-zinc-200"
        >
          <span className="inline-flex items-center gap-1">
            <Upload className="h-3 w-3" />
            Direct upload (secondary)
          </span>
          {uploadExpanded ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
        </button>
      </div>

      {uploadExpanded && (
        <div className="p-3 pt-1">
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setIsDragging(true);
            }}
            onDragLeave={() => setIsDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setIsDragging(false);
              handleFiles(e.dataTransfer.files);
            }}
            onClick={() => inputRef.current?.click()}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') inputRef.current?.click();
            }}
            className={`flex cursor-pointer flex-col items-center justify-center rounded-lg border border-dashed px-3 py-4 text-center transition ${
              isDragging
                ? 'border-amber-400 bg-amber-500/10'
                : 'border-zinc-700 bg-zinc-950/60 hover:border-zinc-600 hover:bg-zinc-950'
            }`}
          >
            <input
              ref={inputRef}
              type="file"
              accept="video/*,.mp4,.mov,.m4v,.webm,.mkv,image/jpeg,image/png,image/webp"
              multiple
              className="hidden"
              aria-label="Upload video clips"
              onChange={(e) => {
                handleFiles(e.target.files);
                e.target.value = '';
              }}
            />
            {isUploading ? (
              <div className="flex items-center gap-2 text-xs text-amber-300">
                <Loader2 className="h-4 w-4 animate-spin" />
                Uploading & analyzing clips...
              </div>
            ) : (
              <>
                <Upload className="mb-1.5 h-5 w-5 text-zinc-400" />
                <p className="text-xs font-medium text-zinc-200">Drop B-roll clips or click to upload</p>
              </>
            )}
          </div>

          {uploadError && (
            <div className="mt-2 rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
              {uploadError}
            </div>
          )}
        </div>
      )}

      <div className="max-h-[320px] space-y-2 overflow-y-auto px-3 pb-3 pt-2">
        {clips.length === 0 ? (
          <button
            type="button"
            onClick={onOpenMediaLibrary}
            className="w-full rounded-lg border border-dashed border-zinc-700 bg-zinc-950/50 p-4 text-center text-xs text-zinc-400 hover:border-amber-500/40 hover:text-amber-200"
          >
            Browse indexed resort footage in the Media Library.
          </button>
        ) : (
          clips.map((item) => {
            const { manifest } = item;
            const status = deriveClipStatus(item);
            const isSelected = selectedHashes.has(manifest.clip_hash);

            return (
              <div
                key={manifest.clip_hash}
                className={`rounded-lg border p-2.5 transition ${
                  isSelected
                    ? 'border-amber-500/40 bg-zinc-950/90'
                    : 'border-zinc-800 bg-zinc-950/40 opacity-80 hover:opacity-100'
                }`}
              >
                <div className="flex gap-2.5">
                  <div className="relative h-16 w-12 shrink-0 overflow-hidden rounded border border-zinc-800 bg-zinc-900">
                    {item.thumbnail_url ? (
                      <img
                        src={item.thumbnail_url}
                        alt={manifest.filename}
                        className="h-full w-full object-cover"
                      />
                    ) : (
                      <div className="flex h-full items-center justify-center text-zinc-600">
                        <Film className="h-4 w-4" />
                      </div>
                    )}
                    <span className="absolute bottom-0.5 right-0.5 rounded bg-black/80 px-1 text-[10px] font-mono text-zinc-200">
                      {manifest.duration_sec.toFixed(1)}s
                    </span>
                  </div>

                  <div className="min-w-0 flex-1">
                    <div className="flex items-start justify-between gap-1.5">
                      <p className="truncate text-xs font-medium text-zinc-100" title={manifest.filename}>
                        {manifest.filename}
                      </p>
                      <button
                        type="button"
                        onClick={() => onToggleClip(manifest.clip_hash)}
                        className="shrink-0 text-zinc-400 hover:text-amber-400"
                      >
                        {isSelected ? (
                          <CheckSquare className="h-4 w-4 text-amber-400" />
                        ) : (
                          <Square className="h-4 w-4" />
                        )}
                      </button>
                    </div>

                    <div className="mt-1 flex flex-wrap items-center gap-1">
                      <span
                        className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold tracking-wide ${STATUS_BADGE_CLASS[status]}`}
                      >
                        {status}
                      </span>
                      {(item.usage?.times_rendered || 0) > 0 ? (
                        <span className="rounded border border-zinc-700 bg-zinc-900 px-1.5 py-0.5 text-[10px] text-zinc-400">
                          Used {item.usage!.times_rendered}×
                        </span>
                      ) : (item.usage?.times_planned || 0) > 0 ? (
                        <span className="rounded border border-zinc-700 bg-zinc-900 px-1.5 py-0.5 text-[10px] text-zinc-500">
                          Draft {item.usage!.times_planned}×
                        </span>
                      ) : (
                        <span className="rounded border border-emerald-500/20 bg-emerald-500/10 px-1.5 py-0.5 text-[10px] text-emerald-400/90">
                          Fresh
                        </span>
                      )}
                      <span className="rounded bg-zinc-800/90 px-1.5 py-0.5 text-[10px] font-medium text-zinc-300">
                        {manifest.scene_tag}
                      </span>
                    </div>

                    <div className="mt-1.5 flex items-center justify-between gap-2 text-[11px] text-zinc-400">
                      <span className="truncate">{manifest.mood}</span>
                      <div className="flex shrink-0 items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => onInspectClip(item)}
                          className="inline-flex items-center gap-0.5 text-zinc-300 hover:text-amber-300"
                        >
                          {status === 'NEEDS ANALYSIS' ? <Tag className="h-3 w-3" /> : <Eye className="h-3 w-3" />}
                        </button>
                        <button
                          type="button"
                          onClick={() => onReanalyzeClip(manifest.clip_hash)}
                          className="text-zinc-400 hover:text-sky-300"
                        >
                          <RefreshCw className="h-3 w-3" />
                        </button>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            );
          })
        )}
      </div>
    </section>
  );
}