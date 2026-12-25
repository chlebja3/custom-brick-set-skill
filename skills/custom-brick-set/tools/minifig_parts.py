"""Minifigure part finder: search hair, heads, torsos, legs and accessories by title, preview candidates and figures.

    python minifig_parts.py PROJECT search hair ponytail
    python minifig_parts.py PROJECT sheet hair 62810 3898 --colour 70
    python minifig_parts.py PROJECT picture 11602p03 --colour 484 [--yaw 30 --pitch 25]
    python minifig_parts.py PROJECT shortlist [figures_shortlist.json]
    python minifig_parts.py PROJECT pick ["Anna: H1 F2 T1 L1 X0" ...]
    python minifig_parts.py PROJECT preview [figures.json]
    python minifig_parts.py PROJECT hold NAME [--model [MPD]] [--figure SUB.ldr]

Kinds: hair, head, torso, legs, headwear, accessory, animal. `search accessory` marks parts the hand cannot hold well
(see holdable); `shortlist` and `preview` warn about such extras. `preview` reads {name: spec} from a file relative to
PROJECT/model/ and writes PROJECT/renders/figures/<name>.png and <name>.ldr (the figure's parts as LDraw lines, its
origin under the feet: the sub-build to copy into the model). A spec is
{"hair": [part, colour], "head": [...], "torso": [...], "legs": [...]} with optional "headwear": [...],
"accessory": [...] (held in the right hand: its bar in the clip, see grip_point; leave it out for an empty hand),
"accessory_top": [...] (a part stacked on the accessory's origin: the scoops on an ice cream cone, see on_top),
"arms": colour and "hands": colour (bare torsos get arms and hands), "pose": "standing" (default) or "sitting" (the
legs' sitting form, see sitting_legs; a posed copy goes to PROJECT/model/parts/ when the library has none), "hold":
{"spin": degrees, "slide": LDU} (the held item turned about the clip's axis and slid along it: written by `hold`) and
"props": [{"part", "colour", "what", "where"}] (things of the person placed in the scene instead of held, "where" in
the user's words: "on her desk"; the tools only check them, Phase 3 places them).

`shortlist` checks the candidate parts per person in a file relative to PROJECT/model/ and shows them in the studio's
figures tab (each candidate packed as its own small LDraw file under PROJECT/studio/models/figures/):
{"<person>": {"photo": "photos/<file>", "description": "the user's own words about the person, verbatim",
              "slots": {"hair": [{"id": "H1", "part": "...", "colour": "...", "reason": "...", "standin": "..."}],
                        "head": [F...], "torso": [T...], "legs": [L...],
                        "extra": [{"id": "X1", ..., "top": {"part": "...", "colour": "..."}}]},
              "pick": {"hair": "H1", "head": "F1", "torso": "T1", "legs": "L1", "extra": "X0"},
              "facts": {"photo": ["Brown bob", "Glasses"], "told": ["Vet", "Walks her dog"]}}}
"photo" or "description" (or both): without a photo the tab shows a card with the user's own description where the
photo would be (at most 600 characters, quoted exactly as they said it; never Claude's summary).
1 to 8 candidates per slot (extra 0 to 8 held items, in the right hand). Every person also gets X0, "nothing in
hand", first in the extra slot (list {"id": "X0", "reason": "..."} only to give it a reason of your own); a pick
without an extra is X0. The page's 3D figure shows printed parts (custom
faces and shirts, textured library parts) with their prints. "standin" (optional) is a plain part the page shows in
the same colour instead, only when a print's picture cannot be loaded. "top"
(optional, extras only) is a second part stacked on the held item (see on_top) and packed with it (an ice cream cone
11610 with its scoops 6254): the page's 3D figure and the tile show it; figures.json gets it as "accessory_top".
"facts" (optional, up to 8 short texts each) are shown beside the photo: what Claude saw in the photo and what the
user said about the person. Bare torsos are packed with arms and hands. Each candidate also gets a small picture
(PNG beside its packed file) for the page's tiles, and each person a face picture of the picked hair and head.

`pick` writes the chosen figures into model/figures.json (one per shortlist person, its key the name in plain
letters): the labels given ("Anna: H1 F2 T1 L1 X0", as the tab's copy button gives them), else the combination the
figures tab has on screen (studio/state.json), else Claude's pick. A person's pose, hold and props stay.

`hold NAME` turns the figure's held item about the clip's axis (all the way round) and slides it along it, on the
figure as posed (a seated figure's thighs), and keeps the way with the least of the item inside the body and, with
--model, inside the model's parts near the hand (the chair, the desk, the floor; the figure must be in the model as
the sub-build NAME.ldr or --figure). It stores the result as the spec's "hold" and redraws the preview.
"""
import argparse
import hashlib
import json
import os
import re
import unicodedata
from pathlib import Path
from weakref import WeakKeyDictionary

import numpy as np
from PIL import Image, ImageDraw

import studio_data
from legoset import project, raster
from legoset.ldraw import Library, library, norm, parse_ref
from legoset.mpd import Model
from legoset.voxels import MIN_AREA, MIN_OVERLAP, _corners, _lookup, overlap, solid, stuck
from studio_pack import models_dir, pack_files, relative

KINDS = ("hair", "head", "torso", "legs", "headwear", "accessory", "animal")
HEADWEAR = ("Minifig Helmet", "Minifig Hat", "Minifig Headdress", "Minifig Cap", "Minifig Headwear")
PREFIXES = {"hair": ("Minifig Hair",), "torso": ("Minifig Torso",), "legs": ("Minifig Hips", "Minifig Leg"),
            "headwear": HEADWEAR, "animal": ("Animal",)}
HEAD_OFFSET, LEGS_OFFSET = -24, 32
FEET = 72                                  # LDU from the torso's origin down to the soles of standing legs
ARM_R = ((-15.552, 9, 0), [[0.985, -0.17, 0], [0.17, 0.985, 0], [0, 0, 1]])
ARM_L = ((15.552, 9, 0), [[0.985, 0.17, 0], [-0.17, 0.985, 0], [0, 0, 1]])
HAND_R = ((-23.6904, 26.774, -9.8982), [[0.985, -0.1202, 0.1202], [0.17, 0.6964, -0.6964], [0, 0.707, 0.707]])
HAND_L = ((23.6904, 26.774, -9.8982), [[0.985, 0.1202, -0.1202], [-0.17, 0.6964, -0.6964], [0, 0.707, 0.707]])
ARM_PARTS = ("3818.dat", "3819.dat")
# The hand's C-clip in the hand's own frame (from 3820.dat's !HELP lines): its centre, and a rotation that turns y into
# the clip axis (tilted 14.5 degrees about x). A held accessory's grip goes there, its bar along that axis.
CLIP = ((0, -0.8229, -9.8948), [[1, 0, 0], [0, 0.968148, -0.25038], [0, 0.25038, 0.968148]])
BAR_RADIUS = 4                             # LDU: the clip holds a 3.2 mm (8 LDU) bar
BAR_MIN_LENGTH = 6                         # LDU: shorter round bits (pegs, knobs) are not something to hold
BULK_OFFSET = 4                            # LDU: a part whose middle is this far off its bar is turned (see held)
CLIP_HALF = 3                              # LDU: half the clip's length along its axis
CLIP_OPEN = 45                             # degrees: the clip is open this far either side of straight out
TURN_STEP = 5                              # degrees between the turns held() tries
SLENDER_FIT, SLENDER_MIN = 1.0, 2 * CLIP_HALF + 2   # slender(): LDU off a bar's radius across, LDU along a handle
UPRIGHT_SHARE = 0.7                        # held(): bulk this much along the part's y counts as above or below it
HOLD_GRIP, HOLD_BODY = 0.5, 40             # holdable(): share of the clip's length gripped; LDU^2 in the body
SURFACE_DENSITY = 2                        # points per LDU^2 of a part's faces for the fit checks
# The figure's head and legs as boxes in figure coordinates (LDU, y down, torso origin), about 2 LDU inside the real
# parts (3626, 3815): a held part may graze them, as build_check.py allows. The torso (973) narrows from TORSO_X[1]
# half-width at the hips to TORSO_X[0] at the shoulders.
BODY = (((-8, -26, -8), (8, 0, 8)), ((-16, LEGS_OFFSET, -8), (16, FEET, 8)))
TORSO_X, TORSO_Z = (12, 17), 8
BAR_SIDE_ROUND = 0.75                      # a bar not along y must be drawn this much round (the clip wraps 3/4)
BAR_PRIMITIVE = re.compile(r"^(?:48/)?\d+-\d+cyl[ioc]\d?\.dat$")      # cylinder surfaces: n-Ncyli/cylo/cylc
HAND_COLOUR = "14"
CELL, LABEL = 200, 22
PICTURE_SIZE = (800, 600)                  # a part picture for the Choices tab: its tiles are 4:3
PICTURE_MARGIN = 0.08                      # free space on every side, as a share of the picture
PREVIEW_VIEW = dict(yaw=0, pitch=10)       # minifig faces point toward -z, where the viewer is
SUPERSAMPLE = 2                            # render at this multiple of the final size, then downscale
LINE_PX = 1.15                             # outline width at the final size
FIGURE_PX = 480                            # longest side of a figure preview
SLOT_PREFIXES = {"hair": "H", "head": "F", "torso": "T", "legs": "L", "extra": "X"}
SLOT_AT = {"hair": "head", "head": "head", "torso": "torso", "legs": "legs", "extra": "hand"}
REQUIRED_SLOTS = ("hair", "head", "torso", "legs")
NO_ITEM, NO_ITEM_REASON = "X0", "Nothing in hand"    # the extra every person gets: no held item
SPEC_KEYS = {"hair", "head", "torso", "legs", "headwear", "accessory", "accessory_top", "arms", "hands", "pose", "hold",
             "props"}
