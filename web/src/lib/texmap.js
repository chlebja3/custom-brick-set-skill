// LDraw !TEXMAP (printed parts: custom faces and shirts from photos, textured library parts) for the 3D view.
//
// three.js's LDrawLoader ignores !TEXMAP, so a printed part would show plain. prepareTexmaps(text) reads a packed
// file the way the TEXMAP language extension says (https://www.ldraw.org/texmap-spec.html):
//   0 !TEXMAP START PLANAR|CYLINDRICAL|SPHERICAL <points and angles> <png> [GLOSSMAP <png>]   ... 0 !TEXMAP END
//   0 !TEXMAP NEXT <same>              the next geometry line only
//   0 !TEXMAP FALLBACK                 lines from here to END are for renderers without textures
//   0 !: <line>                        geometry only for renderers with textures
// It returns the text for the loader (fallback geometry dropped, `0 !: ` lines turned into plain geometry, so the loader
// draws every textured face in its colour underneath) and the textured faces with their UVs, which the viewer draws on
// top with the image. The image is drawn with a transparent pixel border (BORDER_PX), so a face reaching past the
// picture shows the part's colour there, and a picture with transparency lets the part's colour through.
// A PLANAR picture lands only on faces that look toward it (not through the part onto its back), as the tools'
// renderer does (legoset/ldraw.py).

const PARAMS = { PLANAR: 9, CYLINDRICAL: 10, SPHERICAL: 11 };
export const BORDER_PX = 1;

const lower = (name) => String(name ?? '').trim().toLowerCase().replaceAll('\\', '/');

/** {method, numbers, texture} of the words after `0 !TEXMAP START|NEXT`, or null when the method is unknown. */
export function parseTexmap(words) {
  const method = words[0]?.toUpperCase();
  const count = PARAMS[method];
  if (!count || words.length < count + 2) return null;
  const numbers = words.slice(1, count + 1).map(Number);
  if (numbers.some((n) => !Number.isFinite(n))) return null;
  let texture = words.slice(count + 1).join(' ');
  texture = texture.replace(/\s+GLOSSMAP\s+.*$/i, '').trim().replace(/^"(.*)"$/, '$1');
  return texture ? { method, numbers, texture } : null;
}

const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const scale = (a, s) => [a[0] * s, a[1] * s, a[2] * s];
const unit = (a) => scale(a, 1 / Math.hypot(...a));

/**
 * A function from a point (in the frame the TEXMAP was written in) to [u, t]: u across the picture from its left
 * edge, t down it from its top edge, both 0..1 on the picture.
 *
 * PLANAR p1 p2 p3: p1 is the picture's top-left corner, p1->p2 its top edge, p1->p3 its left edge.
 * CYLINDRICAL p1 p2 p3 a: p1 the centre of the bottom, p2 of the top, p3 on the bottom rim under the picture's
 * middle, a degrees of the picture around the axis. SPHERICAL p1 p2 p3 a b: p1 the centre, p2 on the sphere under the
 * picture's middle, p3 with p1 and p2 spans the plane that halves the picture across, a and b degrees across and up.
 * Seen from outside with the picture upright, u grows to the right (LDraw's axes: y down).
 */
export function projector({ method, numbers }) {
  const p1 = numbers.slice(0, 3);
  const p2 = numbers.slice(3, 6);
  const p3 = numbers.slice(6, 9);
  if (method === 'PLANAR') {
    const u = sub(p2, p1);
    const v = sub(p3, p1);
    return (p) => [dot(sub(p, p1), u) / dot(u, u), dot(sub(p, p1), v) / dot(v, v)];
  }
  if (method === 'CYLINDRICAL') {
    const axis = sub(p2, p1);
    const height = Math.hypot(...axis);
    const along = scale(axis, 1 / height);       // the picture's up: from the bottom centre to the top centre
    const toRim = sub(p3, p1);
    const front = unit(sub(toRim, scale(along, dot(toRim, along))));
    const right = cross(along, front);
    const sweep = (numbers[9] * Math.PI) / 180;
    return (p) => {
      const d = sub(p, p1);
      const h = dot(d, along);
      const flat = sub(d, scale(along, h));
      return [0.5 + Math.atan2(dot(flat, right), dot(flat, front)) / sweep, 1 - h / height];
    };
  }
  const front = unit(sub(p2, p1));
  const up = unit(cross(sub(p2, p1), sub(p3, p1)));
  const right = cross(up, front);
  const across = (numbers[9] * Math.PI) / 180;
  const tall = (numbers[10] * Math.PI) / 180;
  return (p) => {
    const d = unit(sub(p, p1));
    const lat = Math.asin(Math.max(-1, Math.min(1, dot(d, up))));
    return [0.5 + Math.atan2(dot(d, right), dot(d, front)) / across, 0.5 - lat / tall];
  };
}

