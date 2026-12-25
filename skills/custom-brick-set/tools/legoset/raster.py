"""Instruction-style renders of LDraw parts: orthographic, flat soft shading, black edge lines, highlighted new pieces."""
import re
from weakref import WeakKeyDictionary

import numpy as np
from numba import njit
from PIL import Image
from scipy import ndimage

from legoset.ldraw import Library

SS = 2
INK, GREY = (22, 22, 22), (120, 124, 128)
LIGHT = np.array([-0.45, -0.75, -0.50])
LIGHT = LIGHT / np.linalg.norm(LIGHT)   # camera space: from the upper left, towards the viewer
STYLE = {"ambient": 0.72, "diffuse": 0.34, "dark_boost": 0.25, "line_px": 2.6, "hi_px": 12, "bias": 0.9,
         "smooth_cos": 0.743}            # smooth_cos: faces meeting within 42 degrees share one shading normal
HIGHLIGHT = (255, 0, 0)
meshes = WeakKeyDictionary()             # Library -> {part name: mesh dict}
textures = {}


def smooth_normals(tri: np.ndarray, geo: np.ndarray) -> np.ndarray:
    """Vertex normals averaged over the faces meeting at a point within 42 degrees, aligned with the face's own normal."""
    n = len(tri)
    _, inv = np.unique(np.round(tri.reshape(-1, 3), 2), axis=0, return_inverse=True)
    inv = inv.ravel()
    order = np.argsort(inv, kind="stable")
    cuts = np.flatnonzero(np.diff(inv[order])) + 1
    vn = np.repeat(geo[:, None], 3, 1).reshape(-1, 3)
    face = np.repeat(np.arange(n), 3)
    for grp in np.split(order, cuts):
        g = geo[face[grp]]
        dot = g @ g.T
        w = np.where(np.abs(dot) > STYLE["smooth_cos"], np.sign(dot), 0)
        v = w @ g
        vn[grp] = v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)
    return vn.reshape(n, 3, 3)


def mesh(lib: Library, name: str) -> dict:
    cache = meshes.setdefault(lib, {})
    if name in cache:
        return cache[name]
    tris, cols, uvs, texs = [], [], [], []
    for c, p, tx, uv in lib.faces(name):
        for ids in ((0, 1, 2),) if len(p) == 3 else ((0, 1, 2), (0, 2, 3)):
            tris.append(p[list(ids)])
            cols.append(c)
            texs.append(tx)
            uvs.append(uv[list(ids)] if uv is not None else np.zeros((3, 2)))
    hard, cond = lib.edges(name)
    tri = np.array(tris)
    geo = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    size = np.linalg.norm(geo, axis=1)
    ok = size > 1e-7
    geo, tri = geo[ok] / size[ok, None], tri[ok]
    cache[name] = {"tri": tri, "vn": smooth_normals(tri, geo), "geo": geo, "col": [c for c, k in zip(cols, ok) if k],
                   "tex": [x for x, k in zip(texs, ok) if k], "uv": np.array(uvs)[ok], "hard": hard, "cond": cond}
    return cache[name]


def view(yaw: float, pitch: float) -> np.ndarray:
    a, b = np.radians(yaw), np.radians(pitch)
    ry = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
    rx = np.array([[1, 0, 0], [0, np.cos(b), -np.sin(b)], [0, np.sin(b), np.cos(b)]])
    return rx @ ry


@njit(cache=True)
def fill(tri, shade, rgb, alpha, uv, tex, use_tex, ident, img, acc, depth, ids):
    """Z-buffered triangles. Opaque ones write depth; translucent ones blend over what is behind them and keep it."""
    h, w = depth.shape
    for i in range(len(tri)):
        x0, y0, z0 = tri[i, 0]
        x1, y1, z1 = tri[i, 1]
        x2, y2, z2 = tri[i, 2]
        area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        if abs(area) < 1e-9:
            continue
        xa, xb = max(0, int(np.floor(min(x0, x1, x2)))), min(w - 1, int(np.ceil(max(x0, x1, x2))))
        ya, yb = max(0, int(np.floor(min(y0, y1, y2)))), min(h - 1, int(np.ceil(max(y0, y1, y2))))
        for y in range(ya, yb + 1):
            for x in range(xa, xb + 1):
                px, py = x + 0.5, y + 0.5
                a = ((x1 - px) * (y2 - py) - (x2 - px) * (y1 - py)) / area
                b = ((x2 - px) * (y0 - py) - (x0 - px) * (y2 - py)) / area
                c = 1 - a - b
                if a < -1e-6 or b < -1e-6 or c < -1e-6:
                    continue
                z = a * z0 + b * z1 + c * z2
                if z >= depth[y, x]:
                    continue
                s = a * shade[i, 0] + b * shade[i, 1] + c * shade[i, 2]
                r0, r1, r2 = rgb[i, 0], rgb[i, 1], rgb[i, 2]
                if use_tex[i]:
                    u = a * uv[i, 0, 0] + b * uv[i, 1, 0] + c * uv[i, 2, 0]
                    v = a * uv[i, 0, 1] + b * uv[i, 1, 1] + c * uv[i, 2, 1]
                    th, tw = tex.shape[0], tex.shape[1]
                    fx = min(max(u * tw - 0.5, 0.0), tw - 1.001)
                    fy = min(max((1 - v) * th - 0.5, 0.0), th - 1.001)
                    ix, iy = int(fx), int(fy)
                    gx, gy = fx - ix, fy - iy
                    px4 = ((1 - gx) * (1 - gy) * tex[iy, ix] + gx * (1 - gy) * tex[iy, ix + 1]
                           + (1 - gx) * gy * tex[iy + 1, ix] + gx * gy * tex[iy + 1, ix + 1])
                    al = px4[3] / 255
                    r0, r1, r2 = r0 * (1 - al) + px4[0] * al, r1 * (1 - al) + px4[1] * al, r2 * (1 - al) + px4[2] * al
                r0, r1, r2 = min(255.0, r0 * s), min(255.0, r1 * s), min(255.0, r2 * s)
                if alpha[i] >= 1.0:
                    depth[y, x] = z
                    ids[y, x] = ident
                    img[y, x, 0], img[y, x, 1], img[y, x, 2] = r0, r1, r2
                    acc[y, x] = 1.0
                else:
                    al = alpha[i]
                    total = acc[y, x] + (1 - acc[y, x]) * al
                    keep = acc[y, x] * (1 - al) / total
                    img[y, x, 0] = img[y, x, 0] * keep + r0 * (1 - keep)
                    img[y, x, 1] = img[y, x, 1] * keep + r1 * (1 - keep)
                    img[y, x, 2] = img[y, x, 2] * keep + r2 * (1 - keep)
                    acc[y, x] = total


