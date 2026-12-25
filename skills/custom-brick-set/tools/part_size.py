"""Part sizes from the LDraw library: footprint in studs, height in LDU and where the part's origin sits.

    python part_size.py PROJECT 3001 3020 3068b [--json]

Use it instead of typing sizes into a model script: the body is measured without its studs (legoset/sizes.py), so a
brick is 24 LDU, a plate or tile 8. "below" is how far the body reaches down from the part's origin (place a part
whose bottom should rest at height h with its origin at y = -(h + below)); "above" is how far it rises above the
origin (a seat's backrest); "centre" is the footprint's middle seen from the origin (0 0 for almost every part).
Sizes are in the part's own frame: studs along x, then along z. --json prints {part: {...}} for scripts.
"""
import argparse
import json
from pathlib import Path

from legoset.ldraw import library
from legoset.sizes import size


def describe(info: dict) -> str:
    w, d = (f"{v:g}" for v in info["studs"])
    text = f"{info['part'][:-4]:<12} {w} x {d} studs, {info['height']:g} LDU tall"
    if info["above"]:
        text += f" ({info['above']:g} above the origin, {info['below']:g} below)"
    else:
        text += f" (origin at its top, {info['below']:g} below)"
    if any(info["centre"]):
        text += f", footprint middle at x {info['centre'][0]:g}, z {info['centre'][1]:g} from the origin"
    if info["studs_on_top"]:
        text += ", studs on top"
    return f"{text}   {info['title']}"


def main(argv: list = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    ap.add_argument("parts", nargs="+", help="part numbers, with or without .dat")
    ap.add_argument("--json", action="store_true", help="print {part: size} as JSON")
    args = ap.parse_args(argv)
    lib = library(args.project)
    sizes = {part: size(lib, part) for part in args.parts}
    if args.json:
        print(json.dumps(sizes, ensure_ascii=False))
    else:
        for info in sizes.values():
            print(describe(info))


if __name__ == "__main__":
    main()
