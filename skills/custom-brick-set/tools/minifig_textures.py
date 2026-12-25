"""Custom prints from photos: a head with a printed face, or any part wrapped in a printed texture.

    python minifig_textures.py PROJECT head NAME PHOTO [--crop x0,y0,x1,y1] [--drawn]
    python minifig_textures.py PROJECT print NAME BASE PHOTO [--crop x0,y0,x1,y1] [--face front|back] [--fill RRGGBB]

Crops are pixel boxes in the photo (left, top, right, bottom); without --crop the whole image is used. PHOTO may also
be a clean drawing (a PNG): --drawn keeps a drawn face as it is instead of filtering it like a photo. Transparent
pixels become head yellow, or the --fill colour for a print (a print with transparency and no --fill is refused,
because pasting RGBA without its alpha turns the transparent parts black). Parts are written to PROJECT/model/parts/NAME.dat and
textures to PROJECT/model/parts/textures/NAME.png (names are lowercased). A head is a lathe-turned head whose front
half carries the photo, filtered down to the print itself, and whose back half stays plain yellow; a print wraps an
existing part and projects the photo onto its front (or back) face.
"""
import argparse
from pathlib import Path

import numpy as np
from PIL import Image

from legoset.ldraw import Library
from minifig_parts import open_library

N = 64
TEXTURE_PX = 512                  # longest side of the written texture
YELLOW = (242, 205, 55)           # LDraw colour 14
HEAD_BASE = "3626c.dat"
STUD = "1 16 0 0 0 1 0 0 0 1 0 0 0 1 s\\3626cs02.dat"
# head side profile (radius, y): rounded top edge, straight face band, rounded bottom edge
_phi = np.radians(np.linspace(90, 0, 7))
PROFILE = ([(8 + 5 * np.cos(f), 4 - 4 * np.sin(f)) for f in _phi]
           + [(8 + 5 * np.cos(f), 17 + 4 * np.sin(f)) for f in _phi[::-1]])
HEAD_RECT = ((-13, -7, -13), (13, -7, -13), (-13, 21, -13))     # top-left, top-right, bottom-left of the face


def fmt(p) -> str:
    return " ".join(f"{v:.4f}".rstrip("0").rstrip(".") for v in p)


def parse_colour(text: str) -> tuple:
    text = text.lstrip("#")
    if len(text) != 6:
        raise argparse.ArgumentTypeError("colour is RRGGBB, e.g. C91A09")
    return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))


def load_crop(photo: Path, crop: tuple | None, fill: tuple | None = None) -> Image.Image:
    """The crop as RGB. Transparent pixels (a drawing with alpha) are laid over `fill`; with no fill they are refused."""
    im = Image.open(photo)
    if im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info:
        im = im.convert("RGBA")
        if im.getchannel("A").getextrema()[0] < 255:
            if fill is None:
                raise ValueError(f"{photo} has transparent pixels: give a fill colour for them (--fill RRGGBB)")
            im = Image.alpha_composite(Image.new("RGBA", im.size, (*fill, 255)), im)
    im = im.convert("RGB")
    if crop is None:
        return im
    x0, y0, x1, y1 = crop
    if not (0 <= x0 < x1 <= im.width and 0 <= y0 < y1 <= im.height):
        raise ValueError(f"crop {crop} is not inside the {im.width}x{im.height} photo")
    return im.crop(crop)


def save_texture(im: Image.Image, name: str, out_dir: Path) -> Path:
    scale = TEXTURE_PX / max(im.size)
    im = im.resize((max(1, round(im.width * scale)), max(1, round(im.height * scale))), Image.LANCZOS)
    path = Path(out_dir) / "textures" / f"{name}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path)
    return path


def keep_print(im: Image.Image) -> Image.Image:
    """Keep only the print (dark lines, red/pink lips and glasses, white teeth/lenses); the yellow plastic,
    baked-in shading, glare and background become flat LEGO yellow."""
    px = np.asarray(im).astype(int)
    r, g, b = px[..., 0], px[..., 1], px[..., 2]
    xs = np.arange(px.shape[1]) / px.shape[1]
    central = ((xs > 0.25) & (xs < 0.75))[None, :]
    print_px = ((r < 150) | (g < 125) | ((b > 140) & (g < 200)) | ((b > 170) & (r < 235))
                | ((r - g > 55) & (b > 45) & central))          # peach lips (not the shaded head edges)
    px[~print_px] = YELLOW
    return Image.fromarray(px.astype(np.uint8))


