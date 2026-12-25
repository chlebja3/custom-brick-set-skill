"""Build check: can the model be built from real bricks? Finds parts inside each other and parts that float.

    python build_check.py PROJECT [--model FILE] [--json]

Checks the live model (project.json -> model) or FILE (relative to PROJECT), prints every problem in plain words and
exits with 1 when there is one. --json prints the problems as a JSON list instead:
{"kind": "overlap" | "floating", "text", "parts": [{"submodel", "line", "part", "colour", "n"}]}, where submodel +
line is the part's MPD line (as the studio's brick selection names it), colour its resolved LDraw code (a number, a
direct colour stays text) and n its number in placement order. Every copy of a submodel placed twice is checked.

How (limits in reference/modeling.md, "Can it be built?"):
- Each part becomes a solid on a voxel grid in its own frame (0.5 LDU, coarser for very big parts): its faces are
  marked and every closed room inside is filled. The underside of a brick stays empty: it is open to the outside.
  Bit masks kept per part type (legoset/voxels.py): its shell (split into the shell of its stud primitives and the
  rest, its skin), the space within TOUCH of it, and its body (the solid without its stud primitives) deeper than
  DEPTH ("deep"), CORE ("core") and STUD_CORE ("plug").
- Overlap: two parts are inside each other when at least MIN_OVERLAP cubic LDU lie deep inside both bodies: an
  overlap of about 2-3 LDU (1 mm), depending on direction, or more. Face-to-face contact, studs in tubes and
  anti-studs, round parts on studs, tiles side by side, slopes against bricks and bars in clips stay below that.
- Sticking in: a thin or hollow part (a cup, binoculars, a round brick) has no deep inside, so the overlap test
  cannot see it. It sticks into another part when at least MIN_AREA square LDU of its skin lie in the other part's
  core (more than about CORE inside), checked both ways. Studs have their own test: at least MIN_AREA square LDU of a
  part's studs in another part's plug (more than about STUD_CORE inside) are studs pushed into a solid body with no
  hole for them (an animal standing on studs). Studs in holes, tubes or a brick's open underside only touch walls, and
  LDraw draws some parts a little thicker than the real ones over studs (a dish on 2 x 2 studs), hence the deeper
  margin. Not checked: studs against minifig legs (LDraw legs have no holes for them), windows, doors and glass
  against each other (LDraw draws the glass edges and the door's hinge inside the frame, where the real parts have
  grooves) and tyres against wheels (a tyre is stretched over its rim).
- Minifigures: a torso, the arms and hands on it (legoset/torso.py) and the legs, head, hair, headwear and neckwear
  in their places on it (minifig_parts.kind_of) are one figure and may share space. Anything else, whatever its
  title, is exempt from the overlap test only against the hand whose clip it sits in and that hand's arm. A hand
  drawn inside another part (a "Torso with Arms and Hands" in one file: any minifig hand found among a part's
  subfiles) is such a hand too, and the part that draws it counts as its arm. Against
  the whole figure holding it the sticking-in test uses the plug instead of the core: it may lie in the clip and rest
  against the legs (a guitar), but not about 1.5 LDU or more off the clip's axis or through the body.
- Floating: parts closer than TOUCH touch; a figure is one piece. Every group of touching parts in which no part
  reaches the lowest level of the model (the table or the baseplate) floats, and is listed once with all its parts.
  Only touching is checked, not whether studs really connect.
"""
import argparse
import json
import sys
from pathlib import Path
from weakref import WeakKeyDictionary

import numpy as np

from legoset import project, torso
from legoset.ldraw import Library, base_part, library, parse_ref
from legoset.mpd import Model
from legoset.voxels import MIN_AREA, MIN_OVERLAP, TOUCH, _corners, _lookup, _to, overlap, solid, stuck, touching
from minifig_parts import CLIP, kind_of
from studio_pack import brick_index

