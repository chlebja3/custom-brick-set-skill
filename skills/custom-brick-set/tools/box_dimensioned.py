"""Dimensioned drawings of a box net, for cutting it by hand without a printed template (box_net.py --dimensioned).

For every piece of the net (the whole net, or the lid and the base) it writes into PROJECT/print/dimensioned/:
- <piece>_net.png: the net over its faded art, cut and crease lines, every crease position and the outer size as
  chains of distances, the depth of every flap, and the reading rules;
- <piece>_detail_<kind>.png: one corner of each kind of flap (lid, tuck, dust, glue, corner flap) zoomed in, with every
  corner point of the cut given as two distances: along the crease from the panel edge, and out from the crease.

Everything works from the piece data that box_net.nets() makes (cut polygon, creases, perforations and the hinge
tree `folds`), so it covers every box style."""
import math
from pathlib import Path

import matplotlib
import numpy as np
from matplotlib import pyplot as plt
from PIL import Image

matplotlib.use("Agg")
INK = "#b00000"
CUT, CREASE, PERF = "#ff00c8", "#0090b0", "#ff00c8"
NET_DPI = 150           # the overview is about 3000 px wide for a 450 mm net
DETAIL_PX = 1800        # longest side of a zoomed detail
NOTE_IN = 0.6           # inches above a detail for its explanation
ROOM = 30               # mm of paper added left and below the net for the distance chains
ART_ALPHA = 0.3
LABEL = dict(boxstyle="round,pad=0.2", fc="white", ec=INK, lw=0.5, alpha=0.95)
DETAIL_KINDS = ("lid", "tuck", "dust", "glue", "flap")
KIND_NAMES = {"lid": "end lid", "tuck": "tuck flap", "dust": "dust flap", "glue": "glue flap", "flap": "corner flap"}
RULES = ("All numbers are real millimetres. Solid magenta = CUT, dashed blue = CREASE (score from the printed side, "
         "before cutting), dotted = perforation.\nOn the printed card the colour runs 3 mm past every cut line (the "
         "bleed): cut 3 mm inside the colour edge. A crease usually sits where two colours meet.")
GLUE_RULE = " The glue flap is bare white."


def fmt(v: float) -> str:
    return f"{round(v, 1):g}"


def crease_positions(piece: dict) -> tuple[list, list]:
    """x of every vertical crease and y of every horizontal one, plus the cut's outer edges, sorted and unique."""
    x0, y0, x1, y1 = piece["trim"]
    xs, ys = {round(x0, 2), round(x1, 2)}, {round(y0, 2), round(y1, 2)}
    for (xa, ya), (xb, yb) in piece["creases"]:
        if abs(xa - xb) < 1e-6:
            xs.add(round(xa, 2))
        elif abs(ya - yb) < 1e-6:
            ys.add(round(ya, 2))
    return sorted(xs), sorted(ys)


def dim(ax: plt.Axes, a: tuple, b: tuple, text: str, size: float = 7, shift: tuple = (0, 0)) -> None:
    """A double arrow from a to b (mm) with its label in the middle (moved by `shift` mm when the gap is small)."""
    ax.annotate("", a, b, arrowprops=dict(arrowstyle="<->", color=INK, lw=0.7, shrinkA=0, shrinkB=0))
    ax.text((a[0] + b[0]) / 2 + shift[0], (a[1] + b[1]) / 2 + shift[1], text, color=INK, fontsize=size, ha="center",
            va="center", bbox=LABEL)


def chain(ax: plt.Axes, values: list, at: float, horizontal: bool, ref: float) -> None:
    """Distances between neighbouring values on one line at `at`, with thin extension lines from `ref` (the net's
    edge); small gaps get their labels staggered so that they do not overlap."""
    for v in values:
        a, b = ((v, ref), (v, at)) if horizontal else ((ref, v), (at, v))
        ax.plot(*zip(a, b), color=INK, lw=0.3, ls=":")
    for n, (a, b) in enumerate(zip(values, values[1:])):
        small = b - a < 12
        shift = (0, (-4 if n % 2 else 4) if small else 0) if horizontal else ((-5 if n % 2 else 5) if small else 0, 0)
        ends = ((a, at), (b, at)) if horizontal else ((at, a), (at, b))
        dim(ax, *ends, fmt(b - a), shift=shift)


def frame(fold: dict) -> tuple:
    """(a, u, n) of a fold: the first end of its hinge, the unit vector along the hinge and the unit normal into the
    fold."""
    a, b = np.array(fold["hinge"][0], float), np.array(fold["hinge"][1], float)
    u = (b - a) / np.linalg.norm(b - a)
    x, y, w, h = fold["rect"]
    centre = np.array((x + w / 2, y + h / 2))
    n = np.array((-u[1], u[0]))
    if np.dot(centre - a, n) < 0:
        n = -n
    return a, u, n


