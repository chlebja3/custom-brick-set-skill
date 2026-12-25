// The Tutorial tab's booklet logic: spreads in reading order, flipping, the steps on a spread and each step's new
// parts. Pages are numbered from 1, as printed; `n` is the number of pages.
import { tidyTitle } from './selection.js';

/** Zoom factors of the book view; 1 fits the whole spread. */
export const ZOOMS = [1, 1.25, 1.5, 2, 3];

/**
 * A manifest page as {file, thumb, screen}: the print page and its two web-size copies (studio/pages/). The page only
 * ever loads the copies; an entry from an older plugin (a bare print path) has none, so it falls back to the file.
 */
export function pageImages(entry) {
  if (typeof entry === 'string') return { file: entry, thumb: entry, screen: entry };
  return { file: entry.file, thumb: entry.thumb ?? entry.file, screen: entry.screen ?? entry.file };
}

/** The spreads of an n-page booklet: the cover alone, then pages 2–3, 4–5, …; a last even page stands alone. */
export function spreads(n) {
  if (n < 1) return [];
  const out = [[1]];
  for (let page = 2; page <= n; page += 2) out.push(page + 1 <= n ? [page, page + 1] : [page]);
  return out;
}

/** A saved page as a page of the booklet (anything that is not a whole page number reads as the cover). */
export function clampPage(page, n) {
  if (!Number.isInteger(page) || n < 1) return 1;
  return Math.min(Math.max(page, 1), n);
}

/** The spread that shows `page`. */
export function spreadOf(page, n) {
  const at = clampPage(page, n);
  return spreads(n).find((spread) => spread.includes(at)) ?? [];
}

/** The first page of the spread `delta` spreads away from the one showing `page` (it stays put at either end). */
export function flip(page, n, delta) {
  const all = spreads(n);
  const at = all.findIndex((spread) => spread.includes(clampPage(page, n)));
  return all[Math.min(Math.max(at + delta, 0), all.length - 1)][0];
}

/** The page a key turns to (←/→ and PageUp/PageDown a spread, Home/End the ends), or null when the key does nothing here. */
export function pageForKey(key, page, n) {
  if (n < 1) return null;
  const current = clampPage(page, n);
  const next_ = () => flip(current, n, 1);
  const previous = () => flip(current, n, -1);
  const moves = { ArrowRight: next_, ArrowLeft: previous, PageDown: next_, PageUp: previous,
                  Home: () => 1, End: () => spreads(n).at(-1)[0] };
  if (!(key in moves)) return null;
  const next = moves[key]();
  return spreadOf(next, n).includes(current) ? null : next;
}

/**
 * The steps printed on `pages`, in booklet order, each with `k`: its place in the manifest's list (the order the step
 * models were packed in). `k` is a step's identity: the printed number `step` starts again in every sub-build.
 */
export function stepsOn(steps, pages) {
  return (steps ?? []).map((step, k) => ({ ...step, k })).filter((step) => pages.includes(step.page));
}

/** The step to show in 3D: the chosen one (by `k`) when it is on the spread, else the first on `page`, else the spread's first. */
export function stepShown(onSpread, page, chosen) {
  return onSpread.find((step) => step.k === chosen) ?? onSpread.find((step) => step.page === page) ??
    onSpread[0] ?? null;
}

/** Printed step numbers as text: "3", "3–5" for a run, "4, 1" when a sub-build starts on the page. */
export function stepNumbers(numbers) {
  const run = numbers.every((number, i) => i === 0 || number === numbers[i - 1] + 1);
  if (numbers.length > 1 && run) return `${numbers[0]}–${numbers.at(-1)}`;
  return numbers.join(', ');
}

/** A short name for a page: Cover, Step 3 / Steps 3–5, Finished model (a pNN_finished.png page), Parts (the parts list). */
export function pageLabel(page, files, steps) {
  if (page === 1) return 'Cover';
  const file = files[page - 1] ?? '';
  if (/_finished\.png$/.test(file)) return 'Finished model';
  const numbers = stepsOn(steps, [page]).map((step) => step.step);
  if (numbers.length) return `${numbers.length === 1 ? 'Step' : 'Steps'} ${stepNumbers(numbers)}`;
  return 'Parts';
}

const lineKey = (entry) => `${entry.submodel}\n${entry.line}\n${entry.part}`;

/**
 * The index numbers `n` of a step's new parts. The packer flags them ("new": true). An index without flags falls back
 * to a derivation: the parts of this step that the previous step's index does not have, matched by submodel, line and
 * part (a line placed twice counts twice). Without flags and without a previous step, every part is new.
 */
export function newNumbers(index, previous = null) {
  if (!index) return [];
  if (index.some((entry) => 'new' in entry)) return index.filter((entry) => entry.new === true).map((entry) => entry.n);
  if (!previous) return index.map((entry) => entry.n);
  const left = new Map();
  for (const entry of previous) left.set(lineKey(entry), (left.get(lineKey(entry)) ?? 0) + 1);
  const out = [];
  for (const entry of index) {
    const have = left.get(lineKey(entry)) ?? 0;
    if (have > 0) left.set(lineKey(entry), have - 1);
    else out.push(entry.n);
  }
  return out;
}

/** The new parts as [{count, title, colour}], one row per part and colour, in the order they are placed. */
export function newPartsList(index, numbers) {
  const wanted = new Set(numbers);
  const rows = new Map();
  for (const entry of index ?? []) {
    if (!wanted.has(entry.n)) continue;
    const key = `${entry.part}\n${entry.colour}`;
    if (!rows.has(key)) {
      rows.set(key, { count: 0, title: tidyTitle(entry.title ?? entry.part),
                      colour: String(entry.colour_name ?? entry.colour).replaceAll('_', ' ') });
    }
    rows.get(key).count += 1;
  }
  return [...rows.values()];
}

/** The page height (px) at which a spread of `pages` pages (width/height `aspect` each) fits the well, less `pad`. */
export function fitHeight(width, height, pages, aspect, pad) {
  const free = Math.max(0, height - 2 * pad);
  const byWidth = Math.max(0, width - 2 * pad) / (pages * aspect);
  return Math.min(free, byWidth);
}
