import { describe, expect, it, vi } from 'vitest';
import { BoxGeometry, Group, LineSegments, Mesh, MeshStandardMaterial, Texture } from 'three';
import { brickGroups, disposeTree, embeddedFileMap, outlineParts } from './viewer.js';

function group(fileName, type, ...children) {
  const g = new Group();
  g.userData = { fileName, type };
  g.add(...children);
  return g;
}

describe('brickGroups', () => {
  it('lists the placed parts depth first, walking into submodels but not into parts', () => {
    const subpart = group('s/3001s01.dat', 'Subpart', new Mesh());
    const brick = (name) => group(name, 'Part', new Mesh(), subpart.clone());
    const tree = group('tree.ldr', null, brick('3005.dat'), brick('3062b.dat'));
    const wrapper = group('wrapper.ldr', 'Model', tree.clone());     // a submodel that holds only submodels
    const root = group('set.ldr', null, brick('3001.dat'), tree, brick('3023.dat'), wrapper, new Mesh());
    const names = brickGroups(root, ['set.ldr', 'Tree.ldr']).map((g) => g.userData.fileName);
    expect(names).toEqual(['3001.dat', '3005.dat', '3062b.dat', '3023.dat', '3005.dat', '3062b.dat']);
  });

  it('counts an unofficial part without a .dat name as a brick when its type says Part', () => {
    const root = group('main.ldr', null, group('custom-sign', 'Unofficial_Part', new Mesh()));
    expect(brickGroups(root, ['main.ldr'])).toHaveLength(1);
  });
});

describe('embeddedFileMap', () => {
  it('maps every embedded file to itself, so the loader never goes looking in parts/ or p/', () => {
    const text = '0 FILE main.ldr\n1 16 0 0 0 1 0 0 0 1 0 0 0 1 3001.dat\n0 FILE 3001.dat\n1 16 0 0 0 1 0 0 0 1 0 0 0 1 s/3001s01.dat\n'
      + '0 FILE s/3001s01.dat\n0 FILE 48/4-4cyli.dat  \n';
    expect(embeddedFileMap(text)).toEqual({ 'main.ldr': 'main.ldr', '3001.dat': '3001.dat',
      's/3001s01.dat': 's/3001s01.dat', '48/4-4cyli.dat': '48/4-4cyli.dat' });
  });
});

describe('resources', () => {
  it('disposeTree frees each geometry and material once', () => {
    const shown = new MeshStandardMaterial();
    const shared = new MeshStandardMaterial();
    const mesh = new Mesh(new BoxGeometry(), shown);
    const other = new Mesh(new BoxGeometry(), [shared, shared]);
    const root = new Group();
    root.add(mesh, other);
    const spies = [shown, shared, mesh.geometry, other.geometry].map((r) => vi.spyOn(r, 'dispose'));
    disposeTree(root);
    expect(spies.map((s) => s.mock.calls.length)).toEqual([1, 1, 1, 1]);
  });

  it('disposeTree also frees the textures of the box panels once (a map and a mask shared by many panels)', () => {
    const map = new Texture();
    const mask = new Texture();
    const material = new MeshStandardMaterial({ map, alphaMap: mask });
    const root = new Group();
    root.add(new Mesh(new BoxGeometry(), material), new Mesh(new BoxGeometry(), material));
    const spies = [map, mask].map((r) => vi.spyOn(r, 'dispose'));
    disposeTree(root);
    expect(spies.map((s) => s.mock.calls.length)).toEqual([1, 1]);
  });

});

describe('outlineParts', () => {
  function brick(n) {
    const g = new Group();
    g.userData.brick = { n };
    const inner = new Group();
    inner.add(new Mesh(), new LineSegments());
    g.add(new Mesh(), inner);
    return g;
  }

  it('splits the meshes into the chosen bricks and the others that may hide them, and sets the lines aside', () => {
    const bricks = [brick(0), brick(1), brick(2)];
    const parts = outlineParts(bricks, [1, 7]);
    expect(parts.chosen).toHaveLength(2);
    expect(parts.chosen.every((m) => bricks[1].getObjectById(m.id))).toBe(true);
    expect(parts.others).toHaveLength(4);
    expect(parts.hidden).toHaveLength(3);
    expect(parts.hidden.every((l) => l.isLineSegments)).toBe(true);
  });

  it('sets see-through bricks aside, so they never hide the outline', () => {
    const glass = brick(1);
    glass.children[0].material = new MeshStandardMaterial({ transparent: true, opacity: 0.5 });
    const parts = outlineParts([brick(0), glass], [0]);
    expect(parts.others).toHaveLength(1);
    expect(parts.hidden).toContain(glass.children[0]);
  });

  it('is null when nothing is chosen (no outline is drawn)', () => {
    expect(outlineParts([brick(0)], [])).toBeNull();
    expect(outlineParts([brick(0)], [5])).toBeNull();
    expect(outlineParts([], [0])).toBeNull();
  });
});
