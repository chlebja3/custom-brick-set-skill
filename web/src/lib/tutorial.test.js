import { describe, expect, it } from 'vitest';
import { ZOOMS, clampPage, pageImages, fitHeight, flip, newNumbers, newPartsList, pageForKey, pageLabel, spreadOf, spreads,
         stepNumbers, stepShown, stepsOn } from './tutorial.js';

describe('spreads', () => {
  it('puts the cover alone, then two pages a spread, and a last even page alone', () => {
    expect(spreads(8)).toEqual([[1], [2, 3], [4, 5], [6, 7], [8]]);
    expect(spreads(7)).toEqual([[1], [2, 3], [4, 5], [6, 7]]);
    expect(spreads(2)).toEqual([[1], [2]]);
    expect(spreads(1)).toEqual([[1]]);
    expect(spreads(0)).toEqual([]);
  });
  it('maps any page to its spread', () => {
    expect(spreadOf(1, 8)).toEqual([1]);
    expect(spreadOf(2, 8)).toEqual([2, 3]);
    expect(spreadOf(3, 8)).toEqual([2, 3]);
    expect(spreadOf(8, 8)).toEqual([8]);
    expect(spreadOf(99, 8)).toEqual([8]);
    expect(spreadOf(1, 0)).toEqual([]);
  });
  it('clamps a saved page into the booklet', () => {
    expect(clampPage(5, 8)).toBe(5);
    expect(clampPage(12, 8)).toBe(8);
    expect(clampPage(0, 8)).toBe(1);
    expect(clampPage(undefined, 8)).toBe(1);
    expect(clampPage(2.7, 8)).toBe(1);
    expect(clampPage(3, 0)).toBe(1);
  });
});

describe('flipping', () => {
  it('moves a whole spread and lands on its first page', () => {
    expect(flip(1, 8, 1)).toBe(2);
    expect(flip(3, 8, 1)).toBe(4);
    expect(flip(3, 8, -1)).toBe(1);
    expect(flip(7, 8, 1)).toBe(8);
  });
  it('stays put at either end', () => {
    expect(flip(1, 8, -1)).toBe(1);
    expect(flip(8, 8, 1)).toBe(8);
  });
  it('turns keys into pages, and ignores other keys', () => {
    expect(pageForKey('ArrowRight', 2, 8)).toBe(4);
    expect(pageForKey('ArrowLeft', 2, 8)).toBe(1);
    expect(pageForKey('Home', 5, 8)).toBe(1);
    expect(pageForKey('End', 5, 8)).toBe(8);
    expect(pageForKey('ArrowRight', 8, 8)).toBe(null);       // nothing to do at the end
    expect(pageForKey('ArrowLeft', 1, 8)).toBe(null);
    expect(pageForKey('Home', 1, 8)).toBe(null);
    expect(pageForKey('a', 3, 8)).toBe(null);
    expect(pageForKey('PageDown', 2, 8)).toBe(4);
    expect(pageForKey('PageUp', 2, 8)).toBe(1);
    expect(pageForKey('ArrowRight', 1, 0)).toBe(null);
  });
});

const steps = [
  { page: 2, step: 1, model: { file: 's1.ldr', index: 's1.index.json' } },
  { page: 2, step: 2, model: { file: 's2.ldr', index: 's2.index.json' } },
  { page: 3, step: 3, model: null },
  { page: 4, step: 4, model: { file: 's4.ldr', index: 's4.index.json' } },
];

