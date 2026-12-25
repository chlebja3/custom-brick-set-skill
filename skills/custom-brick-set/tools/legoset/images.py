"""Opening the skill's own pictures."""
from pathlib import Path

from PIL import Image


def open_own(path: Path) -> Image.Image:
    """Image.open for a picture the skill made itself (box art, booklet pages, renders). At print_dpi these are far
    bigger than Pillow's decompression-bomb limit (a 600 dpi box side or a 1200 dpi page: 100-400 megapixels, a warning
    from 89 and an error from 179), so the limit is off while such a file is opened; pictures from elsewhere (photos,
    logos) keep it."""
    limit = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = None
    try:
        return Image.open(path)
    finally:
        Image.MAX_IMAGE_PIXELS = limit
