import { useRef } from 'react';
import { Activity, Loader2, Music, Upload, Zap } from 'lucide-react';
import type { AudioBeatMap } from '../types/api';

interface AudioWorkspaceProps {
  audio: AudioBeatMap | null;
  audioUrl: string | null;
  audioCacheHit: boolean;
  isUploading: boolean;
  uploadError: string | null;
  onUploadAudio: (file: File) => void;
}

export function AudioWorkspace({
  audio,
  audioUrl,
  audioCacheHit,
  isUploading,
  uploadError,
  onUploadAudio,
}: AudioWorkspaceProps) {
  const inputRef = useRef<HTMLInputElement>(null);

  return (
    <section className="flex flex-col rounded-xl border border-zinc-800/90 bg-zinc-900/60">
      <div className="flex items-center justify-between border-b border-zinc-800/80 px-4 py-3">
        <div className="flex items-center gap-2">
          <Music className="h-4 w-4 text-amber-400" />
          <h2 className="text-sm font-semibold text-zinc-100">Music & Beat Map</h2>
        </div>
        <button
          type="button"
          onClick={() => inputRef.current?.click()}
          disabled={isUploading}
          className="inline-flex items-center gap-1 rounded-md border border-zinc-700/80 bg-zinc-800/80 px-2 py-1 text-[11px] font-medium text-zinc-200 transition hover:bg-zinc-700 disabled:opacity-50"
        >
          <Upload className="h-3 w-3" />
          {audio ? 'Replace Track' : 'Upload Audio'}
        </button>
        <input
          ref={inputRef}
          type="file"
          accept="audio/*,.mp3,.wav,.m4a,.aac,.ogg,.flac"
          className="hidden"
          aria-label="Upload audio track"
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) onUploadAudio(file);
            e.target.value = '';
          }}
        />
      </div>

      <div className="space-y-3 p-3">
        {isUploading && (
          <div className="flex items-center gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
            <Loader2 className="h-4 w-4 animate-spin" />
            Computing BPM, beats, cut boundaries & drop timestamp...
          </div>
        )}

        {uploadError && (
          <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
            {uploadError}
          </div>
        )}

        {!audio ? (
          <button
            type="button"
            onClick={() => inputRef.current?.click()}
            className="flex w-full flex-col items-center justify-center rounded-lg border border-dashed border-zinc-700 bg-zinc-950/60 px-3 py-5 text-center transition hover:border-zinc-600"
          >
            <Activity className="mb-1.5 h-5 w-5 text-zinc-400" />
            <p className="text-xs font-medium text-zinc-200">Upload a music track (MP3, WAV, M4A)</p>
            <p className="mt-0.5 text-[11px] text-zinc-500">Local librosa beat detection works in all modes</p>
          </button>
        ) : (
          <div className="space-y-2.5">
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <div className="flex min-w-0 items-center gap-1.5">
                  <p className="truncate text-xs font-semibold text-zinc-100" title={audio.filename}>
                    {audio.filename}
                  </p>
                  {/\.(mp4|mov|mkv|webm)$/i.test(audio.filename) && (
                    <span
                      className="shrink-0 rounded border border-amber-500/30 bg-amber-500/10 px-1.5 py-0.5 text-[10px] font-semibold text-amber-200"
                      title="Video container used as a music bed"
                    >
                      Audio
                    </span>
                  )}
                </div>
                <p className="text-[11px] text-zinc-400">
                  {audio.duration_sec.toFixed(1)}s · {audio.mood} ({audio.energy_profile})
                </p>
              </div>
              <span
                className={`shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-semibold ${
                  audioCacheHit
                    ? 'border-emerald-500/30 bg-emerald-500/15 text-emerald-300'
                    : 'border-sky-500/30 bg-sky-500/15 text-sky-300'
                }`}
              >
                {audioCacheHit ? 'CACHE HIT' : 'ANALYZED'}
              </span>
            </div>

            {/* Key Acoustic Metrics */}
            <div className="grid grid-cols-3 gap-2 text-center">
              <div className="rounded-md border border-zinc-800 bg-zinc-950/80 px-2 py-1.5">
                <div className="text-[10px] uppercase tracking-wider text-zinc-500">Tempo</div>
                <div className="text-xs font-semibold text-zinc-100">
                  {audio.bpm ? `${Math.round(audio.bpm)} BPM` : 'N/A'}
                </div>
              </div>
              <div className="rounded-md border border-zinc-800 bg-zinc-950/80 px-2 py-1.5">
                <div className="text-[10px] uppercase tracking-wider text-zinc-500">Cut Points</div>
                <div className="text-xs font-semibold text-amber-300">{audio.cut_timestamps.length}</div>
              </div>
              <div className="rounded-md border border-zinc-800 bg-zinc-950/80 px-2 py-1.5">
                <div className="text-[10px] uppercase tracking-wider text-zinc-500">Drop</div>
                <div className="inline-flex items-center gap-0.5 text-xs font-semibold text-emerald-300">
                  {audio.drop_timestamp !== null ? (
                    <>
                      <Zap className="h-3 w-3" />
                      {audio.drop_timestamp.toFixed(1)}s
                    </>
                  ) : (
                    'None'
                  )}
                </div>
              </div>
            </div>

            {/* Beat & Cut Visualization Bar */}
            <div className="rounded-md border border-zinc-800 bg-zinc-950 p-2">
              <div className="mb-1 flex items-center justify-between text-[10px] text-zinc-500">
                <span>Beat & Cut Markers (0s – {audio.duration_sec.toFixed(0)}s)</span>
                <span>{audio.beat_timestamps.length} beats</span>
              </div>
              <div className="relative h-7 w-full overflow-hidden rounded bg-zinc-900">
                {audio.beat_timestamps.map((b, idx) => (
                  <div
                    key={`b-${idx}`}
                    style={{ left: `${Math.min(99.5, (b / audio.duration_sec) * 100)}%` }}
                    className="absolute bottom-0 top-3 w-px bg-zinc-600/70"
                  />
                ))}
                {audio.cut_timestamps.map((c, idx) => (
                  <div
                    key={`c-${idx}`}
                    style={{ left: `${Math.min(99.5, (c / audio.duration_sec) * 100)}%` }}
                    title={`Suggested cut @ ${c.toFixed(2)}s`}
                    className="absolute bottom-0 top-1 w-0.5 bg-amber-400/90"
                  />
                ))}
                {audio.drop_timestamp !== null && (
                  <div
                    style={{ left: `${Math.min(99, (audio.drop_timestamp / audio.duration_sec) * 100)}%` }}
                    title={`Detected energy drop @ ${audio.drop_timestamp.toFixed(2)}s`}
                    className="absolute bottom-0 top-0 w-1 bg-emerald-400"
                  />
                )}
              </div>
            </div>

            {audioUrl && (
              <audio controls src={audioUrl} className="h-8 w-full" preload="metadata" />
            )}

            {audio.warnings.length > 0 && (
              <div className="rounded border border-amber-500/30 bg-amber-500/10 px-2.5 py-1.5 text-[11px] text-amber-200">
                {audio.warnings.join(' ')}
              </div>
            )}
          </div>
        )}
      </div>
    </section>
  );
}
