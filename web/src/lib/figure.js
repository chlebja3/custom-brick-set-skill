// Figures tab logic: which candidate parts make up the figure on screen, and where each one goes.
//
// A person in the figures manifest (tools/minifig_parts.py shortlist) has `slots: {hair: [candidate], ...}` and
// `pick: {slot: id}`; the rig says where each slot's packed file is placed (`rig.at[candidate.at]`, a row-major 4x4 in
// LDraw units and axes). The combination on screen is `{slot: id}`, saved as state.figures[name].combo. The extra
// slot starts with X0, "nothing in hand" (`empty: true`, no file): the figure is shown with an empty hand.

export const SLOTS = ['hair', 'head', 'torso', 'legs', 'extra'];
export const SLOT_NAMES = { hair: 'Hair', head: 'Face', torso: 'Torso', legs: 'Legs', extra: 'Extra' };

const projectUrl = (file) => `/project/${file}`;

/** {candidate, index} of `id` in a slot's list (index -1 and candidate null if it is not there). */
export function candidateAt(list, id) {
  const index = (list ?? []).findIndex((c) => c.id === id);
  return { candidate: index < 0 ? null : list[index], index };
}

/** The id `delta` steps from `id`, wrapping at both ends; an unknown id starts at the first candidate. */
export function stepId(list, id, delta) {
  if (!list?.length) return null;
  const { index } = candidateAt(list, id);
  if (index < 0) return list[0].id;
  return list[(((index + delta) % list.length) + list.length) % list.length].id;
}

/** The combination to show: Claude's pick, overridden by saved choices that are still candidates. */
export function resolveCombo(person, saved) {
  const combo = {};
  for (const slot of SLOTS) {
    const list = person.slots?.[slot] ?? [];
    if (!list.length) continue;
    const wanted = saved?.[slot];
    if (candidateAt(list, wanted).candidate) combo[slot] = wanted;
    else if (candidateAt(list, person.pick?.[slot]).candidate) combo[slot] = person.pick[slot];
    else combo[slot] = list[0].id;
  }
  return combo;
}

/** {slot: candidate} for a combination. */
export function chosen(person, combo) {
  const out = {};
  for (const slot of SLOTS) {
    const { candidate } = candidateAt(person.slots?.[slot], combo[slot]);
    if (candidate) out[slot] = candidate;
  }
  return out;
}

/**
 * The parts of the figure: [{slot, url, matrix, fallback}] in slot order. A printed candidate (`textured`) shows its
 * print; `fallback` is its plain stand-in (or null), which the viewer shows only when the print's picture fails to load.
 */
export function assemble(rig, candidates) {
  const parts = [];
  for (const slot of SLOTS) {
    const candidate = candidates[slot];
    if (!candidate || isEmpty(candidate)) continue;
    const matrix = rig.at?.[candidate.at];
    if (!matrix) throw new Error(`The figure rig has no position "${candidate.at}" (for ${candidate.id}).`);
    const fallback = candidate.textured && candidate.standin?.file ? projectUrl(candidate.standin.file) : null;
    parts.push({ slot, url: projectUrl(candidate.file), matrix, fallback });
  }
  return parts;
}

/** Whether a candidate is "nothing" (X0, an empty hand): no part to show. */
export function isEmpty(candidate) {
  return Boolean(candidate?.empty) || !candidate?.file;
}

/** "H3 F2 T1 L2 X1" */
export function comboLabel(combo) {
  return SLOTS.filter((slot) => combo[slot]).map((slot) => combo[slot]).join(' ');
}

/** "Anna: H3 F2 T1 L2 X1", what the copy button puts on the clipboard. */
export function copyText(name, combo) {
  return `${name}: ${comboLabel(combo)}`;
}

export function sameCombo(a, b) {
  return SLOTS.every((slot) => (a?.[slot] ?? null) === (b?.[slot] ?? null));
}

export function isStarred(stars, combo) {
  return (stars ?? []).some((star) => sameCombo(star, combo));
}

/** The star list with the combination added, or removed when it is already there. */
export function toggleStar(stars, combo) {
  const list = stars ?? [];
  if (isStarred(list, combo)) return list.filter((star) => !sameCombo(star, combo));
  const copy = Object.fromEntries(SLOTS.filter((slot) => combo[slot]).map((slot) => [slot, combo[slot]]));
  return [...list, copy];
}

/** Whether the combination is exactly Claude's pick. */
export function isPick(person, combo) {
  return sameCombo(resolveCombo(person, person.pick), combo);
}
