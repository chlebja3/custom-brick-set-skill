"""Product-photo style preview of the finished box: true perspective, studio light, soft floor shadow, front and back side by side.

    python box_preview.py PROJECT [--views "YAW,PITCH,DIST;YAW,PITCH,DIST"] [--with-logo]

Reads the art of PROJECT/art/ with the bleed trimmed and writes PROJECT/print/preview_3d.jpg. When the project has
a logo, the preview shows art/<side>_preview.png (the render with an empty logo slot) so that the logo never reaches
a preview by accident; --with-logo reads the final art/<side>.png instead, logo included.

A lid_base box is shown lying on its back, as it is opened: one shot looking down at the front (the lid top), with
the near walls and a darker seam line along the floor where the lid's rim meets the base."""
import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import boxkit
from legoset.images import open_own
from legoset.project import box_colours, box_style, load, print_dpi

SS = 2                                  # supersampling
CELL = (1150, 1000)                     # one view, final pixels
LIGHT = {"front": 1.0, "back": 1.0, "right": 0.80, "left": 0.80, "top": 1.08, "bottom": 0.92}
VISIBLE = ("front", "back", "right", "left", "top")     # standing box: the bottom is never seen (camera above)
LYING = ("front", "right", "left", "top", "bottom")     # lid_base, on its back: the back lies on the floor
VIEWS = "-18,6,2500;162,6,2500"
LYING_VIEW = (-20, 38, 2500)            # yaw, pitch, dist of the one lid_base shot
SEAM_MM = 0.6                           # the line along the floor where the lid's rim meets the base
SEAM = (45, 45, 52, 150)                # its colour and opacity
BLEED = boxkit.BLEED
TEXTURE_PX = 2800                       # longest side of a face texture kept in memory


def faces_of(box: dict) -> dict:
    """Image corners tl, tr, br, bl of every visible face in box coordinates (x right, y up, z towards the front), mm."""
    a, b, c = box["w"] / 2, box["h"] / 2, box["d"] / 2
    return {
        "front": [(-a, b, c), (a, b, c), (a, -b, c), (-a, -b, c)],
        "right": [(a, b, c), (a, b, -c), (a, -b, -c), (a, -b, c)],
        "back": [(a, b, -c), (-a, b, -c), (-a, -b, -c), (a, -b, -c)],
        "left": [(-a, b, -c), (-a, b, c), (-a, -b, c), (-a, -b, -c)],
        "top": [(-a, b, -c), (a, b, -c), (a, b, c), (-a, b, c)],
        "bottom": [(-a, -b, c), (a, -b, c), (a, -b, -c), (-a, -b, -c)],
    }


def on_its_back(points: list) -> list:
    """Lay the box on its back: the front faces up (box z -> y) and the box's top points away from the camera."""
    return [(x, z, -y) for x, y, z in points]


def seams(box: dict) -> dict:
    """Seam strip (SEAM_MM high, at the floor) on every lid wall of a box lying on its back, in box coordinates."""
    a, b, c = box["w"] / 2, box["h"] / 2, box["d"] / 2
    s = -c + SEAM_MM
    return {"right": [(a, b, s), (a, -b, s), (a, -b, -c), (a, b, -c)],
            "left": [(-a, -b, s), (-a, b, s), (-a, b, -c), (-a, -b, -c)],
            "top": [(a, b, s), (-a, b, s), (-a, b, -c), (a, b, -c)],
            "bottom": [(-a, -b, s), (a, -b, s), (a, -b, -c), (-a, -b, -c)]}


def camera(points: np.ndarray, yaw: float, pitch: float, dist: float) -> np.ndarray:
    """Turn the box by yaw and look from a camera raised to pitch degrees above the box centre, with the lens
    kept level and shifted (as in product photography), so vertical edges stay vertical; returns x, y, depth."""
    t = np.radians(yaw)
    ry = np.array([[np.cos(t), 0, np.sin(t)], [0, 1, 0], [-np.sin(t), 0, np.cos(t)]])
    q = points @ ry.T
    z = dist - q[:, 2]
    lift = dist * np.tan(np.radians(pitch))
    return np.stack([q[:, 0] / z, -(q[:, 1] - lift) / z, z], axis=1)


def homography(dst: np.ndarray, src: np.ndarray) -> list:
    """Coefficients PIL needs to map output pixels dst back to texture pixels src."""
    m, v = [], []
    for (x, y), (u, w) in zip(dst, src):
        m += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -w * x, -w * y]]
        v += [u, w]
    return list(np.linalg.solve(np.array(m), np.array(v)))


def gloss(img: Image.Image, strength: float) -> Image.Image:
    """Soft diagonal sheen like a laminated print."""
    w, h = img.size
    g = np.linspace(0, 1, w)[None, :] * 0.6 + np.linspace(0, 1, h)[:, None] * 0.4
    sheen = np.clip(1 - np.abs(g - 0.3) / 0.25, 0, 1) * strength
    arr = np.asarray(img).astype(float)
    arr = arr + (255 - arr) * sheen[..., None]
    return Image.fromarray(arr.astype(np.uint8))


