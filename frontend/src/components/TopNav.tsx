import {
  Activity,
  AlertTriangle,
  Clapperboard,
  Database,
  Film,
  History,
  LayoutTemplate,
  Settings,
  Sparkles,
  Wifi,
  WifiOff,
} from 'lucide-react';
import type { ActiveProviderId, AppView, HealthResponse, ProviderId, UsageAndCacheStats } from '../types/api';

interface TopNavProps {
  health: HealthResponse | undefined;
  activeProvider: ProviderId;
  stats: UsageAndCacheStats | undefined;
  activeView: AppView;
  isSwitchingProvider: boolean;
  onSwitchProvider: (provider: ProviderId) => void;
  onChangeView: (view: AppView) => void;
  onOpenUsage: () => void;
}

const PROVIDER_LABELS: Record<ActiveProviderId, string> = {
  gemini: 'Gemini API',
  ollama: 'Ollama (Colab/Local)',
  offline_template: 'Offline Template',
};

const NAV: { id: AppView; label: string; icon: typeof Clapperboard }[] = [
  { id: 'studio', label: 'Studio', icon: Clapperboard },
  { id: 'media-library', label: 'Media Library', icon: Film },
  { id: 'reference-reels', label: 'Reference Reels', icon: Film },
  { id: 'templates', label: 'Templates', icon: LayoutTemplate },
  { id: 'render-history', label: 'Render History', icon: History },
  { id: 'settings', label: 'Settings', icon: Settings },
];

function asActiveProvider(provider: ProviderId): ActiveProviderId {
  if (provider === 'ollama' || provider === 'offline_template' || provider === 'gemini') {
    return provider;
  }
  return 'gemini';
}

