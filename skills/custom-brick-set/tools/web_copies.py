"""Web-size JPEG copies of big pictures for the studio page (print pages at 600 dpi, final Blender renders).

A browser should never decode a print-size picture (a 600 dpi page is about 80 MB decoded), so the tools publish a
thumbnail (long side THUMB_PX) and a screen copy (long side SCREEN_PX) in a folder of their own under PROJECT/studio/.
"""
import hashlib
import os
from pathlib import Path

from PIL import Image

from legoset.images import open_own

THUMB_PX = 240                  # long side of a thumbnail (page strip, render strip)
SCREEN_PX = 2400                # long side of a screen copy, enough for the flipbook's 300% zoom
WEB_QUALITY = 85                # JPEG quality of both copies


def save_jpeg(img: Image.Image, path: Path) -> None:
    """Write atomically, so the studio never shows half a picture."""
    tmp = path.with_name(f".{path.name}.tmp")
    img.save(tmp, format="JPEG", quality=WEB_QUALITY, optimize=True)
    os.replace(tmp, path)


def web_copies(project_dir: Path, files: list, folder: str) -> list:
    """[{"file", "thumb", "screen"}] for `files`, paths relative to the project; the copies live in
    PROJECT/studio/<folder>/. A copy is named by a hash of its picture's bytes and the sizes, so an unchanged picture is
    not drawn again. Afterwards the folder holds only the copies of `files`: every other *.jpg in it is removed, and
    nothing outside it."""
    root = Path(project_dir).resolve()
    out_dir = Path(project_dir) / "studio" / folder
    out_dir.mkdir(parents=True, exist_ok=True)
    made = {}
    for f in map(Path, files):
        if f in made:
            continue
        key = hashlib.sha1(f.read_bytes() + f"{THUMB_PX} {SCREEN_PX} {WEB_QUALITY}".encode()).hexdigest()[:10]
        thumb, screen = out_dir / f"{f.stem}-{key}-thumb.jpg", out_dir / f"{f.stem}-{key}-screen.jpg"
        if not (thumb.is_file() and screen.is_file()):
            with open_own(f) as picture:
                img = picture.convert("RGB")
            img.thumbnail((SCREEN_PX, SCREEN_PX), Image.LANCZOS, reducing_gap=3.0)
            save_jpeg(img, screen)
            img.thumbnail((THUMB_PX, THUMB_PX), Image.LANCZOS)
            save_jpeg(img, thumb)
        made[f] = {"file": f.resolve().relative_to(root).as_posix(),
                   "thumb": thumb.resolve().relative_to(root).as_posix(),
                   "screen": screen.resolve().relative_to(root).as_posix()}
    used = {Path(entry[k]).name for entry in made.values() for k in ("thumb", "screen")}
    for old in out_dir.glob("*.jpg"):
        if old.name not in used:
            old.unlink()
    return [made[Path(f)] for f in files]
