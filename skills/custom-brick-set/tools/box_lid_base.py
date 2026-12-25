"""Lid-and-base box (box.style lid_base): two trays, the lid slides over the base.

The box lies on its back. The lid is full depth (box.d) and its outer size is box.w x box.h, so closed it looks like
the other styles and reuses their art: front = lid top, top/bottom/left/right = lid walls (in the same orientation on
the closed box as on an end-flap box), back = base bottom (outside). The base is ALLOWANCE + CALIPER smaller per side
(ALLOWANCE + 2 * CALIPER on the long axis, where the lid's corner flaps line its short walls) and CALIPER shallower;
its walls are hidden when closed and get a plain fill (theme.band, else white).

Each tray is a cross: the centre panel, four walls hinged on it, and on the two long walls a corner flap at each end
that folds inside the neighbouring short wall (no glue). Pieces are plain data like box_net's, plus a `hinge` on every
wall panel and a `flaps` list (polygon, hinge, index of the wall it hangs on), and `folds` (see fold), the hinge tree
the 3D viewer folds."""
from PIL import Image

import boxkit

ALLOWANCE = 1.0         # mm of clearance per side between the lid's inside and the base's outside
CALIPER = 0.4           # board thickness in mm
FLAP_GAP = 2            # corner flaps are this much shorter than the wall is deep
INSET = 0.5             # the flap hinge stops this far from both ends of the wall's side edge
TAPER = 3               # mm the flap's free corners are cut back (at most a quarter of the depth)
WALLS = ("top", "right", "bottom", "left")      # lid wall art per edge of the centre panel, clockwise from the top
BASE_WALLS = ("wall_top", "wall_left", "wall_bottom", "wall_right")    # base wall ids per edge, named after the box
#   side they stand at: the base lies under the lid with its printed side down, so page left/right swap on the box
BLEED = boxkit.BLEED


def fold(id_: str, kind: str, rect: tuple, parent: str | None = None, hinge: tuple = None,
         towards: tuple = None) -> dict:
    """One panel of a piece's hinge tree (page mm). The root (no parent) is the main face. Every other panel turns
    about its hinge, whose ends are ordered so that (b - a) x (towards - a) points into the page (+z, with page x
    right and y down); `towards` is a point of the panel. Then a positive angle folds the panel away from the printed
    side, inwards, and every closed box fold is +90 degrees."""
    if parent is None:
        return {"id": id_, "kind": kind, "rect": rect, "parent": None, "hinge": None, "closed_angle": 0}
    (ax, ay), (bx, by) = hinge
    if (bx - ax) * (towards[1] - ay) - (by - ay) * (towards[0] - ax) < 0:
        hinge = hinge[::-1]
    return {"id": id_, "kind": kind, "rect": rect, "parent": parent, "hinge": tuple(hinge), "closed_angle": 90}


def bbox(points: list) -> tuple:
    xs, ys = zip(*points)
    return min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)


def flaps_along_w(w: float, h: float) -> bool:
    """True when a w x h tray's corner flaps hang on its walls along w (the long walls; w wins a tie). The flaps fold
    inside the short walls, so the tray's inside is two boards shorter along that axis than across it."""
    return w >= h


def inside_size(w: float, h: float) -> tuple[float, float]:
    """Inside of a tray whose outer size is w x h: one board per side, one more at each end of the flapped axis."""
    if flaps_along_w(w, h):
        return w - 4 * CALIPER, h - 2 * CALIPER
    return w - 2 * CALIPER, h - 4 * CALIPER


def base_size(box: dict) -> tuple[float, float, float]:
    """Outer size of the base: the lid's inside minus the allowance per side."""
    w, h = inside_size(box["w"], box["h"])
    return w - 2 * ALLOWANCE, h - 2 * ALLOWANCE, box["d"] - CALIPER


def plain_fill(project: dict) -> str:
    return project.get("theme", {}).get("band") or "white"


