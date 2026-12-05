import { useRef, useState } from 'react';
import {
  CheckSquare,
  Eye,
  Film,
  FolderPlus,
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
  onInspectClip: (item: ClipItem) => void;
  onReanalyzeClip: (clipHash: string) => void;
  onOpenLibrary: () => void;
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
  onInspectClip,
  onReanalyzeClip,
  onOpenLibrary,
}: AssetBinProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [isDragging, setIsDragging] = useState(false);

  const handleFiles = (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    onUploadFiles(Array.from(fileList));
  };

  return (
    <section className="flex flex-col rounded-xl border border-zinc-800/90 bg-zinc-900/60">
      <div className="flex items-center justify-between border-b border-zinc-800/80 px-4 py-3">
        <div className="flex items-center gap-2">
          <Film className="h-4 w-4 text-amber-400" />
          <h2 className="text-sm font-semibold text-zinc-100">Resort Clips</h2>
          <span className="rounded bg-zinc-800 px-1.5 py-0.5 text-[11px] font-medium text-zinc-300">
            {selectedHashes.size} active
          </span>
        </div>
        <button
          type="button"
          onClick={onOpenLibrary}
          className="inline-flex items-center gap-1 rounded-md border border-zinc-700/80 bg-zinc-800/80 px-2 py-1 text-[11px] font-medium text-zinc-200 transition hover:bg-zinc-700"
        >
          <FolderPlus className="h-3 w-3 text-amber-400" />
          Cached Library
        </button>
      </div>

      {/* Drag & Drop Clip Upload */}
      <div className="p-3">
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
              <p className="mt-0.5 text-[11px] text-zinc-500">MP4, MOV, WebM, JPG, PNG · SHA-256 deduplicated</p>
            </>
          )}
        </div>

        {uploadError && (
          <div className="mt-2 rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
            {uploadError}
          </div>
        )}
      </div>

      {/* Clip Cards */}
      <div className="max-h-[430px] space-y-2 overflow-y-auto px-3 pb-3">
        {clips.length === 0 ? (
          <div className="rounded-lg border border-zinc-800/70 bg-zinc-950/50 p-4 text-center text-xs text-zinc-500">
            No clips loaded yet. Upload raw resort B-roll or load previously analyzed clips from the Cached Library.
          </div>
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
                    {manifest.media_type === "image" && (
                      <span className="absolute top-0.5 right-0.5 rounded bg-sky-500/80 px-1 text-[9px] font-bold text-white shadow-sm tracking-wide">
                        PHOTO
                      </span>
                    )}
                  </div>

                  <div className="min-w-0 flex-1">
                    <div className="flex items-start justify-between gap-1.5">
                      <p className="truncate text-xs font-medium text-zinc-100" title={manifest.filename}>
                        {manifest.filename}
                      </p>
                      <button
                        type="button"
                        onClick={() => onToggleClip(manifest.clip_hash)}
                        title={isSelected ? 'Remove from reel selection' : 'Include in reel selection'}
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
                      <span className="rounded bg-zinc-800/90 px-1.5 py-0.5 text-[10px] font-medium text-zinc-300">
                        {manifest.scene_tag}
                      </span>
                      <span className="rounded bg-zinc-800/90 px-1.5 py-0.5 text-[10px] font-medium text-amber-300">
                        Hook {manifest.hook_score}/10
                      </span>
                    </div>

                    <div className="mt-1.5 flex items-center justify-between gap-2 text-[11px] text-zinc-400">
                      <span className="truncate" title={manifest.mood}>
                        {manifest.camera_motion} · {manifest.mood}
                      </span>
                      <div className="flex shrink-0 items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => onInspectClip(item)}
                          className="inline-flex items-center gap-0.5 text-zinc-300 hover:text-amber-300"
                          title="Inspect manifest or add manual tags"
                        >
                          {status === 'NEEDS ANALYSIS' ? (
                            <Tag className="h-3 w-3" />
                          ) : (
                            <Eye className="h-3 w-3" />
                          )}
                          <span>{status === 'NEEDS ANALYSIS' ? 'Tag' : 'Inspect'}</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => onReanalyzeClip(manifest.clip_hash)}
                          className="text-zinc-400 hover:text-sky-300"
                          title="Re-analyze with active provider"
                        >
                          <RefreshCw className="h-3 w-3" />
                        </button>
                      </div>
                    </div>
                    {manifest.visual_summary ? (
                      <p
                        className="mt-1 line-clamp-2 text-[10px] leading-snug text-zinc-500"
                        title={manifest.visual_summary}
                      >
                        {manifest.visual_summary}
                      </p>
                    ) : null}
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
