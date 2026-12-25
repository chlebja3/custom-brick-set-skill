"""LDraw/Studio MPD models: flattened placements and ordered build steps."""
from pathlib import Path

import numpy as np

from legoset import torso
from legoset.ldraw import Library, norm, parse_ref


def _chunks(lines: list) -> list:
    """Split a submodel's lines at `0 STEP`; empty chunks (e.g. after the last STEP) are dropped."""
    out, cur = [], []
    for raw in lines:
        t = raw.split()
        if t[:2] == ["0", "STEP"]:
            out.append(cur)
            cur = []
        else:
            cur.append(raw)
    out.append(cur)
    return [c for c in out if any(r.split()[:1] == ["1"] for r in c)]


def _check_cycle(path: tuple, ref: str) -> None:
    if ref in path:
        raise ValueError("submodel cycle: " + " -> ".join(path[path.index(ref):] + (ref,)))


class Model:
    def __init__(self, main: str, submodels: dict):
        self.main = main
        self.submodels = submodels

    @classmethod
    def load(cls, path: Path) -> "Model":
        text = Path(path).read_text(encoding="utf-8-sig", errors="replace")
        files, cur, main = {}, None, None
        for raw in text.splitlines():
            t = raw.split(None, 2)
            if t[:2] == ["0", "FILE"]:
                cur = norm(raw.split(None, 2)[2])
                main = main or cur
                files[cur] = []
            elif t[:2] == ["0", "NOFILE"]:
                cur = None
            elif raw.strip():
                if cur is None and main is None:
                    main = cur = norm(Path(path).name)
                    files[cur] = []
                if cur is not None:
                    files[cur].append(raw.strip())
        return cls(main, files)

    def _refs(self, name: str, lines: list, lib: Library, parent: np.ndarray, colour: str):
        """Yield (is_submodel, file, colour, matrix) for each type-1 line, parts checked against the library."""
        for raw in lines:
            t = raw.split()
            if t[:1] != ["1"]:
                continue
            col, m, ref = parse_ref(t)
            if ref not in self.submodels:
                try:
                    lib.find(ref)
                except FileNotFoundError:
                    raise FileNotFoundError(f"unknown part '{ref}' in submodel '{name}'") from None
            yield ref in self.submodels, ref, colour if col == "16" else col, parent @ m

    def placements(self, lib: Library) -> list:
        out = []

        def walk(name: str, parent: np.ndarray, colour: str, path: tuple) -> None:
            for is_sub, ref, col, m in self._refs(name, self.submodels[name], lib, parent, colour):
                if is_sub:
                    _check_cycle(path, ref)
                    walk(ref, m, col, path + (ref,))
                else:
                    out.append((ref, col, m, path))

        walk(self.main, np.eye(4), "16", (self.main,))
        return out

    def _part_ref(self, name: str, raw: str, lib: Library) -> tuple | None:
        """(part, matrix, None) of a type-1 line placing a library part, None for any other line."""
        t = raw.split()
        if t[:1] != ["1"]:
            return None
        _, m, ref = parse_ref(t)
        if ref in self.submodels:
            return None
        try:
            lib.find(ref)
        except FileNotFoundError:
            raise FileNotFoundError(f"unknown part '{ref}' in submodel '{name}'") from None
        return ref, m, None

    def steps(self, lib: Library) -> list:
        """Depth-first: a sub-build's steps precede the parent step that places it as one unit. Minifig arms and hands
        are moved into their torso's step (see torso.py); a step left without parts disappears. "units" lists the
        torso units of a step as indices into its "new": [[torso, arms and hands...]]. "colour" is the colour that
        colour-16 parts of the step's model get: the colour of the reference that first places the sub-build ("16"
        for the main model), so a sub-build placed as `1 4 ... scooter.ldr` is drawn red on its own pages too. A
        sub-build placed several times in different colours is built once, in the colour of its first placement."""
        out, done = [], set()

        def walk(name: str, path: tuple, colour: str) -> None:
            if name in done:
                return
            done.add(name)
            so_far = []
            chunks = torso.regroup(_chunks(self.submodels[name]), lib, lambda raw: self._part_ref(name, raw, lib))
            for index, chunk in enumerate(c for c in chunks if any(r.split()[:1] == ["1"] for r in c)):
                new, subs = [], []
                for is_sub, ref, col, m in self._refs(name, chunk, lib, np.eye(4), colour):
                    if is_sub:
                        _check_cycle(path, ref)
                        walk(ref, path + (ref,), col)
                        subs.append(ref)
                    new.append((ref, col, m, path))
                so_far = so_far + new
                units = torso.units(lib, [None if ref in self.submodels else (ref, m, None) for ref, _, m, _ in new])
                out.append({"model": name, "index": index, "new": new, "so_far": so_far, "sub_builds": subs,
                            "units": units, "colour": colour})

        walk(self.main, (self.main,), "16")
        return out