def parent_corners(fold: dict, parent: dict, a: np.ndarray, n: np.ndarray) -> list:
    """The parent panel's corners that lie on the hinge line."""
    x, y, w, h = parent["rect"]
    corners = [np.array(c, float) for c in ((x, y), (x + w, y), (x + w, y + h), (x, y + h))]
    return [c for c in corners if abs(np.dot(c - a, n)) < 0.01]


def local(points: list, origin: np.ndarray, u: np.ndarray, n: np.ndarray) -> list:
    return [(float(np.dot(np.array(p) - origin, u)), float(np.dot(np.array(p) - origin, n))) for p in points]


def depth(fold: dict) -> float:
    """How far the fold reaches from its hinge (its rect's extent along the normal)."""
    a, _, n = frame(fold)
    x, y, w, h = fold["rect"]
    return max(abs(np.dot(np.array(c) - a, n)) for c in ((x, y), (x + w, y), (x + w, y + h), (x, y + h)))


def draw_lines(ax: plt.Axes, piece: dict, lw: float = 1.0) -> None:
    ax.add_patch(plt.Polygon(piece["cut"], fill=False, ec=CUT, lw=lw * 1.2))
    for (xa, ya), (xb, yb) in piece["creases"]:
        ax.plot((xa, xb), (ya, yb), color=CREASE, lw=lw, ls=(0, (5, 3)))
    for line in piece["perfs"]:
        ax.plot(*zip(*line), color=PERF, lw=lw, ls=(0, (1, 2)))


def side_names(ax: plt.Axes, piece: dict, size: float) -> None:
    for panel in piece["panels"]:
        x, y, w, h = panel["rect"]
        name = panel["side"] if panel["side"] != "plain" else "wall"
        ax.text(x + w / 2, y + h / 2, name.upper(), ha="center", va="center", fontsize=size, color="#555",
                rotation=90 if h > 1.5 * w else 0, alpha=0.8)


def overview(piece: dict, art: Image.Image | None, path: Path) -> None:
    """The whole piece with chains of distances: crease positions below and left, flap depths on the flaps."""
    pw, ph = piece["page"]
    x0, y0, x1, y1 = piece["trim"]
    fig = plt.figure(figsize=((pw + ROOM) / 25.4, (ph + ROOM) / 25.4))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(-ROOM, pw)
    ax.set_ylim(ph + ROOM, 0)
    ax.axis("off")
    if art is not None:
        ax.imshow(art, extent=(0, pw, ph, 0), alpha=ART_ALPHA, interpolation="antialiased")
    draw_lines(ax, piece)
    side_names(ax, piece, 9)
    xs, ys = crease_positions(piece)
    chain(ax, xs, y1 + 12, True, y1)
    dim(ax, (xs[0], y1 + 24), (xs[-1], y1 + 24), f"{fmt(xs[-1] - xs[0])} overall")
    chain(ax, ys, x0 - 12, False, x0)
    dim(ax, (x0 - 24, ys[0]), (x0 - 24, ys[-1]), f"{fmt(ys[-1] - ys[0])}\noverall")
    for fold in piece["folds"]:
        if fold["kind"] not in ("tuck", "dust", "glue", "flap"):
            continue
        a, u, n = frame(fold)
        b = np.array(fold["hinge"][1], float)
        mid = (a + b) / 2
        reach = depth(fold)
        dim(ax, tuple(mid), tuple(mid + reach * n), fmt(reach), size=6)
    for line in piece["perfs"]:
        pts = np.array(line)
        ax.text(*pts.mean(0), f"perforation\nhalf circle {fmt(np.ptp(pts[:, 0]) or np.ptp(pts[:, 1]))}", color=INK,
                fontsize=6, ha="center", va="center", bbox=LABEL)
    rules = RULES + (GLUE_RULE if any(f["kind"] == "glue" for f in piece["folds"]) else "")
    ax.text(-ROOM + 4, 4, rules, fontsize=7, ha="left", va="top",
            bbox=dict(boxstyle="round,pad=0.4", fc="white", ec="black", lw=0.5))
    fig.savefig(path, dpi=NET_DPI)
    plt.close(fig)


def stagger(values: list, gap: float) -> list:
    """A level (0, 1, 2) per sorted value so that labels closer than `gap` mm go on different levels."""
    levels, last = [], {}
    for v in values:
        level = next(k for k in range(len(values) + 1) if v - last.get(k, -1e9) >= gap)
        last[level] = v
        levels.append(level)
    return levels


