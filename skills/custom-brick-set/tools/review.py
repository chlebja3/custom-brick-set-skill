"""Review a model version before the user sees it: the model next to the scene photo, and close-ups of every place
where things meet. Pictures only; you look at them (reference/review.md).

    python review.py PROJECT photo-compare --photo photos/scene.jpg [--yaw Y --pitch P | --camera FILE] [--model FILE]
    python review.py PROJECT closeups [--yaw Y --pitch P | --camera FILE] [--model FILE]
    python review.py look IMAGE [--final] [--box-side SIDE --project PROJECT]

photo-compare and closeups use the built-in renderer (legoset/raster.py, no Blender) and write into PROJECT/renders/review/; the model is
the live one (project.json -> model) or FILE, relative to PROJECT.

photo-compare: the photo and the model seen from about the photo's viewpoint, side by side at the same height, with
thirds lines on both -> photo_<photo>_<model>.png. --yaw turns the camera around the model: 0 looks at its front
(where minifig faces look), positive moves the camera to the right as seen from the front, 90 looks from the right
side. --pitch is the height: 0 eye level, positive looks down. --camera takes both from a Blender camera file
(eye, at; rendering.md); the picture is flat (no perspective), so it never matches a photo exactly.

closeups: one row per place where things meet, each from three angles, the parts in question outlined in red ->
closeups_<model>.png: every figure's hands that hold or touch something, every figure's feet or seat, every animal,
and every small loose item (accessories and 1 x 1 sized parts, near ones grouped). Then the box view (the default
camera: renders/cam_hero.json, else cam_front.json, else yaw 30 pitch 25) with every head outlined and numbered ->
faces_<model>.png, and per figure how much of its head that camera sees and whether the face turns away.

look: plain measurements of any picture before the user sees it (a render, a box side, a lighting test): blown-out
highlights, crushed shadows, exposure and contrast, colour cast in grey and white areas, grain in flat areas (warns
only with --final: drafts are grainy), sharpness, how much of the frame the subject fills and whether it touches an
edge (from the alpha channel, else from a plain background), a grey studio background, a light fringe around a cut-out
subject, and leftover magenta placeholders. --box-side SIDE --project PROJECT also checks the side's proportions with
bleed and draws its trim and safe-area lines. Writes IMAGE_look.png next to the picture (the picture and its problem
areas: magenta = blown out, blue = crushed black, green = the subject's frame, red = an edge it touches); prints one
line per check, WARNING lines for what is clearly off, and exits with 1 when there is any. Your own eyes still decide
(reference/review.md, "Looks professional").
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps
from scipy import ndimage

import boxkit
from legoset import project, raster, torso
from legoset.ldraw import Library, library, parse_ref
from legoset.mpd import Model
from minifig_parts import CLIP, kind_of, matrix

FONTS = Path(__file__).resolve().parent.parent / "fonts"
HEIGHT = 900                    # px: height of both pictures in photo-compare
TILE = 300                      # px: one close-up picture
LABEL_W = 320                   # px: the text column of the close-up sheet
BAND = 44                       # px: label band above the pictures
GAP = 16
FIGURE_KINDS = ("hair", "head", "headwear", "legs")
SEAT_OF = {"head": (0, -24, 0), "hair": (0, -24, 0), "headwear": (0, -24, 0), "legs": (0, 32, 0)}
SEAT_FIT = 10.0                 # LDU between a body part's origin and its place on the torso
NEAR = 8.0                      # LDU: a part this close to a hand's clip is held by or touches that hand
SMALL = 24.0                    # LDU: a loose part no larger than this (a 1 x 1 element, a cup) gets a close-up
CLUSTER = 30.0                  # LDU: small items this close together share one close-up
MAX_SPOTS = 40
ANGLES = ((-35, 20), (90, 0), (0, 70))      # (yaw added to the spot's own front, pitch): front left, low side, top
FACE_SEEN = 0.8                 # share of a head's outline the box camera must see before it counts as visible
BOX_CAMERAS = ("renders/cam_hero.json", "renders/cam_front.json")
DEFAULT_VIEW = (30.0, 25.0)

# look: limits for what is "clearly off"; brightness is 0-255 (Rec. 709 luma of the sRGB values)
CLIP_LEVEL = 250                # two channels at least this bright: the highlight has no detail left (blown out)
CRUSH_LEVEL = 6                 # brightness at most this: crushed black
CLIPPED_WARN = 0.01             # share of the subject blown out
CRUSHED_WARN = 0.10
DARK_MEAN, BRIGHT_MEAN = 50, 205    # the subject's mean brightness outside these looks under- or over-exposed
FLAT_STD = 20                   # brightness spread below this looks flat and washed out
NEUTRAL_CHROMA = 15             # Lab chroma below this is a grey or white area (perhaps tinted), where a cast shows
NEUTRAL_MIN = 0.02              # share of the subject that must be neutral to judge a cast
CAST_WARN = 6.0                 # mean Lab a/b of the neutral areas beyond this is a colour cast
NOISE_WARN = 2.5                # grain: brightness spread of the finest detail in flat areas (finals only)
SHARP_WARN = 1.4                # sharpness: edge steepness before / after a slight blur; a soft picture barely changes
EDGE_STEP = 4.0                 # brightness change per pixel (after the slight blur) that counts as an edge
FILL_WARN = 0.25                # the subject's frame below this share of the picture: small in the frame
EDGE_TOUCH = 0.02               # subject along more than this share of an edge: it touches (is cut off at) that edge
BG_DIFF = 30                    # colour distance from a plain background that counts as subject
PLAIN_BG = 0.6                  # share of the border that must be the background colour for a plain background
GREY_VOID_CHROMA = 6            # a plain background this colourless and of middle brightness is a grey studio void
HALO_WARN = 40                  # a cut-out's soft edge this much brighter than the subject: a light fringe (halo)
MAGENTA_WARN = 0.0005           # share of pure magenta pixels: a placeholder left in
SIDE_RATIO = 0.02               # a box side's proportions may differ this much from the box's
LOOK_HEIGHT = 640               # px: height of the pictures on the contact image
SIDES = ("front", "back", "left", "right", "top", "bottom")


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / ("LiberationSans-Bold.ttf" if bold else "LiberationSans-Regular.ttf")), size)


def camera_angles(path: Path) -> tuple:
    """(yaw, pitch) in degrees of a Blender camera file (eye, at) for the flat renderer's view()."""
    cam = json.loads(Path(path).read_text(encoding="utf-8"))
    d = np.array(cam["at"], float) - np.array(cam["eye"], float)
    d = d / np.linalg.norm(d)
    return float(np.degrees(np.arctan2(-d[0], d[2]))), float(np.degrees(np.arcsin(d[1])))


