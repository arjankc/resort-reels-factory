import { useEffect, useMemo, useRef, useState, type DetailedHTMLProps, type HTMLAttributes } from 'react';
import { Loader2 } from 'lucide-react';
import '@hyperframes/player';
import { api } from '../api/client';
import type { EditDecisionList } from '../types/api';

interface HyperframesPreviewProps {
  edl: EditDecisionList;
}

declare global {
  namespace JSX {
    interface IntrinsicElements {
      'hyperframes-player': DetailedHTMLProps<
        HTMLAttributes<HTMLElement> & {
          src?: string;
          controls?: boolean;
          muted?: boolean;
          width?: number | string;
          height?: number | string;
        },
        HTMLElement
      >;
    }
  }
}

function compositionSignature(edl: EditDecisionList): string {
  const segs = edl.segments
    .map(
      (s) =>
        `${s.segment_id}:${s.clip_hash}:${s.trim_start}-${s.trim_end}:${s.overlay_text}:${s.text_position}:${s.transition}:${s.vfx}`,
    )
    .join('|');
  return `${edl.edl_id}|${edl.audio_hash}|${edl.audio_start_sec ?? 0}|${edl.hook_caption}|${edl.karaoke_enabled ? 1 : 0}|${segs}`;
}

export function HyperframesPreview({ edl }: HyperframesPreviewProps) {
  const [projectUrl, setProjectUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const requestIdRef = useRef(0);
  const signature = useMemo(() => compositionSignature(edl), [edl]);
  const edlRef = useRef(edl);
  edlRef.current = edl;

  useEffect(() => {
    const requestId = ++requestIdRef.current;
    setLoading(true);
    setError(null);
    setProjectUrl(null);

    api
      .exportHyperframes(edlRef.current)
      .then((res) => {
        if (requestId !== requestIdRef.current) return;
        setProjectUrl(res.project_url);
        setLoading(false);
      })
      .catch((err: unknown) => {
        if (requestId !== requestIdRef.current) return;
        setError(err instanceof Error ? err.message : 'HyperFrames export failed');
        setLoading(false);
      });
  }, [signature]);

  if (loading) {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-2 text-xs text-zinc-400">
        <Loader2 className="h-5 w-5 animate-spin text-amber-400" />
        Building HyperFrames composition…
      </div>
    );
  }

  if (error || !projectUrl) {
    return (
      <div className="flex h-full items-center justify-center p-3 text-center text-[11px] text-rose-300">
        {error ?? 'HyperFrames preview unavailable'}
      </div>
    );
  }

  return (
    <hyperframes-player
      key={projectUrl}
      src={projectUrl}
      controls
      width={1080}
      height={1920}
      style={{ width: '100%', height: '100%', display: 'block', background: '#000' }}
    />
  );
}