GROUND = 1.0                        # LDU above the lowest point of the model still stands on the ground
SEATS = {"legs": (0, 32, 0), "head": (0, -24, 0), "hair": (0, -24, 0), "headwear": (0, -24, 0), "neck": (0, 0, 0)}
SEAT_FIT = 10.0                     # LDU between a body part's origin and its seat on the torso (torso coordinates)
NECKWEAR = ("Minifig Neck", "Minifig Cape", "Minifig Armour", "Minifig Scarf")
NESTED = ({"Window", "Door", "Glass"}, {"Wheel", "Tyre"})  # categories not checked for sticking into each other
HELD_MAX = 2                        # a floating figure with at most this many other parts is told as the figure
GRIP = np.array(CLIP[0]) + np.outer(np.arange(-4, 5), np.array(CLIP[1])[:, 1])   # points on a hand's clip axis
_kinds = WeakKeyDictionary()        # Library -> {part: (title, body kind)}
_hands = WeakKeyDictionary()        # Library -> {file: [hand frames in the file]}


def in_clip(item: dict, hand: dict, local: np.ndarray = None) -> bool:
    """Whether the item passes through the hand's clip (comes within TOUCH of the clip's axis). local: where the hand
    sits in the placed part (a hand drawn inside a torso with arms and hands), else the part is the hand."""
    pts = GRIP if local is None else GRIP @ local[:3, :3].T + local[:3, 3]
    return bool(_lookup(item["solid"], "near", _to(item, hand, pts)).any())


def hand_frames(lib: Library, name: str) -> list:
    """4x4 frames of every minifig hand drawn inside a part file (as a subfile, at any depth), in the part's frame:
    a "Torso with Arms and Hands" has two. A hand on its own has none (it is the hand)."""
    cache = _hands.setdefault(lib, {})
    if name not in cache:
        cache[name] = []                                  # a file that names itself finds nothing more
        out = []
        for raw in lib.lines(name):
            t = raw.split()
            if t[:1] != ["1"]:
                continue
            _, m, sub = parse_ref(t)
            if lib.find(sub).parent.name in ("p", "48", "8"):
                continue                                  # primitives (p/, p/48, p/8): never a hand
            if torso.kind(lib, sub) == "hand":
                out.append(m)
            else:
                out += [m @ inner for inner in hand_frames(lib, sub)]
        cache[name] = out
    return cache[name]


def _boxes(placed: list, lo_key: str, hi_key: str, grow: float) -> tuple:
    """World-space bounds (n, 3) of every placed part's box, grown by `grow` (shrunk when negative)."""
    out = [(_corners(p["solid"][lo_key], p["solid"][hi_key]) @ p["m"][:3, :3].T + p["m"][:3, 3]) for p in placed]
    return np.array([c.min(0) for c in out]) - grow, np.array([c.max(0) for c in out]) + grow


def _pairs(lo: np.ndarray, hi: np.ndarray) -> list:
    hit = ((lo[:, None] < hi[None]) & (lo[None] < hi[:, None])).all(2)
    return [(int(i), int(j)) for i, j in np.argwhere(np.triu(hit, 1))]


def _title(lib: Library, part: str) -> str:
    """The part's title, following "~Moved to" stubs to the part they name."""
    title = " ".join(lib.title(part).split())
    if title.startswith("~Moved to"):
        ref = next((raw.split() for raw in lib.lines(part) if raw.split()[:1] == ["1"]), None)
        if ref:
            return _title(lib, parse_ref(ref)[2])
    return " ".join(title.lstrip("~=_ ").split())


def _kind(lib: Library, part: str) -> tuple:
    """(title, body kind): "torso", "arm", "hand", a SEATS key, or "" for anything else."""
    cache = _kinds.setdefault(lib, {})
    if part not in cache:
        title, found = _title(lib, part), torso.kind(lib, part)
        for name in dict.fromkeys([part, base_part(part, lib)]):
            if found:
                break
            clean = _title(lib, name)
            found = "neck" if clean.startswith(NECKWEAR) else kind_of(clean, lib.category(name))
            found = found if found in SEATS else ""
        cache[part] = (title, found)
    return cache[part]