SCENE_KEYS = ("pose", "hold", "props")     # figures.json keys `pick` keeps: how the figure sits in the scene
POSES = ("standing", "sitting")
SIT = np.array([[1.0, 0, 0], [0, 0, 1], [0, -1, 0]])   # a leg turned forward at the hip (as 73200b-f2 draws it)
SEAT_TOP = 53                              # sitting: LDU from the torso's origin down to the seat's top
HOLD_SPIN_STEP = 15                        # hold(): degrees between the turns about the clip's axis it tries
HOLD_SLIDE_MAX, HOLD_SLIDE_STEP = 12, 2    # hold(): LDU the item may slide along the clip's axis, and the step
HOLD_POINTS = 4000                         # hold(): at most this many surface points of the item are tested
HOLD_NEAR = 80                             # hold(): LDU around the hand within which model parts are tested
HOLD_KEEP = 5                              # hold(): the best this many ways are also checked for body parts in the item
MAX_CANDIDATES = 8
FACT_KEYS = ("photo", "told")
MAX_DESCRIPTION = 600                      # characters of the user's own description shown instead of a photo
MAX_FACTS, MAX_FACT_CHARS = 8, 40
THUMB_PX = 144                             # tile pictures: 72 CSS px at 2x
AVATAR_PX = 56                             # person tab faces: 28 CSS px at 2x
THUMB_VIEW = dict(yaw=-25, pitch=15)
# face_turn(): the face opening of hair or headwear, measured in two bands across the face (LDU below the head's top,
# head frame), on the part's surface outside the head's core (FACE_CORE); an opening narrower or wider than FACE_OPEN
# says nothing. Off by more than FACE_TURN_MIN degrees in both bands, the same way, the part is turned on its stud; an
# opening more than FACE_TURN_MAX off is no face opening (a visor or a beard covers the front and opens at the back).
FACE_BANDS = ((10, 16), (16, 22))
FACE_CORE = 9
FACE_OPEN = (40, 300)
FACE_TURN_MIN, FACE_TURN_MAX = 25, 60
FACE_BIN = 5
_surfaces = WeakKeyDictionary()            # Library -> {part: surface points}


def kind_of(title: str, category: str) -> str:
    """Part kind from its title (the LDraw categories are too sparse for minifig parts), or "" if it is none."""
    if title[:1] in "~=_":
        return ""
    words = title.split()
    if len(words) > 1 and words[0] == "Minifig" and words[1] == "Head":
        return "head"
    for kind, prefixes in PREFIXES.items():
        if title.startswith(prefixes):
            return kind
    if title.startswith("Minifig ") or category == "Minifig Accessory":
        return "accessory"
    return ""


def build_index(lib: Library) -> dict:
    index = {}
    for root in lib.roots:
        for path in sorted((root / "parts").glob("*.dat")):
            if path.name in index:
                continue
            with path.open(encoding="utf-8", errors="replace") as f:
                head = [next(f, "") for _ in range(12)]
            title = head[0][2:].strip() if head[0].startswith("0 ") else ""
            category = next((h[len("0 !CATEGORY"):].strip() for h in head if h.startswith("0 !CATEGORY")), "")
            kind = kind_of(title, category)
            if kind:
                index[path.name.lower()] = {"title": title, "kind": kind}
    return index


def stamp_of(lib: Library) -> dict:
    mtimes = [[(root / name).stat().st_mtime if (root / name).exists() else 0 for name in ("LDConfig.ldr", "parts")]
              for root in lib.roots]
    return {"roots": [str(r) for r in lib.roots], "mtimes": mtimes}


def load_index(lib: Library, cache: Path) -> dict:
    """The index from the cache file, rebuilt when the library roots or their LDConfig.ldr change."""
    stamp = stamp_of(lib)
    if cache.is_file():
        data = json.loads(cache.read_text(encoding="utf-8"))
        if data["stamp"] == stamp:
            return data["parts"]
    index = build_index(lib)
    cache.parent.mkdir(parents=True, exist_ok=True)
    temp = cache.with_name(cache.name + ".tmp")
    temp.write_text(json.dumps({"stamp": stamp, "parts": index}), encoding="utf-8")
    os.replace(temp, cache)
    return index


def search(lib: Library, kind: str, words: list, limit: int = 24, index: dict = None) -> list:
    if kind not in KINDS:
        raise SystemExit(f"Unknown kind {kind!r}; valid kinds: {', '.join(KINDS)}")
    index = build_index(lib) if index is None else index
    words = [w.lower() for w in words]
    hits = [{"part": p, "title": v["title"]} for p, v in sorted(index.items())
            if v["kind"] == kind and all(w in f"{p} {v['title']}".lower() for w in words)]
    return hits[:limit]


def matrix(placement: tuple, rotation: list = None) -> np.ndarray:
    m = np.eye(4)
    m[:3, 3] = placement
    if rotation is not None:
        m[:3, :3] = rotation
    return m


def at(y: float) -> np.ndarray:
    return matrix((0, y, 0))


ARM_R_M, ARM_L_M = matrix(*ARM_R), matrix(*ARM_L)
HAND_R_M, HAND_L_M = matrix(*HAND_R), matrix(*HAND_L)
GRIP_M = HAND_R_M @ matrix(*CLIP)          # the right hand's clip: origin at its centre, y along its axis


def dat(part: str) -> str:
    """Part file name; the guide's part numbers come without the .dat suffix."""
    name = norm(part)
    return name if name.endswith(".dat") else name + ".dat"


