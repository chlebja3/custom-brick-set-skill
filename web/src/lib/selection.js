// The bricks the user selected in the Scene tab, as saved in state.json (scene.selected).
//
// An entry is {version, submodel, line, part, colour} plus {n, title, colour_name} copied from the packed model's
// brick index (tools/studio_pack.py), so Claude can find the MPD line: `colour` is the LDraw code as a number (a direct
// colour such as 0x2FF0000 stays text). A brick belongs to the version it was picked in.
//
// A brick's identity is its MPD line (version + submodel + line): that is what Claude edits. A submodel placed several
// times puts several copies of that line in the model; selecting any copy selects the line, i.e. every copy.

const KEYS = ['submodel', 'line', 'part'];

/** The state entry for a brick of the index of `version`. */
export function entryFor(brick, version) {
  const code = String(brick.colour);
  const entry = { version, submodel: brick.submodel, line: brick.line, part: brick.part,
    colour: /^\d+$/.test(code) ? Number(code) : code };
  if (brick.n !== undefined) entry.n = brick.n;
  if (brick.title !== undefined) entry.title = brick.title;
  if (brick.colour_name !== undefined) entry.colour_name = brick.colour_name;
  return entry;
}

function same(a, b) {
  return a.version === b.version && a.submodel === b.submodel && a.line === b.line;
}

export function isSelected(selected, entry) {
  return selected.some((other) => same(other, entry));
}

/** Add the brick, or take it out when it is already selected. */
export function toggleBrick(selected, entry) {
  return isSelected(selected, entry) ? selected.filter((other) => !same(other, entry)) : [...selected, entry];
}

export function clearSelection() {
  return [];
}

/**
 * The selection after a click on `brick` (an index entry, or null for empty space) in `version`: a plain click selects
 * only that brick (empty space clears), shift-click toggles it (empty space changes nothing). A selection holds bricks
 * of one version only, so bricks picked in another version are dropped.
 */
export function pick(selected, brick, version, { shift }) {
  const kept = selected.filter((entry) => entry.version === version);
  if (!brick) return shift ? kept : clearSelection();
  const entry = entryFor(brick, version);
  return shift ? toggleBrick(kept, entry) : [entry];
}

/** The selection without repeated lines (a hand-edited state.json may hold the same line twice); the first one stays. */
export function dedupe(selected) {
  return selected.filter((entry, i) => selected.findIndex((other) => same(other, entry)) === i);
}

/** True when two selections hold the same bricks in the same order (nothing to save). */
export function sameSelection(a, b) {
  return a.length === b.length && a.every((entry, i) => same(entry, b[i]));
}

/** The index entries that are copies of the entry's MPD line (same submodel, line and part). */
export function copiesOf(entry, index) {
  return index.filter((brick) => KEYS.every((key) => brick[key] === entry[key]));
}

/** The index numbers `n` to highlight in `version`: every copy of each selected line that still matches the index. */
export function shownNumbers(selected, version, index) {
  const out = [];
  for (const entry of selected) {
    if (entry.version !== version) continue;
    for (const brick of copiesOf(entry, index)) if (!out.includes(brick.n)) out.push(brick.n);
  }
  return out;
}

/** "Brick  2 x  4" -> "Brick 2×4". */
export function tidyTitle(title) {
  let text = String(title).replace(/\s+/g, ' ').trim();
  while (/(\d) ?x ?(\d)/.test(text)) text = text.replace(/(\d) ?x ?(\d)/, '$1×$2');
  return text;
}

/** "tree_trunk.ldr" -> "tree trunk"; the main model has no name of its own (null). */
export function submodelName(submodel, main) {
  if (!submodel || submodel === main) return null;
  return submodel.replace(/\.(ldr|mpd|dat)$/i, '').replaceAll('_', ' ');
}

/** "#42 · Brick 2×4 · Reddish Brown · (tree)", with " · 2 copies" when the line is placed `copies` times. */
export function brickLabel(entry, main, copies = 1) {
  const words = entry.title !== undefined
    ? [...(entry.n !== undefined ? [`#${entry.n}`] : []), tidyTitle(entry.title),
       String(entry.colour_name ?? `colour ${entry.colour}`).replaceAll('_', ' ')]
    : [entry.part, `colour ${entry.colour}`];
  const where = submodelName(entry.submodel, main);
  if (where) words.push(`(${where})`);
  if (copies > 1) words.push(`${copies} copies`);
  return words.join(' · ');
}