// 3x4 affine matrices as [a b c x; d e f y; g h i z] flattened row-major (12 numbers), as LDraw writes them.
const IDENTITY = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0];

function multiply(m, n) {
  const out = new Array(12);
  for (let r = 0; r < 3; r++) {
    for (let c = 0; c < 4; c++) {
      out[r * 4 + c] = m[r * 4] * n[c] + m[r * 4 + 1] * n[4 + c] + m[r * 4 + 2] * n[8 + c] + (c === 3 ? m[r * 4 + 3] : 0);
    }
  }
  return out;
}

const apply = (m, p) => [0, 1, 2].map((r) => m[r * 4] * p[0] + m[r * 4 + 1] * p[1] + m[r * 4 + 2] * p[2] + m[r * 4 + 3]);
const det = (m) => m[0] * (m[5] * m[10] - m[6] * m[9]) - m[1] * (m[4] * m[10] - m[6] * m[8]) + m[2] * (m[4] * m[9] - m[5] * m[8]);

/** {name: [lines]} of every `0 FILE` section, and the first one's name (the model). Text without FILE is the model. */
export function fileSections(text) {
  const files = new Map();
  let current = '';
  let main = null;
  for (const line of text.split(/\r?\n/)) {
    const match = /^\s*0\s+FILE\s+(.+?)\s*$/.exec(line);
    if (match) {
      current = lower(match[1]);
      main ??= current;
      if (!files.has(current)) files.set(current, []);
      continue;
    }
    if (!files.has(current)) files.set(current, []);
    files.get(current).push(line);
  }
  return { files, main: main ?? '' };
}

function typeOne(words) {
  if (words.length < 15) return null;
  const n = words.slice(2, 14).map(Number);
  return { matrix: [n[3], n[4], n[5], n[0], n[6], n[7], n[8], n[1], n[9], n[10], n[11], n[2]], file: lower(words.slice(14).join(' ')) };
}

/**
 * Read a packed LDraw text: {text, prints}. `text` is what the loader should draw when the pictures load; `prints`
 * is [{texture, positions, uvs}] per picture name (as written in the file), the textured triangles in the model's
 * frame (positions xyz, uvs [u, t] as projector() gives them). No TEXMAP: prints is empty and text is unchanged.
 */
