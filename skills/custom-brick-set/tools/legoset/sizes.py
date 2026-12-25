"""A part's size from its LDraw geometry: footprint in studs, height in LDU and where its origin sits (part_size.py).

LDraw draws a brick or a plate with its origin at the top face of its body, centred on its footprint; the studs
stick up 4 LDU above that. The body is the part without the stud primitives on top or at its sides (p/stud*.dat,
also inside stud groups and subparts; flipped ones are tubes underneath and stay), so a 1 x 1 brick is 24 LDU tall,
a plate or a tile 8, and a part that rises above its origin (a seat's backrest, a slope) says so. Sizes are in the
part's own frame: x across, z front to back, y down.
"""
from weakref import WeakKeyDictionary

import numpy as np

from legoset.ldraw import Library, norm, parse_ref

STUD = 20                           # LDU per stud
_bodies = WeakKeyDictionary()       # Library -> {file: body corner points}


def _is_stud(sub: str) -> bool:
    return "/" not in sub and sub.startswith("stud")


def _body_points(lib: Library, name: str, cache: dict) -> np.ndarray:
    """The corners of the part's faces (type 3 and 4 lines) without its stud primitives, in its frame."""
    if name not in cache:
        points = []
        for raw in lib.lines(name):
            t = raw.split()
            if t[:1] == ["1"]:
                _, m, sub = parse_ref(t)
                if _is_stud(sub) and m[1, 1] > -0.5:       # a stud up or sideways; tubes underneath (flipped) stay
                    continue
                points.append(_body_points(lib, sub, cache) @ m[:3, :3].T + m[:3, 3])
            elif t[:1] in (["3"], ["4"]) and len(t) > 10:
                points.append(np.array([float(v) for v in t[2:]]).reshape(-1, 3))
        cache[name] = np.unique(np.vstack(points).round(3), axis=0) if points else np.zeros((0, 3))
    return cache[name]


def body_box(lib: Library, name: str) -> np.ndarray | None:
    """[[minx, miny, minz], [maxx, maxy, maxz]] of the part's faces without its stud primitives, or None when it has
    none (a stud on its own)."""
    pts = _body_points(lib, norm(name), _bodies.setdefault(lib, {}))
    return np.stack([pts.min(0), pts.max(0)]) if len(pts) else None


def _studs(ldu: float) -> int:
    """Whole studs a span covers: a round 2 x 2 part drawn a little wider still takes 2 x 2 studs of room."""
    return max(1, round(float(ldu) / STUD)) if ldu > 0 else 0


def size(lib: Library, part: str) -> dict:
    """{"part", "title", "studs": [along x, along z] (whole studs), "ldu": the same in LDU, "height" (LDU, body without studs),
    "below" (LDU from the origin down to the body's bottom), "above" (LDU the body rises above the origin, 0 for a
    brick or plate), "centre": [x, z] (LDU from the origin to the footprint's middle, 0 0 for most parts),
    "studs_on_top": bool, "box": the body's bounds}."""
    name = norm(part if part.lower().endswith(".dat") else part + ".dat")
    box = body_box(lib, name)
    if box is None:
        raise SystemExit(f"{name} has no body to measure (only studs).")
    lo, hi = box
    full = lib.bbox(name)
    return {"part": name, "title": lib.title(name),
            "studs": [_studs(hi[0] - lo[0]), _studs(hi[2] - lo[2])],
            "ldu": [round(float(hi[0] - lo[0]), 2) + 0.0, round(float(hi[2] - lo[2]), 2) + 0.0],
            "height": round(float(hi[1] - lo[1]), 2) + 0.0,
            "below": round(float(hi[1]), 2) + 0.0, "above": round(float(-lo[1]), 2) + 0.0,
            "centre": [round(float(lo[0] + hi[0]) / 2, 2) + 0.0, round(float(lo[2] + hi[2]) / 2, 2) + 0.0],
            "studs_on_top": bool(full[0][1] < lo[1] - 0.5),
            "box": [[round(float(v), 2) + 0.0 for v in row] for row in box]}