def tray(name: str, w: float, h: float, d: float, centre: str, walls: tuple, fill: str, margin: float,
         ids: tuple) -> dict:
    """One tray as a piece (page millimetres, origin top-left): centre w x h, walls d deep, flaps on the long walls;
    `ids` names the walls in the hinge tree (`folds`)."""
    e, t = d - FLAP_GAP, min(TAPER, d / 4)
    short = min(w, h)
    if e <= 0 or 2 * e > short:
        raise SystemExit(f"box.style lid_base needs corner flaps ({e:g} mm, the depth minus {FLAP_GAP} mm) that fit "
                         f"twice along the short wall ({short:g} mm) of the {name}. Make the box shallower or its "
                         f"shorter side longer, or use end_flaps.")
    x0 = y0 = margin + d
    c = [(x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)]
    u = [(1, 0), (0, 1), (-1, 0), (0, -1)]          # along each edge, clockwise
    n = [(0, -1), (1, 0), (0, 1), (-1, 0)]          # outwards
    rects = [(x0, y0 - d, w, d), (x0 + w, y0, d, h), (x0, y0 + h, w, d), (x0 - d, y0, d, h)]
    flapped = (0, 2) if flaps_along_w(w, h) else (1, 3)

    def at(p: tuple, along: float, out: float, k: int) -> tuple:
        return p[0] + along * u[k][0] + out * n[k][0], p[1] + along * u[k][1] + out * n[k][1]

    panels = [{"side": centre, "rect": (x0, y0, w, h), "turn": 0}]
    folds = [fold(centre, "face", (x0, y0, w, h))]
    cut, creases, flaps = [], [], []
    for k in range(4):
        a, b = c[k], c[(k + 1) % 4]
        wall = {"side": walls[k], "rect": rects[k], "turn": 0, "hinge": (a, b)}
        if walls[k] == "plain":
            wall["fill"] = fill
        panels.append(wall)
        creases.append((a, b))
        wall_id = ids[k]
        folds.append(fold(wall_id, "wall", rects[k], centre, (a, b), at(a, 0, d / 2, k)))
        if k in flapped:
            start = [at(a, 0, INSET, k), at(a, -e, INSET + t, k), at(a, -e, d - INSET - t, k), at(a, 0, d - INSET, k)]
            end = [at(b, 0, d - INSET, k), at(b, e, d - INSET - t, k), at(b, e, INSET + t, k), at(b, 0, INSET, k)]
            for i, flap in enumerate((start, end), 1):
                flaps.append({"wall": k + 1, "hinge": (flap[0], flap[-1]), "polygon": flap})
                creases.append((flap[0], flap[-1]))
                centroid = tuple(sum(v) / len(flap) for v in zip(*flap))
                folds.append(fold(f"flap_{wall_id}_{i}", "flap", bbox(flap), wall_id, (flap[0], flap[-1]), centroid))
            cut += [a, *start, at(a, 0, d, k), at(b, 0, d, k), *end, b]
        else:
            cut += [a, at(a, 0, d, k), at(b, 0, d, k), b]
    cut = [p for i, p in enumerate(cut) if p != cut[i - 1]]
    xs, ys = zip(*cut)
    return {"name": name, "page": (w + 2 * d + 2 * margin, h + 2 * d + 2 * margin), "cut": cut, "creases": creases,
            "perfs": [], "panels": panels, "trim": (min(xs), min(ys), max(xs), max(ys)), "labels": [], "flaps": flaps,
            "folds": folds}


def pieces(box: dict, theme_fill: str, margin: float) -> list[dict]:
    """The lid (front on top, art walls) and the base (back underneath, plain walls)."""
    bw, bh, bd = base_size(box)
    return [tray("lid", box["w"], box["h"], box["d"], "front", WALLS, theme_fill, margin, WALLS),
            tray("base", bw, bh, bd, "back", ("plain",) * 4, theme_fill, margin, BASE_WALLS)]


def artwork(piece: dict, sides: dict, dpi: int) -> Image.Image:
    """Page image of a tray: plain walls filled (bleed included), art walls with bleed from their own art (walls
    without flaps painted last, so their cut edges get their own colour), the centre panel at trim size. A base
    bottom shows the middle of the back art, 1:1 (the base is smaller than the back side)."""
    boxkit.set_dpi(dpi)
    px = boxkit.mm
    img = Image.new("RGB", (px(piece["page"][0]), px(piece["page"][1])), "white")
    bleed = px(BLEED)
    centre, *walls = piece["panels"]
    flapped = {f["wall"] for f in piece["flaps"]}

    def box_of(rect: tuple) -> tuple:
        x, y, w, h = rect
        return px(x), px(y), px(x + w), px(y + h)

    plain = [p for p in walls if p["side"] == "plain"]
    if plain:
        x0, y0, x1, y1 = piece["trim"]
        img.paste(plain[0]["fill"], (px(x0 - BLEED), px(y0 - BLEED), px(x1 + BLEED), px(y1 + BLEED)))
    trims = []
    order = sorted((n for n, p in enumerate(walls, 1) if p["side"] != "plain"), key=lambda n: n not in flapped)
    for n in order:
        wall = piece["panels"][n]
        box = box_of(wall["rect"])
        full = sides[wall["side"]].rotate(wall["turn"], expand=True)
        size = (box[2] - box[0], box[3] - box[1])
        img.paste(full.resize((size[0] + 2 * bleed, size[1] + 2 * bleed), Image.LANCZOS), (box[0] - bleed, box[1] - bleed))
        trims.append((full.crop((bleed, bleed, full.width - bleed, full.height - bleed)).resize(size, Image.LANCZOS), box))
    box = box_of(centre["rect"])
    size = (box[2] - box[0], box[3] - box[1])
    art = sides[centre["side"]].rotate(centre["turn"], expand=True)
    if centre["side"] == "back":
        left, top = (art.width - size[0]) // 2, (art.height - size[1]) // 2
        img.paste(art.crop((left, top, left + size[0], top + size[1])), box[:2])
    else:
        img.paste(art.crop((bleed, bleed, art.width - bleed, art.height - bleed)).resize(size, Image.LANCZOS), box[:2])
    for trim, box in trims:
        img.paste(trim, box[:2])
    return img