def figures(lib: Library, placed: list) -> tuple:
    """({index of a body part: index of its figure's torso}, [(index of a hand, index of its arm or None, the hand's
    frame in that part or None)]): separate hand parts, and hands drawn inside another part (a torso with arms and
    hands in one file), whose arm is that part itself."""
    items = [(p["part"], p["m"], 0) for p in placed]
    linked = torso.links(lib, items)
    torsos = [i for i, p in enumerate(placed) if p["kind"] == "torso"]
    body = {t: t for t in torsos}
    body.update({i: linked.get(j, j) for i, j in linked.items()})
    for i, p in enumerate(placed):
        if p["kind"] not in SEATS or not torsos:
            continue
        seat = np.array(SEATS[p["kind"]])
        fit = [(np.linalg.norm((np.linalg.inv(placed[t]["m"]) @ p["m"])[:3, 3] - seat), t) for t in torsos]
        dist, t = min(fit)
        if dist <= SEAT_FIT:
            body[i] = t
    hands = [(i, linked.get(i), None) for i, p in enumerate(placed) if p["kind"] == "hand"]
    hands += [(i, None, local) for i, p in enumerate(placed) if p["kind"] != "hand"
              for local in hand_frames(lib, p["part"])]
    return body, hands


def _identity(entry: dict) -> dict:
    colour = str(entry["colour"])
    return {"submodel": entry["submodel"], "line": entry["line"], "part": entry["part"],
            "colour": int(colour) if colour.isdigit() else colour, "n": entry["n"]}


def _name(p: dict, main: str, numbered: bool = False) -> str:
    entry = p["entry"]
    where = "the main model" if entry["submodel"] == main else entry["submodel"]
    colour = str(entry["colour_name"]).replace("_", " ")
    copy = f" (#{entry['n']})" if numbered else ""
    return f"{p['title']} ({colour}) in {where}, line {entry['line']}{copy}"


def _find(parent: list, i: int) -> int:
    while parent[i] != i:
        parent[i] = parent[parent[i]]
        i = parent[i]
    return i


def check_model(model_path: Path, lib: Library) -> list:
    """The build problems of an MPD file: overlaps first, then floating groups; each pair or group once."""
    model = Model.load(Path(model_path))
    placements = model.placements(lib)
    index = brick_index(model_path, lib)
    if [e["part"] for e in index] != [p[0] for p in placements]:
        raise ValueError(f"{model_path}: the brick index does not match the placements")
    placed = []
    for (part, _, m, _), entry in zip(placements, index):
        title, kind = _kind(lib, part)
        placed.append({"part": part, "solid": solid(lib, part), "m": m, "inv": np.linalg.inv(m[:3, :3]),
                       "entry": entry, "title": title, "kind": kind, "category": lib.category(part)})
    body, hands = figures(lib, placed)
    problems = [p for p in _overlaps(placed, body, hands, model.main)] + _floating(placed, body, model.main)
    out, seen = [], set()
    for problem in problems:
        parts = [_identity(placed[i]["entry"]) for i in problem["parts"]]
        key = (problem["kind"], tuple(sorted((p["submodel"], p["line"]) for p in parts)))
        if key not in seen:
            seen.add(key)
            out.append({"kind": problem["kind"], "text": problem["text"], "parts": parts})
    return out


def _gripped(placed: list, item: int, hand: int, n: int, local, cache: dict) -> bool:
    if (item, hand, n) not in cache:
        cache[(item, hand, n)] = in_clip(placed[item], placed[hand], local)
    return cache[(item, hand, n)]


def _held(placed: list, hands: list, item: int, other: int, cache: dict) -> bool:
    """Whether `other` is the hand whose clip holds `item`, or that hand's arm (or the part the hand is drawn in)."""
    return any(other in (hand, arm) and hand != item and _gripped(placed, item, hand, n, local, cache)
               for n, (hand, arm, local) in enumerate(hands))


def _carried(placed: list, body: dict, hands: list, item: int, other: int, cache: dict) -> bool:
    """Whether `other` belongs to the figure of a hand whose clip holds `item`."""
    return any(hand != item and hand in body and body.get(other) == body[hand] and
               _gripped(placed, item, hand, n, local, cache) for n, (hand, _, local) in enumerate(hands))


def _stuck(a: dict, b: dict, into: str) -> tuple:
    """voxels.stuck(A, B); A's studs do not count against minifig legs."""
    return stuck(a, b, into, b["kind"] != "legs")


