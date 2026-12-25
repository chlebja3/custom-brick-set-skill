import { describe, expect, it } from 'vitest';
import { Box3, Vector3 } from 'three';
import { BOARD_NUDGE, OPEN_ANGLE, buildBox, panelCentres, panelNodes, setOpen } from './fold.js';
import endFlaps from '../../../tests/fixtures/box_geometry_end_flaps.json';
import endFlapsCentres from '../../../tests/fixtures/box_geometry_end_flaps_centres.json';
import pushTab from '../../../tests/fixtures/box_geometry_push_tab.json';
import pushTabCentres from '../../../tests/fixtures/box_geometry_push_tab_centres.json';
import lidBase from '../../../tests/fixtures/box_geometry_lid_base.json';
import lidBaseCentres from '../../../tests/fixtures/box_geometry_lid_base_centres.json';

// The fixtures are the Python fold's (tests/test_box_net.py, fixture project 170 x 150 x 50 mm), so the viewer and the
// print file cannot disagree.
const FIXTURES = [['end_flaps', endFlaps, endFlapsCentres], ['push_tab', pushTab, pushTabCentres],
  ['lid_base', lidBase, lidBaseCentres]];
const HALF = [85, 75, 25];

function expectNear(got, want, tolerance = 0.5) {
  got.forEach((v, i) => expect(Math.abs(v - want[i]), `axis ${i}: ${got} vs ${want}`).toBeLessThanOrEqual(tolerance));
}

