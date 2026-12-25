"""Printed instruction booklet: one PDF page by page and one imposed for saddle-stitch printing.

    python instructions.py PROJECT [--dpi N] [--no-inventory] [--a4]

The resolution defaults to project.json print_dpi (600 when absent). The parts inventory pages at the end are on
unless project.json says "inventory_pages": false or --no-inventory is given (--inventory overrides the project).
--a4 also writes the office-printer fallback to PROJECT/print/a4/ (the spreads two-up on A4, see a4.py).
Reads PROJECT/project.json (model, box, booklet size) and PROJECT/art/front.png (the cover; a magenta page
stands in when it is missing). Writes PROJECT/print/instructions.pdf, PROJECT/print/instructions_imposed.pdf and the
single pages as PNG in PROJECT/print/pages/; the studio gets small JPEG copies of them in PROJECT/studio/pages/.
"""
import argparse
import itertools
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfWriter
from scipy.signal import fftconvolve

import a4
import studio_data
from fit_check import booklet_size
from legoset import project, torso
from legoset.ldraw import Library, base_part, hex_rgb, library, parse_ref
from legoset.images import open_own
from legoset.mpd import Model
from legoset.raster import bounds, colour_of, render, view
from studio_pack import models_dir, pack_steps
from web_copies import web_copies

FONTS = Path(__file__).resolve().parent.parent / "fonts"
BLEED = 3                       # mm around the trimmed page
SHEET_MARGIN = 8                # mm of paper beyond two trimmed pages (width) and one page (height)
CROP_FROM, CROP_TO = BLEED + 0.2, BLEED + 5.2   # mm from the trim corner where an imposed sheet's crop marks start and end
CROP_EDGE = 0.5                 # mm a crop mark always keeps from the sheet edge
SHEETS = [("SRA4", 320, 225), ("SRA3", 450, 320), ("A3+", 483, 329), ("12x18 in", 457.2, 304.8), ("13x19 in", 482.6, 330.2)]
INHERIT = "71"                  # colour of parts that never get a colour from their parent
VIEW = (-35, 32)                # yaw, pitch of every model render and part icon
FIGURE_VIEW = (24, 18)          # minifigures and their parts: from the front, a little from the side
FIGURE_TURN = FIGURE_VIEW[0]    # a whole figure is seen this many degrees from where its face looks (figure_view)
FIGURE_STEPS = (("legs", "torso"), ("head",), ("top", "accessory"))   # a figure callout's mini steps: legs and torso,
                                                                      # head, then hair or hat and what it holds
REF_W, REF_H = 150, 135         # mm: the page the sizes below are given for; bigger pages scale them by Layout.u
MARGIN, TOP, FOOT = 6, 5, 10    # mm: page margin left and right, top margin, room kept for the footer
GAP = 3                         # mm kept between a picture and the panels and callouts around it
ICON_SCALE, ICON_MM = 0.22, 23  # parts panel: mm per LDU of every part (so their sizes compare), longest side at most
INVENTORY_SCALE = 0.3           # mm per LDU of the parts on the inventory pages
MAX_SCALE = 0.6                 # mm per LDU at most of a model picture (a stud 12 mm), so a small model is not huge
SHARE_MIN = 0.33                # mm per LDU: steps share a page only if every picture keeps a stud this big (6.6 mm)
SHARE_NEW = 4                   # ... and each of them adds at most this many pieces
PER_PAGE = 4                    # steps on one page at most
CALLOUT_MIN, CALLOUT_MAX, CALLOUT_MM = 0.2, 0.35, 28    # mm per LDU of a callout's mini steps; its longest side if it can
CROWDED = 0.7                   # callouts that leave the model less than this of its size go to pages of their own
CALLOUT_STEPS, CALLOUT_PARTS = 4, 15    # a sub-build of at most this many steps and parts is built in a callout box
FIGURE_PARTS = 20               # a sub-build with a minifig torso and at most this many parts is a figure
FIGURE_MAX = 0.6                # mm per LDU at most of the figure pictures
FIGURE_COLUMN = 68              # mm of page width per figure (or per figure's alternatives)
EXPLODE = {"legs": (0, 26), "torso": (0, 0), "head": (0, -22), "top": (0, -50)}      # LDU a figure's parts move apart
ACCESSORY = (34, -14)           # LDU an accessory moves away from the figure (out to its side) and up
PERSP_MIN, PERSP_K = 240, 3.0   # a model this wide (LDU) or wider gets a mild perspective, the camera PERSP_K widths away
LINE_MM, HIGHLIGHT_MM = 0.1, 0.45   # widths of the black edge lines and of the red outline around new parts
MIN_FIT = 0.01                  # mm per LDU of a picture that does not fit at all
CELL = 0.5                      # mm: grid on which pictures are placed around the panels
SUB_BUILD_MODES = ("callout", "page", "figure")
FINISHED_VIEWS = [(35, 28), (145, 28), (-145, 28)]   # yaw, pitch of the finished-model pages, the last resort to reach 4
FINISHED_MAX = 1.0              # mm per LDU at most of the finished model on such a page
INVENTORY_BIG = 1.5             # the inventory spread over one more page draws its parts at most this much bigger
PAGE_TOP, PAGE_BOTTOM = (220, 236, 247), (176, 209, 234)    # the page's light blue gradient
PANEL, CALLOUT_FILL, BAR, TRACK = (241, 247, 252), (255, 250, 215), (0, 150, 70), (255, 255, 255)
BORDER, BLACK, MAGENTA = (60, 80, 100), (20, 20, 20), (255, 0, 255)
BOLD_FONT, TEXT_FONT = "URWGothic-Demi.otf", "LiberationSans-Regular.ttf"