def _opening(points: np.ndarray) -> tuple:
    """(width, centre) in degrees of the widest gap around the y axis in points seen from above (0 = the front, -z;
    positive toward +x, the figure's left), or (0, 0) without points."""
    if not len(points):
        return 0, 0.0
    angle = np.degrees(np.arctan2(points[:, 0], -points[:, 2]))
    bins = 360 // FACE_BIN
    full = np.zeros(bins, bool)
    full[((angle + 180) // FACE_BIN).astype(int) % bins] = True
    if full.all():
        return 0, 0.0
    start = int(np.argmax(full))                  # walk from a full bin, so a gap is never split by the wrap
    best, run = (0, 0), 0
    for k in range(1, bins + 1):
        i = (start + k) % bins
        run = 0 if full[i] else run + 1
        if run > best[0]:
            best = (run, i)
    width, end = best
    centre = (end - width / 2 + 0.5) * FACE_BIN - 180
    return width * FACE_BIN, (centre + 180) % 360 - 180


def face_turn(lib: Library, part: str) -> float:
    """Degrees to turn hair or headwear about its stud (y, LDraw's yaw) so its face opening looks to the front, or 0.

    Minifig hair and headwear are drawn with the face opening toward -z. A few library parts are not: 2644 (Hair Short
    with Curls and Corn Rows) and 2640 (Hair Wavy Parted on Right with Loose Braid) come from the maker's mini-doll
    range and open about 40 degrees to the figure's right, so on a minifig head they look turned. On a real head the
    part turns freely on the stud, so the figure gets it turned back. The opening is the widest gap in the part's
    surface around the head at two face heights (FACE_BANDS); a part with no clear opening there (a cap, a helmet, a
    bald band), one off by less than FACE_TURN_MIN in either band (a fringe over one eye) and one open more than
    FACE_TURN_MAX away from the front (a visor, a beard: they cover the face, not the head) are left as drawn."""
    pts = surface(lib, part)
    pts = pts[np.hypot(pts[:, 0], pts[:, 2]) > FACE_CORE]
    centres = []
    for low, high in FACE_BANDS:
        width, centre = _opening(pts[(pts[:, 1] > low) & (pts[:, 1] < high)])
        if not FACE_OPEN[0] <= width <= FACE_OPEN[1]:
            return 0.0
        centres.append(centre)
    if min(abs(c) for c in centres) <= FACE_TURN_MIN or max(abs(c) for c in centres) > FACE_TURN_MAX \
            or np.sign(centres[0]) != np.sign(centres[1]):
        return 0.0
    return -float(np.mean(centres))


def turned(degrees: float) -> np.ndarray:
    """A turn about y by degrees: positive turns -z (the front) toward +x."""
    a = np.radians(degrees)
    c, s = np.cos(a), np.sin(a)
    return matrix((0, 0, 0), [[c, 0, -s], [0, 1, 0], [s, 0, c]])


def worn(lib: Library, part: str) -> np.ndarray:
    """Where hair or headwear sits relative to the head: turned on its stud by face_turn."""
    return turned(face_turn(lib, part))


def has_arms(lib: Library, part: str, seen: set = None) -> bool:
    """Whether the part file references an arm (3818/3819) anywhere below it."""
    seen = set() if seen is None else seen
    name = dat(part)
    if name in ARM_PARTS:
        return True
    if name in seen:
        return False
    seen.add(name)
    for raw in lib.find(name).read_text(encoding="utf-8", errors="replace").splitlines():
        t = raw.split()
        if t and t[0] == "1" and has_arms(lib, parse_ref(t)[2], seen):
            return True
    return False


def _cylinders(lib: Library, part: str, m: np.ndarray) -> list:
    """(centre, length, unit axis, drawn fraction of the round) of every bar-sized cylinder surface below the part."""
    out = []
    for raw in lib.lines(dat(part)):
        t = raw.split()
        if not t or t[0] != "1":
            continue
        _, sub_m, sub = parse_ref(t)
        at_m = m @ sub_m
        if BAR_PRIMITIVE.match(sub):
            x, y, z = at_m[:3, 0], at_m[:3, 1], at_m[:3, 2]
            length = np.linalg.norm(y)
            if all(abs(np.linalg.norm(v) - BAR_RADIUS) < 0.3 for v in (x, z)) and length >= BAR_MIN_LENGTH:
                n, total = (int(v) for v in re.match(r"^(?:48/)?(\d+)-(\d+)", sub).groups())
                out.append((at_m[:3, 3] + y / 2, length, y / length, n / total))
        elif not sub.startswith(("stud", "box", "rect", "tri", "4-4", "1-4", "2-4", "3-4", "1-8", "3-8", "48/")):
            out += _cylinders(lib, sub, at_m)
    return out


def bars(lib: Library, part: str) -> list:
    """(centre, length, unit axis, round) of every bar-sized cylinder (radius BAR_RADIUS, at least BAR_MIN_LENGTH
    long) in the part's frame; round is the drawn fraction of its circumference, pieces drawn at the same place added
    up (LDraw often draws a handle as quarters). Bars along the part's y axis count even as a partial surface; a bar
    in any other direction only when at least BAR_SIDE_ROUND of its round is drawn, so the clip, which wraps three
    quarters of a bar, can close on it (binocular tubes yes, a brick's rounded corner no)."""
    merged = {}
    for centre, length, axis, part_round in _cylinders(lib, part, np.eye(4)):
        sign = axis if axis[np.argmax(np.abs(axis))] > 0 else -axis
        key = tuple(np.round(centre, 1) + 0.0) + (round(length, 1),) + tuple(np.round(sign, 2) + 0.0)
        old = merged.get(key, (centre, length, axis, 0.0))
        merged[key] = old[:3] + (min(1.0, old[3] + part_round),)
    return [b for b in merged.values() if abs(b[2][1]) > 0.98 or b[3] >= BAR_SIDE_ROUND]


def slender(lib: Library, part: str) -> tuple | None:
    """(centre, unit axis) of the longest straight handle in the part's shape, for parts whose handle is not drawn with
    bar primitives (a racket's grip, a modelled handle): along each of the part's axes (y first), 1 LDU slices of
    its surface reaching a bar's radius (BAR_RADIUS, the clip's 3.2 mm bar) within SLENDER_FIT from their middle, in a
    row whose middles stay in line, at least SLENDER_MIN long. The hand holds it at the run's end away from the part's
    bulk (a racket by the end of its grip, not at the head), the clip just inside that end; the middle when the bulk
    is not beyond either half. None when there is no such run."""
    pts = surface(lib, part)
    best = None
    for k in (1, 0, 2):
        others = [i for i in range(3) if i != k]
        t = np.round(pts[:, k]).astype(int)
        run, start, last = [], None, None
        found = []
        for level in range(t.min(), t.max() + 2):
            cut = pts[t == level][:, others] if level <= t.max() else np.zeros((0, 2))
            ok = False
            if len(cut):
                mid = (cut.min(0) + cut.max(0)) / 2
                ok = abs(np.linalg.norm(cut - mid, axis=1).max() - BAR_RADIUS) <= SLENDER_FIT and \
                    (last is None or np.linalg.norm(mid - last) <= 1.0)
            if ok:
                run.append((level, mid))
                last = mid
                continue
            if len(run) - 1 >= SLENDER_MIN:
                found.append(run)
            run, last = [], None
            if len(cut):                       # this slice may start a new run
                mid = (cut.min(0) + cut.max(0)) / 2
                if abs(np.linalg.norm(cut - mid, axis=1).max() - BAR_RADIUS) <= SLENDER_FIT:
                    run, last = [(level, mid)], mid
        for r in found:
            length = r[-1][0] - r[0][0]
            if best is None or length > best[0]:
                centre = np.zeros(3)
                low, high = r[0][0], r[-1][0]
                box = lib.bbox(dat(part))
                bulk = (box[0][k] + box[1][k]) / 2
                centre[k] = (low + high) / 2
                if bulk < centre[k] - length / 4:
                    centre[k] = high - CLIP_HALF - 1
                elif bulk > centre[k] + length / 4:
                    centre[k] = low + CLIP_HALF + 1
                centre[others] = np.mean([m for _, m in r], axis=0)
                axis = np.zeros(3)
                axis[k] = 1.0
                best = (length, centre, axis)
    return None if best is None else (best[1], best[2])


def grip(lib: Library, part: str) -> tuple:
    """(point, unit axis): where the hand holds an accessory and the direction of the bar it holds, in the part's frame.

    LDraw draws hand-held tools (brushes, shovels, rakes) with the grip at the origin and the bar along y, so the
    origin is the grip when a bar along y runs through it, and also when the part has no bar at all (the fallback).
    When the origin is near the end of that bar (a turkey leg drawn with the bone's end at the origin), the grip moves
    along the bar until the whole clip (2 * CLIP_HALF long) is on it.
    A shaft on the y axis that ends short of the origin (an ice cream cone drawn with its rim at the origin and its
    shaft below) is held by the shaft's middle, so the cone sits above the hand.
    Containers (cups, cans) are drawn standing on the origin with a handle beside them: then the grip is the middle of
    the longest bar along y, the nearest to the origin when several are as long. A part with no bar primitive at all
    is held by the middle of its longest slender run (slender: a racket's modelled grip), else at its origin. A part
    with no bar along y but a
    round bar in another direction (binoculars: two tubes along z) is held by the longest such bar. A bar drawn all
    round beats one drawn only in part (the half-round top of a croissant is no bar; its round ends are).
    """
    found = bars(lib, part)
    upright = [b for b in found if abs(b[2][1]) > 0.98]
    through = [b for b in upright if np.hypot(b[0][0], b[0][2]) < 1 and abs(b[0][1]) <= b[1] / 2 + 0.5]
    if through:
        (_, y, _), length = max(through, key=lambda b: b[1])[:2]
        if length > 2 * CLIP_HALF:
            y = min(max(0.0, y - length / 2 + CLIP_HALF), y + length / 2 - CLIP_HALF)
        return np.array([0.0, y, 0.0]), np.array([0.0, 1.0, 0.0])
    if not found:
        handle = slender(lib, part)
        return handle if handle is not None else (np.zeros(3), np.array([0.0, 1.0, 0.0]))
    full = [b for b in found if b[3] >= BAR_SIDE_ROUND]
    pool = [b for b in full if abs(b[2][1]) > 0.98] or full or upright
    centre, _, axis, _ = min(pool, key=lambda b: (-round(b[1], 3), round(np.linalg.norm(b[0]), 3)))
    return centre, (axis if axis[1] >= -0.98 else -axis)


def grip_point(lib: Library, part: str) -> np.ndarray:
    """Where the hand holds an accessory, in the part's frame (see grip)."""
    return grip(lib, part)[0]


def _onto_y(axis: np.ndarray) -> np.ndarray:
    """A rotation (3x3) that turns the unit vector `axis` onto +y."""
    y = np.array([0.0, 1.0, 0.0])
    v, c = np.cross(axis, y), float(axis @ y)
    if np.linalg.norm(v) < 1e-9:
        return np.eye(3) if c > 0 else np.diag([1.0, -1.0, -1.0])
    k = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + k + k @ k / (1 + c)


def surface(lib: Library, part: str) -> np.ndarray:
    """Points spread over the part's faces (about SURFACE_DENSITY per LDU^2, the same every time), in its frame."""
    cache = _surfaces.setdefault(lib, {})
    name = dat(part)
    if name not in cache:
        tris = []
        for _, pts, _, _ in lib.faces(name):
            tris += [pts[[0, 1, 2]]] + ([pts[[0, 2, 3]]] if len(pts) == 4 else [])
        tris = np.array(tris)
        area = 0.5 * np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1)
        idx = np.repeat(np.arange(len(tris)), np.ceil(area * SURFACE_DENSITY).astype(int))
        rng = np.random.default_rng(0)
        u, v = rng.random(len(idx)), rng.random(len(idx))
        flip = u + v > 1
        u[flip], v[flip] = 1 - u[flip], 1 - v[flip]
        t = tris[idx]
        cache[name] = np.vstack([tris.reshape(-1, 3), t[:, 0] + u[:, None] * (t[:, 1] - t[:, 0]) +
                                 v[:, None] * (t[:, 2] - t[:, 0])])
    return cache[name]


def _turn(angle: float) -> np.ndarray:
    """A turn about the clip's axis (y) by angle (radians)."""
    c, s = np.cos(angle), np.sin(angle)
    return matrix((0, 0, 0), [[c, 0, -s], [0, 1, 0], [s, 0, c]])


def in_body(points: np.ndarray) -> np.ndarray:
    """Whether each point (in the hand clip's frame, as held() places a part) lies inside the figure's head, torso or
    legs (BODY, simple boxes in figure coordinates; the torso narrows to its shoulders)."""
    p = points @ GRIP_M[:3, :3].T + GRIP_M[:3, 3]
    inside = np.zeros(len(p), bool)
    for lo, hi in BODY:
        inside |= ((p >= lo) & (p <= hi)).all(1)
    torso = (p[:, 1] >= 0) & (p[:, 1] <= LEGS_OFFSET) & (np.abs(p[:, 2]) <= TORSO_Z)
    half = TORSO_X[0] + (TORSO_X[1] - TORSO_X[0]) * p[:, 1] / LEGS_OFFSET
    return inside | torso & (np.abs(p[:, 0]) <= half)


def _figure_up_in_clip() -> np.ndarray:
    """The figure's up (LDraw -y) in the hand clip's frame, across the clip's axis: (x, z), unit length."""
    up = GRIP_M[:3, :3].T @ np.array([0.0, -1.0, 0.0])
    return up[[0, 2]] / np.hypot(up[0], up[2])


def bulk_side(lib: Library, part: str) -> int:
    """1 when the part's bulk (the middle of its bounding box) lies above its grip, across a bar not along the part's
    y (UPRIGHT_SHARE of the way across along LDraw -y: a guitar's neck over the bar on its back), -1 when below (a
    lantern under its top handle), 0 otherwise (see held)."""
    point, axis = grip(lib, part)
    box = lib.bbox(dat(part))
    middle = (box[0] + box[1]) / 2
    across = middle - point - axis * ((middle - point) @ axis)
    size = np.linalg.norm(across)
    if abs(axis[1]) > 0.98 or size < BULK_OFFSET or abs(across[1]) < UPRIGHT_SHARE * size:
        return 0
    return 1 if across[1] < 0 else -1


def held(lib: Library, part: str) -> np.ndarray:
    """The accessory's placement relative to the hand's clip (GRIP_M): its grip point moved onto the clip centre, its
    bar along the clip's axis (y). Then the part is turned about that axis by where its bulk (the middle of its
    bounding box) lies across the bar:
    - Bulk above the bar in the part's own frame (bulk_side 1), with the bar not along y: LDraw draws parts upright,
      so the bulk stays above in the hand. An electric guitar held by the bar on its back keeps its neck up (turned
      out of the clip's opening it pointed down).
    - Otherwise the bulk points out of the clip's opening (-z in the clip frame), not into the hand and arm: a cup's
      body beside its handle, the other tube of binoculars, a turkey leg's meat beside the bone, a lantern or a
      suitcase below its top handle (on the hanging arm the opening looks down), a book drawn with its spine on the
      origin and its pages along +z. When the bulk lies within BULK_OFFSET of the bar (a shovel), the
      part's origin is turned out instead if the grip is off the origin, else the part keeps its LDraw turn.
    A bar not along the part's y may be held either way round; a bar along y keeps the part's up the hand's up. Of the
    ways round, and turns in TURN_STEP steps up to CLIP_OPEN degrees either side (any way for a part centred on its
    bar), the one with the fewest points in the figure's body wins (in_body: a guitar's body in the torso or legs),
    the least turn among equals, the first way round among those."""
    point, axis = grip(lib, part)
    box = lib.bbox(dat(part))
    middle = (box[0] + box[1]) / 2
    vertical = bulk_side(lib, part)
    pts0 = surface(lib, part)
    best = None
    for sign in ((1.0,) if abs(axis[1]) > 0.98 else (1.0, -1.0)):
        upright = matrix((0, 0, 0), _onto_y(sign * axis).tolist()) @ matrix(tuple(-point))
        out = (upright @ np.r_[middle, 1])[[0, 2]]              # from the bar toward the bulk, across the bar
        if vertical == 1:
            want = _figure_up_in_clip()
            base = np.arctan2(out[0] * want[1] - out[1] * want[0], out @ want)   # turns `out` onto `want`
            centred = False
        else:
            if np.hypot(*out) < BULK_OFFSET:
                out = (upright @ np.r_[0, 0, 0, 1])[[0, 2]]     # ...or toward the part's origin
            centred = np.hypot(*out) < 1e-6
            base = 0.0 if centred else np.arctan2(-out[0], -out[1])   # turns `out` onto -z
        pts = pts0 @ upright[:3, :3].T + upright[:3, 3]
        reach = 180 if centred else CLIP_OPEN
        for step in sorted(range(-reach, reach + 1, TURN_STEP), key=abs):
            turned = _turn(base + np.radians(step))
            hits = int(in_body(pts @ turned[:3, :3].T).sum())
            if best is None or (hits, abs(step)) < best[:2]:
                best = (hits, abs(step), turned @ upright)
            if hits == 0:
                break
        if best[0] == 0:
            break
    return best[2]


def holdable(lib: Library, part: str) -> str:
    """Why the right hand cannot hold the part as held() places it, or "" when it can. In the clip's frame: the clip
    closes on something only if the part has surface within a bar's radius of the axis along at least HOLD_GRIP of
    the clip's length (a ball, a cupcake or a mug drawn without a bar has none); the part must not be inside the hand
    or the arm (the voxel overlap of build_check.py, and its sticking-in test with the clip's margin: a croissant or a
    laptop held at its origin, a thin part through the hand); and it must not
    run into the figure's body (a cauldron, a surfboard: more than HOLD_BODY LDU^2 of its faces in_body)."""
    m = held(lib, part)
    p = surface(lib, part) @ m[:3, :3].T + m[:3, 3]
    near = (np.abs(p[:, 1]) <= CLIP_HALF) & (np.hypot(p[:, 0], p[:, 2]) <= BAR_RADIUS + 1)
    rows = np.unique(np.round(p[near, 1]))
    if len(rows) < HOLD_GRIP * (2 * CLIP_HALF + 1):
        return "nothing bar-like for the hand to close on"
    item = _placed(lib, dat(part), m)
    clip = np.linalg.inv(GRIP_M)
    for name, at_m in (("3820.dat", HAND_R_M), ("3818.dat", ARM_R_M)):
        other = _placed(lib, name, clip @ at_m)
        into = max(*stuck(item, other, "plug"), *stuck(other, item, "plug"))
        if overlap(item, other) >= MIN_OVERLAP or into >= MIN_AREA:
            return "the hand or arm would be inside it"
    if in_body(p).sum() / SURFACE_DENSITY > HOLD_BODY:
        return "too big: it runs into the figure's body"
    return ""


def _placed(lib: Library, name: str, m: np.ndarray) -> dict:
    """A part placed at m, as legoset.voxels.overlap takes it."""
    return {"solid": solid(lib, name), "m": m, "inv": np.linalg.inv(m[:3, :3])}


def on_top(lib: Library, top: str, m: np.ndarray) -> np.ndarray:
    """Where a part stacked on a held accessory goes (accessory_top, a shortlist extra's top): the accessory's matrix m,
    raised so the top's lowest point sits at the accessory's origin. An ice cream cone (11610) is drawn with its origin
    at the foot of its top stud, so a swirl (15470, drawn standing on its origin) keeps the cone's matrix and the
    scoops (6254, whose stud hole reaches 8 LDU below their origin) go 8 LDU up."""
    return m @ at(-float(lib.bbox(dat(top))[1][1]))


def arm_parts(arms: str, hands: str) -> list:
    """(part, colour, 4x4) of the arms and hands a bare torso needs, relative to the torso."""
    return [("3818.dat", arms, ARM_R_M), ("3819.dat", arms, ARM_L_M),
            ("3820.dat", hands, HAND_R_M), ("3820.dat", hands, HAND_L_M)]


def _title_words(lib: Library, part: str) -> str:
    return " ".join(lib.title(part).lstrip("~=_").split())


def _shortcut_refs(lib: Library, name: str) -> tuple:
    """([(colour, 4x4, file)] of the part's type-1 lines, its other geometry lines), through files that are only one
    unmoved reference to another part (73200b is 73200b-f1)."""
    lines = [raw.strip() for raw in lib.lines(name)]
    geometry = [raw for raw in lines if raw.split()[:1] in (["2"], ["3"], ["4"], ["5"])]
    refs = [parse_ref(raw.split()) for raw in lines if raw.split()[:1] == ["1"]]
    if not geometry and len(refs) == 1 and np.allclose(refs[0][1], np.eye(4)) \
            and lib.find(refs[0][2]).parent.name not in ("p", "s"):
        return _shortcut_refs(lib, refs[0][2])
    return refs, geometry


def sitting_legs(lib: Library, part: str, parts_dir: Path = None) -> str:
    """The legs part a seated figure wears: the library's own sitting form (`<part>-f2.dat` titled "... (Sitting)",
    73200b-f2), else a posed copy written to parts_dir (PROJECT/model/parts/<part>-sitting.dat): the same real part
    with its legs (the subfiles titled "Minifig Leg ...") turned forward at the hips, `0 !BASE` naming the real part,
    so the order counts the part the user buys (printed legs have no sitting form in the library). Legs without
    separate legs (a skirt, a long coat) cannot sit."""
    name = dat(part)
    stem = name.removesuffix(".dat")
    try:
        if "sitting" in lib.title(f"{stem}-f2.dat").lower():
            return f"{stem}-f2.dat"
    except FileNotFoundError:
        pass
    if stem.endswith("-sitting"):
        return name
    refs, geometry = _shortcut_refs(lib, name)
    legs = [n for n, (_, _, sub) in enumerate(refs) if _title_words(lib, sub).startswith("Minifig Leg ")]
    if not legs:
        raise SystemExit(f"{name} ({_title_words(lib, name)}) has no separate legs to turn, so it cannot sit (a skirt "
                         f"or a long coat stands): offer other legs or a standing figure.")
    if parts_dir is None:
        raise SystemExit(f"A sitting {name} needs a posed copy in the project (model/parts/): give the project.")
    lines = [f"0 {_title_words(lib, name)} (Sitting)", f"0 Name: {stem}-sitting.dat", "0 Author: custom-brick-set",
             "0 !LDRAW_ORG Unofficial_Part", f"0 !BASE {name}",
             f"0 // The real part {name} with its legs turned forward at the hips, as a seated figure wears it.",
             "0 BFC CERTIFY CCW"]
    for n, (colour, m, sub) in enumerate(refs):
        posed = m.copy()
        if n in legs:
            posed[:3, :3] = m[:3, :3] @ SIT
        lines.append(ldraw_line(sub, colour, posed))
    lines += geometry
    out = Path(parts_dir) / f"{stem}-sitting.dat"
    text = "\r\n".join(lines) + "\r\n"
    if not out.is_file() or out.read_text(encoding="utf-8") != text.replace("\r\n", "\n"):
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(text.encode("utf-8"))
    return out.name


def hold_turn(hold: dict | None) -> np.ndarray:
    """The held item's extra turn in the clip's frame: spin degrees about the clip's axis, then slide LDU along it."""
    if not hold:
        return np.eye(4)
    return at(float(hold.get("slide", 0))) @ _turn(np.radians(float(hold.get("spin", 0))))


def figure(lib: Library, spec: dict, parts_dir: Path = None) -> list:
    """(part, colour, 4x4) triples of the assembled figure, in the torso's frame; see the module docstring for the
    spec. A sitting figure (spec "pose") wears its legs' sitting form (sitting_legs, written to parts_dir when the
    library has none); "hold" turns the held item about the clip's axis and slides it along (see hold_options)."""
    missing = [k for k in ("head", "torso", "legs") if k not in spec]
    if missing:
        raise SystemExit(f"Figure spec lacks required: {', '.join(missing)}")
    parts = []
    for key, y in (("hair", HEAD_OFFSET), ("head", HEAD_OFFSET), ("headwear", HEAD_OFFSET),
                   ("torso", 0), ("legs", LEGS_OFFSET)):
        if key in spec:
            part = dat(spec[key][0])
            if key == "legs" and spec.get("pose") == "sitting":
                part = sitting_legs(lib, part, parts_dir)
            parts.append((part, str(spec[key][1]), at(y) @ (worn(lib, part) if key in ("hair", "headwear") else np.eye(4))))
    torso, colour = spec["torso"]
    if not has_arms(lib, torso):
        parts += arm_parts(str(spec.get("arms", colour)), str(spec.get("hands", HAND_COLOUR)))
    if "accessory_top" in spec and "accessory" not in spec:
        raise SystemExit("Figure spec has accessory_top but no accessory to put it on")
    if "accessory" in spec:
        part = dat(spec["accessory"][0])
        m = GRIP_M @ hold_turn(spec.get("hold")) @ held(lib, part)
        parts.append((part, str(spec["accessory"][1]), m))
        if "accessory_top" in spec:
            top = dat(spec["accessory_top"][0])
            parts.append((top, str(spec["accessory_top"][1]), on_top(lib, top, m)))
    return parts


def _part_missing(lib: Library, part) -> bool:
    if not isinstance(part, str) or not part.strip():
        return True
    try:
        lib.find(dat(part))
    except FileNotFoundError:
        return True
    return False


def _check_candidate(lib: Library, person: str, slot: str, c, ids: set, errors: list) -> None:
    prefix = SLOT_PREFIXES[slot]
    if not isinstance(c, dict):
        errors.append(f"{person}: every {slot} candidate must be an object with id, part, colour and reason")
        return
    ident = c.get("id")
    if not isinstance(ident, str) or not re.fullmatch(prefix + r"\d+", ident):
        errors.append(f"{person}: {slot} candidate id {ident!r} must be {prefix} and a number, e.g. {prefix}1")
    elif ident in ids:
        errors.append(f"{person}: id {ident} is used twice")
    ids.add(ident)
    if slot == "extra" and ident == NO_ITEM:
        if c.keys() - {"id", "reason"}:
            errors.append(f"{person}: {NO_ITEM} is 'nothing in hand' (every person gets it): give it no part, at most "
                          f"a reason")
        return
    for key in ("part", "colour", "reason"):
        if key not in c:
            errors.append(f"{person}: {ident} lacks {key!r}")
    if "part" in c and _part_missing(lib, c["part"]):
        errors.append(f"{person}: {ident} part {dat(str(c['part']))} is not in the LDraw library")
    if "standin" in c and _part_missing(lib, c["standin"]):
        errors.append(f"{person}: {ident} standin {dat(str(c['standin']))} is not in the LDraw library")
    colour = str(c.get("colour", ""))
    if "colour" in c and not _colour_ok(lib, colour):
        errors.append(f"{person}: {ident} colour {colour} is not an LDConfig colour code")
    if "top" in c:
        _check_top(lib, person, slot, ident, c["top"], errors)


def _colour_ok(lib: Library, colour: str) -> bool:
    return colour in lib.colours() or colour.lower().startswith("0x")


def _check_top(lib: Library, person: str, slot: str, ident: str, top, errors: list) -> None:
    """A part on a held item ("top" of an extra): {"part", "colour"}."""
    if slot != "extra":
        errors.append(f"{person}: {ident} has a top; only extras (held items) can have one")
    elif not isinstance(top, dict) or set(top) != {"part", "colour"}:
        errors.append(f"{person}: {ident} top must be an object {{\"part\": ..., \"colour\": ...}}")
    elif _part_missing(lib, top["part"]):
        errors.append(f"{person}: {ident} top part {dat(str(top['part']))} is not in the LDraw library")
    elif not _colour_ok(lib, str(top["colour"])):
        errors.append(f"{person}: {ident} top colour {top['colour']} is not an LDConfig colour code")


def _check_facts(person: str, facts, errors: list) -> None:
    if not isinstance(facts, dict):
        errors.append(f"{person}: facts must be an object {{\"photo\": [...], \"told\": [...]}}")
        return
    for key in facts.keys() - set(FACT_KEYS):
        errors.append(f"{person}: facts has unknown key {key!r}; keys are photo and told")
    for key in FACT_KEYS:
        texts = facts.get(key, [])
        if not isinstance(texts, list):
            errors.append(f"{person}: facts.{key} must be a list of short texts")
        elif len(texts) > MAX_FACTS:
            errors.append(f"{person}: facts.{key} has {len(texts)} texts; at most {MAX_FACTS}")
        elif not all(isinstance(t, str) and t.strip() for t in texts):
            errors.append(f"{person}: facts.{key} must hold non-empty text")
        elif any(len(t) > MAX_FACT_CHARS for t in texts):
            errors.append(f"{person}: facts.{key} texts must be at most {MAX_FACT_CHARS} characters")


def validate_shortlist(project_dir: Path, lib: Library, data: dict) -> None:
    """Exit with every problem of a figures shortlist (see the module docstring), or return if there is none."""
    errors = []
    if not isinstance(data, dict) or not data:
        raise SystemExit("The figures shortlist must be an object {person: {photo, slots, pick}}.")
    for person, entry in data.items():
        if not isinstance(entry, dict):
            errors.append(f"{person}: must be an object with photo, slots and pick")
            continue
        photo, description = entry.get("photo"), entry.get("description")
        if photo is None and description is None:
            errors.append(f"{person}: give a photo (a file in photos/) or, without one, a description: the user's "
                          "own words about the person, shown where the photo would be")
        if photo is not None and (not isinstance(photo, str) or not photo.startswith("photos/")):
            errors.append(f"{person}: photo must be a file in photos/, e.g. \"photos/{person.lower()}.jpg\"")
        elif photo is not None and not (Path(project_dir) / photo).is_file():
            errors.append(f"{person}: photo {photo} not found in the project")
        if description is not None and (not isinstance(description, str) or not description.strip()
                                        or len(description) > MAX_DESCRIPTION):
            errors.append(f"{person}: description must be the user's own words, 1 to {MAX_DESCRIPTION} characters")
        if "facts" in entry:
            _check_facts(person, entry["facts"], errors)
        slots = entry.get("slots")
        if not isinstance(slots, dict):
            errors.append(f"{person}: slots must be an object of hair, head, torso, legs and extra")
            continue
        for slot in slots.keys() - SLOT_PREFIXES.keys():
            errors.append(f"{person}: unknown slot {slot!r}; slots are {', '.join(SLOT_PREFIXES)}")
        ids, listed = set(), {}
        for slot in SLOT_PREFIXES:
            if slot not in slots and slot in REQUIRED_SLOTS:
                errors.append(f"{person}: slot {slot} is missing")
                continue
            candidates = slots.get(slot, [])
            low = 0 if slot == "extra" else 1
            real = [c for c in candidates if not (isinstance(c, dict) and c.get("id") == NO_ITEM)] \
                if isinstance(candidates, list) else candidates
            if not isinstance(candidates, list) or not low <= len(real) <= MAX_CANDIDATES:
                count = len(candidates) if isinstance(candidates, list) else "no list of"
                errors.append(f"{person}: slot {slot} has {count} candidates; it needs {low}-{MAX_CANDIDATES}")
                continue
            for c in candidates:
                _check_candidate(lib, person, slot, c, ids, errors)
            listed[slot] = [c.get("id") for c in candidates if isinstance(c, dict)] + ([NO_ITEM] if slot == "extra" else [])
        pick = entry.get("pick")
        if not isinstance(pick, dict):
            errors.append(f"{person}: pick must be an object of slot: id")
            continue
        for slot in REQUIRED_SLOTS:
            if slot not in pick:
                errors.append(f"{person}: pick lacks {slot}")
        for slot, ident in pick.items():
            if slot not in SLOT_PREFIXES:
                errors.append(f"{person}: pick names unknown slot {slot!r}")
            elif slot in listed and ident not in listed[slot]:
                errors.append(f"{person}: pick {slot} {ident!r} is not among the {slot} candidates")
    if errors:
        raise SystemExit("The figures shortlist has problems:\n" + "\n".join(errors))


def hard_to_hold(lib: Library, data: dict) -> list:
    """A warning for every extra of a valid figures shortlist that the hand cannot hold well (see holdable)."""
    out = []
    for person, entry in data.items():
        for c in _items(entry):
            why = holdable(lib, dat(c["part"]))
            if why:
                out.append(f"Warning: {person}: {c['id']} {dat(c['part'])} is hard to hold ({why}); "
                           f"prefer another extra, or check it in the Figures tab.")
    return out


def _items(entry: dict) -> list:
    """The extras of a shortlist entry that are things to hold (not X0, nothing in hand)."""
    return [c for c in entry["slots"].get("extra", []) if c["id"] != NO_ITEM]


def turned_hair(lib: Library, data: dict) -> list:
    """A note for every hair candidate of a valid figures shortlist that the figure wears turned (see face_turn)."""
    out = []
    for person, entry in data.items():
        for c in entry["slots"].get("hair", []):
            turn = face_turn(lib, dat(c["part"]))
            if turn:
                out.append(f"Note: {person}: {c['id']} {dat(c['part'])} is drawn with its face opening {abs(turn):.0f} "
                           f"degrees to the side; the figure wears it turned on its stud so the face is free.")
    return out


def _flat(m: np.ndarray) -> list:
    return [round(float(v), 6) + 0.0 for v in m.flatten()]


def rig() -> dict:
    """Where the page places each slot's packed file, and the arm/hand placements already packed into bare torsos."""
    return {"units": "LDU in LDraw axes (y down); matrices row-major 4x4",
            "at": {"head": _flat(at(HEAD_OFFSET)), "torso": _flat(at(0)), "legs": _flat(at(LEGS_OFFSET)),
                   "hand": _flat(GRIP_M)},
            "slots": dict(SLOT_AT),
            "arms": {key: {"part": part, "matrix": _flat(m)} for key, (part, _, m) in
                     zip(("right_arm", "left_arm", "right_hand", "left_hand"), arm_parts("16", HAND_COLOUR))},
            "hand_colour": HAND_COLOUR,
            "arms_in_torso": True}


def ldraw_line(part: str, colour: str, m: np.ndarray) -> str:
    numbers = list(m[:3, 3]) + list(m[:3, :3].flatten())
    return " ".join(["1", colour] + [f"{round(float(v), 6) + 0.0:g}" for v in numbers] + [part])


def _save_png(img: Image.Image, path: Path) -> None:
    """Write atomically, so the page never shows half a picture."""
    tmp = path.with_name(f".{path.name}.tmp")
    img.save(tmp, format="PNG")
    os.replace(tmp, path)


def picture(lib: Library, pieces: list, path: Path, size: int) -> Path:
    """A small transparent render of the pieces (prints included) at path, unless it is already there."""
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        _save_png(fine_render(pieces, lib, size, **THUMB_VIEW), path)
    return path


def textured(lib: Library, part: str) -> bool:
    """Whether the part carries a printed texture (!TEXMAP; the packed file brings its picture along)."""
    return any(tex is not None for _, _, tex, _ in lib.faces(part))


def _pack_piece(lib: Library, out: Path, stem: str, slot: str, part: str, colour: str, top: tuple = None) -> tuple:
    """Pack one candidate part (a bare torso with arms and hands, an extra moved so its grip is at the origin, with
    its top (part, colour) on it); returns (pack result, whether arms were added, the pieces as (part, colour, 4x4))."""
    m = held(lib, part) if slot == "extra" else worn(lib, part) if slot == "hair" else np.eye(4)
    pieces = [(part, colour, m)] + ([(top[0], top[1], on_top(lib, top[0], m))] if top else [])
    bare = slot == "torso" and not has_arms(lib, part)
    if bare:
        pieces += arm_parts(colour, HAND_COLOUR)
    files = {"figure.ldr": [(n, ldraw_line(*p)) for n, p in enumerate(pieces, 1)]}
    return pack_files("figure.ldr", files, lib, out, stem), bare, pieces


def _avatar(lib: Library, out: Path, slug: str, entry: dict) -> Path:
    """The picked hair and head together, for the person's tab."""
    chosen = {slot: next(c for c in entry["slots"][slot] if c["id"] == entry["pick"][slot]) for slot in ("hair", "head")}
    pieces = [(dat(c["part"]), str(c["colour"]), m) for c, m in
              ((chosen["head"], np.eye(4)), (chosen["hair"], worn(lib, dat(chosen["hair"]["part"]))))]
    key = json.dumps([[p, c] for p, c, _ in pieces] + [AVATAR_PX, THUMB_VIEW], sort_keys=True)
    digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:10]
    return picture(lib, pieces, out / f"{slug}-avatar-{digest}.png", AVATAR_PX)


