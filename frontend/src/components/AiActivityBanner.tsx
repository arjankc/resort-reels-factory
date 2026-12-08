import { useEffect, useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Loader2, Sparkles, X } from 'lucide-react';
import { api } from '../api/client';
import type { AiActivitySnapshot, AiCallSummary } from '../types/api';

interface AiActivityBannerProps {
  /** Keep polling while a known AI mutation is in flight (analyze / generate). */
  active?: boolean;
  /** Last completed call summary from the mutation response (tokens / cost). */
  lastSummary?: AiCallSummary | null;
  onDismissSummary?: () => void;
}

function formatTokens(snap: Pick<AiActivitySnapshot, 'input_tokens' | 'output_tokens' | 'total_tokens'>) {
  if (snap.total_tokens != null) return `${snap.total_tokens.toLocaleString()} tokens`;
  const parts: string[] = [];
  if (snap.input_tokens != null) parts.push(`${snap.input_tokens.toLocaleString()} in`);
  if (snap.output_tokens != null) parts.push(`${snap.output_tokens.toLocaleString()} out`);
  return parts.length ? parts.join(' · ') : null;
}

function formatCost(usd: number | null | undefined) {
  if (usd == null) return null;
  return `~$${usd.toFixed(4)}`;
}

function formatDuration(ms: number | null | undefined) {
  if (ms == null) return null;
  if (ms < 1000) return `${ms}ms`;
  return `${(ms / 1000).toFixed(1)}s`;
}

function kindLabel(kind: string) {
  if (kind === 'clip_analysis') return 'Clip analysis';
  if (kind === 'edl_generation') return 'Edit plan';
  if (kind === 'file_upload') return 'Upload';
  return 'AI';
}

function metaLine(snap: AiActivitySnapshot | AiCallSummary) {
  const bits = [
    snap.provider,
    snap.model,
    formatTokens(snap),
    formatCost(snap.estimated_cost_usd),
    formatDuration(snap.duration_ms),
  ].filter(Boolean);
  return bits.join(' · ');
}

export function AiActivityBanner({ active = false, lastSummary = null, onDismissSummary }: AiActivityBannerProps) {
  const [heldRecent, setHeldRecent] = useState<AiActivitySnapshot | null>(null);

  const activityQuery = useQuery({
    queryKey: ['ai-activity'],
    queryFn: api.getAiActivity,
    refetchInterval: (query) => {
      if (query.state.data?.current?.status === 'running' || active) return 450;
      // Light idle poll so Library analyze / other views surface without an explicit active flag
      return 2000;
    },
    enabled: true,
    staleTime: 0,
  });

  const current = activityQuery.data?.current ?? null;

  useEffect(() => {
    if (active) {
      void activityQuery.refetch();
    }
  }, [active]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!current && activityQuery.data?.recent?.[0]) {
      const latest = activityQuery.data.recent[0];
      // Hold completed/failed briefly after current clears
      if (latest.status === 'completed' || latest.status === 'failed') {
        setHeldRecent(latest);
        const t = window.setTimeout(() => setHeldRecent(null), 8000);
        return () => window.clearTimeout(t);
      }
    }
    if (current) setHeldRecent(null);
  }, [current, activityQuery.data?.recent]);

  const display = useMemo(() => {
    if (current) return current;
    if (heldRecent) return heldRecent;
    return null;
  }, [current, heldRecent]);

  const showSummary = !display && lastSummary;
  if (!display && !showSummary) return null;

  if (showSummary && lastSummary) {
    return (
      <div className="border-b border-emerald-500/25 bg-emerald-950/40 px-4 py-2 text-sm text-emerald-100">
        <div className="mx-auto flex max-w-[1680px] items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2 font-medium">
              <Sparkles className="h-4 w-4 shrink-0 text-emerald-400" />
              <span>{kindLabel(lastSummary.kind)} complete</span>
            </div>
            <p className="mt-0.5 truncate text-emerald-100/90">{lastSummary.message || 'Done'}</p>
            <p className="mt-0.5 font-mono text-xs text-emerald-200/70">{metaLine(lastSummary)}</p>
          </div>
          {onDismissSummary && (
            <button
              type="button"
              className="rounded p-1 text-emerald-200/70 hover:bg-emerald-900/50 hover:text-emerald-50"
              onClick={onDismissSummary}
              aria-label="Dismiss AI summary"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>
    );
  }

  if (!display) return null;

  const running = display.status === 'running';
  const failed = display.status === 'failed';
  const completed = display.status === 'completed';
  // Prefer mutation summary copy when it is a clearer completion line than mid-flight poll text
  const bodyMessage =
    completed && lastSummary?.message && /^(Generating|Analyzing)\b/i.test(display.message)
      ? lastSummary.message
      : display.message;
  const tone = failed
    ? 'border-rose-500/30 bg-rose-950/50 text-rose-100'
    : running
      ? 'border-amber-500/25 bg-amber-950/40 text-amber-50'
      : 'border-emerald-500/25 bg-emerald-950/40 text-emerald-100';

  return (
    <div className={`border-b px-4 py-2 text-sm ${tone}`}>
      <div className="mx-auto flex max-w-[1680px] flex-col gap-1.5">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2 font-medium">
              {running ? (
                <Loader2 className="h-4 w-4 shrink-0 animate-spin text-amber-300" />
              ) : (
                <Sparkles className={`h-4 w-4 shrink-0 ${failed ? 'text-rose-300' : 'text-emerald-400'}`} />
              )}
              <span>
                {kindLabel(display.kind)}
                {completed ? ' complete' : failed ? ' failed' : ''}
                {display.asset_label ? ` · ${display.asset_label}` : ''}
              </span>
              <span className="rounded bg-black/25 px-1.5 py-0.5 font-mono text-[11px] uppercase tracking-wide opacity-80">
                {display.phase}
              </span>
            </div>
            <p className="mt-0.5 truncate opacity-95">{bodyMessage}</p>
            <p className="mt-0.5 font-mono text-xs opacity-70">{metaLine(display)}</p>
            {display.error && <p className="mt-1 text-xs text-rose-200">{display.error}</p>}
          </div>
          {!running && (
            <button
              type="button"
              className="rounded p-1 opacity-70 hover:bg-black/20 hover:opacity-100"
              onClick={() => {
                setHeldRecent(null);
                onDismissSummary?.();
              }}
              aria-label="Dismiss AI activity"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>
        {running && (
          <div className="h-1 overflow-hidden rounded-full bg-black/30">
            <div
              className="h-full rounded-full bg-amber-400/80 transition-[width] duration-300"
              style={{ width: `${Math.max(4, Math.min(100, display.progress_pct))}%` }}
            />
          </div>
        )}
      </div>
    </div>
  );
}
