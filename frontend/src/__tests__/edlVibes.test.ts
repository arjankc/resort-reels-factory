import { describe, expect, it } from 'vitest';
import { pickVisibleVibes, type VibePresetOption } from '../utils/edl';

const pool: VibePresetOption[] = Array.from({ length: 9 }, (_, i) => ({
  id: `story-${i + 1}`,
  label: `Story ${i + 1}`,
  subtitle: 'Nature, at your pace.',
}));

describe('pickVisibleVibes', () => {
  it('returns the full pool when it fits in the limit', () => {
    const small = pool.slice(0, 3);
    expect(pickVisibleVibes(small, 1, 'story-1', 5)).toEqual(small);
  });

  it('returns exactly five stories for a larger pool', () => {
    const visible = pickVisibleVibes(pool, 42, 'story-1', 5);
    expect(visible).toHaveLength(5);
    expect(new Set(visible.map((v) => v.id)).size).toBe(5);
  });

  it('keeps the selected story visible even if shuffle would hide it', () => {
    const selected = 'story-9';
    const visible = pickVisibleVibes(pool, 7, selected, 5);
    expect(visible.some((v) => v.id === selected)).toBe(true);
  });

  it('changes the visible set when the seed changes', () => {
    const a = pickVisibleVibes(pool, 1, 'story-1', 5).map((v) => v.id).join('|');
    const b = pickVisibleVibes(pool, 99, 'story-1', 5).map((v) => v.id).join('|');
    expect(a).not.toBe(b);
  });
});