def pack_shortlist(project_dir: Path, lib: Library, data: dict) -> dict:
    """The figures tab content: {"rig", "people": {person: {"photo", "slots", "pick"}}} with packed candidate files."""
    out = models_dir(project_dir) / "figures"
    people = {}
    for person, entry in data.items():
        slug = re.sub(r"[^A-Za-z0-9_-]+", "_", person)
        slots = {}
        for slot in SLOT_PREFIXES:
            slots[slot] = [_no_item(entry)] if slot == "extra" else []
            for c in (_items(entry) if slot == "extra" else entry["slots"].get(slot, [])):
                part, colour = dat(c["part"]), str(c["colour"])
                top = (dat(c["top"]["part"]), str(c["top"]["colour"])) if "top" in c else None
                got, bare, pieces = _pack_piece(lib, out, f"{slug}-{c['id']}", slot, part, colour, top)
                thumb = picture(lib, pieces, got["path"].with_suffix(".png"), THUMB_PX)
                item = {"id": c["id"], "part": part, "colour": colour, "reason": c["reason"], "title": lib.title(part),
                        "at": SLOT_AT[slot], "file": relative(got, project_dir)["file"],
                        "thumb": thumb.resolve().relative_to(Path(project_dir).resolve()).as_posix(),
                        "textured": textured(lib, part)}
                if slot == "torso":
                    item["arms_added"] = bare
                if top:
                    item["top"] = {"part": top[0], "colour": top[1], "title": lib.title(top[0])}
                if "standin" in c:
                    standin = dat(c["standin"])
                    got = _pack_piece(lib, out, f"{slug}-{c['id']}-standin", slot, standin, colour, top)[0]
                    item["standin"] = {"part": standin, "file": relative(got, project_dir)["file"]}
                slots[slot].append(item)
        facts = entry.get("facts", {})
        avatar = _avatar(lib, out, slug, entry).resolve().relative_to(Path(project_dir).resolve()).as_posix()
        pick = {"extra": NO_ITEM, **entry["pick"]}
        people[person] = {"photo": entry.get("photo"), "description": (entry.get("description") or "").strip(),
                          "slots": slots, "pick": pick, "avatar": avatar,
                          "facts": {key: list(facts.get(key, [])) for key in FACT_KEYS}}
    return {"rig": rig(), "people": people}


