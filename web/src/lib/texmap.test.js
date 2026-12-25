import { describe, expect, it } from 'vitest';
import { borderedUv, loaderText, parseTexmap, prepareTexmaps, projector, textureUrl } from './texmap.js';

// A square face at z = -10 (the front, LDraw's -z) and one at z = +10 (the back), each wound CCW seen from outside
// as LDraw parts are (the winding's cross product points out: -z for the front).
const FRONT = '4 16 -10 20 -10 10 20 -10 10 0 -10 -10 0 -10';
const BACK = '4 16 -10 0 10 10 0 10 10 20 10 -10 20 10';
const PLANAR = '0 !TEXMAP START PLANAR -10 0 -10 10 0 -10 -10 20 -10 face.png';

const close = (a, b) => a.every((x, i) => Math.abs(x - b[i]) < 1e-6);

describe('parseTexmap', () => {
  it('reads the method, its numbers and the picture (quoted names and a GLOSSMAP too)', () => {
    expect(parseTexmap('PLANAR 0 0 0 1 0 0 0 1 0 a.png'.split(' '))).toEqual(
      { method: 'PLANAR', numbers: [0, 0, 0, 1, 0, 0, 0, 1, 0], texture: 'a.png' });
    expect(parseTexmap('CYLINDRICAL 0 0 0 0 -1 0 0 0 -1 90 "my print.png" GLOSSMAP g.png'.split(' ')).texture).toBe('my print.png');
    expect(parseTexmap('SPHERICAL 0 0 0 0 0 -1 1 0 0 180 90 s.png'.split(' ')).numbers).toHaveLength(11);
    expect(parseTexmap('WRAPPED 0 0 0 a.png'.split(' '))).toBeNull();
    expect(parseTexmap('PLANAR 0 0 0 1 0 0 0 1'.split(' '))).toBeNull();
  });
});

describe('projector', () => {
  it('PLANAR: p1 is the top-left corner, p1->p2 the top edge, p1->p3 the left edge', () => {
    const project = projector(parseTexmap(PLANAR.split(' ').slice(3)));
    expect(project([-10, 0, -10])).toEqual([0, 0]);
    expect(project([10, 20, -10])).toEqual([1, 1]);
    expect(project([0, 5, -13])).toEqual([0.5, 0.25]);
  });

  it('CYLINDRICAL: the picture wraps the axis, its middle under p3, its top at p2', () => {
    // a cylinder standing on y = 0 (LDraw y down: its top at y = -20), the picture's middle at the front (-z), 180 degrees
    const project = projector(parseTexmap('CYLINDRICAL 0 0 0 0 -20 0 0 0 -10 180 c.png'.split(' ')));
    expect(close(project([0, 0, -10]), [0.5, 1])).toBe(true);
    expect(close(project([0, -20, -10]), [0.5, 0])).toBe(true);
    // seen from the front the picture's right side is the viewer's right: LDraw +x
    expect(close(project([10, -10, 0]), [1, 0.5])).toBe(true);
    expect(close(project([-10, -10, 0]), [0, 0.5])).toBe(true);
  });

  it('SPHERICAL: the picture is centred on p2, upright, its right to the viewer\'s right', () => {
    const project = projector(parseTexmap('SPHERICAL 0 0 0 0 0 -10 10 0 0 180 90 s.png'.split(' ')));
    expect(close(project([0, 0, -10]), [0.5, 0.5])).toBe(true);
    expect(close(project([10, 0, 0]), [1, 0.5])).toBe(true);
    expect(close(project([0, -10, 0]), [0.5, -0.5])).toBe(true);    // straight up: above a 90-degree tall picture
  });
});

describe('prepareTexmaps', () => {
  it('leaves a file without TEXMAP alone', () => {
    const text = `0 FILE a.ldr\n${FRONT}\n`;
    expect(prepareTexmaps(text)).toEqual({ text, prints: [] });
  });

  it('textures a PLANAR block\'s faces that look toward the picture, not the back', () => {
    const text = ['0 FILE head.dat', PLANAR, FRONT, BACK, '0 !TEXMAP END'].join('\n');
    const { prints } = prepareTexmaps(text);
    expect(prints).toHaveLength(1);
    expect(prints[0].texture).toBe('face.png');
    expect(prints[0].positions).toHaveLength(2 * 3 * 3);           // the front quad: two triangles
    expect(prints[0].positions.filter((_, i) => i % 3 === 2).every((z) => z === -10)).toBe(true);
  });

  it('textures the faces of a part referenced inside the block (a shirt print wrapping a torso), placed', () => {
    const text = ['0 FILE shirt.ldr', '1 16 5 0 0 1 0 0 0 1 0 0 0 1 print.dat',
      '0 FILE print.dat', PLANAR, '1 16 0 0 0 1 0 0 0 1 0 0 0 1 973.dat', '0 !TEXMAP END',
      '0 FILE 973.dat', FRONT, BACK].join('\n');
    const { prints } = prepareTexmaps(text);
    expect(prints[0].positions).toHaveLength(18);
    expect(prints[0].positions[0]).toBe(-5);                       // moved by the placement in shirt.ldr
    expect(prints[0].uvs.slice(0, 2)).toEqual([0, 1]);             // the UVs stay in the print's own frame
  });

  it('follows NEXT for one line, !: lines, and skips FALLBACK geometry', () => {
    const next = prepareTexmaps(['0 FILE a.dat', '0 !TEXMAP NEXT PLANAR -10 0 -10 10 0 -10 -10 20 -10 n.png', FRONT, FRONT].join('\n'));
    expect(next.prints[0].positions).toHaveLength(18);
    const text = ['0 FILE a.dat', PLANAR, `0 !: ${FRONT}`, '0 !TEXMAP FALLBACK', '3 4 0 0 0 1 0 0 0 1 0', '0 !TEXMAP END', FRONT].join('\n');
    const got = prepareTexmaps(text);
    expect(got.prints[0].positions).toHaveLength(18);
    expect(got.text).toContain(`\n${FRONT}\n0 !TEXMAP FALLBACK\n0 !TEXMAP END\n${FRONT}`);
    expect(got.text).not.toContain('3 4 0 0 0');
  });

  it('ends a START at the end of its file', () => {
    const text = ['0 FILE m.ldr', '1 16 0 0 0 1 0 0 0 1 0 0 0 1 p.dat', FRONT, '0 FILE p.dat', PLANAR, FRONT].join('\n');
    expect(prepareTexmaps(text).prints[0].positions).toHaveLength(18);
  });
});

describe('loaderText', () => {
  it('keeps fallback geometry out only inside its block', () => {
    const text = ['0 FILE a.dat', PLANAR, '0 !TEXMAP FALLBACK', 'x', '0 !TEXMAP END', 'y'].join('\n');
    expect(loaderText(text).split('\n')).toEqual(['0 FILE a.dat', PLANAR, '0 !TEXMAP FALLBACK', '0 !TEXMAP END', 'y']);
  });
});

describe('pictures', () => {
  it('maps a UV onto the picture inside its one-pixel transparent frame, v up', () => {
    expect(borderedUv([0, 0], 8, 8)).toEqual([0.1, 0.9]);
    expect(close(borderedUv([1, 1], 8, 8), [0.9, 0.1])).toBe(true);
  });

  it('finds a picture beside the packed file', () => {
    expect(textureUrl('textures/face-ab12.png', '/project/studio/models/figures/A-F1-x.ldr', 'http://127.0.0.1:8765/#figures'))
      .toBe('http://127.0.0.1:8765/project/studio/models/figures/textures/face-ab12.png');
  });
});
