"""Do all the loose parts and the booklet fit in the box?

    python fit_check.py PROJECT [--pages N]

Reads PROJECT/project.json (box size, booklet size, fit.flat) and the model, and prints a plain verdict.
Parts inside the submodels (or with the part names) listed in fit.flat lie flat in a layer at the bottom; everything else is loose in bags.
A lid_base box is checked against the inside of its base, which is smaller than box.w x box.h.
Exits with 1 when something does not fit. Sizes come from the LDraw bounding boxes (1 LDU = 0.4 mm).
"""
import argparse
import math
import sys
from pathlib import Path

import numpy as np

from box_lid_base import CALIPER, base_size, inside_size
from legoset import project
from legoset.ldraw import Library, library, norm
from legoset.mpd import Model

MM_PER_LDU = 0.4
PACKING = 0.45
WALL_MM = 1
DEFAULT_PAGES = 24
MAX_PAGE = (237, 321)           # mm; two such pages plus margin just fit the widest print sheet (A3+, 483 x 329)


def booklet_size(w: float, h: float) -> tuple:
    """Largest booklet that leaves room to lift it out of a w x h box and still prints two pages to a sheet."""
    return min(math.floor(w - 14), MAX_PAGE[0]), min(math.floor(h - 9), MAX_PAGE[1])


def inner_size(box: dict, style: str) -> tuple[float, float, float]:
    """Room inside the box in mm: end_flaps/push_tab the outer size minus WALL_MM; lid_base the inside of the base
    (one board per side, two at the ends of its flapped axis, and the base bottom from the depth)."""
    if style == "lid_base":
        w, h, d = base_size(box)
        return *inside_size(w, h), d - CALIPER
    return box["w"] - WALL_MM, box["h"] - WALL_MM, box["d"] - WALL_MM


def size_mm(lib: Library, part: str) -> list:
    return sorted(float(v) * MM_PER_LDU for v in np.ptp(lib.bbox(part), axis=0))


def fits_face(a: float, b: float, face_w: float, face_h: float) -> bool:
    lo, hi = sorted((a, b))
    return lo <= min(face_w, face_h) and hi <= max(face_w, face_h)


def fit(placements: list, lib: Library, box: dict, booklet: dict, flat: list) -> dict:
    inner_w, inner_h, inner_d = inner_size(box, project.box_style({"box": box}))
    flat_names = {norm(n) for n in flat}
    problems = []
    flat_parts, loose = {}, {}
    for part, _colour, _matrix, path in placements:
        is_flat = norm(part) in flat_names or any(norm(name) in flat_names for name in path)
        (flat_parts if is_flat else loose).setdefault(norm(part), []).append(size_mm(lib, part))

    for part, sizes in flat_parts.items():
        thin, wide, long_ = sizes[0]
        if not fits_face(wide, long_, inner_w, inner_h):
            problems.append(
                f"The flat part {part} is {long_:.0f} x {wide:.0f} mm, wider than the {inner_w:.0f} x {inner_h:.0f} mm "
                "inside of the box. Choose a bigger box or make that part smaller.")
    flat_mm = sum(s[0] for sizes in flat_parts.values() for s in sizes)
    booklet_mm = booklet["pages"] / 4 * 0.3 + 0.5
    if not fits_face(booklet["w"], booklet["h"], inner_w, inner_h):
        problems.append(
            f"The booklet is {booklet['w']:.0f} x {booklet['h']:.0f} mm, wider than the {inner_w:.0f} x {inner_h:.0f} mm "
            f"inside of the box. Make the booklet smaller (try {booklet_size(box['w'], box['h'])[0]} x "
            f"{booklet_size(box['w'], box['h'])[1]} mm).")
    flat_layer = flat_mm + booklet_mm
    room = inner_d - flat_layer
    if room <= 0:
        problems.append(
            f"The flat parts and the booklet are {flat_layer:.1f} mm thick, but the box is only {inner_d:.0f} mm deep inside. "
            "Choose a deeper box, use fewer pages, or list only the big base plates by part name in fit.flat "
            "(for example \"3811.dat\") instead of a whole submodel.")
    free_cm3 = inner_w * inner_h * max(room, 0) / 1000
    loose_sizes = [s for sizes in loose.values() for s in sizes]
    loose_cm3 = sum(math.prod(s) for s in loose_sizes) / 1000
    needed_cm3 = loose_cm3 / PACKING
    longest = max((s[2] for s in loose_sizes), default=0.0)
    thickest_min = max((s[0] for s in loose_sizes), default=0.0)

    if needed_cm3 > free_cm3 and room > 0:
        want = math.ceil((needed_cm3 * 1000 / (inner_w * inner_h) + flat_layer + box["d"] - inner_d) / 5) * 5
        problems.append(
            f"Loose parts need about {needed_cm3:.0f} cm³ but only {free_cm3:.0f} cm³ is free - choose a deeper box "
            f"(try d = {want} mm) or move large plates into fit.flat.")
    elif needed_cm3 > free_cm3:
        problems.append(f"Loose parts need about {needed_cm3:.0f} cm³ but no room is left above the flat layer.")
    diagonal = math.hypot(inner_w, inner_h)
    if longest >= diagonal:
        problems.append(
            f"The longest loose part is {longest:.0f} mm, but the longest line across the box is {diagonal:.0f} mm. "
            "Use a shorter part or a bigger box.")
    if room > 0 and thickest_min > room:
        problems.append(
            f"A loose part is at least {thickest_min:.0f} mm thick but only {room:.0f} mm is free above the flat layer. "
            "Choose a deeper box.")
    return {"ok": not problems, "loose_cm3": loose_cm3, "needed_cm3": needed_cm3, "free_cm3": free_cm3,
            "longest_mm": longest, "flat_layer_mm": flat_layer, "problems": problems}


def main(argv: list = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    ap.add_argument("--pages", type=int, default=DEFAULT_PAGES, help="booklet page count (default 24)")
    args = ap.parse_args(argv)
    data = project.load(args.project)
    box = data["box"]
    size = data.get("booklet") or dict(zip("wh", booklet_size(box["w"], box["h"])))
    booklet = {"w": size["w"], "h": size["h"], "pages": args.pages}
    lib = library(args.project)
    placements = Model.load(args.project / data["model"]).placements(lib)
    result = fit(placements, lib, box, booklet, data.get("fit", {}).get("flat", []))
    print("Everything fits in the box." if result["ok"] else "Not everything fits in the box:")
    for problem in result["problems"]:
        print(f"- {problem}")
    print(f"Loose parts: {result['loose_cm3']:.0f} cm³ of parts, about {result['needed_cm3']:.0f} cm³ of room needed "
          f"in bags; {result['free_cm3']:.0f} cm³ is free.")
    print(f"Flat layer (plates and booklet): {result['flat_layer_mm']:.1f} mm. "
          f"Longest loose part: {result['longest_mm']:.0f} mm.")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