def _no_item(entry: dict) -> dict:
    """The X0 candidate of the figures tab: an empty hand, first in the extra slot (the shortlist may give it a
    reason of its own: "Hands free: she talks with her hands")."""
    given = next((c for c in entry["slots"].get("extra", []) if c.get("id") == NO_ITEM), {})
    return {"id": NO_ITEM, "part": None, "colour": None, "reason": given.get("reason", NO_ITEM_REASON),
            "title": NO_ITEM_REASON, "at": SLOT_AT["extra"], "file": None, "thumb": None, "textured": False,
            "empty": True}


def publish_shortlist(project_dir: Path, lib: Library, data: dict) -> None:
    content = pack_shortlist(project_dir, lib, data)
    rev = studio_data.publish(project_dir, "figures", content)
    count = sum(len(s) for p in content["people"].values() for s in p["slots"].values())
    print(f"Figures tab revision {rev}: {count} candidates for {', '.join(content['people'])}.")


def fine_render(parts: list, lib: Library, size: int, **view) -> Image.Image:
    """Render supersampled so the longest side is size pixels after a LANCZOS downscale, with thin outlines."""
    x0, y0, x1, y1 = raster.bounds(parts, lib, view.get("yaw", 30), view.get("pitch", 25))
    px_ldu = SUPERSAMPLE * size / max(x1 - x0, y1 - y0)
    img, _ = raster.render(parts, lib, px_ldu=px_ldu, line_px=LINE_PX * SUPERSAMPLE, **view)
    img.thumbnail((size, size), Image.LANCZOS)
    return img


