"""Export a project's MPD model as the JSON scene that blender_render.py reads.

    python ldraw_scene.py PROJECT [--model model/set.mpd] [--out renders/scene.json] [--fine]
                          [--seam LDU] [--seam-models NAME ...] [--hide SUBMODEL ...]
"""
import argparse
import json
import shutil
from pathlib import Path

import numpy as np

from legoset import project
from legoset.ldraw import Library, hex_rgb, library
from legoset.mpd import Model

PLACEHOLDER = "#BBBBBB"  # colour 16/24 never resolved by any parent


def colour_hex(code: str, lib: Library) -> str:
    if code in lib.colours():
        return "#%02X%02X%02X" % lib.colours()[code]["rgb"]
    if code.lower().startswith("0x2"):  # direct colour 0x2RRGGBB
        return "#" + code[3:].upper()
    if code in ("16", "24"):
        return PLACEHOLDER
    raise KeyError(f"colour {code} is not in LDConfig.ldr")


def build_mesh(part: str, colour: str, lib: Library, shrink: float) -> dict:
    faces = lib.faces(part)
    pts = np.vstack([f[1] for f in faces])
    lo, hi = pts.min(0), pts.max(0)
    size = hi - lo
    scale = np.where(size > 1, 1 - 2 * shrink / np.maximum(size, 1), 1)
    mid = (lo + hi) / 2
    verts, polys, mats, uvs = [], [], [], []
    for c, q, texture, uv in faces:
        polys.append(list(range(len(verts), len(verts) + len(q))))
        verts += ((q - mid) * scale + mid).round(4).tolist()
        mats.append(texture or (colour if c == "16" else c))
        uvs.append([[0, 0]] * len(q) if uv is None else uv.round(5).tolist())
    return {"v": verts, "f": polys, "m": mats, "uv": uvs}


def export_scene(model: Path, out: Path, lib: Library, seam_models: list = (), seam: float = 0.12,
                 hide: list = ()) -> dict:
    """Write the scene JSON to `out` and return it. Parts inside `seam_models` lose `seam` LDU on every side."""
    placed = [p for p in Model.load(Path(model)).placements(lib) if not set(p[3]) & set(hide)]
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    meshes, inst = {}, []
    for part, colour, matrix, path in placed:
        seamed = path[-1] in seam_models
        key = f"{part}|{colour}|{seamed}"
        if key not in meshes:
            meshes[key] = build_mesh(part, colour, lib, seam if seamed else 0.0)
        inst.append([key, matrix.round(5).tolist(), path[-1]])
    used = {m for me in meshes.values() for m in me["m"]}
    textures = sorted(m for m in used if m.lower().endswith((".png", ".jpg", ".jpeg")))
    texture_dir = Path(out).parent / "textures"
    copied = {}
    for name in textures:
        source = lib.texture_path(name)  # raises when missing
        target = texture_dir / name
        if copied.setdefault(target, source) != source:
            raise ValueError(f"textures {copied[target]} and {source} both map to {target}")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    colour_ids = sorted(used - set(textures))
    alpha = {m: lib.colours()[m]["alpha"] / 255 for m in colour_ids if m in lib.colours() and lib.colours()[m]["alpha"] < 255}
    data = {"meshes": meshes, "colors": {m: colour_hex(m, lib) for m in colour_ids}, "alpha": alpha,
            "textures": textures, "texture_dir": str(texture_dir), "inst": inst}
    Path(out).write_text(json.dumps(data), encoding="utf-8")
    return data


def main(argv: list = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    ap.add_argument("--model", default="model/set.mpd", help="MPD relative to PROJECT")
    ap.add_argument("--out", default="renders/scene.json", help="output JSON relative to PROJECT")
    ap.add_argument("--fine", action="store_true", help="48-segment primitives")
    ap.add_argument("--seam", type=float, default=0.12, help="LDU shrink for --seam-models parts")
    ap.add_argument("--seam-models", nargs="*", default=[], metavar="NAME")
    ap.add_argument("--hide", nargs="*", default=[], metavar="SUBMODEL")
    args = ap.parse_args(argv)
    lib = library(args.project, fine=args.fine)
    data = export_scene(args.project / args.model, args.project / args.out, lib, args.seam_models, args.seam, args.hide)
    print(f"{args.out}: {len(data['inst'])} instances, {len(data['meshes'])} meshes, textures {data['textures']}")


if __name__ == "__main__":
    main()
