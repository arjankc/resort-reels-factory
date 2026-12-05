import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Check,
  Copy,
  Download,
  Film,
  Loader2,
  Pause,
  Play,
  RotateCcw,
  Smartphone,
} from 'lucide-react';
import type { ClipItem, EditDecisionList, RenderJobRecord } from '../types/api';
import { validateEdlSegments } from '../utils/edl';

interface PreviewPanelProps {
  edl: EditDecisionList | null;
  clips: ClipItem[];
  audioUrl: string | null;
  renderJob: RenderJobRecord | null;
  isStartingRender: boolean;
  renderError: string | null;
  renderingAvailable: boolean;
  onStartRender: () => void;
  onUpdateEdl: (next: EditDecisionList) => void;
}

export function PreviewPanel({
  edl,
  clips,
  audioUrl,
  renderJob,
  isStartingRender,
  renderError,
  renderingAvailable,
  onStartRender,
  onUpdateEdl,
}: PreviewPanelProps) {
  const [activeSegIdx, setActiveSegIdx] = useState(0);
  const [isPlayingPreview, setIsPlayingPreview] = useState(false);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const audioRef = useRef<HTMLAudioElement>(null);

  const clipsByHash = useMemo(() => {
    const map: Record<string, ClipItem> = {};
    for (const c of clips) map[c.manifest.clip_hash] = c;
    return map;
  }, [clips]);

  const manifestMap = useMemo(() => {
    const map: Record<string, ClipItem['manifest']> = {};
    for (const c of clips) map[c.manifest.clip_hash] = c.manifest;
    return map;
  }, [clips]);

  const validationErrors = useMemo(
    () => (edl ? validateEdlSegments(edl.segments, manifestMap) : {}),
    [edl, manifestMap],
  );
  const hasValidationErrors = Object.keys(validationErrors).length > 0;

  const isCompletedRender = renderJob?.status === 'completed' && Boolean(renderJob.output_url);
  const isRendering =
    isStartingRender ||
    (renderJob !== null && ['queued', 'preparing', 'rendering', 'validating'].includes(renderJob.status));

  // Reset storyboard preview index when EDL changes
  useEffect(() => {
    setActiveSegIdx(0);
    setIsPlayingPreview(false);
  }, [edl?.edl_id]);

  // Step through storyboard segments in Storyboard Preview mode
  useEffect(() => {
    if (!isPlayingPreview || !edl || edl.segments.length === 0 || isCompletedRender) return;
    const seg = edl.segments[activeSegIdx] ?? edl.segments[0];
    const vid = videoRef.current;
    if (vid) {
      vid.currentTime = seg.trim_start;
      vid.play().catch(() => {});
    }
    const durMs = Math.max(400, (seg.trim_end - seg.trim_start) * 1000);
    const timer = window.setTimeout(() => {
      setActiveSegIdx((prev) => {
        const next = prev + 1;
        if (next >= edl.segments.length) {
          setIsPlayingPreview(false);
          audioRef.current?.pause();
          return 0;
        }
        return next;
      });
    }, durMs);
    return () => window.clearTimeout(timer);
  }, [isPlayingPreview, activeSegIdx, edl, isCompletedRender]);

  const toggleStoryboardPlay = () => {
    if (!edl || edl.segments.length === 0) return;
    if (isPlayingPreview) {
      setIsPlayingPreview(false);
      videoRef.current?.pause();
      audioRef.current?.pause();
    } else {
      setIsPlayingPreview(true);
      if (audioRef.current && audioUrl) {
        audioRef.current.currentTime = 0;
        audioRef.current.play().catch(() => {});
      }
    }
  };

  const copyText = async (key: string, value: string) => {
    try {
      await navigator.clipboard.writeText(value);
      setCopiedKey(key);
      setTimeout(() => setCopiedKey(null), 2000);
    } catch {
      // Fallback for non-HTTPS or test environments without clipboard permissions
      setCopiedKey(key);
      setTimeout(() => setCopiedKey(null), 2000);
    }
  };

  const currentSeg = edl?.segments[activeSegIdx] ?? edl?.segments[0];
  const currentClip = currentSeg ? clipsByHash[currentSeg.clip_hash] : undefined;

  return (
    <section className="flex flex-col rounded-xl border border-zinc-800/90 bg-zinc-900/60">
      <div className="flex items-center justify-between border-b border-zinc-800/80 px-4 py-3">
        <div className="flex items-center gap-2">
          <Smartphone className="h-4 w-4 text-amber-400" />
          <h2 className="text-sm font-semibold text-zinc-100">Vertical Preview & Export</h2>
        </div>
        <span
          className={`rounded px-2 py-0.5 text-[10px] font-semibold tracking-wide ${
            isCompletedRender
              ? 'bg-emerald-500/20 text-emerald-300'
              : 'bg-zinc-800 text-zinc-300'
          }`}
        >
          {isCompletedRender ? 'FINAL RENDERED MP4' : 'STORYBOARD PREVIEW'}
        </span>
      </div>

      <div className="space-y-4 p-4">
        {/* 9:16 Phone Viewport */}
        <div className="mx-auto w-full max-w-[260px]">
          <div className="relative aspect-[9/16] w-full overflow-hidden rounded-[24px] border-4 border-zinc-800 bg-black shadow-2xl">
            {isCompletedRender && renderJob?.output_url ? (
              <video
                key={renderJob.output_url}
                src={renderJob.output_url}
                controls
                playsInline
                className="h-full w-full object-cover"
              />
            ) : currentSeg && currentClip ? (
              <>
                {currentClip.manifest.media_type === 'image' ? (
                  <img
                    key={currentClip.asset_url}
                    src={currentClip.asset_url}
                    alt={currentClip.manifest.filename}
                    className={`h-full w-full object-cover transition-transform duration-1000 ${
                      isPlayingPreview ? 'scale-110' : 'scale-100'
                    }`}
                  />
                ) : (
                  <video
                    ref={videoRef}
                    key={currentClip.asset_url}
                    src={currentClip.asset_url}
                    muted
                    playsInline
                    className={`h-full w-full object-cover transition-transform duration-700 ${
                      currentSeg.transition === 'zoom_in' && isPlayingPreview ? 'scale-105' : 'scale-100'
                    }`}
                  />
                )}
                {audioUrl && <audio ref={audioRef} src={audioUrl} className="hidden" />}

                {/* Live Overlay Text Preview */}
                {currentSeg.overlay_text && (
                  <div
                    className={`pointer-events-none absolute inset-x-4 flex justify-center text-center ${
                      currentSeg.text_position === 'top'
                        ? 'top-10'
                        : currentSeg.text_position === 'bottom'
                          ? 'bottom-16'
                          : 'top-1/2 -translate-y-1/2'
                    }`}
                  >
                    <span className="rounded px-2 py-1 text-sm font-bold leading-tight text-white drop-shadow-[0_2px_4px_rgba(0,0,0,0.95)]">
                      {currentSeg.overlay_text}
                    </span>
                  </div>
                )}

                <div className="absolute inset-x-0 top-2 flex justify-center">
                  <span className="rounded-full bg-black/75 px-2.5 py-0.5 text-[10px] font-medium text-amber-300 backdrop-blur-sm">
                    Storyboard Draft · Seg {activeSegIdx + 1}/{edl?.segments.length ?? 0}
                  </span>
                </div>

                <div className="absolute inset-x-0 bottom-3 flex items-center justify-center gap-2">
                  <button
                    type="button"
                    onClick={toggleStoryboardPlay}
                    className="inline-flex items-center gap-1 rounded-full bg-zinc-900/85 px-3 py-1 text-xs font-medium text-zinc-100 backdrop-blur-sm hover:bg-zinc-800"
                  >
                    {isPlayingPreview ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
                    {isPlayingPreview ? 'Pause' : 'Preview Edit'}
                  </button>
                  <button
                    type="button"
                    aria-label="Reset storyboard preview"
                    onClick={() => {
                      setIsPlayingPreview(false);
                      setActiveSegIdx(0);
                      audioRef.current?.pause();
                    }}
                    className="rounded-full bg-zinc-900/85 p-1.5 text-zinc-300 hover:bg-zinc-800"
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                  </button>
                </div>
              </>
            ) : (
              <div className="flex h-full flex-col items-center justify-center p-4 text-center text-xs text-zinc-500">
                <Film className="mb-2 h-6 w-6 text-zinc-600" />
                Generate an Edit Plan to preview your 9:16 vertical reel.
              </div>
            )}
          </div>
        </div>

        {/* Render Action & Job Progress */}
        <div className="space-y-2">
          <button
            type="button"
            disabled={!edl || hasValidationErrors || isRendering || !renderingAvailable}
            onClick={onStartRender}
            className="flex w-full items-center justify-center gap-2 rounded-lg bg-emerald-500 px-4 py-2.5 text-xs font-semibold text-zinc-950 transition hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-40"
          >
            {isRendering ? <Loader2 className="h-4 w-4 animate-spin" /> : <Film className="h-4 w-4" />}
            {isRendering ? `Rendering (${renderJob?.status ?? 'queued'})...` : 'Render 1080×1920 MP4'}
          </button>

          {hasValidationErrors && (
            <p className="text-center text-[11px] text-rose-300">
              Fix invalid segment trim bounds in the storyboard before rendering.
            </p>
          )}
          {!renderingAvailable && (
            <p className="text-center text-[11px] text-rose-300">
              FFmpeg rendering is unavailable on this host. Check Settings / Health diagnostics.
            </p>
          )}

          {renderJob && (
            <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-3">
              <div className="flex items-center justify-between text-xs">
                <span className="font-medium capitalize text-zinc-200">Status: {renderJob.status}</span>
                <span className="font-mono text-zinc-400">{renderJob.progress_pct}%</span>
              </div>
              <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-zinc-800">
                <div
                  style={{ width: `${renderJob.progress_pct}%` }}
                  className={`h-full transition-all ${
                    renderJob.status === 'failed' ? 'bg-rose-500' : 'bg-emerald-400'
                  }`}
                />
              </div>
              <p className="mt-1.5 text-[11px] text-zinc-400">{renderJob.message}</p>
              {renderJob.error && (
                <p className="mt-1 text-[11px] text-rose-300">{renderJob.error}</p>
              )}
              {isCompletedRender && renderJob.output_url && (
                <div className="mt-2.5 flex items-center justify-between gap-2 border-t border-zinc-800 pt-2">
                  <span className="text-[11px] text-zinc-400">
                    {renderJob.duration_sec?.toFixed(2)}s ·{' '}
                    {renderJob.file_size_bytes ? `${(renderJob.file_size_bytes / (1024 * 1024)).toFixed(2)} MB` : ''}
                  </span>
                  <a
                    href={`${renderJob.output_url}?download=1`}
                    download={renderJob.output_filename ?? 'resort-reel.mp4'}
                    className="inline-flex items-center gap-1.5 rounded-md bg-zinc-100 px-3 py-1.5 text-xs font-semibold text-zinc-950 hover:bg-white"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Download MP4
                  </a>
                </div>
              )}
            </div>
          )}

          {renderError && (
            <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
              {renderError}
            </div>
          )}
        </div>

        {/* Social Caption & Hashtags */}
        {edl && (
          <div className="space-y-2.5 border-t border-zinc-800 pt-3">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-semibold text-zinc-200">Social Post & Hashtags</h3>
              <button
                type="button"
                onClick={() =>
                  copyText('full', `${edl.social_post_caption}\n\n${edl.hashtags.join(' ')}`)
                }
                className="inline-flex items-center gap-1 rounded border border-zinc-700 bg-zinc-800 px-2 py-1 text-[11px] text-zinc-200 hover:bg-zinc-700"
              >
                {copiedKey === 'full' ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
                Copy Full Post
              </button>
            </div>

            <textarea
              rows={3}
              aria-label="Social post caption"
              value={edl.social_post_caption}
              onChange={(e) => onUpdateEdl({ ...edl, social_post_caption: e.target.value })}
              className="w-full rounded-lg border border-zinc-800 bg-zinc-950 px-2.5 py-2 text-xs text-zinc-200"
            />
            <div className="flex items-center justify-between gap-2">
              <input
                type="text"
                aria-label="Hashtags"
                value={edl.hashtags.join(' ')}
                onChange={(e) =>
                  onUpdateEdl({
                    ...edl,
                    hashtags: e.target.value
                      .split(/\s+/)
                      .map((t) => t.trim())
                      .filter(Boolean),
                  })
                }
                className="w-full rounded-lg border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 text-xs text-amber-300"
              />
            </div>

            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => copyText('caption', edl.social_post_caption)}
                className="inline-flex flex-1 items-center justify-center gap-1 rounded-md border border-zinc-800 bg-zinc-950 py-1.5 text-[11px] text-zinc-300 hover:bg-zinc-800"
              >
                {copiedKey === 'caption' ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
                Copy Caption
              </button>
              <button
                type="button"
                onClick={() => copyText('tags', edl.hashtags.join(' '))}
                className="inline-flex flex-1 items-center justify-center gap-1 rounded-md border border-zinc-800 bg-zinc-950 py-1.5 text-[11px] text-zinc-300 hover:bg-zinc-800"
              >
                {copiedKey === 'tags' ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
                Copy Hashtags
              </button>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
