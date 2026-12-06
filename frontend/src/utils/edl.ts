import type { ClipAnalysisStatus, ClipItem, ClipManifest, EDLSegment } from '../types/api';

export const FADE_TRANSITION_SEC = 0.25;
export const SLIDE_WIPE_TRANSITION_SEC = 0.35;

const OVERLAP_TRANSITIONS = new Set(['fade', 'fadeblack', 'slide', 'wipe', 'circleopen']);
const SLIDE_LIKE_TRANSITIONS = new Set(['slide', 'wipe', 'circleopen']);

export function deriveClipStatus(item: ClipItem): ClipAnalysisStatus {
  if (item.ui_status) return item.ui_status;
  if (item.cache_hit) return 'CACHE HIT';
  if (item.manifest.manually_tagged) return 'MANUALLY TAGGED';
  if (item.manifest.analyzed) return 'ANALYZED';
  return 'NEEDS ANALYSIS';
}

export function calculateEdlDuration(segments: EDLSegment[]): number {
  if (segments.length === 0) return 0;
  let total = 0;
  for (let idx = 0; idx < segments.length; idx++) {
    const seg = segments[idx];
    const segDur = Math.max(0, seg.trim_end - seg.trim_start);
    if (idx > 0 && OVERLAP_TRANSITIONS.has(seg.transition)) {
      const prev = segments[idx - 1];
      const prevDur = Math.max(0, prev.trim_end - prev.trim_start);
      const slideLike = SLIDE_LIKE_TRANSITIONS.has(seg.transition);
      const nominal = slideLike ? SLIDE_WIPE_TRANSITION_SEC : FADE_TRANSITION_SEC;
      const ratio = slideLike ? 0.45 : 0.4;
      const overlap = Math.min(nominal, prevDur * ratio, segDur * ratio);
      total += segDur - overlap;
    } else {
      total += segDur;
    }
  }
  return Math.round(Math.max(0, total) * 1000) / 1000;
}

export function validateEdlSegments(
  segments: EDLSegment[],
  clipsByHash: Record<string, ClipManifest>,
): Record<string, string> {
  const errors: Record<string, string> = {};
  for (const seg of segments) {
    const clip = clipsByHash[seg.clip_hash];
    if (!clip) {
      errors[seg.segment_id] = 'Referenced clip is missing from workspace.';
      continue;
    }
    if (Number.isNaN(seg.trim_start) || Number.isNaN(seg.trim_end)) {
      errors[seg.segment_id] = 'Trim values must be valid numbers.';
      continue;
    }
    if (seg.trim_start < 0) {
      errors[seg.segment_id] = 'Trim start cannot be negative.';
      continue;
    }
    if (seg.trim_end <= seg.trim_start) {
      errors[seg.segment_id] = 'Trim end must be greater than trim start.';
      continue;
    }
    if (seg.trim_end - seg.trim_start < 0.3) {
      errors[seg.segment_id] = 'Segment must be at least 0.30s long.';
      continue;
    }
    if (seg.trim_end > clip.duration_sec + 0.05) {
      errors[seg.segment_id] = `Trim end (${seg.trim_end.toFixed(2)}s) exceeds clip duration (${clip.duration_sec.toFixed(2)}s).`;
    }
  }
  return errors;
}

export const VIBE_PRESETS = [
  {
    id: 'POV: Hidden Luxury Escape',
    label: 'POV: Hidden Luxury Escape',
    subtitle: 'Aspirational reveal, clean understated text',
  },
  {
    id: 'Fast Beat-Drop Montage',
    label: 'Fast Beat-Drop Montage',
    subtitle: 'High hook early, beat-synced cuts around drop',
  },
  {
    id: 'Cozy Slow Morning',
    label: 'Cozy Slow Morning',
    subtitle: 'Relaxed pacing, soft fades, minimal text',
  },
  {
    id: 'Food and Sunset Highlights',
    label: 'Food & Sunset Highlights',
    subtitle: 'Dining, golden hour, warm hospitality copy',
  },
  {
    id: 'Nature and Relaxation',
    label: 'Nature & Relaxation',
    subtitle: 'Serene landscapes, spa pacing, gentle fades',
  },
  {
    id: 'Friends Day Out',
    label: 'Friends Day Out',
    subtitle: 'Social energy, shared tables, lively cuts',
  },
  {
    id: 'Golden Hour Close',
    label: 'Golden Hour Close',
    subtitle: 'Warm light, soft fades, evening invitation',
  },
  {
    id: 'Weekend Reset',
    label: 'Weekend Reset',
    subtitle: 'Break-from-routine pacing, calm hospitality',
  },
] as const;

export type VibePresetOption = {
  id: string;
  label: string;
  subtitle: string;
};

/** Seeded shuffle so Refresh is stable within a seed but changes across clicks. */
export function pickVisibleVibes(
  pool: readonly VibePresetOption[],
  seed: number,
  selectedId: string,
  limit = 5,
): VibePresetOption[] {
  if (pool.length <= limit) return [...pool];
  const arr = [...pool];
  let s = seed >>> 0 || 1;
  for (let i = arr.length - 1; i > 0; i -= 1) {
    s = (Math.imul(s, 1664525) + 1013904223) >>> 0;
    const j = s % (i + 1);
    [arr[i], arr[j]] = [arr[j], arr[i]];
  }
  let visible = arr.slice(0, limit);
  const selected = pool.find((p) => p.id === selectedId);
  if (selected && !visible.some((v) => v.id === selected.id)) {
    visible = [selected, ...visible.filter((v) => v.id !== selected.id)].slice(0, limit);
  }
  return visible;
}

export const SCENE_TAGS = [
  'pool',
  'mountain_view',
  'dining',
  'food',
  'room_tour',
  'bonfire',
  'nature',
  'architecture',
  'spa',
  'activity',
  'people',
  'sunset',
  'other',
] as const;
