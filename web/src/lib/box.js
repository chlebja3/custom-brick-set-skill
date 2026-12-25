// The Box tab's plain logic: which styles the picker offers, which one is on screen, what is saved, the card's facts.

export const STYLES = {
  end_flaps: {
    label: 'End flaps',
    description: 'Tuck lids at both short ends, held shut with clear round stickers. The classic toy-box way to open.',
    closes: '2 round clear stickers',
  },
  push_tab: {
    label: 'Push tab',
    description: 'End flaps with a perforated half circle in each end lid. Push it in once to open; after that the lid tucks shut as usual.',
    closes: '2 round clear stickers',
  },
  lid_base: {
    label: 'Lid and base',
    description: 'A full-depth lid slides off a separate base. Closed, it looks like the other styles. For premium sets.',
    closes: '2 tape strips at the ends',
  },
};

export const BOARD = { name: 'Coated folding board, at least 300 g/m²', note: 'About 0.4 mm thick' };
export const ANIMATION_MS = 600;

/**
 * The styles the picker offers, in order: End flaps and Push tab when they were exported, and Lid and base only when
 * it is the project's own style.
 */
export function pickerStyles(available, chosen) {
  const has = new Set(available);
  return ['end_flaps', 'push_tab', 'lid_base'].filter((s) => has.has(s) && (s !== 'lid_base' || chosen === 'lid_base'));
}

/** The style on screen: the saved one if the picker offers it, else the project's, else the first offered. */
export function shownStyle(offered, saved, chosen) {
  const want = Array.isArray(saved) ? saved[0] : null;
  if (offered.includes(want)) return want;
  if (offered.includes(chosen)) return chosen;
  return offered[0] ?? null;
}

/** The state.json patch for what is on screen (box.styles is [viewed, null]: one viewer). */
export function boxState(style, open) {
  return { box: { styles: [style, null], open: Boolean(open) } };
}

export function sizeText(size) {
  return Array.isArray(size) && size.length === 3 ? `${size.map((v) => +Number(v).toFixed(1)).join(' × ')} mm` : null;
}

export function piecesText(geometry) {
  const n = geometry?.pieces?.length ?? 0;
  if (!n) return null;
  if (geometry.style === 'lid_base') return `${n} printed sheets (lid and base)`;
  return n === 1 ? '1 printed sheet' : `${n} printed sheets`;
}

/** Smooth start and stop for the fold animation (t and the result in [0, 1]). */
export function ease(t) {
  const x = Math.min(1, Math.max(0, t));
  return x < 0.5 ? 4 * x * x * x : 1 - (-2 * x + 2) ** 3 / 2;
}

/** The crease lines of a piece (its panels' hinges), for the flat sheet drawing. */
export function creases(piece) {
  return piece.panels.filter((p) => p.hinge).map((p) => p.hinge);
}

/** An SVG points string of a polyline or polygon in page mm. */
export function points(line) {
  return line.map(([x, y]) => `${x},${y}`).join(' ');
}

// ------------------------------------------------------------------ draft (sides still to be painted)

export const SIDES = ['front', 'back', 'left', 'right', 'top', 'bottom'];

/**
 * What the Box tab says about a draft (box_net.py --draft): null when every side has its art, else
 * {painted, total, missing, text} ("Draft: 3 of 6 sides painted", missing in the order of SIDES).
 */
export function draftInfo(missing) {
  if (!Array.isArray(missing) || !missing.length) return null;
  const left = SIDES.filter((side) => missing.includes(side));
  const painted = SIDES.length - left.length;
  const text = painted ? `Draft: ${painted} of ${SIDES.length} sides painted` : 'Draft: no side painted yet';
  return { painted, total: SIDES.length, missing: left, text };
}

/** A project file's URL that changes with the tab's rev, so a redrawn texture is never taken from the cache. */
export function freshUrl(url, rev) {
  return rev ? `${url}?v=${rev}` : url;
}

// ------------------------------------------------------------------ the Texts panel

/** The label of a box text: project.json -> texts_labels, else the key in words ("set_name" -> "Set name"). */
export function textLabel(key, labels = {}) {
  if (typeof labels?.[key] === 'string' && labels[key].trim()) return labels[key];
  const words = key.replace(/[_-]+/g, ' ').trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** A text gets a textarea when it has a line break or is longer than one short line. */
export function isMultiline(value) {
  return typeof value === 'string' && (value.includes('\n') || value.length > 50);
}

// control characters the server refuses (a line break is fine)
const CONTROL = /(?!\n)[\p{Cc}\p{Cf}\p{Zl}\p{Zp}]/u;      // as the server: Unicode categories Cc Cf Zl Zp

/** Why the server would refuse a text, or null. */
export function textProblem(value, max = 300) {
  if (value.length > max) return `At most ${max} characters (this has ${value.length}).`;
  if (CONTROL.test(value)) return 'Holds an invisible control character.';
  return null;
}

/** {key: text} of the fields whose text differs from project.json (an empty field equals a text not decided yet). */
export function changedTexts(texts, edited) {
  const out = {};
  for (const [key, value] of Object.entries(edited ?? {})) {
    if (!(key in (texts ?? {}))) continue;
    if (value !== (texts[key] ?? '')) out[key] = value;
  }
  return out;
}

/**
 * The panel's status line for the last rebuild: {tone: 'busy' | 'ok' | 'warn' | 'info', text, output} or null.
 * `rebuild`: whether Claude registered a rebuild.
 */
export function jobStatus(job, rebuild) {
  if (!job) return rebuild ? null : { tone: 'info', text: 'Your texts are saved in the project. Claude redraws the box when you ask in chat.', output: [] };
  const output = Array.isArray(job.output) ? job.output : [];
  if (job.state === 'running') return { tone: 'busy', text: 'Updating the box…', output };
  if (job.state === 'done') return { tone: 'ok', text: 'The box shows your new text.', output };
  if (job.state === 'failed') return { tone: 'warn', text: `The box could not be redrawn: ${job.error ?? 'unknown error'}. Tell Claude.`, output };
  return { tone: 'info', text: 'Saved. Claude will redraw the box: tell Claude in chat.', output };
}
