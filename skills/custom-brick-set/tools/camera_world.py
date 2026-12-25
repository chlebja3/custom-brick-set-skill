# SPDX-License-Identifier: GPL-2.0-or-later
"""The visible ground and the distant world of a camera file (fields "ground" and "world"), checked and filled with
defaults before Blender starts, and the geometry of the world backdrop. Plain Python: render.py validates with it,
and blender_render.py (inside Blender) builds the scene from the same numbers.

All lengths are LDU, y points down (LDraw), like every other field of a camera file.
"""
import math
from pathlib import Path

GROUND_KEYS = {"colour", "image", "size", "tile", "y", "rough", "bounce"}
WORLD_KEYS = {"image", "sky", "distance", "strength", "lift"}
DEFAULT_GROUND = (0.62, 0.62, 0.6)
DEFAULT_SKY = ("#1c70d6", "#a8d6f6")   # a deep blue top, so white or bright lettering on it reads
DEFAULT_DISTANCE = 2500
MIN_GROUND = 2000
MARGIN = 0.08          # the backdrop reaches this share beyond the picture on each side
FILL = (60, 390, -300, 4, 25)   # the default fill: energy, distance (LDU), height, size, degrees off the camera line


def default_fill(c: dict) -> list:
    """The fill light of a camera file without `areas`, as `[energy, dx, dy, dz, size]` relative to `at`: one small,
    strong light about 390 LDU out and 300 LDU up, 25 degrees to the side of the camera away from the sun. With the
    warm sun and the bluish-white sky this gives the clean, bright product-shot look of a retail box."""
    energy, dist, up, size, deg = FILL
    ex, ez = c["eye"][0] - c["at"][0], c["eye"][2] - c["at"][2]
    n = math.hypot(ex, ez) or 1.0
    ux, uz = ex / n, ez / n
    sx, sz = c["sun_from"][0] - c["at"][0], c["sun_from"][2] - c["at"][2]
    a = math.radians(deg) * (1 if ux * sz - uz * sx <= 0 else -1)
    rx, rz = ux * math.cos(a) - uz * math.sin(a), ux * math.sin(a) + uz * math.cos(a)
    return [energy, round(rx * dist, 1), up, round(rz * dist, 1), size]


def colour(value: object, field: str) -> tuple:
    """`"#rrggbb"` or `[r, g, b]` with 0-255 numbers -> (r, g, b) in 0..1 (sRGB)."""
    if isinstance(value, str) and len(value) == 7 and value[0] == "#":
        return tuple(int(value[i:i + 2], 16) / 255 for i in (1, 3, 5))
    if isinstance(value, (list, tuple)) and len(value) == 3 and all(isinstance(v, (int, float)) and 0 <= v <= 255
                                                                    for v in value):
        return tuple(v / 255 for v in value)
    raise SystemExit(f'Camera field {field} must be a colour such as "#a8a49c" or [168, 164, 156], got {value!r}.')


def find_image(name: str, camera_path: Path) -> Path:
    """A picture named in a camera file: relative to the camera file's folder, else to its parent (the project, when
    the camera file sits in renders/), else absolute."""
    camera_path = Path(camera_path)
    for base in (camera_path.parent, camera_path.parent.parent):
        if (base / name).is_file():
            return (base / name).resolve()
    if Path(name).is_absolute() and Path(name).is_file():
        return Path(name)
    raise SystemExit(f"Picture {name} of camera file {camera_path.name} not found (looked next to the camera file "
                     "and in the project folder).")


def _number(spec: dict, key: str, field: str, default: float | None, low: float = 0) -> float | None:
    value = spec.get(key, default)
    if value is None:
        return None
    if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= low:
        raise SystemExit(f"Camera field {field}.{key} must be a number above {low:g}, got {value!r}.")
    return float(value)


def _unknown(spec: dict, known: set, field: str) -> None:
    extra = sorted(set(spec) - known)
    if extra:
        raise SystemExit(f"Camera field {field} has unknown keys {', '.join(extra)}; known: {', '.join(sorted(known))}.")


def ground_spec(cam: dict, camera_path: Path) -> dict | None:
    """The camera's "ground", completed with defaults, or None without one. `"ground": true` is a plain grey ground."""
    spec = cam.get("ground")
    if spec is None or spec is False:
        return None
    if spec is True:
        spec = {}
    if not isinstance(spec, dict):
        raise SystemExit(f'Camera field ground must be true or an object such as {{"colour": "#a8a49c"}}, got {spec!r}.')
    _unknown(spec, GROUND_KEYS, "ground")
    if "colour" in spec and "image" in spec:
        raise SystemExit("Camera field ground takes a colour or an image, not both.")
    y = spec.get("y")
    if y is not None and (not isinstance(y, (int, float)) or isinstance(y, bool)):
        raise SystemExit(f"Camera field ground.y must be a number (LDU, y points down), got {y!r}.")
    size = _number(spec, "size", "ground", None)
    reach = math.dist(cam["eye"], cam["at"]) * 3
    world = cam.get("world")
    if isinstance(world, dict):
        reach = max(reach, 2.2 * (math.dist(cam["eye"], cam["at"]) + world.get("distance", DEFAULT_DISTANCE)))
    rough = _number(spec, "rough", "ground", 0.75)
    if rough > 1:
        raise SystemExit(f"Camera field ground.rough must be between 0 and 1, got {rough!r}.")
    bounce = spec.get("bounce", True)
    if not isinstance(bounce, bool):
        raise SystemExit(f"Camera field ground.bounce must be true or false, got {bounce!r}.")
    return {
        "colour": colour(spec["colour"], "ground.colour") if "colour" in spec else DEFAULT_GROUND,
        "image": str(find_image(spec["image"], camera_path)) if "image" in spec else None,
        "size": size or max(MIN_GROUND, reach),
        "tile": _number(spec, "tile", "ground", None),
        "y": y,
        "rough": rough,
        "bounce": bounce,
    }