export function prepareTexmaps(text) {
  if (!/!TEXMAP/i.test(text)) return { text, prints: [] };
  const { files, main } = fileSections(text);
  const withTex = new Map();
  const hasTexmap = (name, seen = new Set()) => {
    if (withTex.has(name)) return withTex.get(name);
    if (seen.has(name) || !files.has(name)) return false;
    seen.add(name);
    let found = false;
    for (const line of files.get(name)) {
      const words = line.trim().split(/\s+/);
      if (words[0] === '0' && /^!TEXMAP$/i.test(words[1] ?? '')) found = true;
      else if (words[0] === '1') {
        const ref = typeOne(words);
        if (ref && hasTexmap(ref.file, seen)) found = true;
      }
      if (found) break;
    }
    withTex.set(name, found);
    return found;
  };

  const prints = new Map();
  const add = (tex, frame, world, points) => {
    const toTex = points.map((p) => apply(frame, p));
    if (tex.method === 'PLANAR') {
      // the picture looks along cross(u, v) (p1->p2 x p1->p3); it lands on faces whose winding normal points against
      // that, the same test as legoset/ldraw.py (a mirroring placement turns the winding round)
      const n = tex.numbers;
      const facing = cross(sub(n.slice(3, 6), n.slice(0, 3)), sub(n.slice(6, 9), n.slice(0, 3)));
      const winding = cross(sub(toTex[1], toTex[0]), sub(toTex[2], toTex[0]));
      if ((det(frame) < 0 ? 1 : -1) * dot(winding, facing) <= 0) return;
    }
    if (!prints.has(tex.texture)) prints.set(tex.texture, { texture: tex.texture, positions: [], uvs: [] });
    const entry = prints.get(tex.texture);
    const uvs = toTex.map(tex.project);
    const triangles = points.length === 4 ? [[0, 1, 2], [0, 2, 3]] : [[0, 1, 2]];
    for (const tri of triangles) {
      for (const i of tri) {
        entry.positions.push(...apply(world, points[i]));
        entry.uvs.push(...uvs[i]);
      }
    }
  };

  const walk = (name, world, outer, depth) => {
    if (depth > 64 || !files.has(name)) return;
    const stack = [];
    let active = outer;                       // {texture, method, numbers, project, frame: this file -> TEXMAP frame}
    let next = null;
    let fallback = false;
    const geometry = (words, tex) => {
      if (words[0] === '3' || words[0] === '4') {
        const count = Number(words[0]);
        if (!tex || words.length < 2 + count * 3) return;
        const points = [];
        for (let i = 0; i < count; i++) points.push(words.slice(2 + i * 3, 5 + i * 3).map(Number));
        add(tex, tex.frame, world, points);
      } else if (words[0] === '1') {
        const ref = typeOne(words);
        if (!ref) return;
        const inner = tex ? { ...tex, frame: multiply(tex.frame, ref.matrix) } : null;
        if (inner || hasTexmap(ref.file)) walk(ref.file, multiply(world, ref.matrix), inner, depth + 1);
      }
    };
    for (const line of files.get(name)) {
      const words = line.trim().split(/\s+/);
      if (words[0] === '0' && /^!TEXMAP$/i.test(words[1] ?? '')) {
        const command = (words[2] ?? '').toUpperCase();
        if (command === 'START' || command === 'NEXT') {
          const parsed = parseTexmap(words.slice(3));
          const tex = parsed ? { ...parsed, project: projector(parsed), frame: IDENTITY } : null;
          if (command === 'START') {
            stack.push([active, fallback]);
            active = tex;
            fallback = false;
          } else next = tex;
        } else if (command === 'FALLBACK') fallback = true;
        else if (command === 'END' && stack.length) [active, fallback] = stack.pop();
        continue;
      }
      if (fallback) continue;
      if (words[0] === '0' && words[1] === '!:') {
        if (stack.length) geometry(words.slice(2), active);
        continue;
      }
      if (words[0] === '0' || !words[0]) continue;
      geometry(words, next ?? active);
      next = null;
    }
  };
  walk(main, IDENTITY, null, 0);

  return { text: loaderText(text), prints: [...prints.values()] };
}

/** The text with FALLBACK..END lines dropped and `0 !: ` geometry made plain, for a loader that draws no textures. */
export function loaderText(text) {
  const out = [];
  let depth = 0;
  const fallback = [];
  for (const line of text.split(/\r?\n/)) {
    const words = line.trim().split(/\s+/);
    if (words[0] === '0' && words[1] === 'FILE') {
      depth = 0;
      fallback.length = 0;
    }
    if (words[0] === '0' && /^!TEXMAP$/i.test(words[1] ?? '')) {
      const command = (words[2] ?? '').toUpperCase();
      if (command === 'START') {
        depth++;
        fallback.push(false);
      } else if (command === 'FALLBACK' && depth) fallback[depth - 1] = true;
      else if (command === 'END' && depth) {
        depth--;
        fallback.pop();
      }
      out.push(line);
      continue;
    }
    if (fallback.some(Boolean)) continue;
    out.push(words[0] === '0' && words[1] === '!:' ? line.trim().replace(/^0\s+!:\s*/, '') : line);
  }
  return out.join('\n');
}

/** A picture's UV [u, t] on the picture drawn with a BORDER_PX transparent frame, as three.js reads it (v up). */
export function borderedUv([u, t], width, height) {
  const w = width + 2 * BORDER_PX;
  const h = height + 2 * BORDER_PX;
  return [(u * width + BORDER_PX) / w, 1 - (t * height + BORDER_PX) / h];
}

/** The URL of a picture a packed file names: relative to the packed file's own URL. */
export function textureUrl(name, modelUrl, base = globalThis.location.href) {
  return new URL(String(name).replaceAll('\\', '/'), new URL(modelUrl, base)).href;
}