def view_words(yaw: float, pitch: float) -> str:
    """Plain words for a view: 'from the front right, a little from above'."""
    a = (yaw + 180) % 360 - 180
    side = "right" if a > 0 else "left"
    if abs(a) < 20:
        where = "from the front"
    elif abs(a) < 70:
        where = f"from the front {side}"
    elif abs(a) <= 110:
        where = f"from the {side} side"
    elif abs(a) < 160:
        where = f"from the back {side}"
    else:
        where = "from the back"
    height = ("at eye level" if pitch < 10 else "a little from above" if pitch < 35 else
              "from above" if pitch < 65 else "from the top")
    return f"{where}, {height}"


def model_path(project_dir: Path, model: str | None) -> Path:
    return Path(project_dir) / (model or project.load(project_dir)["model"])


def on_white(img: Image.Image) -> Image.Image:
    out = Image.new("RGB", img.size, "white")
    out.paste(img, (0, 0), img)
    return out


def to_height(img: Image.Image, height: int) -> Image.Image:
    return img.resize((max(1, round(img.width * height / img.height)), height), Image.LANCZOS)


def thirds(img: Image.Image) -> None:
    draw = ImageDraw.Draw(img)
    for k in (1, 2):
        x, y = img.width * k // 3, img.height * k // 3
        draw.line([(x, 0), (x, img.height)], fill=(170, 170, 170), width=1)
        draw.line([(0, y), (img.width, y)], fill=(170, 170, 170), width=1)


def render_view(parts: list, lib: Library, yaw: float, pitch: float, height: int) -> Image.Image:
    """The parts from (yaw, pitch) on white, the model's height scaled to about `height` pixels."""
    x0, y0, x1, y1 = raster.bounds(parts, lib, yaw, pitch)
    px_ldu = height / max(y1 - y0, (x1 - x0) / 3, 1.0)
    img, _ = raster.render(parts, lib, yaw, pitch, px_ldu=px_ldu)
    return on_white(img)


