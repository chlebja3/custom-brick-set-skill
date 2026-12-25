import { describe, expect, it } from 'vitest';
import { brickLabel, clearSelection, copiesOf, dedupe, entryFor, isSelected, pick, sameSelection, shownNumbers, submodelName, tidyTitle,
  toggleBrick } from './selection.js';

const index = [
  { n: 1, submodel: 'park.ldr', line: 3, part: '3811.dat', colour: '2', colour_name: 'Green', title: 'Baseplate  32 x  32' },
  { n: 2, submodel: 'tree.ldr', line: 2, part: '3005.dat', colour: '6', colour_name: 'Brown', title: 'Brick  1 x  1' },
  { n: 42, submodel: 'tree.ldr', line: 5, part: '3001.dat', colour: '70', colour_name: 'Reddish_Brown', title: 'Brick  2 x  4' },
  { n: 43, submodel: 'sign.ldr', line: 1, part: 'custom-sign', colour: '0x2FF0000', colour_name: '0x2FF0000', title: 'Sign' },
];

describe('entryFor', () => {
  it('copies the index entry with its version, and the colour as the LDraw code number', () => {
    expect(entryFor(index[2], 'v3')).toEqual({ version: 'v3', submodel: 'tree.ldr', line: 5, part: '3001.dat', colour: 70,
      n: 42, title: 'Brick  2 x  4', colour_name: 'Reddish_Brown' });
  });
  it('keeps a direct colour (not a number) as text and leaves out what the index lacks', () => {
    const entry = entryFor({ n: 1, submodel: 'a.ldr', line: 1, part: 'x.dat', colour: '0x2FF0000' }, 'v1');
    expect(entry).toEqual({ version: 'v1', submodel: 'a.ldr', line: 1, part: 'x.dat', colour: '0x2FF0000', n: 1 });
  });
});

describe('selecting', () => {
  const a = entryFor(index[1], 'v3');
  const b = entryFor(index[2], 'v3');

  it('a plain click selects only that brick; a click on nothing clears', () => {
    expect(pick([a], index[2], 'v3', { shift: false })).toEqual([b]);
    expect(pick([a, b], null, 'v3', { shift: false })).toEqual([]);
  });
  it('shift-click toggles a brick in or out; shift-click on nothing keeps the selection', () => {
    expect(pick([a], index[2], 'v3', { shift: true })).toEqual([a, b]);
    expect(pick([a, b], index[1], 'v3', { shift: true })).toEqual([b]);
    expect(pick([a], null, 'v3', { shift: true })).toEqual([a]);
  });
  it('toggle and clear return new lists and leave the input alone', () => {
    const list = [a];
    expect(toggleBrick(list, b)).toEqual([a, b]);
    expect(toggleBrick(list, a)).toEqual([]);
    expect(list).toEqual([a]);
    expect(clearSelection()).toEqual([]);
  });
  it('the same line in another version is another brick', () => {
    expect(isSelected([a], entryFor(index[1], 'v4'))).toBe(false);
  });
  it('a selection holds one version: any click drops bricks picked in another version', () => {
    const old = entryFor(index[1], 'v2');
    expect(pick([old], index[2], 'v3', { shift: false })).toEqual([b]);
    expect(pick([old, a], index[2], 'v3', { shift: true })).toEqual([a, b]);
    expect(pick([old, a], null, 'v3', { shift: true })).toEqual([a]);
  });
});

describe('shownNumbers', () => {
  it('highlights only bricks of the shown version that still match its index', () => {
    const selected = [entryFor(index[1], 'v3'), entryFor(index[2], 'v2'), { ...entryFor(index[3], 'v3'), part: 'other.dat' },
      entryFor(index[0], 'v3')];
    expect(shownNumbers(selected, 'v3', index)).toEqual([2, 1]);
  });
  it('finds an entry without `n` by submodel and line', () => {
    const bare = { version: 'v3', submodel: 'tree.ldr', line: 5, part: '3001.dat', colour: 70 };
    expect(shownNumbers([bare], 'v3', index)).toEqual([42]);
  });
});

