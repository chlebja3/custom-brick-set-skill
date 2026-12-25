"""Fit a camera's lens (fov) and lens shift so the model fills a chosen rectangle of the picture.

    python fit_camera.py PROJECT CAMERA --rect X0 Y0 X1 Y1 [--out CAMERA2] [--only SUBMODEL ...] [--x MIN MAX] [--z MIN MAX]

The camera keeps its eye and at (its point of view); only fov and shift change, so the outline of the model (the
camera's "model", default model/set.mpd, without its "hide" sub-builds) lands inside RECT and touches two of its
opposite sides, centred in the other direction. RECT is in fractions of the picture (0 0 is the top left, 1 1 the
bottom right; values below 0 or above 1 let the model run off that edge). Use it to frame the scene into the free
space between a side's text blocks. --only keeps the parts placed directly in those sub-builds, --x/--z keep the
parts inside a range of LDU (one group of a pose model). Writes the camera in place unless --out names another file
(it then keeps every other field of CAMERA). The picture size is the camera's "size" (default 1920x1080).
"""
import argparse
import json
import math
from pathlib import Path

import numpy as np

import render


def model_points(scene: dict, hide: list = (), only: list = (), x_range: tuple | None = None,
                 z_range: tuple | None = None) -> np.ndarray:
    """The model's vertices in LDU (n x 3), without hidden sub-builds, optionally only some sub-builds or a region."""
    pts = []
    for key, mat, owner in scene["inst"]:
        if owner in hide or (only and owner not in only):
            continue
        m = np.array(mat, float)
        pts.append(np.array(scene["meshes"][key]["v"], float) @ m[:3, :3].T + m[:3, 3])
    if not pts:
        raise SystemExit("No parts left to fit: check --only against the sub-build names and the camera's hide.")
    pts = np.concatenate(pts)
    for axis, rng in ((0, x_range), (2, z_range)):
        if rng is not None:
            pts = pts[(pts[:, axis] >= rng[0]) & (pts[:, axis] <= rng[1])]
    if not len(pts):
        raise SystemExit("No part of the model lies inside the --x/--z range.")
    return pts


def view_coords(cam: dict, pts: np.ndarray) -> np.ndarray:
    """Picture coordinates of the points with the camera's fov and no shift, in picture widths from the centre
    (x to the right, y up), as Blender projects them (horizontal fov, LDraw y down)."""
    if cam.get("roll", 0):
        raise SystemExit("Fit the camera without roll, then add the roll.")
    eye, at = np.array(cam["eye"], float), np.array(cam["at"], float)
    fwd = (at - eye) / np.linalg.norm(at - eye)
    right = np.cross(fwd, (0.0, -1.0, 0.0))
    if np.linalg.norm(right) < 1e-9:
        raise SystemExit("The camera looks straight up or down; tilt it a little to fit it.")
    right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    d = pts - eye
    depth = d @ fwd
    if (depth <= 1).any():
        raise SystemExit("Part of the model is behind the camera or touches it; move eye further away.")
    f = 1 / math.tan(math.radians(cam["fov"]) / 2)
    return np.stack([f * (d @ right) / depth / 2, f * (d @ up) / depth / 2], axis=1)


def fit(cam: dict, pts: np.ndarray, rect: tuple, size: tuple) -> dict:
    """The camera with fov and shift set so the points' outline fills `rect` (fractions of the picture)."""
    x0, y0, x1, y1 = rect
    if x1 <= x0 or y1 <= y0:
        raise SystemExit(f"The rectangle must run left to right and top to bottom, got {rect}.")
    w, h = size
    uv = view_coords(cam, pts)
    (umin, vmin), (umax, vmax) = uv.min(axis=0), uv.max(axis=0)
    k = min((x1 - x0) / (umax - umin), (y1 - y0) * h / w / (vmax - vmin))
    fov = 2 * math.degrees(math.atan(math.tan(math.radians(cam["fov"]) / 2) / k))
    if not 1 <= fov <= 120:
        raise SystemExit(f"The fit needs a fov of {fov:.1f} degrees; move eye nearer or further instead.")
    sx = 0.5 + k * (umax + umin) / 2 - (x0 + x1) / 2
    sy = k * (vmax + vmin) / 2 - (h / 2 - (y0 + y1) / 2 * h) / w
    return {**cam, "fov": round(fov, 3), "shift": [round(sx, 5), round(sy, 5)]}


def picture_box(cam: dict, pts: np.ndarray, size: tuple) -> tuple:
    """The points' outline in the picture as (x0, y0, x1, y1) fractions (0 0 top left), with the camera's shift."""
    w, h = size
    uv = view_coords(cam, pts)
    sx, sy = cam.get("shift", (0, 0))
    x = 0.5 + uv[:, 0] - sx
    y = (h / 2 - (uv[:, 1] - sy) * w) / h
    return float(x.min()), float(y.min()), float(x.max()), float(y.max())


def main(argv: list = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    ap.add_argument("camera", type=Path, help="camera JSON (relative to PROJECT, or a path)")
    ap.add_argument("--rect", type=float, nargs=4, required=True, metavar=("X0", "Y0", "X1", "Y1"))
    ap.add_argument("--out", type=Path, help="write the fitted camera here (relative to PROJECT, or a path)")
    ap.add_argument("--only", nargs="+", default=[], metavar="SUBMODEL")
    ap.add_argument("--x", type=float, nargs=2, metavar=("MIN", "MAX"))
    ap.add_argument("--z", type=float, nargs=2, metavar=("MIN", "MAX"))
    args = ap.parse_args(argv)
    camera = args.camera if args.camera.is_file() else args.project / args.camera
    cam = json.loads(camera.read_text(encoding="utf-8"))
    scene_path = render.ensure_scene(args.project, cam.get("model", "model/set.mpd"))
    scene = json.loads(scene_path.read_text(encoding="utf-8"))
    pts = model_points(scene, cam.get("hide", []), args.only, args.x, args.z)
    size = render.pick_size(camera, None)
    fitted = fit(cam, pts, tuple(args.rect), size)
    out = camera if args.out is None else (args.out if args.out.is_absolute() else args.project / args.out)
    out.write_text(json.dumps(fitted, indent=1) + "\n", encoding="utf-8")
    print(f"{out}: fov {fitted['fov']}, shift {fitted['shift']}; the model fills "
          f"{', '.join(f'{v:.3f}' for v in picture_box(fitted, pts, size))} of the picture")


if __name__ == "__main__":
    main()
