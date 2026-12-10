/**
 * Mirror of backend overlay_craft.clip_has_on_frame_text cues (lexical).
 * Used to warn in Studio when overlay would stack on burned-in source text.
 */
const ON_FRAME_TEXT_CUES = [
  'welcome board',
  'welcome sign',
  'name board',
  'names board',
  'sign board',
  'signage',
  'calligraphy',
  'lettering',
  'printed names',
  'couple names',
  'names on the',
  'names written',
  'welcome to',
  'chalkboard',
  'name plaque',
  'the text ',
  "text '",
  'text "',
  'visible text',
  'on-screen text',
  'onscreen text',
  'burned-in',
  'burnt-in',
  'watermark',
  'caption reads',
  'caption visible',
  'top left corner',
  'top-left corner',
  'in the top left',
  'in the upper',
  'logo text',
  'reads "',
  "reads '",
  'on-screen title',
  'onscreen title',
  'title text',
  'burned in',
  'burnt in',
  'part i)',
  'part ii)',
  'part 1)',
  'part 2)',
  'sign reading',
  'sign that reads',
  "labeled '",
  'labeled "',
  "labelled '",
  'labelled "',
  "reading 'treebones'",
  'reading "treebones"',
  'subtitle',
  'subtitles',
  'lower third',
  'overlaid text',
  'words on screen',
  'text on screen',
  'menu board',
  'neon sign',
  'property logo',
  'logo wall',
  'branded wall',
  ' snaptik',
  'tiktok watermark',
  'instagram watermark',
  'on-screen logo/sign text is burned in',
] as const;

export function clipHasOnFrameText(input: {
  scene_tag?: string | null;
  mood?: string | null;
  visual_summary?: string | null;
  filename?: string | null;
} | null | undefined): boolean {
  if (!input) return false;
  const blob = [input.scene_tag, input.mood, input.visual_summary, input.filename]
    .filter(Boolean)
    .join(' ')
    .toLowerCase();
  return ON_FRAME_TEXT_CUES.some((cue) => blob.includes(cue));
}