def head_dat(name: str) -> str:
    """Planar front projection of the texture; the printed face points to -z (the figure's front)."""
    p1, p2, p3 = (np.array(p) for p in HEAD_RECT)
    toward_cam = np.array([0, 0, -1])
    front, back = [], []
    for i in range(N):
        a0, a1 = 2 * np.pi * i / N, 2 * np.pi * (i + 1) / N
        mid = (a0 + a1) / 2
        normal = np.array([np.sin(mid), 0, -np.cos(mid)])
        for (r0, y0), (r1, y1) in zip(PROFILE, PROFILE[1:]):
            # counter-clockwise seen from outside
            pts = [(r0 * np.sin(a0), y0, -r0 * np.cos(a0)), (r1 * np.sin(a0), y1, -r1 * np.cos(a0)),
                   (r1 * np.sin(a1), y1, -r1 * np.cos(a1)), (r0 * np.sin(a1), y0, -r0 * np.cos(a1))]
            (front if normal @ toward_cam > 0 else back).append("4 14 " + " ".join(fmt(q) for q in pts))
    return "\r\n".join([
        f"0 Minifig Head {name} - custom print from photo", f"0 Name: {name}.dat", "0 Author: custom-brick-set",
        "0 !LDRAW_ORG Unofficial_Part", f"0 !BASE {HEAD_BASE}", "0 BFC CERTIFY CCW",
        STUD, *back,
        f"0 !TEXMAP START PLANAR {fmt(p1)} {fmt(p2)} {fmt(p3)} {name}.png", *front, "0 !TEXMAP END", ""])


def make_head(name: str, photo: Path, crop: tuple | None, out_dir: Path, drawn: bool = False) -> Path:
    """A drawn face (drawn=True) is used as it is; a photo is filtered down to the print."""
    name = name.lower()
    im = load_crop(photo, crop, YELLOW)
    save_texture(im if drawn else keep_print(im), name, out_dir)
    path = Path(out_dir) / f"{name}.dat"
    path.write_bytes(head_dat(name).encode())
    return path


def make_print(name: str, base: str, photo: Path, crop: tuple | None, face: str, lib: Library, out_dir: Path,
               fill: tuple | None = None) -> Path:
    """Wrap `base` in a texture projected onto its front (min z) or back (max z) face.

    Seen from the front the image runs left to right along +x; seen from behind it runs along -x, so the back
    print is not mirrored."""
    if face not in ("front", "back"):
        raise ValueError(f"face must be front or back, not {face!r}")
    name, base = name.lower(), base.lower()
    (x0, y0, z0), (x1, y1, z1) = lib.bbox(base)
    if face == "front":
        p1, p2, p3 = (x0, y0, z0), (x1, y0, z0), (x0, y1, z0)
    else:
        p1, p2, p3 = (x1, y0, z1), (x0, y0, z1), (x1, y1, z1)
    save_texture(load_crop(photo, crop, fill), name, out_dir)
    text = "\r\n".join([
        f"0 {name} - custom print from photo", f"0 Name: {name}.dat", "0 Author: custom-brick-set",
        "0 !LDRAW_ORG Unofficial_Part", f"0 !BASE {base}", "0 BFC CERTIFY CCW",
        f"0 !TEXMAP START PLANAR {fmt(p1)} {fmt(p2)} {fmt(p3)} {name}.png",
        f"1 16 0 0 0 1 0 0 0 1 0 0 0 1 {base}", "0 !TEXMAP END", ""])
    path = Path(out_dir) / f"{name}.dat"
    path.write_bytes(text.encode())
    return path


def parse_crop(text: str) -> tuple:
    box = tuple(int(v) for v in text.split(","))
    if len(box) != 4:
        raise argparse.ArgumentTypeError("crop is x0,y0,x1,y1")
    return box


def main(argv: list = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("head", help="head with the photo printed on its front")
    p.add_argument("name")
    p.add_argument("photo", type=Path)
    p.add_argument("--crop", type=parse_crop)
    p.add_argument("--drawn", action="store_true", help="the image is a clean drawing: do not filter it")
    p = sub.add_parser("print", help="wrap a part in a printed texture")
    p.add_argument("name")
    p.add_argument("base", help="part to print on, e.g. 3626c.dat")
    p.add_argument("photo", type=Path)
    p.add_argument("--crop", type=parse_crop)
    p.add_argument("--fill", type=parse_colour, help="colour for transparent pixels (the part's colour), RRGGBB")
    p.add_argument("--face", choices=("front", "back"), default="front")
    args = ap.parse_args(argv)
    out_dir = args.project / "model" / "parts"
    if args.command == "head":
        print(make_head(args.name, args.photo, args.crop, out_dir, args.drawn))
    else:
        _, lib = open_library(args.project)
        print(make_print(args.name, args.base, args.photo, args.crop, args.face, lib, out_dir, args.fill))


if __name__ == "__main__":
    main()
