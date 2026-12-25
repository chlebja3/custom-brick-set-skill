"""Project folder helpers: find the install root, read settings, load/save project.json."""
from __future__ import annotations      # old system Pythons (macOS has 3.9) run this file

import json
import os
import re
from pathlib import Path


def settings_path(root: Path) -> Path:
    return Path(root) / "tools" / "settings.json"


def settings(root: Path) -> dict:
    return json.loads(settings_path(root).read_text(encoding="utf-8"))


def root_of(project_dir: Path) -> Path:
    start = Path(project_dir).resolve()
    for folder in [start, *start.parents]:
        if settings_path(folder).is_file():
            return folder
    raise SystemExit(
        f"No tools/settings.json found above {start}. Run setup.py first "
        "(python setup.py plan, then install each step the user agrees to)."
    )


def load(project_dir: Path) -> dict:
    return json.loads((Path(project_dir) / "project.json").read_text(encoding="utf-8"))


def save(project_dir: Path, data: dict) -> None:
    target = Path(project_dir) / "project.json"
    temp = target.with_name("project.json.tmp")
    temp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(temp, target)


DEFAULT_DPI = 600


def print_dpi(project: dict) -> int:
    """Print resolution of this project's art and booklet (project.json `print_dpi`, default 600)."""
    value = project.get("print_dpi", DEFAULT_DPI)
    if not isinstance(value, int) or isinstance(value, bool) or not 150 <= value <= 1200:
        raise SystemExit(f"project.json key print_dpi must be a whole number from 150 to 1200, got {value!r}.")
    return value


BOX_STYLES = ("end_flaps", "push_tab", "lid_base")


def box_style(project: dict) -> str:
    """Box construction (project.json `box.style`, default end_flaps)."""
    style = project["box"].get("style", "end_flaps")
    if style not in BOX_STYLES:
        raise SystemExit(f"project.json key box.style must be one of {', '.join(BOX_STYLES)}, got {style!r}.")
    return style


# the box looks of reference/box-art.md ("Box looks"); "band" is the original header-band look
BOX_LOOKS = ("band", "sweep", "scene", "three", "technical", "racer", "collector", "landmark", "garden", "art", "big",
             "bricks", "action", "movie", "dream", "pixel", "figure")
# looks that were dropped, and the look an older project that used one gets now
OLD_BOX_LOOKS = {"town": "sweep"}


def box_look(project: dict) -> str:
    """The look of the box art (project.json `box.look`, default band so older projects keep their look; a dropped
    look maps to its nearest current one)."""
    look = project["box"].get("look") or "band"
    look = OLD_BOX_LOOKS.get(look, look)
    if look not in BOX_LOOKS:
        raise SystemExit(f"project.json key box.look must be one of {', '.join(BOX_LOOKS)}, got {look!r}.")
    return look


HEX_COLOUR = re.compile(r"#[0-9a-fA-F]{6}")
FLAP_WORDS = ("band", "edge")      # box.flap_colour may also name where its colour comes from (box_net.flap_fill)


def box_colours(project: dict) -> None:
    """Stop with a clear message unless the box colours in project.json are hex codes: theme.band and theme.accent
    (null while not chosen yet) and box.flap_colour (null, "band", "edge" or a hex code). A description such as
    "deep purple (my favourite)" belongs in STATUS.md; the tools need the code. Checked by every tool that paints or
    builds the box, so a wrong value stops the first script, not the last step."""
    theme = project.get("theme") or {}
    if not isinstance(theme, dict):
        raise SystemExit(f'project.json key theme must be an object such as {{"band": "#7b3fae", "accent": "#f2b705"}}, '
                         f"got {theme!r}.")
    values = [(f"theme.{key}", theme.get(key), ()) for key in ("band", "accent")]
    values.append(("box.flap_colour", (project.get("box") or {}).get("flap_colour"), FLAP_WORDS))
    for key, value, words in values:
        if value is None or value in words or (isinstance(value, str) and HEX_COLOUR.fullmatch(value)):
            continue
        also = f", or {' or '.join(map(repr, words))}" if words else ""
        raise SystemExit(f'project.json key {key} must be a colour as a hex code such as "#7b3fae" (null while not '
                         f"chosen{also}), got {value!r}. Keep a description in STATUS.md and store only the code.")


def perforation(project: dict) -> bool | None:
    """Whether the print shop can perforate (project.json `print.perforation`): None = not asked yet."""
    return project.get("print", {}).get("perforation")