def photo_compare(project_dir: Path, lib: Library, model: Path, photo: Path, yaw: float, pitch: float,
                  out_dir: Path) -> Path:
    """The photo and the model from (yaw, pitch) side by side at one height; returns the file written."""
    parts = [p[:3] for p in Model.load(model).placements(lib)]
    shot = ImageOps.exif_transpose(Image.open(photo)).convert("RGB")
    height = min(HEIGHT, shot.height)
    left, right = to_height(shot, height), to_height(render_view(parts, lib, yaw, pitch, height), height)
    thirds(left)
    thirds(right)
    sheet = Image.new("RGB", (left.width + right.width + 3 * GAP, height + BAND + GAP), "white")
    sheet.paste(left, (GAP, BAND))
    sheet.paste(right, (2 * GAP + left.width, BAND))
    draw = ImageDraw.Draw(sheet)
    f = font(20, bold=True)
    draw.text((GAP, BAND // 2), f"Photo: {photo.name}", fill="black", font=f, anchor="lm")
    draw.text((2 * GAP + left.width, BAND // 2),
              f"Model {model.stem}: {view_words(yaw, pitch)} (yaw {yaw:g}, pitch {pitch:g})",
              fill="black", font=f, anchor="lm")
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"photo_{photo.stem}_{model.stem}.png"
    sheet.save(out)
    return out


def world_box(lib: Library, part: str, m: np.ndarray) -> np.ndarray:
    """[[min], [max]] of the part's bounding box corners placed by m."""
    b = lib.bbox(part)
    corners = np.array([[x, y, z, 1.0] for x in b[:, 0] for y in b[:, 1] for z in b[:, 2]]) @ m.T
    return np.stack([corners[:, :3].min(0), corners[:, :3].max(0)])


def distance_to(lib: Library, part: str, m: np.ndarray, point: np.ndarray) -> float:
    """LDU from a world point to the part's own bounding box (0 inside it)."""
    local = (np.linalg.inv(m) @ np.r_[point, 1.0])[:3]
    b = lib.bbox(part)
    return float(np.linalg.norm(np.maximum(0, np.maximum(b[0] - local, local - b[1]))))


def facing_yaw(m: np.ndarray) -> float:
    """The yaw that looks at the front of a part placed by m (a minifig looks toward its -z)."""
    f = m[:3, :3] @ np.array([0.0, 0.0, -1.0])
    return float(np.degrees(np.arctan2(f[0], -f[2])))


def clean_title(lib: Library, part: str) -> str:
    """The part's title without the =_~ marks and "(Obsolete)", following "~Moved to" stubs to the part they name."""
    title = " ".join(lib.title(part).split())
    if title.startswith("~Moved to"):
        ref = next((raw.split() for raw in lib.lines(part) if raw.split()[:1] == ["1"]), None)
        if ref:
            return clean_title(lib, parse_ref(ref)[2])
    return " ".join(title.lstrip("=_~ ").replace("(Obsolete)", "").split())


def part_kind(lib: Library, part: str) -> str:
    """minifig_parts.kind_of for the part, also for aliases and moved or obsolete parts (73200b, 970c00)."""
    return kind_of(clean_title(lib, part), lib.category(part))


def name_of(lib: Library, part: str, colour: str) -> str:
    return f"{clean_title(lib, part)} ({lib.colours().get(colour, {}).get('name', colour).replace('_', ' ')})"


def on_top_free(boxes: np.ndarray, i: int) -> bool:
    """Whether no part's bounding box (boxes: n x 2 x 3, world) reaches just above the middle of part i's top: it is
    the top of its stack (a flower, a cup on a table), not a brick inside a build."""
    above = np.array([(boxes[i][0][0] + boxes[i][1][0]) / 2, boxes[i][0][1] - 2, (boxes[i][0][2] + boxes[i][1][2]) / 2])
    inside = ((boxes[:, 0] - 1 <= above) & (above <= boxes[:, 1] + 1)).all(1)
    inside[i] = False
    return not inside.any()


def figures(lib: Library, placed: list) -> list:
    """[{"name", "torso", "members", "hands": {"right": i, "left": i}, "head": i or None, "legs": i or None}], one
    per minifig torso. Arms and hands belong to the torso they sit on (torso.py); hair, head, headwear and legs to the
    torso whose place for them is nearest (within SEAT_FIT)."""
    items = [(part, m, path) for part, _, m, path in placed]
    owner = torso.attach(lib, items)
    torsos = [i for i, (part, _, _, _) in enumerate(placed) if torso.kind(lib, part) == "torso"]
    out, names = [], {}
    for t in torsos:
        path = placed[t][3]
        label = path[-1] if len(path) > 1 else "main model"
        names[label] = names.get(label, 0) + 1
        out.append({"name": label, "n": names[label], "torso": t, "members": [t], "hands": {}, "head": None,
                    "legs": None})
    by_torso = {f["torso"]: f for f in out}
    for i, t in owner.items():
        if t not in by_torso:
            continue
        fig = by_torso[t]
        fig["members"].append(i)
        if torso.kind(lib, placed[i][0]) == "hand":
            side = "right" if (np.linalg.inv(placed[t][2]) @ placed[i][2])[0, 3] < 0 else "left"
            fig["hands"][side] = i
    for i, (part, _, m, _) in enumerate(placed):
        k = part_kind(lib, part)
        if k not in FIGURE_KINDS or not torsos:
            continue
        d, t = min((np.linalg.norm((np.linalg.inv(placed[t][2]) @ m)[:3, 3] - SEAT_OF[k]), t) for t in torsos)
        if d <= SEAT_FIT:
            fig = by_torso[t]
            fig["members"].append(i)
            if k in ("head", "legs"):
                fig[k] = i
    for fig in out:
        if names[fig["name"]] == 1:
            fig["n"] = 0
    return out


def where_words(path: tuple, centre: np.ndarray) -> str:
    """'in bench.ldr at x -80, z 120': the submodel and the place in the whole model, so copies can be told apart."""
    name = path[-1] if len(path) > 1 else "the main model"
    return f"in {name} at x {centre[0]:.0f}, z {centre[2]:.0f}"


def figure_label(fig: dict) -> str:
    return fig["name"] + (f" #{fig['n']}" if fig["n"] else "")


def spots(lib: Library, placed: list, figs: list) -> list:
    """Places to look at closely: [{"title", "centre", "radius", "parts" (outlined), "yaw" (its front), "lines"}]."""
    members = {i for f in figs for i in f["members"]}
    out, held = [], set()
    for fig in figs:
        t = fig["torso"]
        front = facing_yaw(placed[t][2])
        for side in ("right", "left"):
            if side not in fig["hands"]:
                continue
            h = fig["hands"][side]
            clip = (placed[h][2] @ matrix(*CLIP))[:3, 3]
            near = [i for i, (part, _, m, _) in enumerate(placed)
                    if i not in members and distance_to(lib, part, m, clip) <= NEAR]
            if not near:
                continue
            held.update(near)
            out.append({"title": f"{figure_label(fig)}: {side} hand", "centre": clip, "radius": 34.0,
                        "parts": [h] + near, "yaw": front,
                        "lines": ["near the hand:"] + [name_of(lib, placed[i][0], placed[i][1]) for i in near]})
        if fig["legs"] is not None:
            box = world_box(lib, placed[fig["legs"]][0], placed[fig["legs"]][2])
            bottom = np.array([(box[0][0] + box[1][0]) / 2, box[1][1], (box[0][2] + box[1][2]) / 2])
            under = [i for i, (part, _, m, _) in enumerate(placed) if i not in members
                     and distance_to(lib, part, m, bottom + (0, 2, 0)) <= 2]
            out.append({"title": f"{figure_label(fig)}: feet or seat", "centre": bottom - (0, 10, 0), "radius": 36.0,
                        "parts": [fig["legs"]], "yaw": front,
                        "lines": ["on: " + ", ".join(sorted({name_of(lib, placed[i][0], placed[i][1]) for i in under}))
                                  if under else "on: nothing found right under the legs"]})
    loose = []
    boxes = np.array([world_box(lib, part, m) for part, _, m, _ in placed])
    for i, (part, colour, m, _) in enumerate(placed):
        if i in members:
            continue
        k = part_kind(lib, part)
        box = boxes[i]
        if k == "animal":                       # an animal gets its own row, also when it touches a hand
            centre = (box[0] + box[1]) / 2
            out.append({"title": f"Animal: {name_of(lib, part, colour)}", "centre": centre,
                        "radius": max(30.0, float(np.max(box[1] - box[0])) / 2 + 16), "parts": [i],
                        "yaw": facing_yaw(m), "lines": [where_words(placed[i][3], centre)]})
        elif i not in held and (k == "accessory" or (float(np.max(box[1] - box[0])) <= SMALL
                                                     and on_top_free(boxes, i))):
            loose.append((i, (box[0] + box[1]) / 2))
    groups = []
    for i, centre in loose:
        for g in groups:
            if min(np.linalg.norm(centre - c) for _, c in g) <= CLUSTER:
                g.append((i, centre))
                break
        else:
            groups.append([(i, centre)])
    for g in groups:
        pts = np.array([c for _, c in g])
        lo, hi = pts.min(0), pts.max(0)
        names = sorted({name_of(lib, placed[i][0], placed[i][1]) for i, _ in g})
        out.append({"title": f"Small item{'s' if len(g) > 1 else ''} {where_words(placed[g[0][0]][3], (lo + hi) / 2)}",
                    "centre": (lo + hi) / 2, "radius": max(26.0, float(np.max(hi - lo)) / 2 + 20),
                    "parts": [i for i, _ in g], "yaw": 0.0,
                    "lines": names[:4] + ([f"and {len(names) - 4} more"] if len(names) > 4 else [])})
    return out


def closeup(lib: Library, placed: list, spot: dict, yaw: float, pitch: float) -> Image.Image:
    """The spot from (yaw, pitch): only the parts near it (so far-away walls do not hide it), its parts outlined."""
    c, r = spot["centre"], spot["radius"]
    keep = [i for i, (part, _, m, _) in enumerate(placed) if distance_to(lib, part, m, c) <= 2.5 * r]
    parts = [placed[i][:3] for i in keep]
    new = {keep.index(i) for i in spot["parts"] if i in keep}
    p = raster.view(yaw, pitch) @ c
    box = np.array([p[0] - r, p[1] - r, p[0] + r, p[1] + r])
    img, _ = raster.render(parts, lib, yaw, pitch, px_ldu=TILE / (2 * r), new=new, highlight=True, box=box,
                           hi_px=3)
    return on_white(img).resize((TILE, TILE), Image.LANCZOS)


def wrap(text: str, f: ImageFont.FreeTypeFont, width: int) -> list:
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if f.getlength(trial) <= width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    return lines + [cur] if cur else lines


def contact_sheet(lib: Library, placed: list, places: list, out: Path) -> Path:
    row_h = TILE + GAP
    sheet = Image.new("RGB", (LABEL_W + len(ANGLES) * (TILE + GAP) + GAP, BAND + row_h * max(1, len(places))), "white")
    draw = ImageDraw.Draw(sheet)
    bold, small = font(18, bold=True), font(15)
    for k, (dyaw, pitch) in enumerate(ANGLES):
        words = view_words(dyaw, pitch).replace("from the ", "").replace(", ", " / ")
        draw.text((LABEL_W + k * (TILE + GAP) + TILE // 2, BAND // 2), words, fill="black", font=bold, anchor="mm")
    if not places:
        draw.text((GAP, BAND + 20), "Nothing to look at closely: no figures, animals or small items.", fill="black",
                  font=bold)
    for n, spot in enumerate(places):
        y = BAND + n * row_h
        text_y = y + 8
        for line in wrap(spot["title"], bold, LABEL_W - 2 * GAP):
            draw.text((GAP, text_y), line, fill="black", font=bold)
            text_y += 22
        for raw in spot["lines"]:
            for line in wrap(raw, small, LABEL_W - 2 * GAP):
                draw.text((GAP, text_y), line, fill=(60, 60, 60), font=small)
                text_y += 19
        for k, (dyaw, pitch) in enumerate(ANGLES):
            tile = closeup(lib, placed, spot, spot["yaw"] + dyaw, pitch)
            x = LABEL_W + k * (TILE + GAP)
            sheet.paste(tile, (x, y))
            draw.rectangle([x, y, x + TILE - 1, y + TILE - 1], outline=(200, 200, 200))
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    return out


def faces(lib: Library, placed: list, figs: list, yaw: float, pitch: float, out: Path) -> tuple:
    """The box view with every head outlined and numbered; (file, [(figure label, share seen, facing)]): the share
    of the head that the figure on its own would show which the whole scene still shows, and the cosine between the
    face's direction and the way back to the camera."""
    parts = [p[:3] for p in placed]
    heads = [f["head"] for f in figs if f["head"] is not None]
    box = raster.bounds(parts, lib, yaw, pitch)
    px_ldu = HEIGHT / max(box[3] - box[1], (box[2] - box[0]) / 2, 1.0)
    seen = []
    img, box = raster.render(parts, lib, yaw, pitch, px_ldu=px_ldu, new=set(heads), highlight=True, box=box,
                             part_map=seen)
    pad = (raster.STYLE["hi_px"] + raster.STYLE["line_px"] + 3) / px_ldu
    img = on_white(img)
    draw = ImageDraw.Draw(img)
    v = raster.view(yaw, pitch)
    camera = np.linalg.inv(v) @ np.array([0.0, 0.0, 1.0])            # the direction the camera looks in
    report = []
    for n, fig in enumerate(figs, 1):
        if fig["head"] is None:
            report.append((figure_label(fig), None, None))
            continue
        h = fig["head"]
        alone = []                                  # the figure on its own: its hair and hat may hide the head too
        raster.render([parts[i] for i in fig["members"]], lib, yaw, pitch, px_ldu=px_ldu, box=box, part_map=alone)
        total = int((alone[0] == fig["members"].index(h)).sum())
        share = float((seen[0] == h).sum()) / total if total else 0.0
        towards = float(placed[fig["torso"]][2][:3, :3] @ np.array([0.0, 0.0, -1.0]) @ -camera)
        report.append((figure_label(fig), share, towards))
        p = v @ (parts[h][2] @ np.array([0.0, 12.0, 0.0, 1.0]))[:3]
        x, y = (p[0] - box[0] + pad) * px_ldu, (p[1] - box[1] + pad) * px_ldu
        draw.rectangle([x + 18, y - 34, x + 46, y - 8], fill="white", outline=(200, 0, 0))
        draw.text((x + 32, y - 21), str(n), fill=(200, 0, 0), font=font(18, bold=True), anchor="mm")
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    return out, report


def lab(rgb: np.ndarray) -> np.ndarray:
    """sRGB values 0-255 (..., 3) as CIE Lab (D65): L 0-100, a green-/red+, b blue-/yellow+."""
    c = rgb / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    xyz = c @ np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]]).T
    xyz = xyz / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def subject_mask(img: Image.Image) -> tuple:
    """(mask, how, background colour): the subject from the alpha channel, else the pixels that differ from a plain
    background (the border's median colour); mask None when the background is not plain (a full scene)."""
    if img.mode in ("RGBA", "LA", "PA") or "transparency" in img.info:
        alpha = np.asarray(img.convert("RGBA"))[..., 3]
        if alpha.min() < 250:
            return alpha > 127, "alpha channel", None
    rgb = np.asarray(img.convert("RGB")).astype(float)
    border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    bg = np.median(border, 0)
    if (np.linalg.norm(border - bg, axis=1) < BG_DIFF).mean() < PLAIN_BG:
        return None, "no plain background", None
    return np.linalg.norm(rgb - bg, axis=2) >= BG_DIFF, "plain background", bg


def shrink(mask: np.ndarray, px: int) -> np.ndarray:
    """The mask with `px` pixels taken off its edge (so edge pixels do not count as flat areas or detail)."""
    return ndimage.binary_erosion(mask, iterations=px)


def blurred(lum: np.ndarray, radius: float) -> np.ndarray:
    return ndimage.gaussian_filter(lum, radius)


def cast_words(a: float, b: float) -> str:
    words = []
    if abs(b) >= abs(a) / 2:
        words.append("yellow/warm" if b > 0 else "blue/cool")
    if abs(a) >= abs(b) / 2:
        words.append("magenta" if a > 0 else "green")
    return " and ".join(words)


def look(path: Path, final: bool = False, side: str | None = None, project_data: dict | None = None) -> dict:
    """Measure a picture: {"lines": [text], "warnings": [text], "clipped", "crushed", "magenta": masks, "bbox",
    "edges": [touched edge names], "safe": (trim, safe) boxes in px or None, "picture": the RGB picture}."""
    img = ImageOps.exif_transpose(Image.open(path))
    img.load()
    rgb = np.asarray(img.convert("RGB")).astype(float)
    lum = rgb @ np.array([0.2126, 0.7152, 0.0722])
    h, w = lum.shape
    lines, warnings = [], []

    def check(text: str, warning: str | None = None) -> None:
        lines.append(text)
        if warning:
            warnings.append(warning)

    if side:
        mask, how, bg = None, "box side", None
    else:
        mask, how, bg = subject_mask(img)
    area = mask if mask is not None and mask.any() else np.ones(lum.shape, bool)
    picture = on_white(img.convert("RGBA")) if how == "alpha channel" else img.convert("RGB")
    out = {"lines": lines, "warnings": warnings, "bbox": None, "edges": [], "safe": None, "picture": picture}
    where = "the whole picture" if area.all() else "the subject"
    check(f"Picture: {w} x {h} px; measured on {where} ({how}).")

    magenta = (rgb[..., 0] > 235) & (rgb[..., 1] < 30) & (rgb[..., 2] > 235)
    clipped = ((rgb >= CLIP_LEVEL).sum(-1) >= 2) & area & ~magenta
    crushed = (lum <= CRUSH_LEVEL) & area
    out["clipped"], out["crushed"] = clipped, crushed
    share = clipped.sum() / area.sum()
    check(f"Blown-out highlights: {share:.1%} of {where} (limit {CLIPPED_WARN:.0%}).",
          None if side or share <= CLIPPED_WARN else
          f"{share:.0%} of {where} is blown out (pure white, no detail): too shiny or too bright. Lower the light or "
          f"the exposure, or make the plastic less glossy.")
    share = crushed.sum() / area.sum()
    check(f"Crushed shadows: {share:.1%} of {where} (limit {CRUSHED_WARN:.0%}).",
          None if side or share <= CRUSHED_WARN else
          f"{share:.0%} of {where} is crushed to black: shadows without detail. Add fill light or raise the exposure.")

    mean, spread = float(lum[area].mean()), float(lum[area].std())
    words = "dark" if mean < DARK_MEAN else "very bright" if mean > BRIGHT_MEAN else "fine"
    check(f"Exposure: mean brightness {mean:.0f} of 255 ({words}); contrast {spread:.0f} "
          f"({'flat' if spread < FLAT_STD else 'fine'}).",
          None if side else
          f"The picture looks {'too dark' if mean < DARK_MEAN else 'too bright'} (mean brightness {mean:.0f} of 255)."
          if words != "fine" else
          f"The picture looks flat and washed out (contrast {spread:.0f}): more contrast between light and shadow."
          if spread < FLAT_STD else None)

    colours = lab(rgb[area])
    neutral = (np.hypot(colours[:, 1], colours[:, 2]) < NEUTRAL_CHROMA) & (colours[:, 0] > 15) & (colours[:, 0] < 97)
    if neutral.mean() >= NEUTRAL_MIN:
        a, b = float(np.median(colours[neutral, 1])), float(np.median(colours[neutral, 2]))
        cast = float(np.hypot(a, b))
        check(f"Colour cast in grey and white areas: {cast:.1f} (Lab a {a:+.1f}, b {b:+.1f}; limit {CAST_WARN:g}).",
              f"Grey and white areas look {cast_words(a, b)} (cast {cast:.1f}): the colours are not true to the parts. "
              f"Use neutral (white) light." if cast > CAST_WARN else None)
    else:
        check("Colour cast: not measured (hardly any grey or white areas).")

    inner = shrink(area, 3) if not area.all() else area
    lum_soft = blurred(lum, 2)
    gy, gx = np.gradient(lum_soft)
    flat = inner & (np.hypot(gx, gy) < 1.0)
    if flat.sum() >= 500:
        noise = float((lum - lum_soft)[flat].std())
        check(f"Grain in flat areas: {noise:.1f} (limit {NOISE_WARN:g} for finals{'' if final else '; a draft may be grainy'}).",
              f"The picture is grainy (grain {noise:.1f}): render with more samples or turn on denoising."
              if final and noise > NOISE_WARN else None)
    else:
        check("Grain: not measured (no flat areas).")

    gy, gx = np.gradient(blurred(lum, 1.5))
    soft = np.hypot(gx, gy)
    edges = inner & (soft >= EDGE_STEP)
    if edges.sum() >= 50:
        gy, gx = np.gradient(lum)
        steepest = ndimage.maximum_filter(np.hypot(gx, gy), 7)[edges]      # each edge's steepest step, nearby
        ratio = float(np.median(steepest / ndimage.maximum_filter(soft, 7)[edges]))
        check(f"Sharpness: {ratio:.2f} (below {SHARP_WARN:g} looks soft).",
              None if side or ratio >= SHARP_WARN else
              f"The {where.split()[-1]} looks soft or blurry (sharpness {ratio:.2f}): check the focus and the size "
              f"(a small picture scaled up).")
    else:
        check("Sharpness: not measured (hardly any edges).")

    if not side:
        if mask is None:
            check("Subject size and edges: not measured (no alpha channel and no plain background).")
        elif not mask.any():
            check("Subject: none found.", "No subject found: the picture is empty or one flat colour.")
        else:
            ys, xs = np.nonzero(mask)
            x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
            out["bbox"] = (x0, y0, x1, y1)
            fill = (x1 - x0 + 1) * (y1 - y0 + 1) / (w * h)
            check(f"Subject fills {fill:.0%} of the frame (its outline {mask.mean():.0%}).",
                  f"The subject is small in the frame ({fill:.0%}): crop closer or move the camera in."
                  if fill < FILL_WARN else None)
            edges = {"top": mask[0], "bottom": mask[-1], "left": mask[:, 0], "right": mask[:, -1]}
            out["edges"] = [name for name, row in edges.items() if row.mean() > EDGE_TOUCH]
            check(f"Subject touches the edges: {', '.join(out['edges']) or 'none'}.",
                  f"The subject touches the {' and '.join(out['edges'])} edge{'s' if len(out['edges']) > 1 else ''}: "
                  f"something is cut off. Intended (a close-up), or move the camera back?" if out["edges"] else None)
        if bg is not None:
            bg_lab = lab(bg)
            if np.hypot(bg_lab[1], bg_lab[2]) < GREY_VOID_CHROMA and 20 < bg_lab[0] < 88:
                check(f"Background: plain grey (brightness {bg @ np.array([0.2126, 0.7152, 0.0722]):.0f}).",
                      "The background is a plain grey studio void: fine for a test you keep yourself, but show the "
                      "user the render on the real box background (or a transparent render pasted onto it).")
        if how == "alpha channel":
            alpha = np.asarray(img.convert("RGBA"))[..., 3]
            soft_edge = (alpha > 10) & (alpha < 245)
            body = shrink(mask, 2)
            if soft_edge.sum() >= 50 and body.any():
                fringe = float(lum[soft_edge].mean() - lum[body].mean())
                check(f"Cut-out edge: {fringe:+.0f} brightness against the subject (limit +{HALO_WARN}).",
                      f"A light fringe (halo) around the subject ({fringe:+.0f}): it will show as a seam on a darker "
                      f"background. Render with a transparent background instead of cutting it out."
                      if fringe > HALO_WARN else None)

    out["magenta"] = magenta
    if magenta.mean() > MAGENTA_WARN:
        check(f"Magenta placeholder: {magenta.mean():.2%} of the picture.",
              "A magenta placeholder is still in the picture: put in the real text or picture.")

    if side:
        trim_w, trim_h = boxkit.side_size(project_data, side)
        full_w, full_h = trim_w + 2 * boxkit.BLEED, trim_h + 2 * boxkit.BLEED
        ratio = (w / h) / (full_w / full_h)
        dpi = w / full_w * 25.4
        check(f"Box {side}: {trim_w:g} x {trim_h:g} mm plus {boxkit.BLEED:g} mm bleed; the picture's proportions "
              f"differ by {abs(ratio - 1):.1%}; {dpi:.0f} dpi.",
              f"The {side} picture does not have the proportions of the box's {side} with bleed "
              f"({full_w:g} x {full_h:g} mm): it will be stretched or cut." if abs(ratio - 1) > SIDE_RATIO else None)
        px = w / full_w
        b, s = boxkit.BLEED, boxkit.BLEED + boxkit.SAFE
        out["safe"] = ((b * px, b * px, w - b * px, h - b * px), (s * px, s * px, w - s * px, h - s * px))
        check("Text in the safe area and text contrast: not measured (the layout is in the side's script). Look at "
              "the contact image: no letters outside the cyan line, every text readable against its background.")
    return out


def look_sheet(result: dict, out: Path) -> Path:
    """The picture as it is and with its problem areas marked, side by side, under a list of the warnings."""
    picture = result["picture"]
    marked = np.asarray(picture).copy()
    marked[result["clipped"]] = (255, 0, 255)
    marked[result["crushed"]] = (0, 110, 255)
    marked = Image.fromarray(marked)
    draw = ImageDraw.Draw(marked)
    w, h = picture.size
    thick = max(2, round(max(w, h) / 250))
    if result["bbox"]:
        draw.rectangle(result["bbox"], outline=(0, 180, 0), width=thick)
    bars = {"top": [0, 0, w, 3 * thick], "bottom": [0, h - 3 * thick, w, h],
            "left": [0, 0, 3 * thick, h], "right": [w - 3 * thick, 0, w, h]}
    for name in result["edges"]:
        draw.rectangle(bars[name], fill=(230, 0, 0))
    if result["safe"]:
        trim, safe = result["safe"]
        draw.rectangle(trim, outline=(230, 0, 0), width=thick)
        draw.rectangle(safe, outline=(0, 200, 230), width=thick)
    left, right = to_height(picture, LOOK_HEIGHT), to_height(marked, LOOK_HEIGHT)
    bold, small = font(18, bold=True), font(15)
    width = left.width + right.width + 3 * GAP
    texts = (result["warnings"] or ["Nothing measurable looks off. Still look at it yourself."]) + [
        "Right: magenta = blown out, blue = crushed black, green = the subject's frame, red = an edge it touches"
        + (" / the trim line, cyan = the safe area for text" if result["safe"] else "") + "."]
    rows = [line for text in texts for line in wrap(text, small, width - 2 * GAP)]
    top = BAND + 19 * len(rows) + GAP
    sheet = Image.new("RGB", (width, top + LOOK_HEIGHT + GAP), "white")
    draw = ImageDraw.Draw(sheet)
    draw.text((GAP, BAND // 2), f"{len(result['warnings'])} warning{'' if len(result['warnings']) == 1 else 's'}",
              fill=(200, 0, 0) if result["warnings"] else (0, 140, 0), font=bold, anchor="lm")
    for n, line in enumerate(rows):
        draw.text((GAP, BAND + 19 * n), line, fill=(60, 60, 60), font=small)
    sheet.paste(left, (GAP, top))
    sheet.paste(right, (2 * GAP + left.width, top))
    sheet.save(out)
    return out


def run_look(path: Path, final: bool, side: str | None, project_dir: Path | None) -> list:
    """Measure the picture, print the checks and write IMAGE_look.png; returns the warnings."""
    result = look(path, final, side, project.load(project_dir) if side else None)
    for line in result["lines"]:
        print(line)
    for warning in result["warnings"]:
        print(f"WARNING: {warning}")
    print(look_sheet(result, path.with_name(f"{path.stem}_look.png")))
    if not result["warnings"]:
        print("Nothing measurable looks off. Now look at it yourself (reference/review.md, \"Looks professional\").")
    return result["warnings"]


def look_main(argv: list) -> None:
    ap = argparse.ArgumentParser(prog="review.py look", description="Measure whether a picture is good enough to show.")
    ap.add_argument("image", type=Path)
    ap.add_argument("--final", action="store_true", help="a final render: grain counts as a problem too")
    ap.add_argument("--box-side", choices=SIDES, help="the picture is this side of the box (needs --project)")
    ap.add_argument("--project", type=Path, help="the project folder (for --box-side)")
    args = ap.parse_args(argv)
    if args.box_side and not args.project:
        raise SystemExit("--box-side needs --project (the box size is in project.json).")
    if not args.image.is_file():
        raise SystemExit(f"No picture at {args.image}.")
    if run_look(args.image, args.final, args.box_side, args.project):
        raise SystemExit(1)


def box_view(project_dir: Path, args: argparse.Namespace) -> tuple:
    """(yaw, pitch, words) from --yaw/--pitch, --camera, or the project's box camera file."""
    if args.camera:
        return (*camera_angles(Path(project_dir) / args.camera), args.camera)
    if args.yaw is not None or args.pitch is not None:
        return (args.yaw or 0.0, args.pitch or 0.0, "--yaw/--pitch")
    for name in BOX_CAMERAS:
        if (Path(project_dir) / name).exists():
            return (*camera_angles(Path(project_dir) / name), name)
    return (*DEFAULT_VIEW, "the default view")


def run_closeups(project_dir: Path, lib: Library, model: Path, yaw: float, pitch: float, source: str) -> list:
    placed = Model.load(model).placements(lib)
    figs = figures(lib, placed)
    places = spots(lib, placed, figs)
    if len(places) > MAX_SPOTS:
        print(f"{len(places)} places found; the sheet shows the first {MAX_SPOTS} (figures and animals first).")
        places = places[:MAX_SPOTS]
    out_dir = Path(project_dir) / "renders" / "review"
    sheet = contact_sheet(lib, placed, places, out_dir / f"closeups_{model.stem}.png")
    face_file, report = faces(lib, placed, figs, yaw, pitch, out_dir / f"faces_{model.stem}.png")
    print(f"{len(places)} places to look at: " + "; ".join(s["title"] for s in places))
    print(f"Faces from the box camera ({source}: {view_words(yaw, pitch)}):")
    for n, (label, share, towards) in enumerate(report, 1):
        if share is None:
            print(f"  {n}. {label}: no head found")
            continue
        note = "visible" if share >= FACE_SEEN else "PARTLY HIDDEN: what covers it?"
        turn = "" if towards > 0.2 else ", FACE TURNED AWAY from the camera"
        print(f"  {n}. {label}: {share:.0%} of the head seen, {note}{turn}")
    return [sheet, face_file]


def main(argv: list = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["look"]:
        return look_main(argv[1:])
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
                                 usage="%(prog)s PROJECT {photo-compare,closeups} ...\n"
                                       "       %(prog)s look IMAGE [--final] [--box-side SIDE --project PROJECT] "
                                       "(see `%(prog)s look --help`)")
    ap.add_argument("project", type=Path)
    sub = ap.add_subparsers(dest="command", required=True)
    for name, text in (("photo-compare", "the photo and the model side by side"),
                       ("closeups", "close-ups of every place where things meet, and the faces from the box camera")):
        p = sub.add_parser(name, help=text)
        p.add_argument("--model", help="model file relative to PROJECT (default: project.json -> model)")
        p.add_argument("--yaw", type=float, help="degrees around the model: 0 front, positive = camera to the right")
        p.add_argument("--pitch", type=float, help="degrees: 0 eye level, positive = looking down")
        p.add_argument("--camera", help="take yaw and pitch from a camera file (eye, at), relative to PROJECT")
        if name == "photo-compare":
            p.add_argument("--photo", required=True, help="the scene photo, relative to PROJECT")
    args = ap.parse_args(argv)
    if args.camera and (args.yaw is not None or args.pitch is not None):
        raise SystemExit("Give either --camera or --yaw/--pitch, not both.")
    lib = library(args.project)
    model = model_path(args.project, args.model)
    yaw, pitch, source = box_view(args.project, args)
    if args.command == "photo-compare":
        if not (args.camera or args.yaw is not None or args.pitch is not None):
            raise SystemExit("Say where the photo was taken from: --yaw and --pitch (or --camera).")
        out = photo_compare(args.project, lib, model, args.project / args.photo, yaw, pitch,
                            args.project / "renders" / "review")
        print(out)
        print("Left and right must match as seen from the photo's camera. Go through notes/photo_checklist.md "
              "item by item.")
    else:
        for out in run_closeups(args.project, lib, model, yaw, pitch, source):
            print(out)
        print("Look at both pictures: build_check.py cannot see everything.")


if __name__ == "__main__":
    main()
