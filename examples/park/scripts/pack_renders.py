"""Turns final Blender renders into the web-size pictures kept in renders/ (the repository takes no big images).

    python pack_renders.py FOLDER_WITH_FINAL_PNGS

Each FOLDER/<name>.png (rendered with renders/cam_<name>.json) becomes renders/<name>.jpg; a transparent render
is trimmed to the model and its shadow first, and its transparency goes into renders/<name>_alpha.png. Prints the
crop box and scale, so the `PX` positions that Blender printed can be turned into positions in the small picture.
A real project keeps its full-size PNGs and needs none of this.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

RENDERS = Path(__file__).resolve().parent.parent / "renders"
LONG_SIDE = {"hero": 2300, "back": 1300, "left": 640, "right": 640, "figure_a": 520, "figure_b": 520}
OPAQUE_LONG_SIDE = 960


def fill_transparent(img: Image.Image) -> Image.Image:
    """RGB in which transparent pixels take the colour of the nearest model pixels, so JPEG leaves no dark fringe."""
    rgba = np.asarray(img, dtype=float)
    alpha = rgba[..., 3:] / 255
    pre = Image.fromarray((rgba[..., :3] * alpha).astype(np.uint8))
    weight = Image.fromarray((alpha[..., 0] * 255).astype(np.uint8))
    spread = np.asarray(pre.filter(ImageFilter.GaussianBlur(12)), dtype=float)
    cover = np.asarray(weight.filter(ImageFilter.GaussianBlur(12)), dtype=float)[..., None] / 255
    around = spread / np.maximum(cover, 1e-3)
    return Image.fromarray(np.clip(rgba[..., :3] * alpha + around * (1 - alpha), 0, 255).astype(np.uint8))


def smooth_shadow(alpha: Image.Image) -> Image.Image:
    """The floor shadow's sampling noise, blurred and in coarser steps (the model's own edges stay sharp): the
    noise is what makes a transparency mask big."""
    solid = alpha.point(lambda a: 255 if a >= 250 else 0).filter(ImageFilter.MaxFilter(7))
    soft = np.asarray(alpha.filter(ImageFilter.GaussianBlur(1.5)), dtype=float)
    out = np.where(np.asarray(solid) > 0, np.asarray(alpha, dtype=float), np.round(soft / 4) * 4)
    return Image.fromarray(out.clip(0, 255).astype(np.uint8))


def pack(src: Path) -> None:
    img = Image.open(src).convert("RGBA")
    name = src.stem
    opaque = img.getchannel("A").getextrema()[0] == 255
    box = (0, 0, *img.size)
    if not opaque:
        mask = img.getchannel("A").point(lambda a: 255 if a > 8 else 0)
        found = mask.getbbox()
        pad = round(max(found[2] - found[0], found[3] - found[1]) * 0.02)
        box = (max(0, found[0] - pad), max(0, found[1] - pad), min(img.width, found[2] + pad),
               min(img.height, found[3] + pad))
        img = img.crop(box)
    scale = min(1, (OPAQUE_LONG_SIDE if opaque else LONG_SIDE[name]) / max(img.size))
    img = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
    (fill_transparent(img) if not opaque else img.convert("RGB")).save(RENDERS / f"{name}.jpg", quality=84,
                                                                         optimize=True, progressive=True)
    if not opaque:
        smooth_shadow(img.getchannel("A")).save(RENDERS / f"{name}_alpha.png", optimize=True)
    print(f"{name}: crop {box}, scale {scale:.4f}, {img.width}x{img.height}")


if __name__ == "__main__":
    for path in sorted(Path(sys.argv[1]).glob("*.png")):
        pack(path)