describe('labels', () => {
  it('tidies LDraw titles: single spaces and 2×4', () => {
    expect(tidyTitle('Brick  2 x  4')).toBe('Brick 2×4');
    expect(tidyTitle('Plate  1 x  2 x  3 with Clip')).toBe('Plate 1×2×3 with Clip');
    expect(tidyTitle('Minifig Hat')).toBe('Minifig Hat');
  });
  it('names a submodel without its extension, and the main model not at all', () => {
    expect(submodelName('tree_trunk.ldr', 'park.ldr')).toBe('tree trunk');
    expect(submodelName('park.ldr', 'park.ldr')).toBe(null);
  });
  it('"#42 · Brick 2×4 · Reddish Brown · (tree)"', () => {
    expect(brickLabel(entryFor(index[2], 'v3'), 'park.ldr')).toBe('#42 · Brick 2×4 · Reddish Brown · (tree)');
    expect(brickLabel(entryFor(index[0], 'v3'), 'park.ldr')).toBe('#1 · Baseplate 32×32 · Green');
  });
  it('falls back to part and colour code when the entry has no title', () => {
    expect(brickLabel({ version: 'v1', submodel: 'a.ldr', line: 4, part: '3001.dat', colour: 4 }, 'park.ldr'))
      .toBe('3001.dat · colour 4 · (a)');
  });
});

describe('sameSelection', () => {
  it('compares bricks by version, submodel and line, in order', () => {
    const a = entryFor(index[1], 'v3');
    const b = entryFor(index[2], 'v3');
    expect(sameSelection([a, b], [{ ...a }, { ...b }])).toBe(true);
    expect(sameSelection([a, b], [b, a])).toBe(false);
    expect(sameSelection([], [])).toBe(true);
    expect(sameSelection([a], [])).toBe(false);
  });
});

describe('a submodel placed twice (one MPD line, two copies in the model)', () => {
  const twice = [
    { n: 6, submodel: 'flowerbed.ldr', line: 3, part: '3062b.dat', colour: '4', colour_name: 'Red', title: 'Brick  1 x  1 Round' },
    { n: 7, submodel: 'flowerbed.ldr', line: 4, part: '4073.dat', colour: '4', colour_name: 'Red', title: 'Plate  1 x  1 Round' },
    { n: 8, submodel: 'flowerbed.ldr', line: 3, part: '3062b.dat', colour: '4', colour_name: 'Red', title: 'Brick  1 x  1 Round' },
    { n: 9, submodel: 'flowerbed.ldr', line: 4, part: '4073.dat', colour: '4', colour_name: 'Red', title: 'Plate  1 x  1 Round' },
  ];

  it('selecting copy 1 then shift-clicking copy 2 removes the line', () => {
    const one = pick([], twice[1], 'v1', { shift: false });
    expect(one).toEqual([entryFor(twice[1], 'v1')]);
    expect(pick(one, twice[3], 'v1', { shift: true })).toEqual([]);
  });
  it('highlights every copy of a selected line', () => {
    const selected = [entryFor(twice[3], 'v1'), entryFor(twice[0], 'v1')];
    expect(shownNumbers(selected, 'v1', twice)).toEqual([7, 9, 6, 8]);
    expect(copiesOf(selected[0], twice).map((b) => b.n)).toEqual([7, 9]);
  });
  it('says how many copies the line has', () => {
    expect(brickLabel(entryFor(twice[1], 'v1'), 'park.ldr', 2)).toBe('#7 · Plate 1×1 Round · Red · (flowerbed) · 2 copies');
  });
  it('dedupe drops a repeated line (hand-edited state), keeping the first', () => {
    const a = entryFor(twice[1], 'v1');
    const b = entryFor(twice[3], 'v1');
    const c = entryFor(twice[0], 'v1');
    expect(dedupe([a, c, b])).toEqual([a, c]);
    expect(dedupe([])).toEqual([]);
  });
});
