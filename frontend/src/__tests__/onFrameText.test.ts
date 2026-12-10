import { describe, expect, it } from 'vitest';
import { clipHasOnFrameText } from '../utils/onFrameText';

describe('clipHasOnFrameText', () => {
  it('detects burned-in title and labeled sign cues', () => {
    expect(
      clipHasOnFrameText({
        visual_summary: 'On-screen title text is burned in at the top: "Hike Part I".',
        filename: 'hike.mp4',
      }),
    ).toBe(true);
    expect(
      clipHasOnFrameText({
        visual_summary: "Entrance wall labeled 'TREEBONES' beside a window.",
        filename: '43.png',
      }),
    ).toBe(true);
  });

  it('returns false for clean nature frames', () => {
    expect(
      clipHasOnFrameText({
        scene_tag: 'nature',
        visual_summary: 'Hammock under trees in soft daylight.',
        filename: 'hammock.mp4',
      }),
    ).toBe(false);
  });
});
