import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Check,
  ClipboardCheck,
  Copy,
  Download,
  Film,
  Loader2,
  Package,
  Pause,
  Play,
  RotateCcw,
  Smartphone,
} from 'lucide-react';
import type { ClipItem, EditDecisionList, RenderJobRecord, TextSafeZone } from '../types/api';
import { validateEdlSegments } from '../utils/edl';
import { clipHasOnFrameText } from '../utils/onFrameText';
import { HyperframesPreview } from './HyperframesPreview';

type PreviewMode = 'final' | 'storyboard' | 'hyperframes';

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

const PRE_POST_CHECKS = [
  'Mute-read overlays: watch once with sound off',
  'Safe margins: text sits in mid-band, not under IG/TikTok chrome',
  'First 2.5s hook lands hard (strongest visual + short text)',
  'No Studio text stacked on burned-in titles / logos / captions',
  'Overlays match the frame (no Fresh air on buffet, no food lines on pure landscape)',
  'No invented amenities, awards, or offers in copy',
  'Loudness feels even (no clipping / buried bed)',
  'Caption + hashtags ready in export pack',
] as const;

function overlayPositionClass(position: TextSafeZone): string {
  if (position === 'top') return 'top-[12%]';
  if (position === 'bottom') return 'top-[70%] -translate-y-1/2';
  return 'top-1/2 -translate-y-1/2';
}