def framed(parts: list, lib: Library, size: tuple, margin: float, **view) -> Image.Image:
    """The parts rendered whole, as large as fits inside `size` less `margin` on every side, centred on a transparent
    canvas of exactly `size`: any shape (a tall sitting cat, a long low one) is shown entire, never cropped."""
    width, height = size
    inner_w, inner_h = width * (1 - 2 * margin), height * (1 - 2 * margin)
    x0, y0, x1, y1 = raster.bounds(parts, lib, view.get("yaw", 30), view.get("pitch", 25))
    px_ldu = SUPERSAMPLE * min(inner_w / max(x1 - x0, 1e-6), inner_h / max(y1 - y0, 1e-6))
    img, _ = raster.render(parts, lib, px_ldu=px_ldu, line_px=LINE_PX * SUPERSAMPLE, **view)
    img.thumbnail((int(inner_w), int(inner_h)), Image.LANCZOS)     # the render adds a little outline padding
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    canvas.paste(img, ((width - img.width) // 2, (height - img.height) // 2), img)
    return canvas


def part_picture(lib: Library, part: str, colour: str, out: Path, yaw: float = 30, pitch: float = 25) -> Path:
    """One part, whole and framed with a margin, as a 4:3 picture for a Choice (transparent background)."""
    img = framed([(dat(part), str(colour), np.eye(4))], lib, PICTURE_SIZE, PICTURE_MARGIN, yaw=yaw, pitch=pitch)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    return Path(out)


def contact_sheet(lib: Library, parts: list, colour: str, out: Path, cols: int = 6) -> Path:
    """Parts side by side with their numbers; as many columns as parts (up to `cols`), each part whole in its cell."""
    cols = max(1, min(cols, len(parts)))
    rows = -(-len(parts) // cols)
    sheet = Image.new("RGB", (cols * CELL, rows * (CELL + LABEL)), "white")
    draw = ImageDraw.Draw(sheet)
    for n, part in enumerate(parts):
        img = framed([(dat(part), str(colour), np.eye(4))], lib, (CELL, CELL), 0.05)
        x, y = (n % cols) * CELL, (n // cols) * (CELL + LABEL)
        sheet.paste(img, (x + (CELL - img.width) // 2, y + (CELL - img.height) // 2), img)
        label = dat(part).removesuffix(".dat")
        draw.text((x + CELL // 2, y + CELL + LABEL // 2), label, fill="black", anchor="mm")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    return Path(out)


def figure_lines(lib: Library, spec: dict, parts_dir: Path = None) -> list:
    """The figure as LDraw lines with its origin under the feet (torso at y = -FEET; a seated figure keeps that
    origin), as a sub-build in the model."""
    return [ldraw_line(part, colour, at(-FEET) @ m) for part, colour, m in figure(lib, spec, parts_dir)]


def figure_preview(lib: Library, spec: dict, out: Path, parts_dir: Path = None) -> Path:
    """Render the figure to out (.png) and write its LDraw lines beside it (.ldr)."""
    pieces = figure(lib, spec, parts_dir)
    img = fine_render(pieces, lib, FIGURE_PX, **PREVIEW_VIEW)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    Path(out).with_suffix(".ldr").write_text("\n".join(figure_lines(lib, spec, parts_dir)) + "\n", encoding="utf-8")
    return Path(out)


def _same(a: np.ndarray, b: np.ndarray) -> bool:
    return bool(np.allclose(a, b, atol=1e-3))


def _gripping(points: np.ndarray) -> bool:
    """Whether the clip closes on the item (points in the clip's frame), as holdable() asks."""
    near = (np.abs(points[:, 1]) <= CLIP_HALF) & (np.hypot(points[:, 0], points[:, 2]) <= BAR_RADIUS + 1)
    return len(np.unique(np.round(points[near, 1]))) >= HOLD_GRIP * (2 * CLIP_HALF + 1)


def _walk(model: Model, lib: Library, name: str, parent: np.ndarray, path: tuple, out: list) -> None:
    """(file, 4x4 in the model, path of submodels above it) of every reference below the submodel name."""
    for raw in model.submodels[name]:
        t = raw.split()
        if t[:1] != ["1"]:
            continue
        _, m, ref = parse_ref(t)
        out.append((ref, parent @ m, path))
        if ref in model.submodels:
            _walk(model, lib, ref, parent @ m, path + (ref,), out)


def scene_of(lib: Library, model_path: Path, figure_name: str) -> dict:
    """{"figures": [the torso frame in the model of every placement of the sub-build figure_name], "parts": [every
    placed part outside it, as legoset.voxels takes it]} for hold_options."""
    model = Model.load(Path(model_path))
    name = norm(figure_name)
    if name not in model.submodels:
        raise SystemExit(f"{model_path} has no sub-build {figure_name}: put the figure in as a sub-build of that name "
                         f"(or give --figure).")
    refs = []
    _walk(model, lib, model.main, np.eye(4), (model.main,), refs)
    places = [m @ at(-FEET) for ref, m, _ in refs if ref == name]
    if not places:
        raise SystemExit(f"{model_path} never places the sub-build {figure_name}.")
    parts = [{"solid": solid(lib, ref), "m": m, "inv": np.linalg.inv(m[:3, :3])} for ref, m, path in refs
             if ref not in model.submodels and name not in path]
    return {"figures": places, "parts": parts}


def hold_options(lib: Library, spec: dict, parts_dir: Path = None, scene: dict = None) -> list:
    """[(share, spin, slide)], best first: how much of the held item (accessory and its top, share 0-1 of their
    surface) runs into something, for each turn about the clip's axis (spin, degrees, in HOLD_SPIN_STEP steps, all
    the way round) and slide along it (up to HOLD_SLIDE_MAX LDU, only while the clip still closes on the item), on the
    figure as posed by spec (a sitting figure's thighs reach forward under the hand). "Something" is the figure's own
    body deeper than voxels' plug (head, torso, legs, the other arm; the holding hand and arm excepted) and either the
    model's parts near the hand (scene, see scene_of: the chair, the desk, the floor; their core) or, without a model,
    everything below the seat's top (sitting) or the soles (standing). Ties go to the smaller slide, then the smaller
    turn, so a free hand keeps the plain grip."""
    if "accessory" not in spec:
        raise SystemExit("The figure holds nothing (no accessory): there is nothing to turn.")
    base = {k: v for k, v in spec.items() if k != "hold"}
    pieces = figure(lib, base, parts_dir)
    count = 2 if "accessory_top" in spec else 1
    body, item = pieces[:-count], pieces[-count:]
    to_clip = np.linalg.inv(GRIP_M)
    clip_pts = [surface(lib, part) @ (to_clip @ m)[:3, :3].T + (to_clip @ m)[:3, 3] for part, _, m in item]
    pts = np.vstack(clip_pts)
    pts = pts[::max(1, len(pts) // HOLD_POINTS)]
    own = [(solid(lib, part), np.linalg.inv(m)) for part, _, m in body
           if not (_same(m, HAND_R_M) or _same(m, ARM_R_M))]
    floor = SEAT_TOP if spec.get("pose") == "sitting" else FEET
    options = []
    for slide in range(-HOLD_SLIDE_MAX, HOLD_SLIDE_MAX + 1, HOLD_SLIDE_STEP):
        if not _gripping(clip_pts[0] + [0, slide, 0]):
            continue
        for spin in range(-180, 180, HOLD_SPIN_STEP):
            t = GRIP_M @ hold_turn({"spin": spin, "slide": slide})
            p = pts @ t[:3, :3].T + t[:3, 3]                     # torso frame
            bad = np.zeros(len(p), bool)
            for sol, inv in own:
                bad |= _lookup(sol, "plug", p @ inv[:3, :3].T + inv[:3, 3])
            if scene is None:
                bad |= p[:, 1] > floor
            else:
                for place in scene["figures"]:
                    world = p @ place[:3, :3].T + place[:3, 3]
                    hand = (place @ GRIP_M)[:3, 3]
                    for other in scene["parts"]:
                        box = other["solid"]
                        corners = _corners(box["lo"], box["hi"]) @ other["m"][:3, :3].T + other["m"][:3, 3]
                        if (corners.min(0) > hand + HOLD_NEAR).any() or (corners.max(0) < hand - HOLD_NEAR).any():
                            continue
                        bad |= _lookup(box, "core", (world - other["m"][:3, 3]) @ other["inv"].T)
            options.append((float(bad.mean()), abs(slide), abs(spin), spin, slide))
    options.sort()
    clean, rest = [], []
    for share, _, _, spin, slide in options:          # the best few that no body part sticks into
        if len(clean) < HOLD_KEEP and not _clashes(lib, item, body, hold_turn({"spin": spin, "slide": slide})):
            clean.append((share, spin, slide))
        else:
            rest.append((share, spin, slide))
    return clean + rest


def _clashes(lib: Library, item: list, body: list, turn: np.ndarray) -> bool:
    """Whether a part of the figure sticks into the held item turned by `turn` (in the clip's frame), which the point
    test of hold_options cannot see (a hand inside a hollow cup): build_check's test for a carried item, both ways for
    the holding hand and arm (the item lies in their clip, so their overlap counts only from voxels' plug)."""
    placed = GRIP_M @ turn @ np.linalg.inv(GRIP_M)
    items = [_placed(lib, part, placed @ m) for part, _, m in item]
    for part, _, m in body:
        other = _placed(lib, part, m)
        holding = _same(m, HAND_R_M) or _same(m, ARM_R_M)
        for it in items:
            if stuck(other, it, "plug")[0] >= MIN_AREA:
                return True
            if holding and (overlap(it, other) >= MIN_OVERLAP or stuck(it, other, "plug")[0] >= MIN_AREA):
                return True
    return False


def check_spec(lib: Library, name: str, spec) -> list:
    """Every problem of one figures.json entry (see the module docstring), as texts."""
    if not isinstance(spec, dict):
        return [f"{name}: must be an object of parts"]
    errors = [f"{name}: unknown key {key!r}; keys are {', '.join(sorted(SPEC_KEYS))}" for key in spec.keys() - SPEC_KEYS]
    errors += [f"{name}: {key} is required" for key in ("head", "torso", "legs") if key not in spec]
    for key in spec.keys() & {"hair", "head", "torso", "legs", "headwear", "accessory", "accessory_top"}:
        value = spec[key]
        if not (isinstance(value, list) and len(value) == 2) or _part_missing(lib, value[0]) \
                or not _colour_ok(lib, str(value[1])):
            errors.append(f"{name}: {key} must be [part in the library, LDraw colour], not {value!r}")
    if spec.get("pose", "standing") not in POSES:
        errors.append(f"{name}: pose must be one of {', '.join(POSES)}")
    hold = spec.get("hold", {})
    if not isinstance(hold, dict) or hold.keys() - {"spin", "slide"} or \
            not all(isinstance(v, (int, float)) for v in hold.values()):
        errors.append(f"{name}: hold must be {{\"spin\": degrees, \"slide\": LDU}} (written by the hold command)")
    elif hold and "accessory" not in spec:
        errors.append(f"{name}: hold turns the held item, but the figure holds nothing")
    props = spec.get("props", [])
    if not isinstance(props, list):
        errors.append(f"{name}: props must be a list")
        props = []
    for n, prop in enumerate(props, 1):
        if not isinstance(prop, dict) or prop.keys() - {"part", "colour", "what", "where", "top"} \
                or not {"part", "colour", "where"} <= prop.keys():
            errors.append(f"{name}: prop {n} must be {{\"part\", \"colour\", \"what\", \"where\"}} (where: the user's "
                          f"words for its place)")
        elif _part_missing(lib, prop["part"]) or not _colour_ok(lib, str(prop["colour"])):
            errors.append(f"{name}: prop {n} part {prop['part']!r} or colour {prop['colour']!r} is not in the library")
        elif not isinstance(prop["where"], str) or not prop["where"].strip():
            errors.append(f"{name}: prop {n} needs \"where\": where it goes, in the user's words")
    return errors


def check_specs(lib: Library, specs: dict) -> None:
    """Exit with every problem of a figures.json file, or return."""
    if not isinstance(specs, dict):
        raise SystemExit("figures.json must be an object {name: figure}.")
    errors = [e for name, spec in specs.items() for e in check_spec(lib, name, spec)]
    if errors:
        raise SystemExit("The figures file has problems:\n" + "\n".join(errors))


def figure_key(name: str) -> str:
    """A person's name as a figures.json key and file name: plain lowercase letters, digits and _ ("Zoe B." -> zoe_b,
    accents dropped)."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    key = re.sub(r"[^a-z0-9]+", "_", plain.lower()).strip("_")
    if not key:
        raise SystemExit(f"{name!r} gives no file name: rename the person in the shortlist.")
    return key


def _slot_ids(entry: dict, slot: str) -> list:
    if slot == "extra":
        return [NO_ITEM] + [c["id"] for c in _items(entry)]
    return [c["id"] for c in entry["slots"].get(slot, [])]


def resolve_combo(entry: dict, wanted: dict | None) -> dict:
    """{slot: id} as the figures tab shows it (web/src/lib/figure.js resolveCombo): each wanted id that is still a
    candidate, else Claude's pick, else the first candidate; the extra defaults to X0 (nothing in hand)."""
    pick = {"extra": NO_ITEM, **entry["pick"]}
    combo = {}
    for slot in SLOT_PREFIXES:
        ids = _slot_ids(entry, slot)
        if ids:
            combo[slot] = next(i for i in ((wanted or {}).get(slot), pick.get(slot), ids[0]) if i in ids)
    return combo


def parse_labels(data: dict, texts: list) -> dict:
    """{person: {slot: id}} from texts like "Anna: H1 F2 T1 L1 X0" (as the figures tab's copy button gives them)."""
    out, errors = {}, []
    prefixes = {p: slot for slot, p in SLOT_PREFIXES.items()}
    for text in texts:
        name, sep, labels = text.partition(":")
        person = next((p for p in data if p.casefold() == name.strip().casefold()), None)
        if not sep or person is None:
            errors.append(f"{text!r}: start with a person of the shortlist and a colon, e.g. "
                          f"\"{next(iter(data))}: H1 F1 T1 L1 X0\"")
            continue
        for label in labels.split():
            slot = prefixes.get(label[:1].upper())
            if slot is None or label.upper() not in _slot_ids(data[person], slot):
                errors.append(f"{person}: {label} is not a candidate in the shortlist")
            else:
                out.setdefault(person, {})[slot] = label.upper()
    if errors:
        raise SystemExit("The labels have problems:\n" + "\n".join(errors))
    return out


def _colour_value(colour) -> int | str:
    return int(colour) if str(colour).isdigit() else str(colour)


def spec_of(entry: dict, combo: dict) -> dict:
    """The figures.json parts of a combination: extra X0 gives no accessory, an extra's top its accessory_top."""
    spec = {}
    for slot, ident in combo.items():
        if slot == "extra" and ident == NO_ITEM:
            continue
        c = next(c for c in entry["slots"][slot] if c["id"] == ident)
        spec["accessory" if slot == "extra" else slot] = [str(c["part"]), _colour_value(c["colour"])]
        if "top" in c:
            spec["accessory_top"] = [str(c["top"]["part"]), _colour_value(c["top"]["colour"])]
    return spec


def write_picks(project_dir: Path, lib: Library, data: dict, texts: list, out_name: str = "figures.json") -> list:
    """Write the chosen figures into PROJECT/model/<out_name>, one per shortlist person (key figure_key(person)):
    the labels in texts where given, else what the figures tab has on screen (studio/state.json), else Claude's
    pick. Figures not in the shortlist stay, and so do a person's pose, hold and props (SCENE_KEYS; hold only while
    the held item is unchanged). Returns one line per person for the chat and STATUS.md."""
    project_dir = Path(project_dir)
    typed = parse_labels(data, texts)
    screen = studio_data.read_json(project_dir / "studio" / "state.json", {}).get("figures", {})
    path = project_dir / "model" / out_name
    old = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    out, lines, keys = dict(old), [], {}
    for person, entry in data.items():
        key = figure_key(person)
        if key in keys:
            raise SystemExit(f"{person} and {keys[key]} both give the file name {key}: rename one in the shortlist.")
        keys[key] = person
        saved = (screen.get(person) or {}).get("combo") or {}
        combo = resolve_combo(entry, {**saved, **typed.get(person, {})})
        spec = spec_of(entry, combo)
        before = old.get(key, {})
        for name in SCENE_KEYS:
            if name in before and (name != "hold" or before.get("accessory") == spec.get("accessory")):
                spec[name] = before[name]
        out[key] = spec
        source = "typed" if person in typed else "on screen" if saved else "Claude's pick"
        label = " ".join(combo[slot] for slot in SLOT_PREFIXES if slot in combo)
        empty = " (nothing in hand)" if combo.get("extra") == NO_ITEM else ""
        lines.append(f"{person}: {label}{empty} [{source}] -> {key}")
    check_specs(lib, out)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return lines


def open_library(project_dir: Path) -> tuple:
    return project.root_of(project_dir), library(project_dir)


def hold_command(project_dir: Path, lib: Library, name: str, file: str, model: str | None, sub_build: str | None) -> None:
    """Find the best turn of the figure's held item (hold_options), store it as its "hold" and draw the figure."""
    path = Path(project_dir) / "model" / file
    specs = json.loads(path.read_text(encoding="utf-8"))
    if name not in specs:
        raise SystemExit(f"{file} has no figure {name!r}; figures: {', '.join(specs)}")
    check_specs(lib, specs)
    spec = specs[name]
    parts_dir = Path(project_dir) / "model" / "parts"
    scene = None
    if model is not None:
        model_path = Path(project_dir) / (model or project.load(project_dir)["model"])
        scene = scene_of(lib, model_path, sub_build or f"{name}.ldr")
    options = hold_options(lib, spec, parts_dir, scene)
    if not options:
        raise SystemExit(f"{name}: the clip cannot close on {spec['accessory'][0]} at all (see holdable).")
    against = "the body and the model's parts near the hand" if scene else (
        "the body and everything below the seat" if spec.get("pose") == "sitting" else "the body and the ground")
    print(f"{name} ({spec.get('pose', 'standing')}), {dat(spec['accessory'][0])} tested against {against}:")
    for share, spin, slide in options[:5]:
        print(f"  turn {spin:+d} degrees, slide {slide:+d} LDU: {100 * share:.1f}% of the item inside something")
    share, spin, slide = options[0]
    spec["hold"] = {"spin": spin, "slide": slide}
    path.write_text(json.dumps(specs, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    out = figure_preview(lib, spec, Path(project_dir) / "renders" / "figures" / f"{name}.png", parts_dir)
    print(f"Kept the best as {name}.hold in {file}; {out} and {out.with_suffix('.ldr').name} redrawn: copy the lines "
          f"into the figure's sub-build.")
    if share > 0:
        print(f"Warning: even the best way {100 * share:.1f}% of the item is inside something: look at the close-up, "
              f"and if it shows, offer the user options (the item on the table, another item, another pose).")


def main(argv: list = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("search", help="find parts whose title contains all words")
    p.add_argument("kind", choices=KINDS)
    p.add_argument("words", nargs="*")
    p.add_argument("--limit", type=int, default=24)
    p = sub.add_parser("sheet", help="contact sheet of parts with their numbers under them")
    p.add_argument("kind", choices=KINDS, help="kind of the parts (names the output file)")
    p.add_argument("parts", nargs="+")
    p.add_argument("--colour", default="7", help="LDraw colour code for all parts")
    p.add_argument("--cols", type=int, default=6)
    p = sub.add_parser("picture", help="one framed 4:3 picture per part, whole with a margin (for a Choice)")
    p.add_argument("parts", nargs="+")
    p.add_argument("--colour", default="7", help="LDraw colour code for all parts")
    p.add_argument("--yaw", type=float, default=30)
    p.add_argument("--pitch", type=float, default=25)
    p = sub.add_parser("preview", help="render the figures of a JSON file {name: spec} (relative to model/)")
    p.add_argument("file", nargs="?", default="figures.json")
    p = sub.add_parser("shortlist", help="check a figures shortlist (relative to model/) and show it in the studio")
    p.add_argument("file", nargs="?", default="figures_shortlist.json")
    p = sub.add_parser("pick", help="write the chosen figures (labels, else the figures tab on screen) to figures.json")
    p.add_argument("labels", nargs="*", help='e.g. "Anna: H1 F2 T1 L1 X0" (people not named: what is on screen)')
    p.add_argument("--shortlist", default="figures_shortlist.json")
    p.add_argument("--out", default="figures.json")
    p = sub.add_parser("hold", help="turn a figure's held item so it runs into nothing (posed body, model parts)")
    p.add_argument("name", help="the figure's key in figures.json")
    p.add_argument("--file", default="figures.json")
    p.add_argument("--model", nargs="?", const="", default=None,
                   help="also test the model's parts near the hand (default: the live model)")
    p.add_argument("--figure", help="the figure's sub-build in the model (default: NAME.ldr)")
    args = ap.parse_args(argv)
    root, lib = open_library(args.project)
    if args.command == "search":
        index = load_index(lib, root / "tools" / "cache" / "minifig_index.json")
        for hit in search(lib, args.kind, args.words, args.limit, index):
            why = holdable(lib, hit["part"]) if args.kind == "accessory" else ""
            print(f"{hit['part']:<16} {hit['title']}" + (f"   [hard to hold: {why}]" if why else ""))
    elif args.command == "sheet":
        print(contact_sheet(lib, args.parts, args.colour, args.project / "renders" / "figures" / f"sheet-{args.kind}.png", args.cols))
    elif args.command == "picture":
        for part in args.parts:
            name = f"part-{dat(part).removesuffix('.dat')}-{args.colour}.png"
            print(part_picture(lib, part, args.colour, args.project / "renders" / "figures" / name, args.yaw, args.pitch))
    elif args.command == "shortlist":
        data = json.loads((args.project / "model" / args.file).read_text(encoding="utf-8"))
        validate_shortlist(args.project, lib, data)
        for warning in hard_to_hold(lib, data) + turned_hair(lib, data):
            print(warning)
        studio_data.try_publish(lambda: publish_shortlist(args.project, lib, data))
    elif args.command == "pick":
        data = json.loads((args.project / "model" / args.shortlist).read_text(encoding="utf-8"))
        validate_shortlist(args.project, lib, data)
        for text in write_picks(args.project, lib, data, args.labels, args.out):
            print(text)
        print(f"Written to model/{args.out}; run `preview` to see them.")
    elif args.command == "hold":
        hold_command(args.project, lib, args.name, args.file, args.model, args.figure)
    else:
        specs = json.loads((args.project / "model" / args.file).read_text(encoding="utf-8"))
        check_specs(lib, specs)
        for name, spec in specs.items():
            print(figure_preview(lib, spec, args.project / "renders" / "figures" / f"{name}.png",
                                 args.project / "model" / "parts"))
            why = holdable(lib, spec["accessory"][0]) if "accessory" in spec else ""
            if why:
                print(f"Warning: {name}: the hand cannot hold {dat(spec['accessory'][0])} well ({why}); "
                      f"look at the preview and pick another accessory if it looks wrong.")


if __name__ == "__main__":
    main()