def view(faces: dict, box: dict, yaw: float, pitch: float, dist: float, seam: bool = True) -> Image.Image:
    """One shot of the box. faces: trimmed texture per visible side, as seen from outside. A lid_base box lies on its
    back (the front up) and, with seam, gets the line where the lid's rim meets the base."""
    cw, ch = CELL[0] * SS, CELL[1] * SS
    lying = box_style({"box": box}) == "lid_base"
    geometry = {n: p for n, p in faces_of(box).items() if n in faces}
    if lying:
        geometry = {n: on_its_back(p) for n, p in geometry.items()}
    names = list(geometry)
    a, b, c = box["w"] / 2, box["h"] / 2, box["d"] / 2
    if lying:
        b, c = c, b             # half height and half depth as the box now lies
    proj = {n: camera(np.array(geometry[n], float), yaw, pitch, dist) for n in names}
    allp = np.concatenate([p[:, :2] for p in proj.values()])
    scale = 0.66 * min(cw, ch) / np.ptp(allp, axis=0).max()
    centre = (allp.max(axis=0) + allp.min(axis=0)) / 2
    off = np.array([cw / 2, ch * 0.44]) - centre * scale

    img = Image.new("RGB", (cw, ch))
    yy = np.linspace(0, 1, ch)[:, None, None]
    img.paste(Image.fromarray((np.array([252, 252, 251]) * (1 - yy) + np.array([226, 227, 230]) * yy).repeat(cw, 1).astype(np.uint8)))

    floor = camera(np.array([(-a, -b, c), (a, -b, c), (a, -b, -c), (-a, -b, -c)], float), yaw, pitch, dist)[:, :2] * scale + off
    for spread, alpha, grow in ((40, 60, 1.06), (6, 110, 1.0)):     # wide soft shadow, then tight contact shadow
        sh = Image.new("L", (cw, ch), 0)
        cen = floor.mean(axis=0)
        pts = (floor - cen) * np.array([grow, grow * 1.3]) + cen
        ImageDraw.Draw(sh).polygon([tuple(p) for p in pts], fill=alpha)
        sh = sh.filter(ImageFilter.GaussianBlur(spread * SS))
        img.paste(Image.new("RGB", (cw, ch), (60, 62, 70)), mask=sh)

    def visible(n: str) -> bool:
        p = proj[n]
        e1, e2 = p[1, :2] - p[0, :2], p[3, :2] - p[0, :2]
        return e1[0] * e2[1] - e1[1] * e2[0] > 0

    mirror = {n: camera(np.array([(x, -2 * b - y, z) for x, y, z in geometry[n]], float), yaw, pitch, dist) for n in names}
    for layer, shown in (("mirror", mirror), ("box", proj)):
        target = Image.new("RGB", (cw, ch)) if layer == "mirror" else img
        drawn = Image.new("L", (cw, ch), 0)
        up = "front" if lying else "top"        # the face looking up has no reflection
        for n in sorted([n for n in names if visible(n) and n != up] if layer == "mirror" else [n for n in names if visible(n)],
                        key=lambda n: -shown[n][:, 2].mean()):
            paint(target, drawn, faces[n], n, shown[n][:, :2] * scale + off, layer == "box")
        if layer == "mirror":     # faint reflection on a glossy floor, fading out downwards
            top = int(floor[:, 1].min())
            fade = np.clip(1 - (np.arange(ch) - top) / (0.22 * ch), 0, 1) * 0.16
            fade[:top] = 0
            alpha = (np.asarray(drawn).astype(float) * fade[:, None]).astype(np.uint8)
            img.paste(target, mask=Image.fromarray(alpha))
    if lying and seam:
        layer = Image.new("L", (cw, ch), 0)
        for n, strip in seams(box).items():
            if n in proj and visible(n):
                pts = camera(np.array(on_its_back(strip), float), yaw, pitch, dist)[:, :2] * scale + off
                ImageDraw.Draw(layer).polygon([tuple(p) for p in pts], fill=SEAM[3])
        img.paste(Image.new("RGB", (cw, ch), SEAM[:3]), mask=layer)
    return img.resize(CELL, Image.Resampling.LANCZOS)


