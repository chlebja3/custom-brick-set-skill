"""Parts as voxel solids, and whether two placed parts are inside each other or touch (used by build_check.py and
minifig_parts.holdable; how it works and its limits: build_check.py's docstring and reference/modeling.md)."""
from weakref import WeakKeyDictionary

import numpy as np
from scipy import ndimage

from legoset.ldraw import Library, parse_ref

PITCHES = (0.5, 1.0, 2.0, 4.0)      # LDU per voxel: the finest that keeps a part under MAX_VOXELS
MAX_VOXELS = 4_000_000
PAD = 3                             # empty voxels around a part
DEPTH = 1.0                         # LDU inside both bodies: real overlap of about 2 * DEPTH or more
MIN_OVERLAP = 8.0                   # LDU^3 of such points before it counts
CORE = 1.25                         # LDU: a part's core is its body deeper than this (at least one voxel)
STUD_CORE = 2.0                     # LDU: its plug, where another part's studs must not reach
MIN_AREA = 8.0                      # LDU^2 of a part's skin in another's core, or of its studs in another's plug
TOUCH = 1.0                         # LDU: closer than this is touching (0.5 LDU gap plus the voxel error)
_solids = WeakKeyDictionary()       # Library -> {part: solid}
_studs = WeakKeyDictionary()        # Library -> {file: stud boxes}


def _corners(lo: np.ndarray, hi: np.ndarray) -> np.ndarray:
    return np.array([[(lo, hi)[i][0], (lo, hi)[j][1], (lo, hi)[k][2]] for i in (0, 1) for j in (0, 1) for k in (0, 1)])


def _triangles(lib: Library, name: str) -> np.ndarray:
    tris = []
    for _, pts, _, _ in lib.faces(name):
        tris.append(pts[[0, 1, 2]])
        if len(pts) == 4:
            tris.append(pts[[0, 2, 3]])
    return np.array(tris)


def _stud_boxes(lib: Library, name: str, cache: dict) -> list:
    """(4x4 matrix, local bbox) of every stud primitive (p/stud*.dat) the part uses, in the part's frame."""
    if name not in cache:
        out = []
        for raw in lib.lines(name):
            t = raw.split()
            if t[:1] != ["1"]:
                continue
            _, m, sub = parse_ref(t)
            if "/" not in sub and sub.startswith("stud"):
                if lib.faces(sub):
                    out.append((m, lib.bbox(sub)))
            else:
                out += [(m @ inner, box) for inner, box in _stud_boxes(lib, sub, cache)]
        cache[name] = out
    return cache[name]