export function TopNav({
  health,
  activeProvider,
  stats,
  activeView,
  isSwitchingProvider,
  onSwitchProvider,
  onChangeView,
  onOpenUsage,
}: TopNavProps) {
  const healthReady = Boolean(health);
  const effectiveProvider = asActiveProvider(activeProvider);
  const providerStatus = health?.providers?.[effectiveProvider];
  const isAvailable = providerStatus?.available ?? false;
  const usageToday = health?.gemini_usage_today;
  const budgetAlert = usageToday?.stop_reached || usageToday?.warning_active;

  const statusLabel = !healthReady
    ? 'Connecting…'
    : effectiveProvider === 'offline_template'
      ? 'Offline Ready'
      : isAvailable
        ? effectiveProvider === 'ollama'
          ? 'Ollama Ready'
          : 'Connected'
        : effectiveProvider === 'gemini' && usageToday?.stop_reached
          ? 'Budget Stop'
          : 'Unavailable';

  const statusToneClass = !healthReady
    ? 'bg-zinc-800 text-zinc-300'
    : effectiveProvider === 'offline_template'
      ? 'bg-zinc-800 text-zinc-200'
      : isAvailable
        ? 'bg-emerald-500/15 text-emerald-300'
        : 'bg-rose-500/15 text-rose-300';

  return (
    <header className="sticky top-0 z-30 border-b border-zinc-800/90 bg-zinc-950/95 backdrop-blur-md">
      <div className="mx-auto flex max-w-[1680px] flex-wrap items-center justify-between gap-3 px-4 py-3">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-amber-500/30 bg-amber-500/10 text-amber-400">
            <Clapperboard className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-sm font-semibold tracking-tight text-zinc-100">Resort Reels Factory</h1>
            <p className="text-xs text-zinc-400">Local-First Hospitality Video Studio</p>
          </div>
        </div>

        <nav className="order-3 flex w-full flex-wrap gap-1 md:order-none md:w-auto" aria-label="Main">
          {NAV.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              onClick={() => onChangeView(id)}
              className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium transition ${
                activeView === id
                  ? 'bg-amber-500/15 text-amber-200 ring-1 ring-amber-500/35'
                  : 'text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200'
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {label}
            </button>
          ))}
        </nav>

        <div className="hidden flex-wrap items-center gap-2 xl:flex">
          {stats ? (
            <>
              <div className="flex items-center gap-1.5 rounded-md border border-zinc-800 bg-zinc-900/90 px-2.5 py-1 text-xs text-zinc-300">
                <Database className="h-3.5 w-3.5 text-emerald-400" />
                <span className="font-medium text-zinc-100">{stats.cached_clips}</span>
                <span className="text-zinc-400">Clips Cached</span>
              </div>
              <div className="flex items-center gap-1.5 rounded-md border border-zinc-800 bg-zinc-900/90 px-2.5 py-1 text-xs text-zinc-300">
                <span className="font-medium text-zinc-100">{stats.cached_audio}</span>
                <span className="text-zinc-400">Audio Cached</span>
              </div>
              <div className="flex items-center gap-1.5 rounded-md border border-zinc-800 bg-zinc-900/90 px-2.5 py-1 text-xs text-zinc-300">
                <Sparkles className="h-3.5 w-3.5 text-amber-400" />
                <span className="font-medium text-zinc-100">{stats.cache_hits}</span>
                <span className="text-zinc-400">Cache Hits</span>
              </div>
            </>
          ) : (
            <div className="rounded-md border border-zinc-800 bg-zinc-900/90 px-2.5 py-1 text-xs text-zinc-500">
              Loading cache stats…
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-2 rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-1.5">
            <label htmlFor="provider-select" className="text-xs font-medium text-zinc-400">
              AI Provider
            </label>
            <select
              id="provider-select"
              aria-label="Active AI Provider"
              value={effectiveProvider}
              disabled={isSwitchingProvider || !healthReady}
              onChange={(e) => onSwitchProvider(e.target.value as ProviderId)}
              className="rounded bg-zinc-950 px-2 py-1 text-xs font-medium text-zinc-100 outline-none ring-1 ring-zinc-700 focus:ring-amber-500 disabled:opacity-60"
            >
              <option value="gemini">{PROVIDER_LABELS.gemini}</option>
              <option value="ollama">{PROVIDER_LABELS.ollama}</option>
              <option value="offline_template">{PROVIDER_LABELS.offline_template}</option>
            </select>

            <span
              title={providerStatus?.message ?? 'Checking provider status…'}
              className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-[11px] font-medium ${statusToneClass}`}
            >
              {!healthReady ? (
                <Wifi className="h-3 w-3 animate-pulse" />
              ) : effectiveProvider === 'offline_template' ? (
                <WifiOff className="h-3 w-3" />
              ) : (
                <Wifi className="h-3 w-3" />
              )}
              {statusLabel}
            </span>
          </div>

          <button
            type="button"
            onClick={onOpenUsage}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
              usageToday?.stop_reached
                ? 'border-rose-500/50 bg-rose-500/15 text-rose-200 hover:bg-rose-500/25'
                : budgetAlert
                  ? 'border-amber-500/50 bg-amber-500/15 text-amber-200 hover:bg-amber-500/25'
                  : 'border-zinc-800 bg-zinc-900 text-zinc-200 hover:border-zinc-700 hover:bg-zinc-800'
            }`}
          >
            {budgetAlert ? <AlertTriangle className="h-3.5 w-3.5" /> : <Activity className="h-3.5 w-3.5 text-sky-400" />}
            <span>
              {effectiveProvider === 'gemini'
                ? usageToday?.estimated_cost_usd !== null && usageToday?.estimated_cost_usd !== undefined
                  ? `Usage (~$${usageToday.estimated_cost_usd.toFixed(2)})`
                  : `Usage (${usageToday?.request_count ?? 0} req)`
                : effectiveProvider === 'ollama'
                  ? `Ollama (${stats?.ollama_requests ?? 0})`
                  : 'Offline (0 LLM)'}
            </span>
          </button>
        </div>
      </div>
    </header>
  );
}