describe('buildBox / setOpen', () => {
  it.each(FIXTURES)('%s folds closed where the Python fold puts every panel', (style, geometry, centres) => {
    const box = buildBox(geometry);
    setOpen(box, 0);
    const got = panelCentres(box);
    expect(Object.keys(got)).toEqual(Object.keys(centres));
    for (const [piece, panels] of Object.entries(centres)) {
      expect(Object.keys(got[piece])).toEqual(Object.keys(panels));
      for (const [id, want] of Object.entries(panels)) expectNear(got[piece][id], want);
    }
  });

  it.each(FIXTURES)('%s closed stays inside the box, with the inner flaps nudged inwards', (style, geometry) => {
    const box = buildBox(geometry);
    setOpen(box, 0);
    box.updateMatrixWorld(true);
    const bounds = new Box3().setFromObject(box);
    expectNear(bounds.max.toArray(), HALF, 0.6);
    expectNear(bounds.min.toArray(), HALF.map((v) => -v), 0.6);
    for (const { panel, mesh } of panelNodes(box)) {
      if (!['dust', 'tuck', 'glue', 'flap'].includes(panel.kind)) continue;
      const centre = new Vector3(panel.rect[0] + panel.rect[2] / 2, panel.rect[1] + panel.rect[3] / 2, 0);
      const z = mesh.geometry.getAttribute('position').getZ(0);
      expect(z, panel.id).toBeCloseTo(BOARD_NUDGE, 6);
      const moved = mesh.localToWorld(centre.clone().setZ(z));
      const plain = mesh.localToWorld(centre.clone());
      expect(moved.length(), panel.id).toBeLessThan(plain.length());          // closer to the box centre
      expect(moved.distanceTo(plain)).toBeCloseTo(BOARD_NUDGE, 5);
    }
  });

  it.each([['end_flaps', endFlaps, endFlapsCentres], ['push_tab', pushTab, pushTabCentres]])(
    '%s open swings both end lids up, relaxes the tucks and swings the dust flaps out', (style, geometry, centres) => {
      const box = buildBox(geometry);
      setOpen(box, 1);
      const got = panelCentres(box).net;
      const panels = geometry.pieces[0].panels;
      const lids = panels.filter((p) => p.kind === 'lid');
      expect(lids).toHaveLength(2);
      for (const p of panels) {
        if (p.kind in OPEN_ANGLE) continue;
        expectNear(got[p.id], centres.net[p.id], 1e-3);               // ring, glue: still closed
      }
      for (const lid of lids) {
        expect(got[lid.id][2], lid.id).toBeGreaterThan(25 + 10);       // raised above the front, out past the end,
        expect(Math.abs(got[lid.id][0]), lid.id).toBeGreaterThan(85 + 10);   // so the opening under it shows
        expect(Math.sign(got[lid.id][0])).toBe(Math.sign(centres.net[lid.id][0]));
      }
      for (const p of panels.filter((q) => q.kind === 'dust')) {
        expect(Math.abs(got[p.id][0]), p.id).toBeGreaterThan(85 + 10);  // swung out, the opening is clear
      }
      // nothing that opens passes through the box: every corner of every moved panel is outside the closed box
      box.updateMatrixWorld(true);
      for (const { panel, node } of panelNodes(box)) {
        if (!(panel.kind in OPEN_ANGLE)) continue;
        const [x, y, w, h] = panel.rect;
        for (const [cx, cy] of [[x, y], [x + w, y], [x, y + h], [x + w, y + h], [x + w / 2, y + h / 2]]) {
          const q = new Vector3(cx, cy, 0).applyMatrix4(node.matrixWorld);
          const inside = Math.abs(q.x) < 85 - 0.5 && Math.abs(q.y) < 75 - 0.5 && Math.abs(q.z) < 25 - 0.5;
          expect(inside, `${panel.id} ${q.toArray()}`).toBe(false);
        }
      }
      setOpen(box, 0.5);
      const half = panelCentres(box).net;
      const lid = lids[0].id;
      expect(half[lid][2]).toBeGreaterThan(centres.net[lid][2]);        // on its way up
      expect(half[lid][2]).toBeLessThan(got[lid][2]);
    });

  it('lid_base open lifts the whole lid by lid_offset and keeps both trays closed', () => {
    const box = buildBox(lidBase);
    setOpen(box, 1);
    const got = panelCentres(box);
    const [dx, dy, dz] = lidBase.assembled.lid_offset;
    for (const [id, want] of Object.entries(lidBaseCentres.lid)) expectNear(got.lid[id], [want[0] + dx, want[1] + dy, want[2] + dz], 1e-3);
    for (const [id, want] of Object.entries(lidBaseCentres.base)) expectNear(got.base[id], want, 1e-3);
    setOpen(box, 0);
    expectNear(panelCentres(box).lid.front, lidBaseCentres.lid.front, 1e-3);
  });

  it('puts the printed side outwards and the plain board inwards', () => {
    const box = buildBox(endFlaps);
    setOpen(box, 0);
    box.updateMatrixWorld(true);
    const front = panelNodes(box).find(({ panel }) => panel.id === 'front');
    const normal = (mesh) => {
      const n = mesh.geometry.getAttribute('normal');
      return new Vector3(n.getX(0), n.getY(0), n.getZ(0)).transformDirection(mesh.matrixWorld);
    };
    const winding = (mesh) => {          // the side three.js draws (FrontSide) is the counter-clockwise one
      const pos = mesh.geometry.getAttribute('position');
      const [a, b, c] = Array.from(mesh.geometry.getIndex().array.slice(0, 3), (i) => new Vector3().fromBufferAttribute(pos, i));
      return b.sub(a).cross(c.sub(a)).normalize().transformDirection(mesh.matrixWorld);
    };
    for (const { mesh, back } of panelNodes(box)) {
      expectNear(winding(mesh).toArray(), normal(mesh).toArray(), 1e-6);
      expectNear(winding(back).toArray(), normal(back).toArray(), 1e-6);
    }
    expectNear(normal(front.mesh).toArray(), [0, 0, 1], 1e-6);
    expectNear(normal(front.back).toArray(), [0, 0, -1], 1e-6);
    expect(front.mesh.material.userData.printed).toBe(true);
    expect(front.back.material.userData.printed).toBe(false);
  });

  it('maps every panel to its part of the page art (u right, v up the page)', () => {
    const box = buildBox(endFlaps);
    const [w, h] = endFlaps.pieces[0].page;
    for (const { panel, mesh } of panelNodes(box)) {
      const pos = mesh.geometry.getAttribute('position');
      const uv = mesh.geometry.getAttribute('uv');
      for (let i = 0; i < pos.count; i += 1) {
        expect(uv.getX(i)).toBeCloseTo(pos.getX(i) / w, 6);
        expect(uv.getY(i)).toBeCloseTo(1 - pos.getY(i) / h, 6);
      }
      expect(pos.count, panel.id).toBe(4);
    }
  });

  it('clamps and eases the open amount', () => {
    const box = buildBox(endFlaps);
    setOpen(box, 7);
    expect(box.userData.open).toBe(1);
    setOpen(box, -1);
    expect(box.userData.open).toBe(0);
  });
});