def paint(target: Image.Image, drawn: Image.Image, texture: Image.Image, n: str, dst: np.ndarray, edge: bool) -> None:
    long_x = max(np.linalg.norm(dst[1] - dst[0]), np.linalg.norm(dst[2] - dst[3]))
    long_y = max(np.linalg.norm(dst[3] - dst[0]), np.linalg.norm(dst[2] - dst[1]))
    size = (max(int(long_x), 1), max(int(long_y), 1))       # the texture needs no more pixels than the face covers
    tex = texture.convert("RGB")
    if tex.width > size[0] or tex.height > size[1]:
        tex = tex.resize((min(tex.width, size[0]), min(tex.height, size[1])), Image.Resampling.LANCZOS)
    tex = Image.fromarray(np.clip(np.asarray(tex).astype(float) * LIGHT[n], 0, 255).astype(np.uint8))
    tex = gloss(tex, 0.10 if n in ("front", "back") else 0.05)
    tw, th = tex.size
    cw, ch = target.size
    coeffs = homography(dst, np.array([(0, 0), (tw, 0), (tw, th), (0, th)], float))
    warped = tex.transform((cw, ch), Image.Transform.PERSPECTIVE, coeffs, Image.Resampling.BICUBIC)
    mask = Image.new("L", (cw, ch), 0)
    ImageDraw.Draw(mask).polygon([tuple(p) for p in dst], fill=255)
    target.paste(warped, mask=mask)
    drawn.paste(255, mask=mask)
    if edge:
        ImageDraw.Draw(target).line([tuple(p) for p in dst] + [tuple(dst[0])], fill=(255, 255, 255), width=SS)   # soft card edge


def sheet(shots: list, gap: int = 1, pad: int = 10) -> Image.Image:
    """Shots side by side, cropped to what differs from the empty background, separated by gap pixels of background."""
    spans = []
    for s in shots:
        diff = np.abs(np.asarray(s).astype(int) - np.asarray(s)[:, :1].astype(int)).sum(axis=2).max(axis=0)
        cols = np.where(diff > 12)[0]
        spans.append((max(cols[0] - pad, 0), min(cols[-1] + pad, s.width)))
    height = shots[0].height
    out = Image.new("RGB", (sum(b - a for a, b in spans) + gap * (len(shots) - 1), height))
    x = 0
    for n, (s, (a, b)) in enumerate(zip(shots, spans)):
        out.paste(s.crop((a, 0, b, height)), (x, 0))
        x += b - a
        if gap and n < len(shots) - 1:
            out.paste(s.crop((0, 0, 1, height)).resize((gap, height)), (x, 0))
            x += gap
    return out


def art_suffix(project: dict, with_logo: bool) -> str:
    """File name suffix of the art a preview may show: art/<side>_preview.png (empty logo slot) when the project has a
    logo, unless the final art with the logo is asked for."""
    return "_preview" if project.get("logo") and not with_logo else ""


def load_faces(project_dir: Path, project: dict, with_logo: bool) -> dict:
    """Trimmed (bleed removed) texture of every visible side, each shrunk right away to what the preview can use."""
    boxkit.set_dpi(print_dpi(project))
    suffix = art_suffix(project, with_logo)
    faces = {}
    for side in LYING if box_style(project) == "lid_base" else VISIBLE:
        path = Path(project_dir) / "art" / f"{side}{suffix}.png"
        if not path.is_file():
            hint = " Render the preview variant of the art (empty logo slot) or pass --with-logo." if suffix else ""
            raise SystemExit(f"Missing {path}.{hint}")
        img = open_own(path).convert("RGB")
        w, h = boxkit.side_size(project, side)
        expected = (boxkit.mm(w + 2 * BLEED), boxkit.mm(h + 2 * BLEED))
        if img.size != expected:
            raise SystemExit(f"{path.name} is {img.size[0]}x{img.size[1]} px, expected {expected[0]}x{expected[1]} "
                             f"for a {w} x {h} mm side with bleed at {boxkit.DPI} dpi.")
        bleed = boxkit.mm(BLEED)
        img = img.crop((bleed, bleed, img.width - bleed, img.height - bleed))
        if max(img.size) > TEXTURE_PX:
            img.thumbnail((TEXTURE_PX, TEXTURE_PX), Image.Resampling.LANCZOS)
        faces[side] = img
    return faces


def main(argv: list = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    ap.add_argument("--views", help=f'"yaw,pitch,dist;yaw,pitch,dist" for the front and back shot (default {VIEWS}; '
                    f'lid_base: one shot, {",".join(map(str, LYING_VIEW))})')
    ap.add_argument("--with-logo", action="store_true", help="read the final art, the user's logo included")
    args = ap.parse_args(argv)
    project = load(args.project)
    box_colours(project)
    faces = load_faces(args.project, project, args.with_logo)
    views = args.views or (",".join(map(str, LYING_VIEW)) if box_style(project) == "lid_base" else VIEWS)
    shots = [view(faces, project["box"], *map(float, v.split(","))) for v in views.split(";")]
    out = args.project / "print"
    out.mkdir(exist_ok=True)
    result = sheet(shots)
    result.save(out / "preview_3d.jpg", quality=92)
    print(f"preview_3d.jpg: {result.width} x {result.height} px")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
