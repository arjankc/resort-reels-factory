import { useMemo, useRef } from 'react';
import { Activity, Loader2, Music, Upload, Zap } from 'lucide-react';
import type { AudioBeatMap, MediaAssetListItem } from '../types/api';

export type LibraryAudioTrack = {
  beat_map: AudioBeatMap;
  asset_url: string;
};

interface AudioWorkspaceProps {
  audio: AudioBeatMap | null;
  audioUrl: string | null;
  audioCacheHit: boolean;
  isUploading: boolean;
  isSelectingTrack?: boolean;
  uploadError: string | null;
  libraryTracks?: LibraryAudioTrack[];
  mediaAudioAssets?: MediaAssetListItem[];
  onUploadAudio: (file: File) => void;
  onSelectLibraryTrack?: (beatMap: AudioBeatMap, assetUrl: string) => void;
  onSelectMediaAudio?: (assetId: string) => void;
}

type TrackOption =
  | { kind: 'cached'; key: string; label: string; beat_map: AudioBeatMap; asset_url: string }
  | { kind: 'media'; key: string; label: string; asset_id: string };

export function AudioWorkspace({
  audio,
  audioUrl,
  audioCacheHit,
  isUploading,
  isSelectingTrack = false,
  uploadError,
  libraryTracks = [],
  mediaAudioAssets = [],
  onUploadAudio,
  onSelectLibraryTrack,
  onSelectMediaAudio,
}: AudioWorkspaceProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const busy = isUploading || isSelectingTrack;

  const trackOptions = useMemo(() => {
    const options: TrackOption[] = [];
    const seenHashes = new Set<string>();

    for (const track of libraryTracks) {
      const hash = track.beat_map.audio_hash;
      if (seenHashes.has(hash)) continue;
      seenHashes.add(hash);
      const bpm = track.beat_map.bpm ? `${Math.round(track.beat_map.bpm)} BPM` : 'No BPM';
      options.push({
        kind: 'cached',
        key: `cache:${hash}`,
        label: `${track.beat_map.filename} · ${track.beat_map.duration_sec.toFixed(1)}s · ${bpm}`,
        beat_map: track.beat_map,
        asset_url: track.asset_url,
      });
    }

    if (audio && audioUrl && !seenHashes.has(audio.audio_hash)) {
      seenHashes.add(audio.audio_hash);
      const bpm = audio.bpm ? `${Math.round(audio.bpm)} BPM` : 'No BPM';
      options.push({
        kind: 'cached',
        key: `cache:${audio.audio_hash}`,
        label: `${audio.filename} · ${audio.duration_sec.toFixed(1)}s · ${bpm}`,
        beat_map: audio,
        asset_url: audioUrl,
      });
    }

    for (const asset of mediaAudioAssets) {
      if (!asset.available) continue;
      if (seenHashes.has(asset.sha256) || seenHashes.has(asset.asset_id)) continue;
      seenHashes.add(asset.sha256);
      const dur = asset.duration_sec != null ? `${asset.duration_sec.toFixed(1)}s` : 'audio';
      const bpm = asset.bpm ? `${Math.round(asset.bpm)} BPM` : null;
      options.push({
        kind: 'media',
        key: `media:${asset.asset_id}`,
        label: [asset.filename, dur, bpm].filter(Boolean).join(' · '),
        asset_id: asset.asset_id,
      });
    }

    return options.sort((a, b) => a.label.localeCompare(b.label));
  }, [libraryTracks, mediaAudioAssets, audio, audioUrl]);

  const selectedKey = audio ? `cache:${audio.audio_hash}` : '';

  const handleSelectTrack = (key: string) => {
    if (!key || busy) return;
    const option = trackOptions.find((t) => t.key === key);
    if (!option) return;
    if (option.kind === 'cached') {
      onSelectLibraryTrack?.(option.beat_map, option.asset_url);
      return;
    }
    onSelectMediaAudio?.(option.asset_id);
  };

  const canSelect = Boolean(onSelectLibraryTrack || onSelectMediaAudio) && trackOptions.length > 0;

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
          disabled={busy}
          className="inline-flex items-center gap-1 rounded-md border border-zinc-700/80 bg-zinc-800/80 px-2 py-1 text-[11px] font-medium text-zinc-200 transition hover:bg-zinc-700 disabled:opacity-50"
        >
          <Upload className="h-3 w-3" />
          {audio ? 'Replace Track' : 'Upload Audio'}
        </button>
        <input
          ref={inputRef}
          type="file"
          accept="audio/*,video/mp4,video/quicktime,.mp3,.wav,.m4a,.aac,.ogg,.flac,.mp4,.mov"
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
        {canSelect && (
          <div>
            <label
              htmlFor="studio-library-track"
              className="mb-1 block text-[10px] font-semibold uppercase tracking-wider text-zinc-500"
            >
              Library tracks ({trackOptions.length})
            </label>
            <select
              id="studio-library-track"
              value={selectedKey}
              onChange={(e) => handleSelectTrack(e.target.value)}
              disabled={busy}
              className="w-full truncate rounded-lg border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 text-xs text-zinc-200"
            >
              {!audio && <option value="">Select a library track…</option>}
              {trackOptions.map((track) => (
                <option key={track.key} value={track.key}>
                  {track.label}
                </option>
              ))}
            </select>
          </div>
        )}

        {(isUploading || isSelectingTrack) && (
          <div className="flex items-center gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
            <Loader2 className="h-4 w-4 animate-spin" />
            {isSelectingTrack
              ? 'Loading library track into studio…'
              : 'Computing BPM, beats, cut boundaries & drop timestamp...'}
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
            <p className="text-xs font-medium text-zinc-200">
              {trackOptions.length > 0
                ? 'Pick a library track above, or upload a new one'
                : 'Upload a music track (MP3, WAV, M4A, MP4)'}
            </p>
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