def detail(piece: dict, fold: dict, path: Path) -> None:
    """One corner of a fold zoomed in: every corner point of the cut there as (along the crease, out from it)."""
    parents = {f["id"]: f for f in piece["folds"]}
    a, u, n = frame(fold)
    corners = parent_corners(fold, parents[fold["parent"]], a, n)
    origin = min(corners, key=lambda c: np.dot(c - a, u))
    edge = max(np.dot(c - origin, u) for c in corners)
    reach = depth(fold)
    cut = local(piece["cut"], origin, u, n)
    near = sorted({(round(s, 2), round(t, 2)) for s, t in cut if -0.01 <= t <= reach + 0.01 and -0.01 <= s <= edge / 2})
    alongs = sorted({s for s, _ in near if abs(s) > 0.01})       # 0 is the reference line itself
    outs = sorted({t for _, t in near if t > 0.01})
    if not near:
        return
    s_max = max([*alongs, min(edge / 2, 12)]) + 8
    t_max = reach + 14
    box = [origin + s * u + t * n for s in (-16, s_max) for t in (-8, t_max)]
    xs, ys = zip(*box)
    lo, hi = np.array((min(xs), min(ys))), np.array((max(xs), max(ys)))
    size = hi - lo
    zoom = DETAIL_PX / NET_DPI * 25.4 / max(size)
    fig = plt.figure(figsize=(size[0] * zoom / 25.4, size[1] * zoom / 25.4 + NOTE_IN))
    ax = fig.add_axes((0, 0, 1, 1 - NOTE_IN / fig.get_figheight()))
    ax.set_xlim(lo[0], hi[0])
    ax.set_ylim(hi[1], lo[1])
    ax.axis("off")
    draw_lines(ax, piece, lw=2)

    def at(s: float, t: float) -> tuple:
        p = origin + s * u + t * n
        return float(p[0]), float(p[1])

    ax.plot(*zip(at(0, -6), at(0, t_max - 4)), color=INK, lw=0.6, ls="-.")
    ax.text(*at(0, -6), "0", color=INK, fontsize=8, ha="center", va="center", bbox=LABEL)
    ax.text(*at(s_max - 5, 0), "crease", color=CREASE, fontsize=7, ha="center", va="center", bbox=LABEL)
    for s, level in zip(alongs, stagger(alongs, 3)):
        label = at(s, reach + 4 + 4 * level)
        ax.plot(*zip(at(s, max(t for v, t in near if v == s)), label), color=INK, lw=0.4, ls=":")
        ax.text(*label, fmt(s), color=INK, fontsize=8, ha="center", va="center", bbox=LABEL)
    for t, level in zip(outs, stagger(outs, 3)):
        label = at(-5 - 6 * level, t)
        ax.plot(*zip(at(min(v for v, w in near if w == t), t), label), color=INK, lw=0.4, ls=":")
        ax.text(*label, fmt(t), color=INK, fontsize=8, ha="center", va="center", bbox=LABEL)
    for s, t in near:
        ax.plot(*at(s, t), "o", color=INK, ms=3)
    kind = KIND_NAMES[fold["kind"]]
    fig.text(0.02, 1 - 0.1 / fig.get_figheight(), f"{kind.capitalize()}, zoomed in; the numbers are real mm.\n"
             f"Numbers beyond the free edge: distance along the crease from the line marked 0 (the panel edge).\n"
             f"Numbers beside the 0 line: distance out from the dashed crease. The other end is the mirror image.",
             fontsize=8, ha="left", va="top")
    fig.savefig(path, dpi=NET_DPI)
    plt.close(fig)


def write(pieces: list[dict], arts: list, out: Path) -> list[Path]:
    """The overview and the details of every piece into `out` (older PNGs there are removed); returns the files."""
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.png"):
        old.unlink()
    written = []
    for piece, art in zip(pieces, arts, strict=True):
        path = out / f"{piece['name']}_net.png"
        overview(piece, art, path)
        written.append(path)
        seen = set()
        for fold in piece["folds"]:
            if fold["kind"] in DETAIL_KINDS and fold["kind"] not in seen:
                seen.add(fold["kind"])
                path = out / f"{piece['name']}_detail_{fold['kind']}.png"
                detail(piece, fold, path)
                if path.is_file():
                    written.append(path)
    return written


def small_art(art: Image.Image) -> Image.Image:
    """A screen-size copy of a piece's page art for the overview (it is drawn faded behind the lines)."""
    k = min(1, 2000 / max(art.size))
    return art.resize((max(1, math.floor(art.width * k)), max(1, math.floor(art.height * k))), Image.LANCZOS)