def _overlaps(placed: list, body: dict, hands: list, main: str) -> list:
    out, clips = [], {}
    lo, hi = _boxes(placed, "lo", "hi", 0)
    for i, j in _pairs(lo, hi):
        if i in body and body.get(j) == body[i]:
            continue
        held = _held(placed, hands, i, j, clips) or _held(placed, hands, j, i, clips)
        same = placed[i]["entry"]["submodel"] == placed[j]["entry"]["submodel"] and \
            placed[i]["entry"]["line"] == placed[j]["entry"]["line"]
        a, b = _name(placed[i], main, same), _name(placed[j], main, same)
        if not held and overlap(placed[i], placed[j]) >= MIN_OVERLAP:
            out.append({"kind": "overlap", "parts": [i, j],
                        "text": f"{a} and {b} are inside each other: real bricks cannot sit like that."})
            continue
        if any({placed[i]["category"], placed[j]["category"]} <= group for group in NESTED):
            continue
        carried = held or _carried(placed, body, hands, i, j, clips) or _carried(placed, body, hands, j, i, clips)
        into = "plug" if carried else "core"
        (skin, studs), (back, back_studs) = _stuck(placed[i], placed[j], into), _stuck(placed[j], placed[i], into)
        if max(skin, back) >= MIN_AREA:
            a, b = (a, b) if skin >= back else (b, a)
            text = f"{a} sticks into {b}: real bricks cannot sit like that."
        elif max(studs, back_studs) >= MIN_AREA:
            a, b = (a, b) if studs >= back_studs else (b, a)
            text = (f"The studs or tubes of {a} go into {b}, which has no hole for them there: real bricks cannot "
                    f"sit like that.")
        else:
            continue
        out.append({"kind": "overlap", "parts": [i, j], "text": text})
    return out


def _floating(placed: list, body: dict, main: str) -> list:
    """Groups of touching parts (a figure counts as one) of which no part reaches the lowest level of the model."""
    parent = list(range(len(placed)))
    for i, t in body.items():
        parent[_find(parent, i)] = _find(parent, t)
    lo, hi = _boxes(placed, "lo", "hi", TOUCH / 2 + 0.5)
    for i, j in _pairs(lo, hi):
        a, b = _find(parent, i), _find(parent, j)
        if a != b and (touching(placed[i], placed[j]) or touching(placed[j], placed[i])):
            parent[a] = b
    bottom = [float((p["solid"]["vertices"] @ p["m"][:3, :3].T + p["m"][:3, 3])[:, 1].max()) for p in placed]
    ground = max(bottom, default=0.0)
    groups = {}
    for i in range(len(placed)):
        groups.setdefault(_find(parent, i), []).append(i)
    out = []
    for members in groups.values():
        if any(bottom[i] >= ground - GROUND for i in members):
            continue
        torsos = sorted({body[i] for i in members if i in body})
        if len(members) == 1:
            text = f"{_name(placed[members[0]], main)} touches no other part and is not on the ground: it would fall off."
        elif len(torsos) == 1 and sum(i not in body for i in members) <= HELD_MAX:
            text = (f"The minifigure with {_name(placed[torsos[0]], main)} (and what it holds) touches nothing that "
                    f"stands on the ground: it would fall off.")
        else:
            names = "; ".join(_name(placed[i], main) for i in members[:3])
            more = f" and {len(members) - 3} more" if len(members) > 3 else ""
            text = (f"These {len(members)} parts hold together but nothing holds them up (none of them stands on the "
                    f"ground or on a part that does): {names}{more}. The whole group would fall off.")
        out.append({"kind": "floating", "parts": members, "text": text})
    return out


def model_file(project_dir: Path, model: str | None = None) -> Path:
    project_dir = Path(project_dir)
    return project_dir / (model or project.load(project_dir)["model"])


def check(project_dir: Path, model: str | None = None) -> list:
    """Build problems of the project's live model, or of `model` (a path relative to the project)."""
    return check_model(model_file(project_dir, model), library(project_dir))


def main(argv: list | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    ap.add_argument("--model", help="MPD relative to PROJECT (default: project.json -> model)")
    ap.add_argument("--json", action="store_true", help="print the problems as JSON")
    args = ap.parse_args(argv)
    problems = check(args.project, args.model)
    if args.json:
        print(json.dumps(problems, ensure_ascii=False))
    elif problems:
        print(f"{model_file(args.project, args.model).name} cannot be built as it is:")
        for problem in problems:
            print(f"  - {problem['text']}")
    else:
        print("The model can be built: no parts inside each other or floating.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
