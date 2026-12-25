"""Read LDraw part files: faces with texture UVs (!TEXMAP), edge lines, bounding boxes, titles and colours."""
from pathlib import Path

import numpy as np

from legoset import project

# moulded logos on the studs; only used when stud_logos=True
STUD_LOGOS = {"stud.dat": "stud-logo4.dat", "stud2.dat": "stud2-logo4.dat"}
TEXMAP_PARAMS = {"PLANAR": 9, "CYLINDRICAL": 10, "SPHERICAL": 11}


def norm(name: str) -> str:
    return name.strip().replace("\\", "/").lower()


def parse_ref(t: list) -> tuple:
    """Type-1 line tokens -> (colour, 4x4 matrix, normalised file name)."""
    v = np.array([float(x) for x in t[2:14]])
    m = np.eye(4)
    m[:3, 3] = v[:3]
    m[:3, :3] = v[3:].reshape(3, 3)
    return t[1], m, norm(" ".join(t[14:]))


def parse_texmap(words: list) -> tuple | None:
    """(method, numbers, picture name, index of the name's first word) of the words after `0 !TEXMAP START|NEXT`, or
    None for an unknown method. The name may be quoted and followed by `GLOSSMAP <name>` (ignored)."""
    method = words[0].upper() if words else ""
    count = TEXMAP_PARAMS.get(method)
    if count is None or len(words) < count + 2:
        return None
    rest = " ".join(words[count + 1:])
    name = rest.split(" GLOSSMAP ")[0].strip().strip('"')
    return method, np.array([float(x) for x in words[1:count + 1]]), name, count + 1


def texmap_uv(method: str, numbers: np.ndarray, pts: np.ndarray) -> np.ndarray:
    """(n, 2) [u, t] of points in the TEXMAP's frame: u across the picture from its left edge, t down from its top edge.
    PLANAR p1 p2 p3: p1 the top-left corner, p1->p2 the top edge, p1->p3 the left edge. CYLINDRICAL p1 p2 p3 a: bottom
    centre, top centre, a point on the bottom rim under the picture's middle, degrees around. SPHERICAL p1 p2 p3 a b:
    centre, the point under the picture's middle, a point in the plane that halves it across, degrees across and up.
    Seen from outside with the picture upright, u grows to the right (the studio's web/src/lib/texmap.js agrees)."""
    p1, p2, p3 = numbers[0:3], numbers[3:6], numbers[6:9]
    if method == "PLANAR":
        u, v = p2 - p1, p3 - p1
        return np.stack([(pts - p1) @ u / (u @ u), (pts - p1) @ v / (v @ v)], 1)
    if method == "CYLINDRICAL":
        axis = p2 - p1
        height = np.linalg.norm(axis)
        along = axis / height
        rim = p3 - p1
        front = rim - along * (rim @ along)
        front /= np.linalg.norm(front)
        right = np.cross(along, front)
        d = pts - p1
        h = d @ along
        flat = d - np.outer(h, along)
        return np.stack([0.5 + np.arctan2(flat @ right, flat @ front) / np.radians(numbers[9]), 1 - h / height], 1)
    front = (p2 - p1) / np.linalg.norm(p2 - p1)
    up = np.cross(p2 - p1, p3 - p1)
    up /= np.linalg.norm(up)
    right = np.cross(up, front)
    d = (pts - p1) / np.linalg.norm(pts - p1, axis=1, keepdims=True)
    lat = np.arcsin(np.clip(d @ up, -1, 1))
    return np.stack([0.5 + np.arctan2(d @ right, d @ front) / np.radians(numbers[9]), 0.5 - lat / np.radians(numbers[10])], 1)


def hex_rgb(value: str) -> tuple:
    return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))