def world_spec(cam: dict, camera_path: Path) -> dict | None:
    """The camera's "world" (a distant backdrop: a picture or a sky gradient), completed with defaults, or None."""
    spec = cam.get("world")
    if spec is None or spec is False:
        return None
    if spec is True:
        spec = {}
    if not isinstance(spec, dict):
        raise SystemExit(f'Camera field world must be true or an object such as {{"image": "art/world.png"}}, got {spec!r}.')
    _unknown(spec, WORLD_KEYS, "world")
    if "image" in spec and "sky" in spec:
        raise SystemExit("Camera field world takes an image or sky colours, not both.")
    sky = spec.get("sky", DEFAULT_SKY)
    if not isinstance(sky, (list, tuple)) or len(sky) != 2:
        raise SystemExit(f'Camera field world.sky must be two colours, top and bottom, e.g. ["#1c70d6", "#a8d6f6"], got {sky!r}.')
    lift = spec.get("lift", 0)
    if not isinstance(lift, (int, float)) or isinstance(lift, bool):
        raise SystemExit(f"Camera field world.lift must be a number (LDU), got {lift!r}.")
    return {
        "image": str(find_image(spec["image"], camera_path)) if "image" in spec else None,
        "sky": None if "image" in spec else tuple(colour(c, "world.sky") for c in sky),
        "distance": _number(spec, "distance", "world", DEFAULT_DISTANCE),
        "strength": _number(spec, "strength", "world", 1.0),
        "lift": float(lift),
    }


def check_camera(cam: dict, camera_path: Path) -> None:
    """Fail fast, with a plain message, before Blender starts."""
    if ("ground" in cam or "world" in cam) and not all(k in cam for k in ("eye", "at", "fov")):
        raise SystemExit(f"Camera file {Path(camera_path).name} with a ground or world needs eye, at and fov.")
    ground_spec(cam, camera_path)
    world_spec(cam, camera_path)


def _sub(a: tuple, b: tuple) -> tuple:
    return tuple(x - y for x, y in zip(a, b))


def _dot(a: tuple, b: tuple) -> float:
    return sum(x * y for x, y in zip(a, b))


def _unit(a: tuple) -> tuple:
    n = math.sqrt(_dot(a, a))
    return tuple(x / n for x in a)


def _cross(a: tuple, b: tuple) -> tuple:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def backdrop_plane(cam: dict, width: int, height: int, distance: float, aspect: float | None,
                   ground_y: float | None, lift: float = 0) -> dict:
    """An upright plane `distance` LDU behind the camera's target, facing the camera, big enough to fill the picture.
    With a picture of `aspect` (width / height) the plane keeps that shape and covers the view (cropping the sides
    or the top); its bottom edge sits at the ground (`ground_y`) raised by `lift`, else at the bottom of the view.
    Returns centre [x, y, z], width, height (LDU) and the unit vectors right and facing (towards the camera)."""
    eye, at = tuple(map(float, cam["eye"])), tuple(map(float, cam["at"]))
    up = (0.0, -1.0, 0.0)
    fwd = _unit(_sub(at, eye))
    flat = _unit((fwd[0], 0.0, fwd[2])) if abs(fwd[0]) + abs(fwd[2]) > 1e-9 else (0.0, 0.0, 1.0)
    right = _unit(_cross(fwd, up))
    cam_up = _cross(right, fwd)
    across = _unit(_cross(flat, up))
    t = math.tan(math.radians(cam["fov"]) / 2)
    sx, sy = cam.get("shift", (0, 0))
    plane_d = _dot(_sub(at, eye), flat) + distance
    us, ys = [], []
    for u in (-0.5, 0.5):
        for v in (-0.5, 0.5):
            x = 2 * t * (u + sx)
            y = 2 * t * (v * height / width + sy)
            ray = tuple(f + x * r + y * c for f, r, c in zip(fwd, right, cam_up))
            along = _dot(ray, flat)
            if along <= 1e-6:
                raise SystemExit("The camera looks too steeply down or up for a world backdrop; leave out world.")
            p = tuple(e + d * plane_d / along for e, d in zip(eye, ray))
            us.append(_dot(_sub(p, eye), across))
            ys.append(p[1])
    u0, u1 = min(us), max(us)
    top, bottom = min(ys), max(ys)
    pad_u, pad_y = (u1 - u0) * MARGIN, (bottom - top) * MARGIN
    u0, u1, top = u0 - pad_u, u1 + pad_u, top - pad_y
    bottom = bottom + pad_y if ground_y is None else min(bottom + pad_y, ground_y - lift)
    if bottom - top <= 0:
        raise SystemExit("The ground fills the picture up to its top edge, so the world behind it is hidden. Lower the "
                         "camera (eye nearer the height of at) or aim higher so the horizon is in the picture, or "
                         "leave out world.")
    w, h = u1 - u0, bottom - top
    if aspect:
        w, h = max(w, h * aspect), max(w, h * aspect) / aspect
    mid_u = (u0 + u1) / 2
    base = tuple(e + flat_i * plane_d + across_i * mid_u for e, flat_i, across_i in zip(eye, flat, across))
    centre = (base[0], bottom - h / 2, base[2])
    return {"centre": centre, "width": w, "height": h, "right": across, "facing": tuple(-v for v in flat)}