@njit(cache=True)
def strokes(seg, ink, r, bias, img, depth, cover):
    h, w = depth.shape
    for i in range(len(seg)):
        x0, y0, z0 = seg[i, 0]
        x1, y1, z1 = seg[i, 1]
        dx, dy = x1 - x0, y1 - y0
        ll = dx * dx + dy * dy
        xa, xb = max(0, int(min(x0, x1) - r - 1)), min(w - 1, int(max(x0, x1) + r + 1))
        ya, yb = max(0, int(min(y0, y1) - r - 1)), min(h - 1, int(max(y0, y1) + r + 1))
        for y in range(ya, yb + 1):
            for x in range(xa, xb + 1):
                px, py = x + 0.5 - x0, y + 0.5 - y0
                t = 0.0 if ll < 1e-9 else min(1.0, max(0.0, (px * dx + py * dy) / ll))
                ex, ey = px - t * dx, py - t * dy
                if ex * ex + ey * ey > r * r:
                    continue
                if z0 + t * (z1 - z0) - bias > depth[y, x]:
                    continue
                img[y, x, 0], img[y, x, 1], img[y, x, 2] = ink[0], ink[1], ink[2]
                cover[y, x] = 1


def texture(lib: Library, name: str) -> np.ndarray:
    path = lib.texture_path(name)
    if path not in textures:
        textures[path] = np.array(Image.open(path).convert("RGBA"), dtype=np.float32)
    return textures[path]


DIRECT = re.compile(r"0x2([0-9a-f]{6})", re.IGNORECASE)


def colour_of(colours: dict, code: str) -> dict:
    direct = DIRECT.fullmatch(str(code))
    if direct:
        rgb = tuple(int(direct[1][i:i + 2], 16) for i in (0, 2, 4))
        return {"name": code, "rgb": rgb, "edge": (51, 51, 51), "alpha": 255}
    if code not in colours:
        raise KeyError(f"unknown LDraw colour code {code}")
    return colours[code]


def project(p: np.ndarray, persp: tuple | None) -> np.ndarray:
    """Camera-space points (..., 3) with a mild perspective: persp = (distance, centre) in LDU, the centre a camera-space
    point that keeps its place and size; None = orthographic. Depth stays as it is, so the z-buffer still works."""
    if persp is None:
        return p
    d, c = persp[0], np.asarray(persp[1], float)
    k = d / (d + p[..., 2:] - c[2])
    return np.concatenate([c[:2] + (p[..., :2] - c[:2]) * k, p[..., 2:]], axis=-1)


def bounds(parts: list, lib: Library, yaw: float = 30, pitch: float = 25, persp: tuple | None = None) -> np.ndarray:
    """Camera-plane extent [x0, y0, x1, y1] in LDU (y down) of the parts."""
    v = view(yaw, pitch)
    lo, hi = np.full(2, 1e9), np.full(2, -1e9)
    for name, _, m in parts:
        p = project(mesh(lib, name)["tri"].reshape(-1, 3) @ (v @ m[:3, :3]).T + v @ m[:3, 3], persp)[:, :2]
        lo, hi = np.minimum(lo, p.min(0)), np.maximum(hi, p.max(0))
    return np.array([*lo, *hi])