def _surface(tris: np.ndarray, origin: np.ndarray, pitch: float, shape: tuple) -> np.ndarray:
    """Voxels the faces pass through, from points sampled on each triangle at most half a voxel apart."""
    grid = np.zeros(int(np.prod(shape)), bool)
    tris = ((tris - origin) / pitch).astype(np.float32)          # in voxels
    longest = np.linalg.norm(tris - np.roll(tris, 1, axis=1), axis=2).max(1)
    steps = np.maximum(1, np.ceil(longest * 2)).astype(int)
    flat = np.array([shape[1] * shape[2], shape[2], 1], np.int64)
    for n in np.unique(steps):
        i, j = np.meshgrid(np.arange(n + 1), np.arange(n + 1), indexing="ij")
        keep = i + j <= n
        uv = np.stack([i[keep], j[keep]], 1).astype(np.float32) / n
        group = tris[steps == n]
        chunk = max(1, 2_000_000 // len(uv))
        for start in range(0, len(group), chunk):
            g = group[start:start + chunk]
            pts = g[:, None, 0] + uv @ np.stack([g[:, 1] - g[:, 0], g[:, 2] - g[:, 0]], 1)
            grid[(np.rint(pts).astype(np.int64) @ flat).ravel()] = True
    return grid.reshape(shape)


def _cut_studs(full: np.ndarray, origin: np.ndarray, pitch: float, studs: list) -> np.ndarray:
    """The solid without the space of its stud primitives; the layer at a stud's base (the part's top face) stays."""
    body = full.copy()
    for m, (lo, hi) in studs:
        rot = m[:3, :3]
        scale = np.linalg.norm(rot, axis=0)
        if (scale < 1e-9).any():
            continue
        grow = pitch / 2 / scale
        box = _corners(lo - grow, hi + grow) @ rot.T + m[:3, 3]
        i0 = np.maximum(np.floor((box.min(0) - origin) / pitch).astype(int), 0)
        i1 = np.minimum(np.ceil((box.max(0) - origin) / pitch).astype(int) + 1, full.shape)
        if (i1 <= i0).any():
            continue
        idx = np.stack(np.meshgrid(*[np.arange(a, b) for a, b in zip(i0, i1)], indexing="ij"), -1).reshape(-1, 3)
        local = (origin + idx * pitch - m[:3, 3]) @ np.linalg.inv(rot).T
        inside = ((local >= lo - grow) & (local <= hi + grow)).all(1) & (np.abs(local[:, 1]) * scale[1] > 0.6 * pitch)
        hit = idx[inside]
        body[hit[:, 0], hit[:, 1], hit[:, 2]] = False
    return body


def _ball(radius: float) -> np.ndarray:
    r = int(radius)
    grid = np.indices((2 * r + 1,) * 3) - r
    return (grid ** 2).sum(0) <= radius ** 2 + 1e-9


def _packed(mask: np.ndarray) -> dict:
    return {"bits": np.packbits(mask.ravel()), "shape": mask.shape}


def _slab(mask: dict, i0: np.ndarray, i1: np.ndarray) -> np.ndarray:
    """The unpacked box i0..i1 (index bounds) of a packed mask."""
    rows = mask["shape"][1] * mask["shape"][2]
    start, stop = i0[0] * rows, i1[0] * rows
    bits = np.unpackbits(mask["bits"][start // 8:(stop + 7) // 8])[start % 8:start % 8 + stop - start]
    return bits.reshape(i1[0] - i0[0], *mask["shape"][1:])[:, i0[1]:i1[1], i0[2]:i1[2]].astype(bool)


def solid(lib: Library, name: str) -> dict:
    """The part as voxels in its own frame: {"origin", "pitch", "shape", "lo"/"hi" (bounds), "body_lo"/"body_hi" (bounds
    of the body: the solid without its stud primitives), "vertices", and packed bit masks: "shell" (the surface), split
    into "studs" (in its stud primitives) and "skin" (the rest), "near" (within TOUCH of the solid), and the body
    deeper than DEPTH ("deep"), CORE ("core") and STUD_CORE ("plug")}."""
    cache = _solids.setdefault(lib, {})
    if name in cache:
        return cache[name]
    tris = _triangles(lib, name)
    lo, hi = tris.min((0, 1)), tris.max((0, 1))
    pitch = next((p for p in PITCHES if np.prod((hi - lo) / p + 2 * PAD + 2) <= MAX_VOXELS), PITCHES[-1])
    first = np.floor(lo / pitch) - PAD
    origin = first * pitch
    shape = tuple(int(n) for n in np.floor(hi / pitch) - first + PAD + 2)
    full = ndimage.binary_fill_holes(_surface(tris, origin, pitch, shape))
    body = _cut_studs(full, origin, pitch, _stud_boxes(lib, name, _studs.setdefault(lib, {})))
    shell = full & ~ndimage.binary_erosion(full)
    where = np.argwhere(body)
    body_lo, body_hi = (origin + where.min(0) * pitch, origin + where.max(0) * pitch) if len(where) else (lo, lo)
    # deep: depth (LDU, the face voxels at 0) above DEPTH = no outside voxel within DEPTH / pitch + 1 voxels
    cache[name] = {"origin": origin, "pitch": pitch, "shape": shape, "shell": _packed(shell),
                   "skin": _packed(shell & body), "studs": _packed(shell & ~body),
                   "near": _packed(ndimage.binary_dilation(full, _ball(TOUCH / pitch))),
                   "deep": _packed(ndimage.binary_erosion(body, _ball(DEPTH / pitch + 1))),
                   "core": _packed(ndimage.binary_erosion(body, _ball(max(CORE / pitch, 1)))),
                   "plug": _packed(ndimage.binary_erosion(body, _ball(max(STUD_CORE / pitch, 1)))),
                   "lo": lo, "hi": hi, "body_lo": body_lo, "body_hi": body_hi,
                   "vertices": np.unique(tris.reshape(-1, 3).round(3), axis=0)}
    return cache[name]


def _lookup(shape: dict, key: str, pts: np.ndarray) -> np.ndarray:
    """Whether the mask `key` of the part is set at each point (in the part's frame; nearest voxel)."""
    idx = np.rint((pts - shape["origin"]) / shape["pitch"]).astype(np.int64)
    ok = ((idx >= 0) & (idx < shape["shape"])).all(1)
    out = np.zeros(len(pts), bool)
    flat = np.ravel_multi_index(idx[ok].T, shape["shape"])
    out[ok] = (shape[key]["bits"][flat >> 3] >> (7 - (flat & 7))) & 1
    return out


def _points(a: dict, key: str, b: dict, b_lo: np.ndarray, b_hi: np.ndarray) -> np.ndarray:
    """The voxels of A's mask `key` inside B's box b_lo..b_hi (B's frame), as points in A's frame."""
    sa = a["solid"]
    box = (_corners(b_lo, b_hi) @ b["m"][:3, :3].T + b["m"][:3, 3] - a["m"][:3, 3]) @ a["inv"].T
    pitch, origin = sa["pitch"], sa["origin"]
    i0 = np.maximum(np.floor((box.min(0) - origin) / pitch).astype(int), 0)
    i1 = np.minimum(np.ceil((box.max(0) - origin) / pitch).astype(int) + 1, sa["shape"])
    if (i1 <= i0).any():
        return np.zeros((0, 3))
    return origin + (np.argwhere(_slab(sa[key], i0, i1)) + i0) * pitch


def _to(b: dict, a: dict, pts: np.ndarray) -> np.ndarray:
    """A-frame points in B's frame."""
    world = pts @ a["m"][:3, :3].T + a["m"][:3, 3]
    return (world - b["m"][:3, 3]) @ b["inv"].T


def overlap(a: dict, b: dict) -> float:
    """Volume (LDU^3) deep inside both bodies, counted on the finer part's grid."""
    if a["solid"]["pitch"] > b["solid"]["pitch"]:
        a, b = b, a
    sb = b["solid"]
    pts = _points(a, "deep", b, sb["body_lo"], sb["body_hi"])
    if len(pts) * a["solid"]["pitch"] ** 3 < MIN_OVERLAP:
        return 0.0
    return float(_lookup(sb, "deep", _to(b, a, pts)).sum() * a["solid"]["pitch"] ** 3)


def sticking(a: dict, b: dict, key: str, into: str) -> float:
    """Area (LDU^2) of A's shell mask `key` ("skin" or "studs") inside B's mask `into` ("core" or "plug")."""
    sb = b["solid"]
    pts = _points(a, key, b, sb["body_lo"], sb["body_hi"])
    if not len(pts):
        return 0.0
    return float(_lookup(sb, into, _to(b, a, pts)).sum() * a["solid"]["pitch"] ** 2)


def stuck(a: dict, b: dict, into: str = "core", studs: bool = True) -> tuple:
    """(area of A's skin in B's mask `into`, area of A's studs in B's plug, 0 when not `studs`), in LDU^2. A thin or
    hollow part sticks into B when either reaches MIN_AREA (see build_check.py)."""
    return sticking(a, b, "skin", into), sticking(a, b, "studs", "plug") if studs else 0.0


def touching(a: dict, b: dict) -> bool:
    sb = b["solid"]
    pts = _points(a, "shell", b, sb["lo"] - TOUCH - 1, sb["hi"] + TOUCH + 1)
    return bool(len(pts)) and bool(_lookup(sb, "near", _to(b, a, pts)).any())
