"""Shared helpers of the example's box-art scripts: finds the skill's tools and loads the pictures of the model.

The pictures are the Blender renders in renders/ (made with the camera files there, see pack_renders.py). When a
render is missing, the built-in raster renderer draws a flat preview instead, so the box can be built without
Blender. The scripts need the skill folder: set SKILL_DIR, or run them from a checkout of this repository.
"""
import os
import sys
from pathlib import Path

from PIL import Image

PROJECT_DIR = Path(__file__).resolve().parent.parent
SKILL_DIR = Path(os.environ.get("SKILL_DIR", PROJECT_DIR.parents[1] / "skills" / "custom-brick-set"))
sys.path.insert(0, str(SKILL_DIR / "tools"))

import boxkit  # noqa: E402
from legoset import project as projects  # noqa: E402
from legoset.ldraw import library  # noqa: E402
from legoset.mpd import Model  # noqa: E402
from legoset.raster import render  # noqa: E402

PROJECT = projects.load(PROJECT_DIR)
RENDERS = PROJECT_DIR / "renders"
INK = "#1d2b24"
SKY = ("#7cc3ef", "#e4f4ff")
GROUND = "#6dbb4f"
# raster stand-ins: (yaw, pitch, only this sub-build or None)
RASTER = {"hero": (-35, 25, None), "back": (145, 40, None), "left": (-60, 30, None), "right": (30, 30, None),
          "play_bench": (-20, 20, None), "play_cat": (-50, 30, None), "play_lamp": (20, 30, None),
          "figure_a": (-20, 10, "figure_a.ldr"), "figure_b": (20, 10, "figure_b.ldr")}


def picture(name: str) -> Image.Image:
    """The Blender render renders/<name>.png, or renders/<name>.jpg with its renders/<name>_alpha.png mask, or
    renders/<name>.jpg alone (an opaque picture); without any of them a raster preview of the same view."""
    png, jpg, alpha = RENDERS / f"{name}.png", RENDERS / f"{name}.jpg", RENDERS / f"{name}_alpha.png"
    if png.is_file():
        print(f"{name}: Blender render {png.name}")
        return Image.open(png).convert("RGBA")
    if jpg.is_file():
        print(f"{name}: Blender render {jpg.name}")
        img = Image.open(jpg).convert("RGBA")
        if alpha.is_file():
            img.putalpha(Image.open(alpha).convert("L"))
        return img
    print(f"{name}: raster preview (no Blender render in renders/)")
    yaw, pitch, only = RASTER[name]
    lib = library(PROJECT_DIR)
    placed = Model.load(PROJECT_DIR / PROJECT["model"]).placements(lib)
    parts = [(ref, col, m) for ref, col, m, path in placed if only is None or only in path]
    return render(parts, lib, yaw, pitch, 3.0 if only is None else 8.0)[0]


def backdrop(side: str, horizon_mm: float):
    """A side's canvas with the park's sky-and-hills background."""
    img = boxkit.canvas(PROJECT, side)
    boxkit.backdrop(img, *SKY, GROUND, horizon_mm)
    return img
