import { Loader2 } from 'lucide-react';
import type { LibraryScanJob } from '../../types/api';

interface ScanProgressProps {
  job: LibraryScanJob | null | undefined;
  onDismiss?: () => void;
}

const STATUS_LABEL: Record<LibraryScanJob['status'], string> = {
  queued: 'Queued',
  running: 'Scanning',
  completed: 'Scan complete',
  failed: 'Scan failed',
  cancelled: 'Cancelled',
};

export function ScanProgress({ job, onDismiss }: ScanProgressProps) {
  if (!job) return null;

  const isActive = job.status === 'queued' || job.status === 'running';
  const tone =
    job.status === 'failed'
      ? 'border-rose-500/40 bg-rose-500/10'
      : job.status === 'completed'
        ? 'border-emerald-500/40 bg-emerald-500/10'
        : 'border-amber-500/40 bg-amber-500/10';

  return (
    <div className={`rounded-lg border px-3 py-2.5 text-xs ${tone}`}>
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 font-medium text-zinc-100">
          {isActive && <Loader2 className="h-3.5 w-3.5 animate-spin text-amber-400" />}
          <span>{STATUS_LABEL[job.status]}</span>
          {job.source_id ? (
            <span className="font-normal text-zinc-400">· source {job.source_id.slice(0, 8)}…</span>
          ) : (
            <span className="font-normal text-zinc-400">· all sources</span>
          )}
        </div>
        {!isActive && onDismiss && (
          <button type="button" onClick={onDismiss} className="text-zinc-400 hover:text-zinc-200">
            Dismiss
          </button>
        )}
      </div>
      {job.message && <p className="mt-1 text-zinc-300">{job.message}</p>}
      {isActive && (
        <div className="mt-2">
          <div className="mb-1 flex justify-between text-[11px] text-zinc-400">
            <span>
              {job.processed}/{job.total_candidates || '…'} files
            </span>
            <span>{job.progress_pct.toFixed(0)}%</span>
          </div>
          <div className="h-1.5 overflow-hidden rounded-full bg-zinc-800">
            <div
              className="h-full rounded-full bg-amber-500 transition-all"
              style={{ width: `${Math.min(100, job.progress_pct)}%` }}
            />
          </div>
          {job.current_filename && (
            <p className="mt-1 truncate text-[10px] text-zinc-500">{job.current_filename}</p>
          )}
        </div>
      )}
      {job.error_summary.length > 0 && (
        <ul className="mt-2 list-disc pl-4 text-[11px] text-rose-200">
          {job.error_summary.slice(0, 3).map((e) => (
            <li key={e}>{e}</li>
          ))}
        </ul>
      )}
    </div>
  );
}