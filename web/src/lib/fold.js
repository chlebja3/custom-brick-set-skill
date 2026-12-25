// The box in 3D, folded from the geometry box_net.py exports (PROJECT/studio/box/<style>.json, see its `geometry`):
//
//   const box = buildBox(geometry, { net: { map, mask } });   // a THREE.Group in the box frame (mm)
//   setOpen(box, 0);        // closed: every panel at its closed_angle
//   setOpen(box, 1);        // open: end styles swing both end lids up and out, dust flaps out; lid_base lifts the lid
//
// Fold convention (the Python fold in tests/test_box_net.py does the same, and the tests compare the two):
// - Net frame: page mm, x right, y down, z = x × y (into the page, away from the printed side). The flat piece lies
//   in z = 0, printed side facing -z.
// - local(panel) = local(parent) · R(hinge, angle): a right-hand turn by `angle` degrees about the axis through
//   hinge[0] towards hinge[1]. A positive angle folds inwards; closed = closed_angle.
// - Open (amended in Task 14; a presentation choice of the viewer, not a geometry fact): end styles turn the kinds in
//   OPEN_ANGLE to those angles (lids swung up past flat, tucks relaxed, dust flaps out), so the open end shows like a
//   real opened box; angle(t) = closed + (open - closed) * t. lid_base keeps both trays closed and lifts the lid.
// - world = placement · local(panel). Box frame: origin at the box centre, x right, y up, z towards the front's viewer.
//
// Every panel is its bounding rect drawn twice, back to back and one-sided: the printed side with the page art, the
// other side plain board. The piece's cut outline is a mask (see pieceTextures), so flaps keep their real shapes.

import {
  BufferGeometry,
  CanvasTexture,
  Color,
  Float32BufferAttribute,
  FrontSide,
  Group,
  Matrix4,
  Mesh,
  MeshStandardMaterial,
  NoColorSpace,
  Object3D,
  SRGBColorSpace,
  Vector3,
} from 'three';

export const BOARD = '#efebe3';                 // the unprinted side of white folding board
export const BOARD_NUDGE = 0.3;                 // mm an inner flap sits inside the wall it lies against
const INNER = new Set(['dust', 'tuck', 'glue', 'flap']);
export const OPEN_ANGLE = { lid: -45, tuck: 35, dust: 15 };   // degrees, end styles; other kinds stay closed
const PERF_COLOUR = 'rgba(30, 30, 30, 0.55)';

/** Right-hand rotation by `degrees` about the axis through hinge[0] towards hinge[1] (net frame, z = 0). */
export function hingeMatrix(hinge, degrees) {
  const [[ax, ay], [bx, by]] = hinge;
  const axis = new Vector3(bx - ax, by - ay, 0).normalize();
  return new Matrix4().makeTranslation(ax, ay, 0)
    .multiply(new Matrix4().makeRotationAxis(axis, (degrees * Math.PI) / 180))
    .multiply(new Matrix4().makeTranslation(-ax, -ay, 0));
}

/** A one-sided quad over `rect` at height z, facing -z (printed) or +z (board), with page UVs. */
function quad(rect, page, z, printed) {
  const [x, y, w, h] = rect;
  const corners = [[x, y], [x + w, y], [x + w, y + h], [x, y + h]];
  const order = printed ? [0, 2, 1, 0, 3, 2] : [0, 1, 2, 0, 2, 3];     // +z is x × y, so 0-1-2 faces +z
  const position = [];
  const uv = [];
  for (const [px, py] of corners) {
    position.push(px, py, z);
    uv.push(px / page[0], 1 - py / page[1]);
  }
  const geometry = new BufferGeometry();
  geometry.setAttribute('position', new Float32BufferAttribute(position, 3));
  geometry.setAttribute('uv', new Float32BufferAttribute(uv, 2));
  geometry.setAttribute('normal', new Float32BufferAttribute(corners.flatMap(() => [0, 0, printed ? -1 : 1]), 3));
  geometry.setIndex(order);
  return geometry;
}

function materials(textures) {
  const mask = textures?.mask ?? null;
  const common = { side: FrontSide, alphaMap: mask, alphaTest: mask ? 0.5 : 0 };
  const printed = new MeshStandardMaterial({ ...common, map: textures?.map ?? null, color: textures?.map ? 0xffffff : BOARD,
                                             roughness: 0.5, metalness: 0 });
  const board = new MeshStandardMaterial({ ...common, color: new Color(BOARD), roughness: 0.85, metalness: 0 });
  printed.userData.printed = true;
  board.userData.printed = false;
  return { printed, board };
}

/**
 * The box of one style as a group in the box frame. `textures`: {pieceName: {map, mask}} (THREE textures; the mask is
 * white inside the cut outline), or nothing for plain board. The group starts closed.
 */