def render(parts: list, lib: Library, yaw: float = 30, pitch: float = 25, px_ldu: float = 2.0, new: set = frozenset(),
           highlight: bool = False, box: np.ndarray = None, *, line_px: float = STYLE["line_px"],
           hi_px: float = STYLE["hi_px"], part_map: list = None, persp: tuple | None = None) -> tuple:
    """parts: (file, colour code, 4x4 matrix). Returns the RGBA image (transparent background) and the box used.
    box: camera-plane bounds from bounds() so that several steps share one canvas size and offset.
    new: indices into parts, drawn last; with highlight=True they get a coloured outline.
    part_map: a list that gets the index of the part seen at each pixel (-1: none), at SS times the image size.
    persp: (distance, camera-space centre) for a mild perspective (see project); box must come from bounds() with
    the same persp."""
    v = view(yaw, pitch)
    k = px_ldu * SS
    colours = lib.colours()
    if box is None:
        box = bounds(parts, lib, yaw, pitch, persp)
    pad = (hi_px + line_px + 3) / px_ldu
    x0, y0, x1, y1 = box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad
    w, h = int(np.ceil((x1 - x0) * px_ldu)), int(np.ceil((y1 - y0) * px_ldu))
    img = np.zeros((h * SS, w * SS, 3), np.float32)
    acc = np.zeros((h * SS, w * SS), np.float32)
    depth = np.full((h * SS, w * SS), 1e9, np.float32)
    ids = np.full((h * SS, w * SS), -1, np.int32)
    cover = np.zeros((h * SS, w * SS), np.uint8)
    drawn, lines = [], []
    for n in sorted(range(len(parts)), key=lambda i: i in new):
        name, col, m = parts[n]
        me = mesh(lib, name)
        a = v @ m[:3, :3]
        shift = v @ m[:3, 3]
        inv = np.linalg.inv(a)
        geo, vn = me["geo"] @ inv, me["vn"] @ inv           # normals go with the inverse transpose
        geo = geo / np.linalg.norm(geo, axis=1, keepdims=True)
        vn = vn / np.maximum(np.linalg.norm(vn, axis=2, keepdims=True), 1e-9)
        vn = vn * np.where(geo[:, 2] > 0, -1.0, 1.0)[:, None, None]      # the viewer is at -z
        info = [colour_of(colours, col if c == "16" else c) for c in me["col"]]
        rgb = np.array([i["rgb"] for i in info], float)
        alpha = np.array([i["alpha"] / 255 for i in info], np.float32)
        lit = np.clip(vn @ LIGHT, 0, 1)
        shade = STYLE["ambient"] + STYLE["diffuse"] * lit
        shade = np.where((rgb.mean(1) < 60)[:, None], shade + STYLE["dark_boost"] * lit, shade)
        tri = (project(me["tri"] @ a.T + shift, persp) - (x0, y0, 0)) * (k, k, 1)
        for tx in {x for x in me["tex"] if x} | {None}:
            pick = np.array([x == tx for x in me["tex"]])
            if pick.any():
                tex = texture(lib, tx) if tx else np.zeros((2, 2, 4), np.float32)
                drawn.append((tri[pick], shade[pick], rgb[pick], alpha[pick], me["uv"][pick], tex,
                              np.full(pick.sum(), tx is not None), n))
        hard = (project(me["hard"] @ a.T + shift, persp) - (x0, y0, 0)) * (k, k, 1)
        cond = (project(me["cond"] @ a.T + shift, persp) - (x0, y0, 0)) * (k, k, 1)
        if len(cond):
            d = cond[:, 1, :2] - cond[:, 0, :2]
            side = [d[:, 0] * (cond[:, j, 1] - cond[:, 0, 1]) - d[:, 1] * (cond[:, j, 0] - cond[:, 0, 0]) for j in (2, 3)]
            cond = cond[side[0] * side[1] > 1e-6]
        ink = GREY if np.mean(colour_of(colours, col)["rgb"]) < 75 else INK
        lines.append((np.vstack([hard, cond[:, :2]]), np.array(ink, float)))
    for translucent in (False, True):                       # opaque first so glass blends over what is behind it
        for tri, shade, rgb, alpha, uv, tex, use_tex, n in drawn:
            keep = (alpha < 1) == translucent
            if keep.any():
                fill(tri[keep], shade[keep], rgb[keep], alpha[keep], uv[keep], tex, use_tex[keep], n, img, acc, depth, ids)
    for seg, ink in lines:
        if len(seg):
            strokes(seg, ink, line_px * SS / 2, STYLE["bias"], img, depth, cover)
    alpha = np.maximum(acc, cover)
    if highlight and new:
        mask = np.isin(ids, sorted(new))
        r = int(hi_px * SS * 0.5)
        ring = ((ndimage.distance_transform_edt(~mask) <= r) & ~mask) | (mask & (ndimage.distance_transform_edt(mask) <= r))
        img[ring] = HIGHLIGHT
        alpha[ring] = 1
    if part_map is not None:
        part_map.append(ids)
    rgba = np.dstack([img * alpha[..., None], alpha * 255]).reshape(h, SS, w, SS, 4).mean((1, 3))
    rgb = rgba[..., :3] / np.maximum(rgba[..., 3:], 1e-6) * 255
    return Image.fromarray(np.dstack([rgb, rgba[..., 3:]]).clip(0, 255).astype(np.uint8)), box