describe('steps on a spread', () => {
  it('lists the steps of the shown pages in booklet order, numbered by their place in the list', () => {
    expect(stepsOn(steps, [2, 3]).map((s) => s.step)).toEqual([1, 2, 3]);
    expect(stepsOn(steps, [3, 4]).map((s) => s.k)).toEqual([2, 3]);
    expect(stepsOn(steps, [1])).toEqual([]);
    expect(stepsOn(undefined, [2])).toEqual([]);
  });
  it('shows the chosen step, else the first step of the page turned to, else the first of the spread', () => {
    const on = stepsOn(steps, [2, 3]);
    expect(stepShown(on, 3, 1).step).toBe(2);
    expect(stepShown(on, 3, null).step).toBe(3);
    expect(stepShown(on, 2, 7).step).toBe(1);
    expect(stepShown(stepsOn(steps, [4, 5]), 5, null).step).toBe(4);
  });
  it('tells apart steps with the same printed number (a sub-build starts again at 1)', () => {
    const restart = [{ page: 2, step: 1, model: null }, { page: 3, step: 1, model: null }];
    const on = stepsOn(restart, [2, 3]);
    expect(stepShown(on, 2, 1).page).toBe(3);
    expect(stepShown(on, 3, null).k).toBe(1);
    expect(stepNumbers([3, 4, 5])).toBe('3–5');
    expect(stepNumbers([4, 1])).toBe('4, 1');
    expect(stepNumbers([2])).toBe('2');
    expect(stepShown([], 1, null)).toBe(null);
  });
  it('names each page', () => {
    const files = ['print/pages/p01.png', 'print/pages/p02.png', 'print/pages/p03.png', 'print/pages/p04.png',
                   'print/pages/p05_finished.png', 'print/pages/p06.png', 'print/pages/p07.png', 'print/pages/p08.png'];
    expect(pageLabel(1, files, steps)).toBe('Cover');
    expect(pageLabel(2, files, steps)).toBe('Steps 1–2');
    expect(pageLabel(4, files, steps)).toBe('Step 4');
    expect(pageLabel(5, files, steps)).toBe('Finished model');
    expect(pageLabel(6, files, steps)).toBe('Parts');
    expect(pageLabel(8, files, steps)).toBe('Parts');
  });
});

describe('new parts of a step', () => {
  const index = [
    { n: 1, submodel: 'a.ldr', line: 3, part: '3001.dat', colour: '4', title: 'Brick  2 x  4', colour_name: 'Red', new: false },
    { n: 2, submodel: 'a.ldr', line: 4, part: '3001.dat', colour: '4', title: 'Brick  2 x  4', colour_name: 'Red', new: true },
    { n: 3, submodel: 'a.ldr', line: 5, part: '3001.dat', colour: '4', title: 'Brick  2 x  4', colour_name: 'Red', new: true },
    { n: 4, submodel: 'b.ldr', line: 2, part: '3024.dat', colour: '1', title: 'Plate  1 x  1', colour_name: 'Blue', new: true },
  ];
  it('uses the packer\'s "new" flags', () => {
    expect(newNumbers(index)).toEqual([2, 3, 4]);
    expect(newNumbers(index, [])).toEqual([2, 3, 4]);         // flags win over a derivation
  });
  it('without flags, takes what the previous step did not have (by submodel, line and part)', () => {
    const plain = index.map(({ new: _, ...entry }) => entry);
    const previous = [plain[0], { ...plain[1], n: 7 }];
    expect(newNumbers(plain, previous)).toEqual([3, 4]);
    // a repeated submodel places the same line twice: each copy counts once
    const twice = [plain[3], { ...plain[3], n: 5 }];
    expect(newNumbers(twice, [plain[3]])).toEqual([5]);
  });
  it('without flags and no previous step, everything is new', () => {
    const plain = index.map(({ new: _, ...entry }) => entry);
    expect(newNumbers(plain, null)).toEqual([1, 2, 3, 4]);
    expect(newNumbers(null)).toEqual([]);
  });
  it('lists the new parts with counts, tidy titles and colour names', () => {
    expect(newPartsList(index, [2, 3, 4])).toEqual([
      { count: 2, title: 'Brick 2×4', colour: 'Red' },
      { count: 1, title: 'Plate 1×1', colour: 'Blue' },
    ]);
    expect(newPartsList(index, [])).toEqual([]);
  });
});

describe('zoom', () => {
  it('fits a spread into the well by height or by width', () => {
    expect(fitHeight(1000, 600, 2, 0.75, 20)).toBe(560);               // height bound
    expect(fitHeight(500, 600, 2, 0.75, 20)).toBeCloseTo(460 / 1.5);   // width bound
    expect(fitHeight(500, 600, 1, 0.75, 20)).toBe(560);
    expect(fitHeight(0, 0, 2, 0.75, 20)).toBe(0);
  });
  it('starts at fit', () => {
    expect(ZOOMS[0]).toBe(1);
  });
});

describe('page images', () => {
  it('uses the web-size copies, and falls back to the print page for an older manifest', () => {
    const entry = { file: 'print/pages/p01.png', thumb: 'studio/pages/p01-a-thumb.jpg', screen: 'studio/pages/p01-a-screen.jpg' };
    expect(pageImages(entry)).toEqual(entry);
    expect(pageImages('print/pages/p01.png')).toEqual({ file: 'print/pages/p01.png', thumb: 'print/pages/p01.png',
                                                        screen: 'print/pages/p01.png' });
  });
});