export function buildBox(geometry, textures = {}) {
  const box = new Group();
  box.name = `box-${geometry.style}`;
  box.userData = { style: geometry.style, lidOffset: geometry.assembled?.lid_offset ?? null, pieces: [], open: 0 };
  for (const piece of geometry.pieces) {
    const holder = new Group();
    holder.name = piece.name;
    holder.matrixAutoUpdate = false;
    const placement = new Matrix4().set(...piece.placement.flat());
    holder.matrix.copy(placement);
    holder.userData = { placement, lifts: geometry.style === 'lid_base' && piece.name === 'lid' };
    const { printed, board } = materials(textures[piece.name]);
    const nodes = {};
    const panels = [];
    for (const panel of piece.panels) {         // parents come first
      const node = new Object3D();
      node.name = panel.id;
      node.matrixAutoUpdate = false;
      const z = INNER.has(panel.kind) ? BOARD_NUDGE : 0;
      const mesh = new Mesh(quad(panel.rect, piece.page, z, true), printed);
      const back = new Mesh(quad(panel.rect, piece.page, z, false), board);
      for (const m of [mesh, back]) {
        m.castShadow = true;
        m.receiveShadow = true;
      }
      node.add(mesh, back);
      (panel.parent === null ? holder : nodes[panel.parent]).add(node);
      nodes[panel.id] = node;
      panels.push({ panel, node, mesh, back });
    }
    box.add(holder);
    box.userData.pieces.push({ name: piece.name, holder, panels });
  }
  setOpen(box, 0);
  return box;
}

/** Fold the box to `t` (0 closed, 1 open; clamped). */
export function setOpen(box, t) {
  const open = Math.min(1, Math.max(0, Number(t) || 0));
  const lift = box.userData.lidOffset;
  for (const { holder, panels } of box.userData.pieces) {
    for (const { panel, node } of panels) {
      if (panel.parent === null) continue;
      const target = box.userData.style === 'lid_base' ? undefined : OPEN_ANGLE[panel.kind];
      const angle = target === undefined ? panel.closed_angle : panel.closed_angle + (target - panel.closed_angle) * open;
      node.matrix.copy(hingeMatrix(panel.hinge, angle));
      node.matrixWorldNeedsUpdate = true;
    }
    holder.matrix.copy(holder.userData.placement);
    if (holder.userData.lifts && lift) {
      holder.matrix.premultiply(new Matrix4().makeTranslation(lift[0] * open, lift[1] * open, lift[2] * open));
    }
    holder.matrixWorldNeedsUpdate = true;
  }
  box.userData.open = open;
}

/** Every panel of the box: {piece, panel, node, mesh (printed side), back (board side)}. */
export function panelNodes(box) {
  return box.userData.pieces.flatMap(({ name, panels }) => panels.map((entry) => ({ piece: name, ...entry })));
}

/** {piece: {panel id: [x, y, z]}}: the centre of every panel's rect in the box's own frame, in mm. */
export function panelCentres(box) {
  box.updateMatrixWorld(true);
  const toBox = box.matrixWorld.clone().invert();
  const out = {};
  for (const { piece, panel, node } of panelNodes(box)) {
    const [x, y, w, h] = panel.rect;
    const centre = new Vector3(x + w / 2, y + h / 2, 0).applyMatrix4(node.matrixWorld).applyMatrix4(toBox);
    (out[piece] ??= {})[panel.id] = centre.toArray();
  }
  return out;
}

/**
 * The textures of one piece (browser only): `map`, the page art with any perforation drawn on it as a dotted line,
 * and `mask`, white inside the cut outline. `image` is the loaded texture JPEG.
 */
export function pieceTextures(image, piece, maxAnisotropy = 1) {
  const width = image.naturalWidth || image.width;
  const height = image.naturalHeight || image.height;
  const sx = width / piece.page[0];
  const sy = height / piece.page[1];
  const path = new Path2D();
  piece.cut.forEach(([x, y], i) => (i ? path.lineTo(x * sx, y * sy) : path.moveTo(x * sx, y * sy)));
  path.closePath();

  const art = document.createElement('canvas');
  art.width = width;
  art.height = height;
  const paint = art.getContext('2d');
  paint.drawImage(image, 0, 0, width, height);
  if (piece.perfs?.length) {
    paint.strokeStyle = PERF_COLOUR;
    paint.lineWidth = Math.max(1, 0.5 * sx);
    paint.setLineDash([1 * sx, 1.2 * sx]);
    for (const line of piece.perfs) {
      paint.beginPath();
      line.forEach(([x, y], i) => (i ? paint.lineTo(x * sx, y * sy) : paint.moveTo(x * sx, y * sy)));
      paint.stroke();
    }
  }

  const cut = document.createElement('canvas');
  cut.width = width;
  cut.height = height;
  const shape = cut.getContext('2d');
  shape.fillStyle = '#000';
  shape.fillRect(0, 0, width, height);
  shape.fillStyle = '#fff';
  shape.fill(path);

  const map = new CanvasTexture(art);
  map.colorSpace = SRGBColorSpace;
  map.anisotropy = maxAnisotropy;
  const mask = new CanvasTexture(cut);
  mask.colorSpace = NoColorSpace;
  return { map, mask };
}
