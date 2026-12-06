import { useEffect } from 'react';
import { AlertTriangle, CheckCircle2, Clock, Info, X, XCircle } from 'lucide-react';
import type { GeminiUsageReport } from '../types/api';

interface UsageBudgetModalProps {
  open: boolean;
  usage: GeminiUsageReport | undefined;
  isLoading: boolean;
  onClose: () => void;
}

export function UsageBudgetModal({ open, usage, isLoading, onClose }: UsageBudgetModalProps) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  if (!open) return null;

  const today = usage?.today;
  const budget = usage?.budget;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm"
      onClick={onClose}
      role="presentation"
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Gemini API Usage & Local Budget Guard"
        className="max-h-[90vh] w-full max-w-3xl overflow-y-auto rounded-xl border border-zinc-800 bg-zinc-900 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-zinc-800 px-5 py-3.5">
          <div>
            <h3 className="text-sm font-semibold text-zinc-100">Gemini API Usage & Local Budget Guard</h3>
            <p className="text-xs text-zinc-400">
              Daily reset timezone: <span className="font-mono text-zinc-200">{usage?.timezone ?? 'Asia/Kathmandu'}</span>{' '}
              ({usage?.current_local_date ?? '...'})
            </p>
          </div>
          <button
            type="button"
            aria-label="Close Usage Modal"
            onClick={onClose}
            className="rounded p-1 text-zinc-400 hover:bg-zinc-800"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-4 p-5 text-xs">
          {/* Estimate Disclaimer */}
          <div className="flex items-start gap-2 rounded-lg border border-sky-500/30 bg-sky-500/10 p-3 text-sky-200">
            <Info className="mt-0.5 h-4 w-4 shrink-0" />
            <div>
              <div className="font-semibold">Local Estimate Only — Not an Official Google Billing Statement</div>
              <p className="mt-0.5 text-[11px] text-sky-200/80">
                {usage?.disclaimer ??
                  'Local estimate calculated from SDK usage metadata and configurable .env pricing rates.'}
              </p>
            </div>
          </div>

          {isLoading || !usage || !today || !budget ? (
            <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-6 text-center text-zinc-400">
              Loading Gemini usage ledger...
            </div>
          ) : (
            <>
              {/* Budget Warning / Stop Banners */}
              {today.stop_reached && (
                <div className="flex items-start gap-2 rounded-lg border border-rose-500/50 bg-rose-500/15 p-3 text-rose-200">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                  <div>
                    <div className="font-semibold">Daily Stop Threshold Reached (${budget.stop_threshold_usd.toFixed(2)})</div>
                    <p className="mt-0.5 text-[11px]">
                      New paid Gemini requests are blocked by the local budget guard for {usage.current_local_date}.
                      Switch to Offline Template mode or adjust <code>GEMINI_BUDGET_STOP_USD</code> in <code>.env</code>.
                    </p>
                  </div>
                </div>
              )}

              {!today.stop_reached && today.warning_active && (
                <div className="flex items-start gap-2 rounded-lg border border-amber-500/50 bg-amber-500/15 p-3 text-amber-200">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                  <div>
                    <div className="font-semibold">
                      Approaching Daily Budget (${budget.warning_threshold_usd.toFixed(2)} warning)
                    </div>
                    <p className="mt-0.5 text-[11px]">
                      Estimated spend today is approaching your ${budget.daily_budget_usd.toFixed(2)} daily allowance.
                    </p>
                  </div>
                </div>
              )}

              {/* Today's Summary Cards */}
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-3">
                  <div className="text-[10px] uppercase tracking-wider text-zinc-500">Today&apos;s Requests</div>
                  <div className="mt-1 text-base font-semibold text-zinc-100">{today.request_count}</div>
                  <div className="text-[11px] text-zinc-400">
                    {today.success_count} ok · {today.failure_count} failed
                  </div>
                </div>
                <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-3">
                  <div className="text-[10px] uppercase tracking-wider text-zinc-500">Input / Output Tokens</div>
                  <div className="mt-1 text-sm font-semibold font-mono text-zinc-100">
                    {today.input_tokens.toLocaleString()} / {today.output_tokens.toLocaleString()}
                  </div>
                  <div className="text-[11px] text-zinc-400">Total {today.total_tokens.toLocaleString()}</div>
                </div>
                <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-3">
                  <div className="text-[10px] uppercase tracking-wider text-zinc-500">Estimated Spend (Today)</div>
                  <div className="mt-1 text-base font-semibold font-mono text-amber-300">
                    {today.estimated_cost_usd !== null ? `~$${today.estimated_cost_usd.toFixed(4)}` : 'Unavailable'}
                  </div>
                  <div className="text-[11px] text-zinc-400">{today.estimation_status}</div>
                </div>
                <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-3">
                  <div className="text-[10px] uppercase tracking-wider text-zinc-500">Daily Allowance</div>
                  <div className="mt-1 text-base font-semibold font-mono text-zinc-100">
                    ${budget.daily_budget_usd.toFixed(2)}
                  </div>
                  <div className="text-[11px] text-zinc-400">
                    Warn ${budget.warning_threshold_usd.toFixed(2)} · Stop ${budget.stop_threshold_usd.toFixed(2)}
                  </div>
                </div>
              </div>

              {/* Limitation / Pricing Note */}
              <div className="rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-[11px] text-zinc-300">
                <span className="font-semibold text-zinc-100">Estimation Status: </span>
                {today.estimation_note}
              </div>

              {/* Historical Daily Rollups */}
              <div>
                <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-zinc-300">
                  Daily History ({usage.timezone})
                </h4>
                {usage.history.length === 0 ? (
                  <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-3 text-zinc-500">
                    No Gemini requests recorded yet.
                  </div>
                ) : (
                  <div className="overflow-x-auto rounded-lg border border-zinc-800 bg-zinc-950">
                    <table className="w-full text-left text-[11px]">
                      <thead className="border-b border-zinc-800 text-zinc-400">
                        <tr>
                          <th className="px-3 py-2">Local Date</th>
                          <th className="px-3 py-2">Requests</th>
                          <th className="px-3 py-2">Tokens (In / Out)</th>
                          <th className="px-3 py-2">Est. Spend</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-zinc-800/70">
                        {usage.history.map((day) => (
                          <tr key={day.local_date}>
                            <td className="px-3 py-2 font-mono text-zinc-200">{day.local_date}</td>
                            <td className="px-3 py-2 text-zinc-300">
                              {day.request_count} ({day.success_count} ok / {day.failure_count} err)
                            </td>
                            <td className="px-3 py-2 font-mono text-zinc-300">
                              {day.input_tokens.toLocaleString()} / {day.output_tokens.toLocaleString()}
                            </td>
                            <td className="px-3 py-2 font-mono text-amber-300">
                              {day.estimated_cost_usd !== null
                                ? `~$${day.estimated_cost_usd.toFixed(4)}`
                                : day.estimation_status}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              {/* Recent Requests */}
              <div>
                <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-zinc-300">
                  Recent Gemini Requests ({usage.recent_requests.length})
                </h4>
                <div className="max-h-56 space-y-1.5 overflow-y-auto">
                  {usage.recent_requests.map((req) => (
                    <div
                      key={req.request_id}
                      className="flex items-start justify-between gap-3 rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-[11px]"
                    >
                      <div className="min-w-0 space-y-0.5">
                        <div className="flex items-center gap-1.5">
                          {req.success ? (
                            <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
                          ) : (
                            <XCircle className="h-3.5 w-3.5 shrink-0 text-rose-400" />
                          )}
                          <span className="font-semibold text-zinc-200">{req.request_type}</span>
                          <span className="font-mono text-zinc-400">{req.model}</span>
                        </div>
                        <div className="flex items-center gap-2 text-zinc-500">
                          <Clock className="h-3 w-3" />
                          <span>{new Date(req.timestamp_utc).toLocaleString()}</span>
                          {req.asset_hashes.length > 0 && (
                            <span className="font-mono">
                              assets: {req.asset_hashes.map((h) => h.slice(0, 8)).join(', ')}
                            </span>
                          )}
                        </div>
                        {req.error_message && <div className="text-rose-300">{req.error_message}</div>}
                      </div>
                      <div className="shrink-0 text-right font-mono text-zinc-300">
                        <div>
                          {req.input_tokens ?? '?'} / {req.output_tokens ?? '?'} tok
                        </div>
                        <div className="text-amber-300">
                          {req.estimated_cost_usd !== null ? `~$${req.estimated_cost_usd.toFixed(5)}` : 'no rate'}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
