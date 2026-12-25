import { describe, expect, it } from 'vitest';
import { buildState, problemSelection, problemsOf } from './problems.js';
import { shownNumbers } from './selection.js';

const overlap = {
  kind: 'overlap',
  text: 'Tile 2 x 2 with Groove (Tan) in path.ldr, line 39 and Brick 1 x 4 (Dark Green) in hedge.ldr, line 49 are inside each other.',
  parts: [
    { submodel: 'path.ldr', line: 39, part: '3068b.dat', colour: 19, n: 8 },
    { submodel: 'hedge.ldr', line: 49, part: '3010.dat', colour: 288, n: 14 },
  ],
};

// A submodel placed twice: the flower bed's plate is one MPD line with two copies.
const floating = {
  kind: 'floating',
  text: 'Plate 2 x 4 (Brown) in flowers.ldr, line 3 touches no other part.',
  parts: [
    { submodel: 'flowers.ldr', line: 3, part: '3020.dat', colour: 70, n: 30 },
    { submodel: 'flowers.ldr', line: 3, part: '3020.dat', colour: 70, n: 40 },
  ],
};

const index = [
  { n: 8, submodel: 'path.ldr', line: 39, part: '3068b.dat', colour: '19', title: 'Tile  2 x  2 with Groove', colour_name: 'Tan' },
  { n: 14, submodel: 'hedge.ldr', line: 49, part: '3010.dat', colour: '288', title: 'Brick  1 x  4', colour_name: 'Dark_Green' },
  { n: 30, submodel: 'flowers.ldr', line: 3, part: '3020.dat', colour: '70', title: 'Plate  2 x  4', colour_name: 'Reddish_Brown' },
  { n: 40, submodel: 'flowers.ldr', line: 3, part: '3020.dat', colour: '70', title: 'Plate  2 x  4', colour_name: 'Reddish_Brown' },
];

describe('buildState', () => {
  it('tells a version not checked (null or no key), checked and fine (empty list), and with problems', () => {
    expect(buildState({ id: 'v1', problems: null })).toBe('unchecked');
    expect(buildState({ id: 'v1' })).toBe('unchecked');
    expect(buildState(null)).toBe('unchecked');
    expect(buildState({ id: 'v1', problems: [] })).toBe('ok');
    expect(buildState({ id: 'v1', problems: [overlap] })).toBe('problems');
  });

  it('lists the problems only when there are some', () => {
    expect(problemsOf({ problems: null })).toEqual([]);
    expect(problemsOf({})).toEqual([]);
    expect(problemsOf({ problems: [overlap, floating] })).toEqual([overlap, floating]);
  });
});

describe('problemSelection', () => {
  it('selects the MPD line of each part, in the version, as a click on the brick would', () => {
    const picked = problemSelection(overlap, 'v2', index);
    expect(picked).toEqual([
      { version: 'v2', submodel: 'path.ldr', line: 39, part: '3068b.dat', colour: 19, n: 8,
        title: 'Tile  2 x  2 with Groove', colour_name: 'Tan' },
      { version: 'v2', submodel: 'hedge.ldr', line: 49, part: '3010.dat', colour: 288, n: 14,
        title: 'Brick  1 x  4', colour_name: 'Dark_Green' },
    ]);
    expect(shownNumbers(picked, 'v2', index)).toEqual([8, 14]);
  });

  it('keeps one entry for a line placed several times, and that entry outlines every copy', () => {
    const picked = problemSelection(floating, 'v2', index);
    expect(picked).toHaveLength(1);
    expect(picked[0]).toMatchObject({ submodel: 'flowers.ldr', line: 3, n: 30 });
    expect(shownNumbers(picked, 'v2', index)).toEqual([30, 40]);
  });

  it('works from the problem alone before the brick index is loaded', () => {
    expect(problemSelection(overlap, 'v2')).toEqual([
      { version: 'v2', submodel: 'path.ldr', line: 39, part: '3068b.dat', colour: 19, n: 8 },
      { version: 'v2', submodel: 'hedge.ldr', line: 49, part: '3010.dat', colour: 288, n: 14 },
    ]);
    expect(problemSelection({ kind: 'overlap', text: 'x' }, 'v2')).toEqual([]);
  });
});