def imposition(n_pages: int) -> list:
    """(left, right) page numbers per sheet side: sheet 1 outside, sheet 1 inside, sheet 2 outside, ..."""
    if n_pages % 4:
        raise ValueError(f"A saddle-stitched booklet needs a multiple of 4 pages, got {n_pages}.")
    n = n_pages
    return [p for i in range(n // 4) for p in ((n - 2 * i, 1 + 2 * i), (2 + 2 * i, n - 1 - 2 * i))]


def nesting(n_pages: int) -> list[str]:
    """For binding by hand: the sheets in nesting order, outermost first, as 'outside left|right, inside left|right'
    page numbers (the same sheets as imposition)."""
    pairs = imposition(n_pages)
    return [f"sheet {k + 1}: outside {a}|{b}, inside {c}|{d}"
            for k, ((a, b), (c, d)) in enumerate(zip(pairs[::2], pairs[1::2]))]


def pick_sheet(page_w: float, page_h: float) -> tuple:
    """(name, width, height) in mm of the smallest preset that holds two pages side by side plus the margin."""
    fits = [s for s in SHEETS if s[1] >= 2 * page_w + SHEET_MARGIN and s[2] >= page_h + SHEET_MARGIN]
    if not fits:
        raise SystemExit(f"A spread of {2 * page_w:.0f} x {page_h:.0f} mm does not fit on any sheet; make the booklet smaller.")
    return min(fits, key=lambda s: s[1] * s[2])


class Layout:
    """Millimetres to pixels for a page of w x h mm plus bleed, the fonts and the page background. u scales the
    panels, numbers and gaps of a page bigger than the 150 x 135 mm they are given for (gently: a bigger page shows
    bigger models, not much bigger text)."""

    def __init__(self, w: float, h: float, dpi: int, top: tuple = PAGE_TOP, bottom: tuple = PAGE_BOTTOM):
        self.w, self.h, self.dpi, self.px = w, h, dpi, dpi / 25.4
        self.u = min(w / REF_W, h / REF_H) ** 0.5
        self.top, self.bottom = top, bottom

    def mm(self, v: float) -> int:
        return round(v * self.px)

    def at(self, x: float, y: float) -> tuple:
        """Page millimetres (trim corner = 0, 0) to pixels."""
        return self.mm(x + BLEED), self.mm(y + BLEED)

    def font(self, cap_height: float, bold: bool = True) -> ImageFont.FreeTypeFont:
        """Bold: the geometric sans of the step numbers and counts; else a plain sans for small print."""
        if bold:
            return ImageFont.truetype(str(FONTS / BOLD_FONT), self.mm(cap_height * 1.38))
        return ImageFont.truetype(str(FONTS / TEXT_FONT), self.mm(cap_height * 1.4))

    def blank(self) -> Image.Image:
        h, w = self.mm(self.h + 2 * BLEED), self.mm(self.w + 2 * BLEED)
        t = np.linspace(0, 1, h)[:, None, None]
        a = np.array(self.top) * (1 - t) + np.array(self.bottom) * t
        return Image.fromarray(np.broadcast_to(a, (h, w, 3)).round().astype(np.uint8).copy())

    def cover(self, art: Path) -> Image.Image:
        size = (self.mm(self.w + 2 * BLEED), self.mm(self.h + 2 * BLEED))
        if art is None or not Path(art).is_file():
            return Image.new("RGB", size, MAGENTA)
        a = open_own(art).convert("RGB")
        k = max(size[0] / a.width, size[1] / a.height)
        a = a.resize((round(a.width * k) + 1, round(a.height * k) + 1), Image.LANCZOS)
        x, y = (a.width - size[0]) // 2, (a.height - size[1]) // 2
        return a.crop((x, y, x + size[0], y + size[1]))


def flat(model: Model, lib: Library, entries: list) -> list:
    """Step entries (ref, colour, matrix, path) -> (file, colour, matrix) parts, sub-builds expanded in place."""
    out = []

    def walk(ref: str, col: str, m: np.ndarray) -> None:
        if ref not in model.submodels:
            out.append((ref, INHERIT if col == "16" else col, m))
            return
        for is_sub, child, child_col, child_m in model._refs(ref, model.submodels[ref], lib, m, col):
            walk(child, child_col, child_m)

    for ref, col, m, _ in entries:
        walk(ref, col, m)
    return out


def elements(entries: list, units: list, skip: set = frozenset()) -> tuple:
    """(Counter {key: count}, {key: parts}) of the elements among entries (ref, colour, matrix, path), leaving out the
    indices in skip: a loose part, or a minifig torso unit (units: [[torso, arms and hands...]] as indices into
    entries) as one element drawn with the arms and hands placed relative to the torso. key = (file, colour, the
    (file, colour) pairs attached to it)."""
    heads = {u[0]: u for u in units}
    attached = {k for u in units for k in u[1:]}
    count, parts = Counter(), {}
    for k, (ref, col, _, _) in enumerate(entries):
        if k in attached or k in skip:
            continue
        unit = heads.get(k, [k])
        inv = np.linalg.inv(entries[k][2])
        group = [(entries[j][0], INHERIT if entries[j][1] == "16" else entries[j][1], inv @ entries[j][2]) for j in unit]
        key = (group[0][0], group[0][1], tuple(sorted((r, c) for r, c, _ in group[1:])))
        parts.setdefault(key, group)
        count[key] += 1
    return count, parts


def part_elements(lib: Library, parts: list) -> tuple:
    """elements() of (file, colour, matrix) parts, minifig torsos with their arms and hands as one element."""
    entries = [(f, c, m, ()) for f, c, m in parts]
    return elements(entries, torso.units(lib, [(f, m, ()) for f, _, m in parts]))


def cells(rect: tuple, cols: int, rows: int, gap: float) -> list:
    """The rect (x0, y0, x1, y1) mm cut into cols x rows equal cells, in reading order."""
    x0, y0, x1, y1 = rect
    w, h = (x1 - x0 - gap * (cols - 1)) / cols, (y1 - y0 - gap * (rows - 1)) / rows
    return [(x0 + c * (w + gap), y0 + r * (h + gap), x0 + c * (w + gap) + w, y0 + r * (h + gap) + h)
            for r in range(rows) for c in range(cols)]


def split(rect: tuple, weights: list, across: bool, gap: float) -> list:
    """The rect cut side by side (across) or stacked into pieces sized by weights."""
    x0, y0, x1, y1 = rect
    room = (x1 - x0 if across else y1 - y0) - gap * (len(weights) - 1)
    out, at = [], x0 if across else y0
    for wt in weights:
        size = room * wt / sum(weights)
        out.append((at, y0, at + size, y1) if across else (x0, at, x1, at + size))
        at += size + gap
    return out


def grids(n: int) -> list:
    """(columns, rows) arrangements of n steps on one page."""
    return {1: [(1, 1)], 2: [(2, 1), (1, 2)], 3: [(3, 1), (1, 3), (2, 2)], 4: [(2, 2), (4, 1), (1, 4)]}[n]


def fit(box: np.ndarray, w: float, h: float) -> float:
    """mm per LDU at which a render of camera-plane bounds `box` fits into w x h mm, at most MAX_SCALE and at least
    MIN_FIT."""
    return max(MIN_FIT, min(w / (box[2] - box[0]), h / (box[3] - box[1]), MAX_SCALE))


def perspective(parts: list, lib: Library, v: tuple = VIEW) -> tuple | None:
    """(camera distance, camera-space centre) of the mild perspective for a model this wide (see raster.project), or
    None (orthographic) for a model narrower than PERSP_MIN LDU."""
    corners = []
    for name, _, m in parts:
        lo, hi = lib.bbox(name)
        box = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
        corners.append(box @ m[:3, :3].T + m[:3, 3])
    pts = np.vstack(corners)
    width = float(max(np.ptp(pts[:, 0]), np.ptp(pts[:, 2])))
    if width < PERSP_MIN:
        return None
    cam = pts @ view(*v).T
    return PERSP_K * width, (cam.min(0) + cam.max(0)) / 2


def twin_steps(steps: list) -> list:
    """(model, step number, next step number) of consecutive steps that add (nearly) the same parts side by side at
    the same height: mirrored or repeated halves (both halves of a roof, a pair of windows) that belong in one step.
    Courses of a wall are not twins: they are stacked, not side by side."""
    out = []
    for a, b in zip(steps, steps[1:]):
        if a["model"] != b["model"]:
            continue
        ca, cb = (Counter((e[0], e[1]) for e in s["new"]) for s in (a, b))
        common = sum((ca & cb).values())
        if common < 2 or common < 0.75 * max(sum(ca.values()), sum(cb.values())):
            continue
        pa, pb = (np.array([e[2][:3, 3] for e in s["new"]]) for s in (a, b))
        level = max(pa[:, 1].min(), pb[:, 1].min()) - min(pa[:, 1].max(), pb[:, 1].max()) <= 8
        apart = np.linalg.norm(pa[:, [0, 2]].mean(0) - pb[:, [0, 2]].mean(0)) >= 20
        if level and apart:
            out.append((a["model"], a["index"] + 1, b["index"] + 1))
    return out


def figure_builds(model: Model, lib: Library, steps: list) -> set:
    """The sub-builds that are minifigures: a minifig torso, at most FIGURE_PARTS parts, no sub-builds of their own."""
    by_model = {}
    for s in steps:
        by_model.setdefault(s["model"], []).append(s)
    out = set()
    for name, own in by_model.items():
        if name == model.main or any(s["sub_builds"] for s in own):
            continue
        parts = flat(model, lib, own[-1]["so_far"])
        if len(parts) <= FIGURE_PARTS and any(torso.kind(lib, p[0]) == "torso" for p in parts):
            out.add(name)
    return out


def sub_build_modes(model: Model, lib: Library, steps: list, modes: dict) -> dict:
    """{sub-build: "figure" | "callout" | "page"}: a figure (figure_builds) is built in a callout box on the page of
    the step that places it, facing the reader; only a figure with alternative looks (alternatives) gets a figure page
    of its own, drawn taken apart and put together, its alternatives beside it. Other sub-builds of at most
    CALLOUT_STEPS steps and CALLOUT_PARTS parts without sub-builds of their own (a cake, a scooter) are built in a
    callout box too; the others get pages of their own. modes (project.json "sub_builds") overrides this per
    sub-build."""
    for name, mode in modes.items():
        if name not in model.submodels or name == model.main:
            raise SystemExit(f"project.json sub_builds: '{name}' is not a sub-build of the model.")
        if mode not in SUB_BUILD_MODES:
            raise SystemExit(f"project.json sub_builds: '{name}' must be \"callout\", \"figure\" or \"page\", got {mode!r}.")
    figures = figure_builds(model, lib, steps)
    by_model = {}
    for s in steps:
        by_model.setdefault(s["model"], []).append(s)
    out = {}
    for name, own in by_model.items():
        if name == model.main:
            continue
        leaf = not any(s["sub_builds"] for s in own)
        if modes.get(name) in ("callout", "figure") and not leaf:
            raise SystemExit(f"project.json sub_builds: '{name}' has sub-builds of its own, so it cannot be a "
                             f"{modes[name]}.")
        parts = flat(model, lib, own[-1]["so_far"])
        small = leaf and len(own) <= CALLOUT_STEPS and len(parts) <= CALLOUT_PARTS
        if name in figures:
            default = "figure" if alternatives(model, [name])[name] else "callout"
        else:
            default = "callout" if small else "page"
        out[name] = modes.get(name, default)
    return out


def callout_models(model: Model, lib: Library, steps: list, modes: dict) -> set:
    """The sub-builds built in a callout box (sub_build_modes)."""
    return {name for name, mode in sub_build_modes(model, lib, steps, modes).items() if mode == "callout"}


def alternatives(model: Model, figures: list) -> dict:
    """{figure: [alternative look]}: submodels the model never places, named after a figure sub-build plus "_alt"
    (her_alt.ldr, her_alt2.ldr for her.ldr): another head, hair or accessory that comes in the box."""
    placed = {ref for lines in model.submodels.values() for raw in lines
              if raw.split()[:1] == ["1"] for ref in [parse_ref(raw.split())[2]]}
    loose = [name for name in model.submodels if name not in placed and name != model.main]
    return {f: sorted(n for n in loose if n.startswith(Path(f).stem + "_alt")) for f in figures}


def element_ids(project_dir: Path) -> dict:
    """{(LDraw part, LDraw colour): element id} from the parts table of orders/parts_report.md (parts.py); {} when
    there is none."""
    path = Path(project_dir) / "orders" / "parts_report.md"
    if not path.is_file():
        return {}
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        cols = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cols) >= 5 and cols[0].lower().endswith(".dat") and cols[3].isdigit():
            out[(cols[0].lower(), cols[2].split("/")[0].strip())] = cols[3]
    return out


def kernel(mask: np.ndarray, w: int, h: int) -> np.ndarray:
    """A boolean mask scaled to w x h cells; a cell is set if any of the mask under it is."""
    img = Image.fromarray(mask.astype(np.uint8) * 255).resize((max(1, w), max(1, h)), Image.BOX)
    return np.asarray(img) > 0


class Booklet:
    """The pages, in the style of a real set's booklet. Each step page: the parts panel at the top left, the big step
    number under it, callout boxes of small sub-builds at the top right and the model as built so far, as big as the
    page allows, new parts outlined in red; a progress bar and the page number at the foot. Usually one step per page;
    tiny steps share a page only if every model stays big (SHARE_MIN). All pictures of one model have one scale and
    view. A figure is built in a callout box on the step that places it, in mini steps (legs and torso, head, hair or
    hat) and facing the reader; a figure with alternative looks gets a page of its own before that step instead,
    taken apart next to put together, its alternatives beside it."""

    def __init__(self, model: Model, lib: Library, w: float, h: float, dpi: int, sub_builds: dict | None = None,
                 style: dict | None = None, ids: dict | None = None):
        """style: {"bar": rgb of the progress bar, "page": (top rgb, bottom rgb) of the background}; ids: element
        ids for the inventory (element_ids)."""
        style = style or {}
        self.model, self.lib = model, lib
        self.lay = Layout(w, h, dpi, *style.get("page", (PAGE_TOP, PAGE_BOTTOM)))
        self.bar, self.ids = style.get("bar", BAR), ids or {}
        self.steps = model.steps(lib)
        self.parts = {i: flat(model, lib, s["so_far"]) for i, s in enumerate(self.steps)}
        self.new_count = {i: len(flat(model, lib, s["new"])) for i, s in enumerate(self.steps)}
        self.last = {s["model"]: i for i, s in enumerate(self.steps)}
        self.persp = {name: perspective(self.parts[i], lib) for name, i in self.last.items()}
        self.boxes = {name: bounds(self.parts[i], lib, *VIEW, self.persp[name]) for name, i in self.last.items()}
        u = self.lay.u
        self.area = (MARGIN * u, TOP * u, w - MARGIN * u, h - FOOT * u)
        modes = sub_builds or {}
        self.modes = sub_build_modes(model, lib, self.steps, modes)
        self.figure_builds = figure_builds(model, lib, self.steps)
        self.alts = alternatives(model, sorted(self.figure_builds))
        self.icons, self.masks, self.arts, self._inventory = {}, {}, {}, None
        self.single = set()         # figures whose callout shows the finished figure only, not its mini steps
        self.alone, self.inventory_extra, self.finished, self.notes = set(), 0, 0, []
        self.assign()
        while True:     # callouts that do not fit, or crowd the model: figures first lose their mini steps, then
            crowded = [i for i in self.callouts if self.crowded(i)]        # the biggest boxes get pages instead
            mini = {box["name"] for i in crowded for box in self.callout_layout(i)[0]
                    if box["name"] in self.figure_builds and box["name"] not in self.single}
            if mini:
                self.single |= mini
                self.assign()
                continue
            movable = [(round(r[2] - r[0]) * round(r[3] - r[1]), box["name"]) for i in crowded
                       for box in self.callout_layout(i)[0] for r in [box["rect"]] if modes.get(box["name"]) != "callout"]
            if not movable:
                break
            biggest = max(movable)[0]
            for n, name in movable:
                if n == biggest:            # two alike sub-builds stay alike; a figure goes to a figure page
                    self.modes[name] = "figure" if name in self.figure_builds else "page"
            self.assign()

    @property
    def in_callout(self) -> set:
        return {name for name, mode in self.modes.items() if mode == "callout"}

    @property
    def figures(self) -> set:
        return {name for name, mode in self.modes.items() if mode == "figure"}

    def assign(self) -> None:
        """self.callouts and self.figure_of {step: [(sub-build, its steps, how many the step places)]}, and self.top
        (the steps drawn on step pages) from self.modes."""
        self.callouts, self.figure_of, pending = {}, {}, {}
        self.paged, self.plans, self._figure_scale = None, {}, None
        for i, s in enumerate(self.steps):
            if self.modes.get(s["model"]) in ("callout", "figure"):
                pending.setdefault(s["model"], []).append(i)
                continue
            for ref in dict.fromkeys(s["sub_builds"]):
                if ref in pending:
                    own = pending.pop(ref)
                    colour = self.steps[own[0]]["colour"]
                    count = sum(1 for e in s["new"] if e[0] == ref and e[1] == colour)
                    target = self.callouts if self.modes[ref] == "callout" else self.figure_of
                    target.setdefault(i, []).append((ref, own, count))
        self.top = [i for i, s in enumerate(self.steps) if self.modes.get(s["model"], "page") == "page"]

    # parts and icons

    def figure_like(self, parts: list) -> bool:
        """Minifig parts (heads, torsos, hair, legs) and whole figures are drawn from the front."""
        for name, _, _ in parts:
            base = base_part(name, self.lib)
            if (self.lib.title(base).lstrip("~_=").startswith("Minifig")
                    and self.lib.category(base) != torso.ACCESSORY):
                return True
        return False

    def figure_view(self, parts: list) -> tuple:
        """(yaw, pitch) that shows a whole figure from the front, a little from the side, like the box portraits,
        however it is turned in its file: the camera faces its head (minifig faces look along -Z of the part),
        FIGURE_TURN degrees off to the side its torso turns to, so a turned head still shows its face and the torso
        stays as frontal as it can."""
        def facing(kind: str) -> float | None:
            for n, _, m in parts:
                if (torso.kind(self.lib, n) == "torso") if kind == "torso" else self.layer(n, m, None) == "head":
                    f = -m[:3, 2]
                    return float(np.degrees(np.arctan2(f[0], -f[2])))
            return None

        def wrap(a: float) -> float:
            return (a + 180) % 360 - 180

        body, head = facing("torso"), facing("head")
        body = head if body is None else body
        head = body if head is None else head
        if head is None:
            return FIGURE_VIEW
        side = min((FIGURE_TURN, -FIGURE_TURN), key=lambda d: abs(wrap(head + d - body)))
        return wrap(head + side), FIGURE_VIEW[1]

    def icon(self, parts: list, limit: float, scale: float = ICON_SCALE) -> Image.Image:
        """The parts drawn as one piece at `scale` mm per LDU (times u), longest side at most `limit` mm (times u)."""
        key = (tuple((n, c, m.tobytes()) for n, c, m in parts), limit, scale)
        if key not in self.icons:
            lay = self.lay
            v = self.figure_view(parts) if self.figure_like(parts) else VIEW
            b = bounds(parts, self.lib, *v)
            k = min(scale * lay.u, limit * lay.u / max(b[2] - b[0], b[3] - b[1], 1e-6))
            self.icons[key] = render(parts, self.lib, *v, k * lay.px, line_px=LINE_MM * lay.px, hi_px=0)[0]
        return self.icons[key]

    def needed(self, i: int) -> list:
        """[(parts, count)] for the parts panel of step i: loose parts counted, a minifig torso with its arms and hands
        as one piece, the parts of the sub-builds built in this step's callouts (times how many it places), and each
        other sub-build it places (a figure, a sub-build with pages of its own) as one piece."""
        new = self.steps[i]["new"]
        boxed = {(ref, self.steps[own[0]]["colour"]) for ref, own, _ in self.callouts.get(i, [])}
        subs = {k for k, entry in enumerate(new) if entry[0] in self.model.submodels}
        count, parts = elements(new, self.steps[i]["units"], subs)
        for _, own, n in self.callouts.get(i, []):
            for j in own:
                c, p = elements(self.steps[j]["new"], self.steps[j]["units"])
                for key, k in c.items():
                    count[key] += k * n
                    parts.setdefault(key, p[key])
        whole, first = Counter(), {}
        for k in sorted(subs):
            if (new[k][0], new[k][1]) not in boxed:
                whole[new[k][0], new[k][1]] += 1
                first.setdefault((new[k][0], new[k][1]), k)
        return ([(parts[key], n) for key, n in count.items()]
                + [(flat(self.model, self.lib, [new[first[key]]]), n) for key, n in whole.items()])

    def figure_needed(self, own: list) -> list:
        """[(parts, count)] of one figure built in steps own."""
        count, parts = Counter(), {}
        for j in own:
            c, p = elements(self.steps[j]["new"], self.steps[j]["units"])
            count.update(c)
            for key in c:
                parts.setdefault(key, p[key])
        return [(parts[key], n) for key, n in count.items()]

    def pieces(self, i: int) -> int:
        return sum(n for _, n in self.needed(i))

    def panel_rows(self, pics: list, max_w: float, k: float = 1) -> tuple:
        """(rows, row heights px, width px, height px) of a parts panel at most max_w mm wide; k scales its gaps and
        text."""
        lay = self.lay
        u = lay.u * k
        gap, pad, under = lay.mm(4 * u), lay.mm(3 * u), lay.mm(5 * u)
        rows, row, width = [], [], 0
        for p, n in pics:
            if row and width + p.width > lay.mm(max_w) - 2 * pad:
                rows.append(row)
                row, width = [], 0
            row.append((p, n))
            width += p.width + gap
        rows.append(row)
        heights = [max(p.height for p, _ in r) + under + (pad if j else 0) for j, r in enumerate(rows)]
        w = max(sum(p.width for p, _ in r) + gap * (len(r) - 1) for r in rows) + 2 * pad
        return rows, heights, max(w, lay.mm(16 * u)), sum(heights) + 2 * pad - lay.mm(0.5 * u)

    def panel_size(self, pics: list, max_w: float, k: float = 1) -> tuple:
        """(width, height) mm of a parts panel; (0, 0) without parts."""
        if not pics:
            return 0, 0
        _, _, w, h = self.panel_rows(pics, max_w, k)
        return w / self.lay.px, h / self.lay.px

    def panel(self, img: Image.Image, x: float, y: float, pics: list, max_w: float, k: float = 1) -> None:
        """Parts panel with its top left at (x, y) mm: the parts side by side, bottoms aligned, each with its count
        under it ("2x"), wrapping into rows."""
        if not pics:
            return
        lay, d = self.lay, ImageDraw.Draw(img)
        u = lay.u * k
        rows, heights, w, h = self.panel_rows(pics, max_w, k)
        gap, pad, under = lay.mm(4 * u), lay.mm(3 * u), lay.mm(5 * u)
        x0, y0 = lay.at(x, y)
        d.rounded_rectangle((x0, y0, x0 + w, y0 + h), lay.mm(2 * u), fill=PANEL, outline=BORDER,
                            width=max(1, lay.mm(0.3)))
        base = y0 + pad
        for r, rh in zip(rows, heights):
            row_w = sum(p.width for p, _ in r) + gap * (len(r) - 1)
            cx = x0 + (w - row_w) // 2
            bottom = base + rh - under + lay.mm(0.5 * u)
            for p, n in r:
                img.paste(p, (cx, bottom - p.height), p)
                d.text((cx, bottom + under - lay.mm(0.2 * u)), f"{n}x", font=lay.font(3.0 * u), fill=BLACK, anchor="ls")
                cx += p.width + gap
            base += rh

    def pics(self, i: int) -> list:
        return [(self.icon(g, ICON_MM), n) for g, n in self.needed(i)]

    # placing pictures around the panels

    def mask(self, name: str) -> np.ndarray:
        """Silhouette of the finished model `name` over its box (self.boxes), about 400 cells on its longer side."""
        if name not in self.masks:
            b = self.boxes[name]
            pk = 400 / max(b[2] - b[0], b[3] - b[1])
            img = render(self.parts[self.last[name]], self.lib, *VIEW, pk, box=b, line_px=0, hi_px=0,
                         persp=self.persp[name])[0]
            self.masks[name] = np.asarray(img)[3:-3, 3:-3, 3] > 0
        return self.masks[name]

    def occupied(self, area: tuple, rects: list, pad: float) -> np.ndarray:
        """Page grid (CELL mm) with everything outside area (shrunk by pad) and the rects (grown by pad + GAP) set."""
        lay = self.lay
        occ = np.ones((int(np.ceil(lay.h / CELL)), int(np.ceil(lay.w / CELL))), bool)
        x0, y0, x1, y1 = area
        occ[int(np.ceil((y0 + pad) / CELL)):int((y1 - pad) / CELL), int(np.ceil((x0 + pad) / CELL)):int((x1 - pad) / CELL)] = False
        g = pad + GAP * lay.u
        for rx0, ry0, rx1, ry1 in rects:
            occ[max(0, int((ry0 - g) / CELL)):max(0, int(np.ceil((ry1 + g) / CELL))),
                max(0, int((rx0 - g) / CELL)):max(0, int(np.ceil((rx1 + g) / CELL)))] = True
        return occ

    @staticmethod
    def spot(occ: np.ndarray, k: np.ndarray, target: tuple) -> tuple | None:
        """(x, y) mm of the top left corner of kernel k on the free cells of occ nearest to target (x, y) mm."""
        kh, kw = k.shape
        if kh > occ.shape[0] or kw > occ.shape[1]:
            return None
        hit = fftconvolve(occ.astype(np.float32), k[::-1, ::-1].astype(np.float32), mode="valid")
        free = np.argwhere(hit < 0.5)
        if not len(free):
            return None
        best = free[np.argmin(((free - (target[1] / CELL, target[0] / CELL)) ** 2).sum(1))]
        return best[1] * CELL, best[0] * CELL

    def centred(self, name: str, area: tuple, scale: float) -> tuple:
        """(x, y) mm of the box corner of model `name` centred in area."""
        b = self.boxes[name]
        return ((area[0] + area[2] - (b[2] - b[0]) * scale) / 2, (area[1] + area[3] - (b[3] - b[1]) * scale) / 2)

    def where(self, name: str, area: tuple, rects: list, scale: float, target: tuple | None, pad: float = 0) -> tuple | None:
        """(x, y) mm of the box corner of model `name` drawn at scale (mm per LDU) inside area around the rects,
        nearest to target (default: centred), or None if it does not fit. pad: the picture is framed, pad mm around
        its box."""
        b = self.boxes[name]
        w, h = int(np.ceil((b[2] - b[0]) * scale / CELL)), int(np.ceil((b[3] - b[1]) * scale / CELL))
        k = np.ones((h, w), bool) if pad else kernel(self.mask(name), w, h)      # a framed picture: its whole frame
        return self.spot(self.occupied(area, rects, pad), k, target or self.centred(name, area, scale))

    def biggest(self, name: str, area: tuple, rects: list, pad: float = 0) -> float:
        """The largest scale (mm per LDU, at most MAX_SCALE) at which model `name` fits in area around the rects."""
        b = self.boxes[name]
        s = fit(b, area[2] - area[0] - 2 * pad, area[3] - area[1] - 2 * pad)
        while s > MIN_FIT and self.where(name, area, rects, s, None, pad) is None:
            s *= 0.96
        return max(s, MIN_FIT)

    # step pages

    def header(self, i: int, x: float, y: float, max_w: float) -> dict:
        """The parts panel at (x, y) mm and the step number under it: {"pics", "panel", "number", "rects"}."""
        lay = self.lay
        pics = self.pics(i)
        pw, ph = self.panel_size(pics, max_w)
        cap = 8 * lay.u
        ny = y + ph + 3 * lay.u if pics else y
        nw = lay.font(cap).getlength("88") / lay.px
        rects = ([(x, y, x + pw, y + ph)] if pics else []) + [(x, ny, x + nw, ny + cap)]
        return {"pics": pics, "panel": (x, y, max_w), "number": (x, ny, cap), "rects": rects}

    def callout_art(self, name: str, own: list) -> dict:
        """What a callout box of sub-build `name` (built in steps own) draws: {"frames": [(parts, new part indices)]
        (its mini steps), "box" (camera-plane bounds shared by them), "view" (yaw, pitch), "persp"}. A sub-build's mini
        steps are its own steps, seen like the model; a figure's are FIGURE_STEPS (or the finished figure alone when it
        is in self.single), seen from the front (figure_view)."""
        key = (name, name in self.single)
        if key not in self.arts:
            if name in self.figure_builds:
                parts = self.figure_parts(name)
                v = self.figure_view(parts)
                frames = [(parts, set())] if name in self.single else self.figure_frames(parts)
                self.arts[key] = {"frames": frames, "box": bounds(parts, self.lib, *v), "view": v, "persp": None}
            else:
                frames = [(self.parts[j], set(range(len(self.parts[j]) - self.new_count[j], len(self.parts[j]))))
                          for j in own]
                self.arts[key] = {"frames": frames, "box": self.boxes[name], "view": VIEW, "persp": self.persp[name]}
        return self.arts[key]

    def figure_frames(self, parts: list) -> list:
        """[(parts, new part indices)] of a figure put together as a real booklet shows it (FIGURE_STEPS): legs and
        torso, then the head, then hair or hat and what it holds; mini steps that add nothing are left out."""
        heads = [(self.lib.bbox(n) @ m[:3, :3].T + m[:3, 3])[:, 1].min() for n, _, m in parts
                 if self.layer(n, m, None) == "head"]
        head_top = min(heads) if heads else None
        where = [self.layer(n, m, head_top) for n, _, m in parts]
        frames, so_far = [], []
        for group in FIGURE_STEPS:
            new = [p for p, w in zip(parts, where) if w in group]
            if not new:
                continue
            frames.append((so_far + new, set(range(len(so_far), len(so_far) + len(new))) if frames else set()))
            so_far = so_far + new
        return frames

    def callout_size(self, art: dict, count: int, scale: float, cols: int) -> tuple:
        """(width, height) mm of a callout box of art's mini steps (callout_art) in rows of cols."""
        u, b, n = self.lay.u, art["box"], len(art["frames"])
        cw, ch = (b[2] - b[0]) * scale, (b[3] - b[1]) * scale
        rows = -(-n // cols)
        num = 5 * u if n > 1 else 0
        w = 2 * 3 * u + cols * cw + (cols - 1) * 4 * u
        h = 3 * u + rows * (num + ch) + (rows - 1) * 3 * u + (7 * u if count > 1 else 3 * u)
        return max(w, 16 * u), h

    def callout_layout(self, i: int, shrink: float = 1) -> tuple:
        """([{"name", "own", "count", "scale", "cols", "rect"}], ok) of the callout boxes of step i at the top right of
        its page, beside the parts panel and step number: in a row, or stacked when the row is too wide. A box draws
        its sub-build as big as CALLOUT_MAX allows (CALLOUT_MM long), in fewer columns or smaller (down to
        CALLOUT_MIN) when it must, shrink times that to leave the model more room; ok is False if the boxes do not fit
        even so."""
        if (i, shrink) in self.plans:
            return self.plans[i, shrink]
        u = self.lay.u
        x0, y0, x1, y1 = self.area
        head = self.header(i, x0, y0, x1 - x0)
        left = max(r[2] for r in head["rects"]) + 2 * GAP * u
        room = x1 - left
        boxes = []
        ok = True
        for name, own, count in self.callouts.get(i, []):
            art = self.callout_art(name, own)
            b, n = art["box"], len(art["frames"])
            top = max(CALLOUT_MIN, shrink * min(CALLOUT_MAX, max(CALLOUT_MIN, CALLOUT_MM * u / max(b[2] - b[0], b[3] - b[1]))))
            best = None
            for cols in range(n, 0, -1):
                s = top
                while s >= CALLOUT_MIN and self.callout_size(art, count, s, cols)[0] > room:
                    s *= 0.95
                score = s * (1 if cols == n else 0.85)
                if s >= CALLOUT_MIN and (best is None or score > best[0]):
                    best = (score, s, cols)
            if best is None:
                ok, best = False, (0, CALLOUT_MIN, 1)
            boxes.append({"name": name, "own": own, "count": count, "scale": best[1], "cols": best[2], "art": art})
        sizes = [self.callout_size(bx["art"], bx["count"], bx["scale"], bx["cols"]) for bx in boxes]
        if sum(w for w, _ in sizes) + 3 * u * (len(sizes) - 1) <= room:
            x = x1
            for bx, (w, h) in reversed(list(zip(boxes, sizes))):
                bx["rect"] = (x - w, y0, x, y0 + h)
                x -= w + 3 * u
        else:
            y = y0
            for bx, (w, h) in zip(boxes, sizes):
                bx["rect"] = (x1 - w, y, x1, y + h)
                y += h + 3 * u
            ok = ok and y - 3 * u <= y0 + 0.7 * (y1 - y0)
        self.plans[i, shrink] = (boxes, ok)
        return self.plans[i, shrink]

    def slot_plan(self, i: int, slot: tuple) -> dict:
        """Step i alone in slot (x0, y0, x1, y1) mm: its header, callouts, and the biggest scale of its picture. The
        callouts get smaller (down to CALLOUT_MIN) only where that draws the model clearly (8 %) bigger."""
        head = self.header(i, slot[0], slot[1], slot[2] - slot[0])
        name = self.steps[i]["model"]
        pad = 3 * self.lay.u if name != self.model.main else 0
        best = None
        for shrink in (1, 0.8, 0.65, 0.5) if self.callouts.get(i) else (1,):
            boxes = self.callout_layout(i, shrink)[0] if self.callouts.get(i) else []
            rects = head["rects"] + [b["rect"] for b in boxes]
            scale = self.biggest(name, slot, rects, pad)
            if best is None or scale > 1.08 * best["scale"]:
                best = {"step": i, "slot": slot, "head": head, "callouts": boxes, "rects": rects, "pad": pad,
                        "scale": scale}
        return best

    def crowded(self, i: int) -> bool:
        """Whether the callouts of step i do not fit, or shrink its model below CROWDED of what it gets without them."""
        if not self.callout_layout(i)[1]:
            return True
        plan = self.slot_plan(i, self.area)
        alone = self.biggest(self.steps[i]["model"], self.area, plan["head"]["rects"], plan["pad"])
        return plan["scale"] < CROWDED * alone

    def sharable(self, i: int) -> bool:
        return (i not in self.alone and not self.callouts.get(i) and not self.figure_of.get(i)
                and self.pieces(i) <= SHARE_NEW)

    def pages(self) -> list:
        """The pages after the cover: {"kind": "steps", "plans": [slot_plan + "pos"], "scale"} or {"kind": "figures",
        "figures": [(sub-build, its steps, count)]}. A step gets a page of its own; up to PER_PAGE consecutive small
        steps of one model (SHARE_NEW pieces at most, no callouts) share one only if every picture keeps SHARE_MIN.
        The pages of one model share one scale (the smallest that fits all, but not below 0.9 x their median) and keep
        the model in place where the panels allow. The figures a step places come on pages just before it."""
        if self.paged is not None:
            return self.paged
        lay, out, k = self.lay, [], 0
        while k < len(self.top):
            i = self.top[k]
            for figs in self.figure_pages(self.figure_of.get(i, [])):
                out.append({"kind": "figures", "figures": figs})
            page = None
            if self.sharable(i):
                for n in range(min(PER_PAGE, len(self.top) - k), 1, -1):
                    group = self.top[k:k + n]
                    if len({self.steps[j]["model"] for j in group}) > 1 or not all(map(self.sharable, group)):
                        continue
                    best = None
                    for cols, rows in grids(n):
                        plans = [self.slot_plan(j, c) for j, c in zip(group, cells(self.area, cols, rows, 2 * GAP * lay.u))]
                        scale = min(p["scale"] for p in plans)
                        if scale >= SHARE_MIN and (best is None or scale > best["scale"]):
                            best = {"kind": "steps", "plans": plans, "scale": scale, "shared": True}
                    if best:
                        page = best
                        break
            if page is None:
                plan = self.slot_plan(i, self.area)
                page = {"kind": "steps", "plans": [plan], "scale": plan["scale"], "shared": False}
            out.append(page)
            k += len(page["plans"])
        by_model = {}
        for page in out:
            if page["kind"] == "steps" and not page["shared"]:
                by_model.setdefault(self.steps[page["plans"][0]["step"]]["model"], []).append(page)
        for own in by_model.values():
            scales = [p["scale"] for p in own]
            common = max(min(scales), 0.9 * float(np.median(scales)))
            for p in own:
                p["scale"] = min(p["scale"], common)
        last = {}
        for page in out:
            if page["kind"] != "steps":
                continue
            for plan in page["plans"]:
                name = self.steps[plan["step"]]["model"]
                pos = self.where(name, plan["slot"], plan["rects"], page["scale"], None if page["shared"] else last.get(name),
                                 plan["pad"])
                plan["pos"] = pos or self.centred(name, plan["slot"], page["scale"])
                if not page["shared"]:
                    last[name] = plan["pos"]
        self.paged = out
        return out

    def numbers(self) -> dict:
        """{step: printed step number}: step pages and figures numbered on through the booklet; the mini steps of a
        callout 1, 2, 3 inside their box."""
        out, n = {}, 0
        for page in self.pages():
            if page["kind"] == "figures":
                for _, own, _ in page["figures"]:
                    n += 1
                    out.update((j, n) for j in own)
                continue
            for plan in page["plans"]:
                n += 1
                out[plan["step"]] = n
                for _, own, _ in self.callouts.get(plan["step"], []):
                    out.update((j, m + 1) for m, j in enumerate(own))
        return out

    def picture(self, img: Image.Image, i: int, scale: float, pos: tuple, highlight: bool = True) -> None:
        """The model as built after step i, new parts outlined, its box corner at pos (x, y) mm."""
        name = self.steps[i]["model"]
        new = set(range(len(self.parts[i]) - self.new_count[i], len(self.parts[i])))
        self.paste_parts(img, self.parts[i], new, VIEW, self.boxes[name], self.persp[name], scale, pos, highlight)

    def paste_parts(self, img: Image.Image, parts: list, new: set, v: tuple, box: np.ndarray, persp: tuple | None,
                    scale: float, pos: tuple, highlight: bool = True) -> None:
        """parts seen from v (yaw, pitch) at scale mm per LDU, the new ones outlined, the corner of box at pos mm."""
        lay = self.lay
        hi, line = HIGHLIGHT_MM * lay.px, LINE_MM * lay.px
        pic = render(parts, self.lib, *v, scale * lay.px, new=new, highlight=highlight and 0 < len(new) < len(parts),
                     box=box, line_px=line, hi_px=hi, persp=persp)[0]
        x, y = lay.at(*pos)
        off = hi + line + 3
        img.paste(pic, (round(x - off), round(y - off)), pic)

    def draw_callout(self, img: Image.Image, box: dict) -> None:
        """A pale yellow box: the sub-build's mini steps side by side, numbered when more than one, "2x" in the corner
        when the step places two."""
        lay, d, u = self.lay, ImageDraw.Draw(img), self.lay.u
        x0, y0, x1, y1 = box["rect"]
        d.rounded_rectangle((*lay.at(x0, y0), *lay.at(x1, y1)), lay.mm(2 * u), fill=CALLOUT_FILL, outline=BORDER,
                            width=max(1, lay.mm(0.3)))
        art, s = box["art"], box["scale"]
        b, frames = art["box"], art["frames"]
        cw, ch = (b[2] - b[0]) * s, (b[3] - b[1]) * s
        num = 5 * u if len(frames) > 1 else 0
        inner = 2 * 3 * u + box["cols"] * cw + (box["cols"] - 1) * 4 * u
        left = x0 + (x1 - x0 - inner) / 2 + 3 * u
        for m, (parts, new) in enumerate(frames):
            r, c = divmod(m, box["cols"])
            cx, cy = left + c * (cw + 4 * u), y0 + 3 * u + r * (num + ch + 3 * u)
            if num:
                d.text(lay.at(cx, cy), str(m + 1), font=lay.font(3 * u), fill=BLACK, anchor="lt")
            self.paste_parts(img, parts, new, art["view"], b, art["persp"], s, (cx, cy + num), highlight=m > 0)
        if box["count"] > 1:
            d.text(lay.at(x1 - 2.5 * u, y1 - 2.5 * u), f"{box['count']}x", font=lay.font(4.6 * u), fill=BLACK, anchor="rs")

    def draw_head(self, img: Image.Image, head: dict, number: int) -> None:
        x, y, max_w = head["panel"]
        self.panel(img, x, y, head["pics"], max_w)
        nx, ny, cap = head["number"]
        ImageDraw.Draw(img).text(self.lay.at(nx, ny), str(number), font=self.lay.font(cap), fill=BLACK, anchor="lt")

    def draw_steps(self, img: Image.Image, page: dict, numbers: dict) -> None:
        lay = self.lay
        for plan in page["plans"]:
            i = plan["step"]
            self.draw_head(img, plan["head"], numbers[i])
            for box in plan["callouts"]:
                self.draw_callout(img, box)
            name = self.steps[i]["model"]
            if plan["pad"]:         # a sub-build on pages of its own: framed, as in a real booklet
                b, s, (x, y), p = self.boxes[name], page["scale"], plan["pos"], plan["pad"]
                rect = (x - p, y - p, x + (b[2] - b[0]) * s + p, y + (b[3] - b[1]) * s + p)
                ImageDraw.Draw(img).rounded_rectangle((*lay.at(rect[0], rect[1]), *lay.at(rect[2], rect[3])),
                                                      lay.mm(2 * lay.u), fill=PANEL, outline=BORDER,
                                                      width=max(1, lay.mm(0.3)))
            self.picture(img, i, page["scale"], plan["pos"])

    # figure pages

    def layer(self, name: str, m: np.ndarray, head_top: float | None) -> str:
        """Where a part of a figure goes when the figure is taken apart: "legs", "torso" (with arms and hands),
        "head", "top" (hair, hat: above the head) or "accessory"."""
        base = base_part(name, self.lib)
        title = " ".join(self.lib.title(base).lstrip("~_=").split())
        if torso.kind(self.lib, name):
            return "torso"
        if self.lib.category(base) != torso.ACCESSORY and title.startswith("Minifig"):
            if any(w in title for w in ("Hips", "Leg", "Skirt")):
                return "legs"
            if title.startswith("Minifig Head") and not title.startswith(("Minifig Headdress", "Minifig Headgear")):
                return "head"
        lo = (self.lib.bbox(name) @ m[:3, :3].T + m[:3, 3])[:, 1].min()
        return "top" if head_top is not None and lo < head_top - 2 else "accessory"

    def exploded(self, parts: list) -> list:
        """A figure's parts moved apart in the order they go together: legs, torso, head, hair or hat; accessories out
        to the side they are held on."""
        heads = [(self.lib.bbox(n) @ m[:3, :3].T + m[:3, 3])[:, 1].min() for n, _, m in parts
                 if self.layer(n, m, None) == "head"]
        head_top = min(heads) if heads else None
        centre = np.mean([m[0, 3] for n, _, m in parts if self.layer(n, m, head_top) == "torso"] or [0])
        out = []
        for n, c, m in parts:
            where = self.layer(n, m, head_top)
            if where == "accessory":
                side = -1 if m[0, 3] < centre else 1
                dx, dy = side * ACCESSORY[0], ACCESSORY[1]
            else:
                dx, dy = EXPLODE[where]
            moved = m.copy()
            moved[0, 3] += dx
            moved[1, 3] += dy
            out.append((n, c, moved))
        return out

    def figure_parts(self, name: str) -> list:
        return self.parts[self.last[name]]

    def alt_parts(self, alt: str) -> list:
        return flat(self.model, self.lib, [(alt, "16", np.eye(4), ())])

    def alt_needed(self, figure: str, alt: str) -> list:
        """[(parts, count)] of an alternative look that are not in the figure itself."""
        base, _ = part_elements(self.lib, self.figure_parts(figure))
        count, parts = part_elements(self.lib, self.alt_parts(alt))
        return [(parts[key], n) for key, n in (count - base).items()]

    def figure_pages(self, figs: list) -> list:
        """The figures a step places on figure pages, grouped into pages: a page is FIGURE_COLUMN mm wide per figure,
        and as much again for its alternative looks."""
        lay = self.lay
        room = max(1, int((lay.w - 2 * MARGIN * lay.u + 4 * lay.u) // (FIGURE_COLUMN * lay.u + 4 * lay.u)))
        pages, cur, used = [], [], 0
        for f in figs:
            need = min(room, 2 if self.alts.get(f[0]) else 1)
            if cur and used + need > room:
                pages.append(cur)
                cur, used = [], 0
            cur.append(f)
            used += need
        return pages + ([cur] if cur else [])

    def figure_scale(self) -> float:
        """One mm-per-LDU scale for every figure picture of the booklet: the figure taken apart and put together fit
        side by side in a column under the parts panel."""
        if self._figure_scale is not None:
            return self._figure_scale
        u = self.lay.u
        s = FIGURE_MAX
        for page in self.pages():
            if page["kind"] != "figures":
                continue
            for col, (name, own, _) in zip(self.figure_columns(page), page["figures"]):
                parts = self.figure_parts(name)
                v = self.figure_view(parts)
                a, b = bounds(self.exploded(parts), self.lib, *v), bounds(parts, self.lib, *v)
                x0, y0, x1, y1 = col["main"]
                pw, ph = self.panel_size([(self.icon(g, ICON_MM * 0.75), n) for g, n in self.figure_needed(own)], x1 - x0)
                h = y1 - y0 - ph - 3 * u - 8 * u - 2 * GAP * u
                s = min(s, (x1 - x0 - 8 * u) / (a[2] - a[0] + b[2] - b[0]), h / max(a[3] - a[1], b[3] - b[1]))
        self._figure_scale = max(s, MIN_FIT)
        return self._figure_scale

    def figure_columns(self, page: dict) -> list:
        """[{"main": rect, "alts": rect or None}] of the figures of a figure page, side by side."""
        u = self.lay.u
        weights = [2 if self.alts.get(name) else 1 for name, _, _ in page["figures"]]
        if len(weights) == 1 and weights[0] == 1:
            weights = [1]
        cols = split(self.area, weights, True, 4 * u)
        out = []
        for col, wt in zip(cols, weights):
            if wt == 2:
                main, alts = split(col, [1.15, 0.85], True, 4 * u)
                out.append({"main": main, "alts": alts})
            else:
                out.append({"main": col, "alts": None})
        return out

    def draw_figures(self, img: Image.Image, page: dict, numbers: dict) -> None:
        """Each figure: its parts panel and number, then taken apart and put together; its alternative looks to the
        right, each with the parts it needs; thin white lines between them."""
        lay, d, u = self.lay, ImageDraw.Draw(img), self.lay.u
        s = self.figure_scale()
        line = max(1, lay.mm(0.5))
        columns = self.figure_columns(page)
        for k, (col, (name, own, count)) in enumerate(zip(columns, page["figures"])):
            x0, y0, x1, y1 = col["main"]
            if k:
                d.line((lay.at(x0 - 2 * u, y0 + 3 * u), lay.at(x0 - 2 * u, y1 - 1 * u)), fill="white", width=line)
            pics = [(self.icon(g, ICON_MM * 0.75), n) for g, n in self.figure_needed(own)]
            head = {"pics": pics, "panel": (x0, y0, x1 - x0)}
            pw, ph = self.panel_size(pics, x1 - x0)
            head["number"] = (x0, y0 + ph + 3 * u, 8 * u)
            self.draw_head(img, head, numbers[own[0]])
            parts = self.figure_parts(name)
            v = self.figure_view(parts)
            apart = render(self.exploded(parts), self.lib, *v, s * lay.px, line_px=LINE_MM * lay.px, hi_px=0)[0]
            whole = render(parts, self.lib, *v, s * lay.px, line_px=LINE_MM * lay.px, hi_px=0)[0]
            gap = lay.mm(6 * u)
            both = Image.new("RGBA", (apart.width + gap + whole.width, max(apart.height, whole.height)), (0, 0, 0, 0))
            both.paste(apart, (0, both.height - apart.height), apart)
            both.paste(whole, (apart.width + gap, both.height - whole.height), whole)
            rects = [(x0, y0, x0 + pw, y0 + ph), (x0, y0 + ph + 3 * u, x0 + 12 * u, y0 + ph + 11 * u)]
            if count > 1:
                rects.append((x1 - 12 * u, y1 - 8 * u, x1, y1))
            self.paste_free(img, both, col["main"], rects, (0.5, 0.8))
            if count > 1:
                d.text(lay.at(x1 - 1 * u, y1 - 1 * u), f"{count}x", font=lay.font(4.6 * u), fill=BLACK, anchor="rs")
            if col["alts"]:
                self.draw_alts(img, name, col["alts"], s)

    def draw_alts(self, img: Image.Image, name: str, rect: tuple, s: float) -> None:
        lay, d, u = self.lay, ImageDraw.Draw(img), self.lay.u
        x0, y0, x1, y1 = rect
        line = max(1, lay.mm(0.5))
        d.line((lay.at(x0 - 2 * u, y0 + 3 * u), lay.at(x0 - 2 * u, y1 - 1 * u)), fill="white", width=line)
        alts = self.alts[name]
        for k, (ax0, ay0, ax1, ay1) in enumerate(split(rect, [1] * len(alts), False, 4 * u)):
            if k:
                d.line((lay.at(ax0 + 1 * u, ay0 - 2 * u), lay.at(ax1, ay0 - 2 * u)), fill="white", width=line)
            pics = [(self.icon(g, ICON_MM * 0.6, ICON_SCALE * 0.8), n) for g, n in self.alt_needed(name, alts[k])]
            self.panel(img, ax0, ay0, pics, ax1 - ax0, 0.8)
            pw, ph = self.panel_size(pics, ax1 - ax0, 0.8)
            look = self.alt_parts(alts[k])
            whole = render(look, self.lib, *self.figure_view(look), s * 0.8 * lay.px, line_px=LINE_MM * lay.px,
                           hi_px=0)[0]
            self.paste_free(img, whole, (ax0, ay0, ax1, ay1), [(ax0, ay0, ax0 + pw, ay0 + ph)], (1, 1))

    def paste_free(self, img: Image.Image, pic: Image.Image, area: tuple, rects: list, prefer: tuple = (0.5, 1)) -> None:
        """Paste pic inside area clear of the rects, as near as it can to the point prefer (fractions of area: 0.5, 1
        = bottom centre); at that point anyway if it fits nowhere."""
        lay = self.lay
        alpha = np.asarray(pic)[..., 3] > 0
        k = kernel(alpha, int(np.ceil(pic.width / lay.px / CELL)), int(np.ceil(pic.height / lay.px / CELL)))
        w, h = pic.width / lay.px, pic.height / lay.px
        target = (area[0] + (area[2] - area[0] - w) * prefer[0], area[1] + (area[3] - area[1] - h) * prefer[1])
        pos = self.spot(self.occupied(area, rects, 0), k, target) or target
        img.paste(pic, lay.at(*pos), pic)

    # footer, pages, inventory

    def footer(self, img: Image.Image, page: int, total: int) -> Image.Image:
        """Page number in the outer bottom corner, a progress bar in the theme colour between."""
        lay, d, u = self.lay, ImageDraw.Draw(img), self.lay.u
        left = page % 2 == 0
        y = lay.h - 5 * u
        d.text(lay.at(MARGIN * u if left else lay.w - MARGIN * u, y), str(page), font=lay.font(2.6 * u), fill=BLACK,
               anchor="ls" if left else "rs")
        x0, x1 = 22 * u, lay.w - 22 * u
        bar = (*lay.at(x0, y - 1.6 * u), *lay.at(x1, y - 0.2 * u))
        d.rounded_rectangle(bar, lay.mm(0.7 * u), fill=TRACK)
        d.rounded_rectangle((*bar[:2], lay.at(x0 + max(1.6 * u, (x1 - x0) * page / total), 0)[0], bar[3]),
                            lay.mm(0.7 * u), fill=self.bar)
        return img

    def content_pages(self, first: int, total: int):
        numbers = self.numbers()
        for n, page in enumerate(self.pages()):
            img = self.lay.blank()
            if page["kind"] == "figures":
                self.draw_figures(img, page, numbers)
            else:
                self.draw_steps(img, page, numbers)
            yield self.footer(img, first + n, total)

    def page_of_steps(self, first: int) -> dict:
        """{step: booklet page}; a callout's steps are on the page of the step that places the sub-build."""
        out = {}
        for n, page in enumerate(self.pages()):
            if page["kind"] == "figures":
                for _, own, _ in page["figures"]:
                    out.update((j, first + n) for j in own)
                continue
            for plan in page["plans"]:
                out[plan["step"]] = first + n
                for _, own, _ in self.callouts.get(plan["step"], []):
                    out.update((j, first + n) for j in own)
        return out

    def inventory(self) -> tuple:
        """(keys in page order, Counter, {key: parts}) of every element in the box: the model, plus the parts of the
        figures' alternative looks."""
        if self._inventory is not None:
            return self._inventory
        colours = self.lib.colours()
        placed = self.model.placements(self.lib)
        count, parts = elements(placed, torso.units(self.lib, [(ref, m, path) for ref, _, m, path in placed]))
        for figure, alts in self.alts.items():
            for alt in alts:
                for group, n in self.alt_needed(figure, alt):
                    key = (group[0][0], group[0][1], tuple(sorted((r, c) for r, c, _ in group[1:])))
                    count[key] += n
                    parts.setdefault(key, group)

        def size(ref: str) -> float:
            return float(np.ptp(self.lib.bbox(ref), axis=0).max())

        def name(c: str) -> str:
            return colour_of(colours, c)["name"]

        keys = sorted(count, key=lambda k: (name(k[1]), size(k[0]), k[0], k[2]))
        self._inventory = keys, count, parts
        return self._inventory

    def inventory_grids(self) -> tuple:
        """(the usual grid, the spread grid or None) as (columns, rows). Usual: cells about 28 x 34 mm (times u), a
        little denser (down to 22 x 27) when that saves a page. Spread: the grid with the fewest cells (at least 3 x 2)
        that holds the parts on one page more, so its cells are as big as they can be."""
        lay, u = self.lay, self.lay.u
        w, h = lay.w - 14 * u, lay.h - 19 * u
        cols, rows = max(4, round(w / (28 * u))), max(3, round(h / (34 * u)))
        n = len(self.inventory()[0])
        pages = -(-n // (cols * rows))
        denser = [(c, r) for c in range(cols, int(w // (22 * u)) + 1) for r in range(rows, int(h // (27 * u)) + 1)
                  if -(-n // (c * r)) < pages]
        usual = min(denser, key=lambda g: g[0] * g[1]) if denser else (cols, rows)
        more = -(-n // (usual[0] * usual[1])) + 1
        wider = [(c, r) for c in range(3, usual[0] + 1) for r in range(2, usual[1] + 1) if -(-n // (c * r)) == more]
        spread = min(wider, key=lambda g: (g[0] * g[1], abs(w / g[0] / (h / g[1]) - 28 / 34))) if wider else None
        return usual, spread

    def inventory_grid(self) -> tuple:
        """(columns, rows) of the inventory grid: the spread one when self.inventory_extra, else the usual one."""
        usual, spread = self.inventory_grids()
        return spread if self.inventory_extra else usual

    def inventory_count(self) -> int:
        cols, rows = self.inventory_grid()
        return -(-len(self.inventory()[0]) // (cols * rows))

    def inventory_pages(self, first: int, total: int):
        """Every element on a pale panel in a grid: the part, its count and, when orders/parts_report.md has it, its
        element id. The parts are shared out evenly over the pages; bigger cells draw them bigger."""
        lay, u = self.lay, self.lay.u
        keys, count, parts = self.inventory()
        cols, rows = self.inventory_grid()
        per = -(-len(keys) // self.inventory_count())
        cw, ch = (lay.w - 14 * u) / cols, (lay.h - 19 * u) / rows
        scale = INVENTORY_SCALE * min(max(1, min(cw / (28 * u), ch / (34 * u))), INVENTORY_BIG)
        for n in range(0, len(keys), per):
            img = lay.blank()
            d = ImageDraw.Draw(img)
            d.rounded_rectangle((*lay.at(5 * u, 5 * u), *lay.at(lay.w - 5 * u, lay.h - 10 * u)), lay.mm(2 * u),
                                fill=PANEL, outline=BORDER, width=max(1, lay.mm(0.3)))
            for i, key in enumerate(keys[n:n + per]):
                x, y = 8 * u + (i % cols) * cw, 7 * u + (i // cols) * ch
                pic = self.icon(parts[key], min(cw - 4 * u, ch - 10 * u) / u, scale)
                img.paste(pic, lay.at(x, y + ch - 8.5 * u - pic.height / lay.px), pic)
                d.text(lay.at(x, y + ch - 4.6 * u), f"{count[key]}x", font=lay.font(2.4 * u), fill=BLACK, anchor="ls")
                element = self.ids.get((base_part(key[0], self.lib), key[1]))
                if element:
                    d.text(lay.at(x, y + ch - 1.6 * u), element, font=lay.font(1.5 * u, bold=False), fill=BLACK,
                           anchor="ls")
            yield self.footer(img, first + n // per, total)

    # a multiple of 4 pages

    def count(self, inventory: bool) -> int:
        """Pages of the booklet without the finished-model pages: the cover, the step and figure pages, the
        inventory."""
        return 1 + len(self.pages()) + (self.inventory_count() if inventory else 0)

    def to_four(self, inventory: bool) -> None:
        """Give the content room until the booklet has a multiple of 4 pages (saddle stitching), in this order: steps
        that share a page on pages of their own, the inventory over one more page with bigger cells. Only what still
        lacks is filled with pages of the finished model from other angles (self.finished), just before the
        inventory; self.notes then says which step to split in the MPD instead. Figures never get extra pages for
        this: a figure page is only for a figure with alternative looks (sub_build_modes). The booklet ends with the
        inventory (its last page is the back), never with a blank page."""
        self.alone, self.inventory_extra, self.finished, self.notes = set(), 0, 0, []
        self.relayout()
        target = -(-self.count(inventory) // 4) * 4

        def grow(where: set, items: list) -> None:
            new = set(items) - where
            if not new or self.count(inventory) >= target:
                return
            where.update(new)
            self.relayout()
            if self.count(inventory) > target:
                where.difference_update(new)
                self.relayout()

        groups = [[plan["step"] for plan in p["plans"]] for p in self.pages() if p["kind"] == "steps" and p["shared"]]
        for items in [*groups, *[[i] for g in groups for i in g]]:
            grow(self.alone, items)
        if inventory and self.count(inventory) < target and self.inventory_grids()[1]:
            self.inventory_extra = 1
            if self.count(inventory) > target:
                self.inventory_extra = 0
        self.finished = target - self.count(inventory)
        if self.finished:
            numbers = self.numbers()
            big = max(self.top, key=self.pieces)
            self.notes.append(
                f"{self.finished} page{'s' if self.finished > 1 else ''} before the inventory "
                f"show{'' if self.finished > 1 else 's'} the finished model "
                f"from another angle, to reach a multiple of 4 pages. To use {'them' if self.finished > 1 else 'it'} "
                f"for building instead, split a big step in the MPD (step {numbers[big]} adds {self.pieces(big)} "
                f"pieces) and build again.")

    def relayout(self) -> None:
        """Forget the page layout after self.alone changed."""
        self.paged, self._figure_scale = None, None

    def finished_pages(self, first: int, total: int):
        """The finished model, as big as the page allows, each page from another angle (FINISHED_VIEWS)."""
        lay = self.lay
        name = self.model.main if self.model.main in self.last else self.steps[-1]["model"]
        parts = self.parts[self.last[name]]
        x0, y0, x1, y1 = self.area
        for n in range(self.finished):
            v = FINISHED_VIEWS[n % len(FINISHED_VIEWS)]
            persp = perspective(parts, self.lib, v)
            b = bounds(parts, self.lib, *v, persp)
            room = 8 * lay.u                    # a calm margin all round
            s = max(MIN_FIT, min((x1 - x0 - 2 * room) / (b[2] - b[0]), (y1 - y0 - 2 * room) / (b[3] - b[1]),
                                 FINISHED_MAX * lay.u))
            line = LINE_MM * lay.px
            pic = render(parts, self.lib, *v, s * lay.px, box=b, line_px=line, hi_px=0, persp=persp)[0]
            img = lay.blank()
            x, y = lay.at((x0 + x1 - (b[2] - b[0]) * s) / 2, (y0 + y1 - (b[3] - b[1]) * s) / 2)
            off = line + 3
            img.paste(pic, (round(x - off), round(y - off)), pic)
            yield self.footer(img, first + n, total)


def mark(d: ImageDraw.ImageDraw, lay: Layout, x: float, y: float, dx: int, dy: int, room: float) -> None:
    """A crop mark pointing away from the trim corner (x, y) in direction (dx, dy): it starts just outside the bleed
    and is at most 5 mm long, but always ends CROP_EDGE mm before the sheet edge (`room` mm away from the corner)."""
    start, end = CROP_FROM, min(CROP_TO, room - CROP_EDGE)
    d.line((lay.mm(x + dx * start), lay.mm(y + dy * start), lay.mm(x + dx * end), lay.mm(y + dy * end)),
           fill="black", width=max(1, lay.mm(0.1)))


def spread(left: Path, right: Path, lay: Layout, sheet: tuple) -> Image.Image:
    """Two pages side by side on a sheet, with crop marks at the trim and dashed fold marks."""
    _, sw, sh = sheet
    img = Image.new("RGB", (lay.mm(sw), lay.mm(sh)), "white")
    x0, y0 = (sw - 2 * lay.w) / 2, (sh - lay.h) / 2
    b = lay.mm(BLEED)
    a = open_own(left).convert("RGB")
    img.paste(a.crop((0, 0, a.width - b, a.height)), (lay.mm(x0 + lay.w) - (a.width - b), lay.mm(y0 - BLEED)))
    a = open_own(right).convert("RGB")
    img.paste(a.crop((b, 0, a.width, a.height)), (lay.mm(x0 + lay.w), lay.mm(y0 - BLEED)))
    d = ImageDraw.Draw(img)
    for x in (x0, x0 + 2 * lay.w):
        mark(d, lay, x, y0, 0, -1, y0)
        mark(d, lay, x, y0 + lay.h, 0, 1, sh - y0 - lay.h)
    for y in (y0, y0 + lay.h):
        mark(d, lay, x0, y, -1, 0, x0)
        mark(d, lay, x0 + 2 * lay.w, y, 1, 0, sw - x0 - 2 * lay.w)
    for y, s in ((y0 - 4, -1), (y0 + lay.h + 4, 1)):            # fold
        for k in range(3):
            d.line((lay.mm(x0 + lay.w), lay.mm(y + 2 * k * s), lay.mm(x0 + lay.w), lay.mm(y + (2 * k + 1) * s)),
                   fill="black", width=max(1, lay.mm(0.1)))
    return img


def save_pdf(images, out: Path, dpi: int, temp: Path) -> None:
    """One page at a time into its own PDF, then merged, so that only one page image is in memory at once."""
    merged = PdfWriter()
    for n, img in enumerate(images):
        part = temp / f"part{n:03d}.pdf"
        img.save(part, resolution=dpi, quality=93)
        del img
        merged.append(str(part))
        part.unlink()
    merged.write(out)


def build(model: Model, lib: Library, size: tuple, art: Path, out_dir: Path, dpi: int = project.DEFAULT_DPI,
          inventory: bool = True, sub_builds: dict | None = None) -> list:
    """Write the booklet PDFs and page PNGs into out_dir; returns the page files in booklet order, one file per page
    (a multiple of 4, no blank pages: Booklet.to_four): the cover, the step and figure pages, any finished-model pages
    (their files are named pNN_finished.png), the inventory. inventory: end with the parts inventory pages (the last
    one is the back of the booklet). sub_builds: {name: "callout" | "figure" | "page"} (sub_build_modes)."""
    return build_with_steps(model, lib, size, art, out_dir, dpi, inventory, sub_builds)[0]


def build_with_steps(model: Model, lib: Library, size: tuple, art: Path, out_dir: Path, dpi: int = project.DEFAULT_DPI,
                     inventory: bool = True, sub_builds: dict | None = None, book: Booklet | None = None) -> tuple:
    """build(), plus the steps as [{"page", "step", "model"}] in Model.steps order: the booklet page each step is on
    and its printed number. book: an already made Booklet of the same model and size to use (its notes then say
    what to_four could not do with the content alone)."""
    out_dir = Path(out_dir)
    (out_dir / "pages").mkdir(parents=True, exist_ok=True)
    book = book or Booklet(model, lib, size[0], size[1], dpi, sub_builds)
    lay = book.lay
    book.to_four(inventory)
    n_steps = len(book.pages())
    total = book.count(inventory) + book.finished
    kinds = ["p"] * (1 + n_steps) + ["finished"] * book.finished + ["p"] * (total - 1 - n_steps - book.finished)
    images = itertools.chain([lay.cover(art)], book.content_pages(2, total), book.finished_pages(2 + n_steps, total),
                             book.inventory_pages(2 + n_steps + book.finished, total) if inventory else [])
    pages_dir = out_dir / "pages"
    pages = []
    for old in [*pages_dir.glob("p[0-9][0-9]*.png"), pages_dir / "blank.png", pages_dir / "back.png"]:
        old.unlink(missing_ok=True)                     # a shorter booklet than last time leaves no stale pages
    for img, kind in zip(images, kinds, strict=True):
        pages.append(pages_dir / (f"p{len(pages) + 1:02d}.png" if kind == "p" else f"p{len(pages) + 1:02d}_{kind}.png"))
        img.save(pages[-1])
    save_pdf((open_own(f).convert("RGB") for f in pages), out_dir / "instructions.pdf", dpi, out_dir)
    sheet = pick_sheet(lay.w, lay.h)
    save_pdf((spread(pages[a - 1], pages[b - 1], lay, sheet) for a, b in imposition(len(pages))),
             out_dir / "instructions_imposed.pdf", dpi, out_dir)
    page_of, number = book.page_of_steps(2), book.numbers()
    steps = [{"page": page_of[i], "step": number[i], "model": None} for i in range(len(book.steps))]
    return pages, steps


def booklet_style(data: dict) -> dict:
    """Booklet colours from project.json theme: the progress bar in theme.accent, else theme.band, else green; the
    page background from theme.booklet_pages ["#top", "#bottom"] when set, else light blue."""
    project.box_colours(data)
    theme = data.get("theme") or {}
    style = {}
    bar = theme.get("accent") or theme.get("band")
    if bar:
        style["bar"] = hex_rgb(bar)
    pages = theme.get("booklet_pages")
    if pages is not None:
        if not (isinstance(pages, list) and len(pages) == 2 and all(isinstance(c, str) and project.HEX_COLOUR.fullmatch(c)
                                                                    for c in pages)):
            raise SystemExit(f'project.json key theme.booklet_pages must be two hex codes (top and bottom of the page '
                             f'background) such as ["#dcecf7", "#b0d1ea"], got {pages!r}.')
        style["page"] = tuple(hex_rgb(c) for c in pages)
    return style


def with_step_models(project_dir: Path, model_path: Path, lib: Library, steps: list) -> list:
    """The tutorial steps with "model": {"file", "index"} of each step's packed 3D model (steps are in step order).
    If packing fails, a warning, and the steps keep "model": None so the pages still reach the studio."""
    root = project_dir.resolve()
    try:
        paths = pack_steps(model_path, lib, models_dir(project_dir))
        return [{**step, "model": {"file": path.resolve().relative_to(root).as_posix(),
                                   "index": path.with_suffix(".index.json").resolve().relative_to(root).as_posix()}}
                for step, path in zip(steps, paths, strict=True)]
    except (OSError, ValueError) as reason:
        print(f"Warning: the steps were not packed for the studio's 3D view ({reason}).", file=sys.stderr)
        return steps


def web_pages(project_dir: Path, files: list) -> list:
    """The studio's tutorial pages: [{"file", "thumb", "screen"}], paths relative to the project. The print pages are
    far too big for a browser, so the studio gets web_copies of them in PROJECT/studio/pages/ (copies no page uses any
    more are removed)."""
    return web_copies(project_dir, files, "pages")


def print_entry(project_dir: Path, path: Path, pages: int, page_mm: tuple, trim: tuple, dpi: int, sheets: list,
                images: list, crop: list | None) -> dict:
    """The studio manifest entry of a booklet PDF; trim = x0, y0, x1, y1 on its page. All pages share one format.
    sheets: the booklet page numbers on each PDF page, in print order ([[n]] per page, or [left, right] per imposed
    sheet side); images: the studio's web copies of the booklet pages (web_pages), for the Print tab to lay out;
    crop: [start, end, edge gap] of the crop marks in mm from the trim corner (see mark), or None for a PDF without
    crop marks."""
    trim_mm = list(trim)
    return {"file": path.relative_to(project_dir).as_posix(), "kind": "booklet", "pages": pages, "page_mm": list(page_mm),
            "trim_mm": trim_mm,
            "pieces": [{"name": "pages", "page_mm": list(page_mm), "trim_mm": trim_mm,
                        "cut_mm": [trim[2] - trim[0], trim[3] - trim[1]]}],
            "bleed_mm": BLEED, "crop_mm": crop, "sheets": [list(s) for s in sheets],
            "images": [{"thumb": i["thumb"], "screen": i["screen"]} for i in images], "dpi": dpi,
            "bytes": path.stat().st_size, "mtime": studio_data.file_time(path), "previews": []}


def inventory_setting(data: dict, flag: bool | None) -> bool:
    """Whether the booklet ends with the inventory pages: --inventory / --no-inventory (flag) wins, else project.json
    inventory_pages (true or false), else yes."""
    value = data.get("inventory_pages", True)
    if not isinstance(value, bool):
        raise SystemExit(f"project.json key inventory_pages must be true or false, got {value!r}.")
    return value if flag is None else flag


def main(argv: list = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    ap.add_argument("--dpi", type=int, default=None, help="print resolution; default project.json print_dpi; 150 for drafts")
    ap.add_argument("--inventory", action=argparse.BooleanOptionalAction, default=None,
                    help="end with the parts inventory pages (default: project.json inventory_pages, else yes)")
    ap.add_argument("--a4", action="store_true", help="also write the booklet two-up on A4 for an office printer")
    args = ap.parse_args(argv)
    data = project.load(args.project)
    inventory = inventory_setting(data, args.inventory)
    size = data.get("booklet") or dict(zip("wh", booklet_size(data["box"]["w"], data["box"]["h"])))
    lib = library(args.project)
    dpi = args.dpi or project.print_dpi(data)
    out = args.project / "print"
    model = Model.load(args.project / data["model"])
    book = Booklet(model, lib, size["w"], size["h"], dpi, data.get("sub_builds"), booklet_style(data),
                   element_ids(args.project))
    files, steps = build_with_steps(model, lib, (size["w"], size["h"]), args.project / "art" / "front.png", out, dpi,
                                    inventory, book=book)
    print(f"Booklet of {len(files)} pages written to {out}" + ("" if inventory else ", without inventory pages") + ".")
    for note in book.notes:
        print(note)
    print(f"Check the box still holds it: fit_check.py {args.project} --pages {len(files)}")
    subs = [name for name in dict.fromkeys(s["model"] for s in book.steps) if name != model.main]
    if subs:
        named = lambda mode: ", ".join(n for n in subs if book.modes[n] == mode) or "none"
        print(f"Sub-builds in a callout box: {named('callout')}; on figure pages: {named('figure')}; on pages "
              f'of their own: {named("page")} (change with project.json "sub_builds": {{"name.ldr": "callout" | '
              f'"figure" | "page"}}).')
    for figure, alts in book.alts.items():
        if alts:
            print(f"Alternative looks of {figure}: {', '.join(alts)}.")
    for name, a, b in twin_steps(book.steps):
        print(f"Check: steps {a} and {b} of {name} add the same parts side by side, like the two halves of a roof or "
              f"a pair of windows. Put them in one step (instructions.md, Writing good steps).")
    print("Binding by hand, nesting order (outermost sheet first):\n  " + "\n  ".join(nesting(len(files))))
    w, h = size["w"], size["h"]
    if args.a4:
        (out / "a4").mkdir(exist_ok=True)
        made, scale = a4.booklet(files, imposition(len(files)), w, h, BLEED, out / "a4")
        print(f"a4/: the booklet two-up on A4 at {round(scale * 100)} % ({', '.join(f.name for f in made)}); print "
              f"booklet_A4_flip_test.pdf first")
    _, sheet_w, sheet_h = pick_sheet(w, h)
    web = []

    def publish_tutorial() -> None:
        web.extend(web_pages(args.project, files))
        studio_data.publish(args.project, "tutorial", {
            "pages": web, "steps": with_step_models(args.project, args.project / data["model"], lib, steps)})

    studio_data.try_publish(publish_tutorial)
    studio_data.try_publish(lambda: studio_data.publish_items(args.project, "print", "files", [
        print_entry(args.project, out / "instructions.pdf", len(files), (w + 2 * BLEED, h + 2 * BLEED),
                    (BLEED, BLEED, BLEED + w, BLEED + h), dpi, [[n] for n in range(1, len(files) + 1)], web, None),
        print_entry(args.project, out / "instructions_imposed.pdf", len(files) // 2, (sheet_w, sheet_h),
                    ((sheet_w - 2 * w) / 2, (sheet_h - h) / 2, (sheet_w + 2 * w) / 2, (sheet_h + h) / 2), dpi,
                    imposition(len(files)), web, [CROP_FROM, CROP_TO, CROP_EDGE])]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