class Library:
    """LDraw part lookup over several roots (project parts first, then the official library)."""

    def __init__(self, roots: list, fine: bool = False, stud_logos: bool = False):
        self.roots = [Path(r) for r in roots]
        self.subdirs = ["parts"] + (["p/48"] if fine else []) + ["p", "parts/s", "models"]
        self.stud_logos = stud_logos
        self._faces, self._edges, self._bbox, self._colours = {}, {}, {}, None

    def find(self, name: str) -> Path:
        name = norm(name)
        for root in self.roots:
            for sub in self.subdirs:
                if (root / sub / name).exists():
                    return root / sub / name
        raise FileNotFoundError(f"LDraw part not found: {name}")

    def lines(self, name: str) -> list:
        """The text lines of an LDraw file."""
        return self.find(name).read_text(encoding="utf-8", errors="replace").splitlines()

    def faces(self, name: str) -> list:
        """Faces (colour or '16', points (n, 3), texture or None, uv (n, 2) or None), with the !TEXMAP extension:
        START/END blocks (a START ends with its file), NEXT for the next line, FALLBACK geometry skipped and `0 !:`
        geometry drawn. A texture applies to the faces of parts referenced inside its block too."""
        name = norm(name)
        if self.stud_logos:
            name = STUD_LOGOS.get(name, name)
        if name in self._faces:
            return self._faces[name]
        out, tex, stack, nxt, fallback = [], None, [], None, False

        def geometry(t: list, tx: tuple) -> None:
            if t and t[0] == "1":
                col, m, sub = parse_ref(t)
                flip = np.linalg.det(m[:3, :3]) < 0
                for c, pts, sub_tx, uv in self.faces(sub):
                    q = pts @ m[:3, :3].T + m[:3, 3]
                    out.append(self._with_uv(col if c == "16" else c, q, tx, flip) if sub_tx is None else (c, q, sub_tx, uv))
            elif t and t[0] in ("3", "4") and len(t) > 10:
                out.append(self._with_uv(t[1], np.array([float(x) for x in t[2:]]).reshape(-1, 3), tx))

        for raw in self.lines(name):
            t = raw.split()
            if t[:2] == ["0", "!TEXMAP"] and len(t) > 2:
                command = t[2].upper()
                if command in ("START", "NEXT"):
                    got = parse_texmap(t[3:])
                    parsed = got[:3] if got else None
                    if command == "START":
                        stack.append((tex, fallback))
                        tex, fallback = parsed, False
                    else:
                        nxt = parsed
                elif command == "FALLBACK":
                    fallback = True
                elif command == "END" and stack:
                    tex, fallback = stack.pop()
                continue
            if fallback:
                continue
            if t[:2] == ["0", "!:"]:
                if stack:
                    geometry(t[2:], tex)
                continue
            if not t or t[0] == "0":
                continue
            geometry(t, nxt or tex)
            nxt = None
        self._faces[name] = out
        return out

    @staticmethod
    def _with_uv(col: str, pts: np.ndarray, tex: tuple, flip: bool = False) -> tuple:
        """Attach texture UVs [u, 1 - t] (see texmap_uv) when the face's middle is on the picture. A PLANAR picture
        lands only on faces looking along its projection direction cross(u, v): LDraw's y axis points down, so a face
        wound counter-clockwise seen from outside has a cross-product normal pointing inward; the outward normal is its
        negation (checked against real printed parts); a mirroring placement (`flip`) turns it round.
        """
        if tex is None:
            return col, pts, None, None
        method, numbers, name = tex
        if method == "PLANAR":
            o, a, b = numbers[0:3], numbers[3:6], numbers[6:9]
            normal = np.cross(pts[1] - pts[0], pts[2] - pts[0]) * (-1 if flip else 1)
            if -normal @ np.cross(a - o, b - o) <= 0:
                return col, pts, None, None
        ut = texmap_uv(method, numbers, pts)
        c = ut.mean(0)
        if c.min() < 0 or c.max() > 1:
            return col, pts, None, None
        return col, pts, name, np.stack([ut[:, 0], 1 - ut[:, 1]], 1)

    def edges(self, name: str) -> tuple:
        """Hard edges (n, 2, 3) from type-2 lines and conditional edges (n, 4, 3) from type-5 lines."""
        name = norm(name)
        if name in self._edges:
            return self._edges[name]
        hard, cond = [], []
        for raw in self.lines(name):
            t = raw.split()
            if t and t[0] == "1":
                _, m, sub = parse_ref(t)
                for kind, got in zip((hard, cond), self.edges(sub)):
                    if len(got):
                        kind.append(got @ m[:3, :3].T + m[:3, 3])
            elif t and t[0] in ("2", "5"):
                (hard if t[0] == "2" else cond).append(np.array([float(x) for x in t[2:]]).reshape(1, -1, 3))
        out = (np.vstack(hard) if hard else np.zeros((0, 2, 3)), np.vstack(cond) if cond else np.zeros((0, 4, 3)))
        self._edges[name] = out
        return out

    def bbox(self, name: str) -> np.ndarray:
        """[[minx, miny, minz], [maxx, maxy, maxz]] in LDU."""
        name = norm(name)
        if name not in self._bbox:
            pts = np.vstack([f[1] for f in self.faces(name)])
            self._bbox[name] = np.stack([pts.min(0), pts.max(0)])
        return self._bbox[name]

    def title(self, name: str) -> str:
        first = self.lines(name)[0].split(None, 1)
        return first[1].strip() if len(first) > 1 else ""

    def category(self, name: str) -> str:
        for raw in self.lines(name):
            if raw.startswith("0 !CATEGORY"):
                return raw[len("0 !CATEGORY"):].strip()
        return self.title(name).lstrip("~_=").split()[0]

    def colours(self) -> dict:
        """LDConfig colours by code: {"name", "rgb", "edge", "alpha"}; earlier roots win."""
        if self._colours is None:
            self._colours = {}
            for root in self.roots:
                config = root / "LDConfig.ldr"
                if not config.exists():
                    continue
                for raw in config.read_text(encoding="utf-8", errors="replace").splitlines():
                    t = raw.split()
                    if t[:2] != ["0", "!COLOUR"]:
                        continue
                    alpha = int(t[t.index("ALPHA") + 1]) if "ALPHA" in t else 255
                    self._colours.setdefault(t[4], {"name": t[2], "rgb": hex_rgb(t[6]), "edge": hex_rgb(t[8]), "alpha": alpha})
        return self._colours

    def texture_path(self, name: str) -> Path:
        """A !TEXMAP picture: as the TEXMAP spec searches, textures/<name> before <name>, in each root's folders."""
        name = name.replace("\\", "/")
        for root in self.roots:
            for sub in ("parts/textures", "parts", "p/textures", "p"):
                if (root / sub / name).is_file():
                    return root / sub / name
        raise FileNotFoundError(f"LDraw texture not found: {name}")


def base_part(part: str, lib: Library) -> str:
    """The real part a custom textured part names in its `0 !BASE <part>.dat` header line, or the part itself."""
    for raw in lib.lines(part):
        if raw.startswith("0 !BASE"):
            return norm(raw[len("0 !BASE"):])
    return norm(part)


def library(project_dir: Path, fine: bool = False) -> Library:
    """LDraw library that also finds the project's own parts in PROJECT/model/parts/."""
    project_dir = Path(project_dir)
    return Library([project_dir / "model", project.settings(project.root_of(project_dir))["ldraw"]], fine=fine)