function cropObjectPosition(position: TextSafeZone): string {
  // Mirror renderer subject bias: text-safe top ⇒ subject lower in frame
  if (position === 'top') return '50% 72%';
  if (position === 'bottom') return '50% 22%';
  return '50% 50%';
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
  const [previewMode, setPreviewMode] = useState<PreviewMode>('storyboard');
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [checklistDone, setChecklistDone] = useState<Record<number, boolean>>({});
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

  useEffect(() => {
    setActiveSegIdx(0);
    setIsPlayingPreview(false);
    // Prefer HyperFrames seekable composition once an EDL exists (FFmpeg still renders the MP4).
    setPreviewMode(edl ? 'hyperframes' : 'storyboard');
  }, [edl?.edl_id]);

  useEffect(() => {
    // After FFmpeg finishes, land on the final MP4 — but keep HyperFrames reachable.
    if (isCompletedRender) {
      setPreviewMode('final');
      setIsPlayingPreview(false);
    }
  }, [isCompletedRender, renderJob?.job_id]);

  useEffect(() => {
    setChecklistDone({});
  }, [renderJob?.job_id, renderJob?.status]);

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
      setCopiedKey(key);
      setTimeout(() => setCopiedKey(null), 2000);
    }
  };

  const currentSeg = edl?.segments[activeSegIdx] ?? edl?.segments[0];
  const currentClip = currentSeg ? clipsByHash[currentSeg.clip_hash] : undefined;
  const overlayStacksOnFrameText = Boolean(
    currentSeg?.overlay_text?.trim() &&
      currentClip &&
      clipHasOnFrameText(currentClip.manifest),
  );
  const mediaObjectPosition = currentSeg ? cropObjectPosition(currentSeg.text_position) : '50% 50%';
  const warmGradeClass =
    currentSeg?.vfx === 'warm_grade' ? 'saturate-125 contrast-110 brightness-105' : '';

  const zoomPreviewClass = (() => {
    if (!currentSeg) return 'scale-100';
    if (currentSeg.transition === 'zoom_in' && isPlayingPreview) return 'scale-110';
    if (currentSeg.transition === 'zoom_out' && isPlayingPreview) return 'scale-100';
    if (currentSeg.transition === 'zoom_out') return 'scale-110 origin-center';
    if (currentSeg.transition === 'zoom_in') return 'scale-100';
    return 'scale-100';
  })();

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
          {previewMode === 'final' && isCompletedRender
            ? 'FINAL RENDERED MP4'
            : previewMode === 'hyperframes'
              ? 'HYPERFRAMES PREVIEW'
              : 'STORYBOARD PREVIEW'}
        </span>
      </div>

      <div className="space-y-4 p-4">
        {edl && (
          <div className="mx-auto flex w-full max-w-[260px] rounded-lg border border-zinc-800 bg-zinc-950 p-0.5">
            {isCompletedRender && (
              <button
                type="button"
                onClick={() => {
                  setPreviewMode('final');
                  setIsPlayingPreview(false);
                  videoRef.current?.pause();
                  audioRef.current?.pause();
                }}
                className={`flex-1 rounded-md px-2 py-1.5 text-[10px] font-semibold ${
                  previewMode === 'final'
                    ? 'bg-zinc-800 text-zinc-100'
                    : 'text-zinc-400 hover:text-zinc-200'
                }`}
              >
                Final MP4
              </button>
            )}
            <button
              type="button"
              onClick={() => {
                setPreviewMode('storyboard');
                setIsPlayingPreview(false);
              }}
              className={`flex-1 rounded-md px-2 py-1.5 text-[10px] font-semibold ${
                previewMode === 'storyboard'
                  ? 'bg-zinc-800 text-zinc-100'
                  : 'text-zinc-400 hover:text-zinc-200'
              }`}
            >
              Storyboard
            </button>
            <button
              type="button"
              onClick={() => {
                setPreviewMode('hyperframes');
                setIsPlayingPreview(false);
                videoRef.current?.pause();
                audioRef.current?.pause();
              }}
              className={`flex-1 rounded-md px-2 py-1.5 text-[10px] font-semibold ${
                previewMode === 'hyperframes'
                  ? 'bg-zinc-800 text-zinc-100'
                  : 'text-zinc-400 hover:text-zinc-200'
              }`}
            >
              HyperFrames
            </button>
          </div>
        )}

        <div className="mx-auto w-full max-w-[260px]">
          <div className="relative aspect-[9/16] w-full overflow-hidden rounded-[24px] border-4 border-zinc-800 bg-black shadow-2xl">
            {previewMode === 'final' && isCompletedRender && renderJob?.output_url ? (
              <video
                key={renderJob.output_url}
                src={renderJob.output_url}
                controls
                playsInline
                className="h-full w-full object-cover"
              />
            ) : previewMode === 'hyperframes' && edl ? (
              <HyperframesPreview edl={edl} />
            ) : currentSeg && currentClip ? (
              <>
                {currentClip.manifest.media_type === 'image' ? (
                  <img
                    key={currentClip.asset_url}
                    src={currentClip.asset_url}
                    alt={currentClip.manifest.filename}
                    style={{ objectPosition: mediaObjectPosition }}
                    className={`h-full w-full object-cover transition-transform duration-1000 ${zoomPreviewClass} ${warmGradeClass} ${
                      isPlayingPreview ? 'scale-110' : ''
                    }`}
                  />
                ) : (
                  <video
                    ref={videoRef}
                    key={currentClip.asset_url}
                    src={currentClip.asset_url}
                    muted
                    playsInline
                    style={{ objectPosition: mediaObjectPosition }}
                    className={`h-full w-full object-cover transition-transform duration-700 ${zoomPreviewClass} ${warmGradeClass}`}
                  />
                )}
                {currentSeg.vfx === 'flash' && isPlayingPreview && (
                  <div className="pointer-events-none absolute inset-0 animate-pulse bg-white/50" />
                )}
                {currentSeg.vfx === 'warm_grade' && (
                  <div className="pointer-events-none absolute inset-0 bg-amber-500/10 mix-blend-soft-light" />
                )}
                {audioUrl && <audio ref={audioRef} src={audioUrl} className="hidden" />}

                {currentSeg.overlay_text && !edl?.karaoke_enabled && (
                  <div
                    className={`pointer-events-none absolute inset-x-4 flex justify-center text-center ${overlayPositionClass(
                      currentSeg.text_position,
                    )}`}
                  >
                    <span className="rounded px-2.5 py-1.5 text-[13px] font-semibold leading-snug tracking-wide text-white/95 shadow-[0_2px_10px_rgba(0,0,0,0.45)] bg-black/20 [font-family:'Segoe_UI',Georgia,serif]">
                      {currentSeg.overlay_text}
                    </span>
                  </div>
                )}
                {edl?.karaoke_enabled && currentSeg.overlay_text && (
                  <div className="pointer-events-none absolute inset-x-4 top-[70%] flex -translate-y-1/2 justify-center text-center">
                    <span className="rounded px-2 py-1 text-sm font-bold leading-tight text-amber-200 drop-shadow-[0_2px_4px_rgba(0,0,0,0.95)]">
                      {currentSeg.overlay_text}
                    </span>
                  </div>
                )}

                <div className="absolute inset-x-0 top-2 flex flex-col items-center gap-1">
                  <span className="rounded-full bg-black/75 px-2.5 py-0.5 text-[10px] font-medium text-amber-300 backdrop-blur-sm">
                    Storyboard Draft · Seg {activeSegIdx + 1}/{edl?.segments.length ?? 0}
                  </span>
                  {overlayStacksOnFrameText && (
                    <span className="max-w-[90%] rounded-full bg-rose-900/90 px-2.5 py-0.5 text-center text-[10px] font-medium text-rose-100 backdrop-blur-sm">
                      Overlay may stack on burned-in source text — clear overlay
                    </span>
                  )}
                </div>
                <div className="pointer-events-none absolute inset-x-3 top-[10%] h-px bg-white/10" title="Safe mid-band" />
                <div className="pointer-events-none absolute inset-x-3 top-[78%] h-px bg-white/10" />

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
          <p className="mt-1.5 text-center text-[10px] text-zinc-500">
            {previewMode === 'hyperframes'
              ? 'HyperFrames composition preview (seekable) · publish MP4 still comes from FFmpeg'
              : previewMode === 'storyboard'
                ? 'Storyboard draft · switch to HyperFrames for full-timeline scrub'
                : 'Overlay guide: safe mid-band (~70%), above platform chrome'}
          </p>
        </div>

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
                <div className="mt-2.5 space-y-2 border-t border-zinc-800 pt-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[11px] text-zinc-400">
                      {renderJob.duration_sec?.toFixed(2)}s ·{' '}
                      {renderJob.file_size_bytes
                        ? `${(renderJob.file_size_bytes / (1024 * 1024)).toFixed(2)} MB`
                        : ''}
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
                  <a
                    href={`/api/media/outputs/${renderJob.edl_id}/export-pack`}
                    className="inline-flex w-full items-center justify-center gap-1.5 rounded-md border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-xs font-semibold text-emerald-200 hover:bg-emerald-500/20"
                  >
                    <Package className="h-3.5 w-3.5" />
                    Export for posting (MP4 + caption + silent)
                  </a>
                </div>
              )}
            </div>
          )}

          {isCompletedRender && (
            <div className="rounded-lg border border-zinc-800 bg-zinc-950/80 p-3">
              <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-zinc-200">
                <ClipboardCheck className="h-3.5 w-3.5 text-amber-400" />
                Pre-post checklist
              </div>
              <ul className="space-y-1.5">
                {PRE_POST_CHECKS.map((label, idx) => (
                  <li key={label}>
                    <label className="flex cursor-pointer items-start gap-2 text-[11px] text-zinc-300">
                      <input
                        type="checkbox"
                        checked={Boolean(checklistDone[idx])}
                        onChange={(e) =>
                          setChecklistDone((prev) => ({ ...prev, [idx]: e.target.checked }))
                        }
                        className="mt-0.5 rounded border-zinc-600"
                      />
                      <span className={checklistDone[idx] ? 'text-zinc-500 line-through' : ''}>
                        {label}
                      </span>
                    </label>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {renderError && (
            <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
              {renderError}
            </div>
          )}
        </div>

        {edl && (
          <div className="space-y-2.5 border-t border-zinc-800 pt-3">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-semibold text-zinc-200">Hook, Social Post & Hashtags</h3>
              <button
                type="button"
                onClick={() =>
                  copyText(
                    'full',
                    [edl.hook_caption, edl.social_post_caption, edl.hashtags.join(' ')]
                      .filter(Boolean)
                      .join('\n\n'),
                  )
                }
                className="inline-flex items-center gap-1 rounded border border-zinc-700 bg-zinc-800 px-2 py-1 text-[11px] text-zinc-200 hover:bg-zinc-700"
              >
                {copiedKey === 'full' ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
                Copy Full Post
              </button>
            </div>

            <label className="block text-[10px] font-medium uppercase tracking-wide text-zinc-500">
              Hook caption
              <input
                type="text"
                aria-label="Hook caption"
                value={edl.hook_caption}
                onChange={(e) => onUpdateEdl({ ...edl, hook_caption: e.target.value })}
                className="mt-1 w-full rounded-lg border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 text-xs text-amber-200"
              />
            </label>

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

            <label className="flex cursor-pointer items-start gap-2 rounded-lg border border-zinc-800 bg-zinc-950/60 px-2.5 py-2 text-[11px] text-zinc-300">
              <input
                type="checkbox"
                checked={Boolean(edl.karaoke_enabled)}
                onChange={(e) =>
                  onUpdateEdl({
                    ...edl,
                    karaoke_enabled: e.target.checked,
                  })
                }
                className="mt-0.5 rounded border-zinc-600"
              />
              <span>
                Burn timed karaoke captions (ASS mid-band). Uses Whisper words when set; otherwise
                paces overlay phrases across each beat. Skips static drawtext when on.
              </span>
            </label>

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

