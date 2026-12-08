import { useEffect } from 'react';
import { X } from 'lucide-react';
import type { HealthResponse, SettingsResponse } from '../types/api';

interface SettingsModalProps {
  open: boolean;
  settings: SettingsResponse | undefined;
  health: HealthResponse | undefined;
  onClose: () => void;
}

export function SettingsModal({ open, settings, health, onClose }: SettingsModalProps) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm"
      onClick={onClose}
      role="presentation"
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Studio Diagnostics & Configuration"
        className="w-full max-w-lg rounded-xl border border-zinc-800 bg-zinc-900 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-zinc-800 px-5 py-3.5">
          <h3 className="text-sm font-semibold text-zinc-100">Studio Diagnostics & Configuration</h3>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close settings"
            className="rounded p-1 text-zinc-400 hover:bg-zinc-800"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-4 p-5 text-xs">
          <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-3 space-y-1.5">
            <div className="font-semibold text-zinc-200">Active Provider Status</div>
            {health &&
              (['gemini', 'ollama', 'offline_template'] as const).map((id) => {
                const p = health.providers[id];
                return (
                  <div key={id} className="flex items-start justify-between gap-3 border-t border-zinc-800/70 pt-1.5">
                    <span className="font-mono text-zinc-300">{id}</span>
                    <span className={p?.available ? 'text-right text-emerald-300' : 'text-right text-rose-300'}>
                      {p?.message ?? 'Unavailable'}
                    </span>
                  </div>
                );
              })}
          </div>

          <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-3 space-y-1.5">
            <div className="font-semibold text-zinc-200">Media & Budget Environment</div>
            <div className="flex justify-between text-zinc-400">
              <span>FFmpeg / FFprobe / drawtext</span>
              <span className="text-zinc-200">
                {health?.ffmpeg_available ? 'Yes' : 'No'} / {health?.ffprobe_available ? 'Yes' : 'No'} /{' '}
                {health?.drawtext_available ? 'Yes' : 'No'}
              </span>
            </div>
            <div className="flex justify-between text-zinc-400">
              <span>Output Spec</span>
              <span className="font-mono text-zinc-200">
                {settings?.output_width ?? 1080}×{settings?.output_height ?? 1920} @ {settings?.output_fps ?? 30}fps
              </span>
            </div>
            <div className="flex justify-between text-zinc-400">
              <span>Daily Gemini Budget (Warning / Stop)</span>
              <span className="font-mono text-zinc-200">
                ${(settings?.gemini_daily_budget_usd ?? 25).toFixed(2)} ($
                {(settings?.gemini_budget_warning_usd ?? 20).toFixed(2)} / $
                {(settings?.gemini_budget_stop_usd ?? 25).toFixed(2)})
              </span>
            </div>
            <div className="flex justify-between text-zinc-400">
              <span>Local Reset Timezone</span>
              <span className="font-mono text-zinc-200">{settings?.app_timezone ?? 'Asia/Kathmandu'}</span>
            </div>
            <div className="flex justify-between text-zinc-400">
              <span>Cache Schema / Analysis Version</span>
              <span className="font-mono text-zinc-200">
                v{settings?.cache_schema_version ?? 1} / v{settings?.analysis_version ?? 1}
              </span>
            </div>
          </div>

          {health && health.warnings.length > 0 && (
            <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-amber-200">
              {health.warnings.map((w, i) => (
                <p key={i}>{w}</p>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
