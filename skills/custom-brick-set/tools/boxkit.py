"""Helpers for the per-project scripts that paint each side of the gift box.

All box_mm tuples are (x0, y0, x1, y1) in millimetres on the canvas, which starts at the outer
edge of the bleed (so the trim line is BLEED mm in from every edge)."""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from legoset.project import DEFAULT_DPI, box_colours, load, print_dpi

DPI = DEFAULT_DPI               # print resolution; canvas() sets it from the project, everything derives from it
PX_PER_MM = DPI / 25.4
BLEED = 3.0                     # mm of art beyond the trim line
SAFE = 5.0                      # mm inside the trim line where text and logos stay
MAGENTA = (255, 0, 255)
FONTS = Path(__file__).resolve().parent.parent / "fonts"


def set_dpi(dpi: int) -> None:
    global DPI, PX_PER_MM
    DPI = dpi
    PX_PER_MM = dpi / 25.4


def mm(v: float) -> int:
    return round(v * PX_PER_MM)


def side_size(project: dict, side: str) -> tuple[float, float]:
    """Trim size in mm: front/back W x H, left/right D x H, top/bottom W x D."""
    box = project["box"]
    if side in ("front", "back"):
        return box["w"], box["h"]
    if side in ("left", "right"):
        return box["d"], box["h"]
    if side in ("top", "bottom"):
        return box["w"], box["d"]
    raise ValueError(f"Unknown box side {side!r}")


def canvas(project: dict, side: str, colour: str = "#ffffff") -> Image.Image:
    """A blank side with bleed at the project's dpi. Checks the box colours of project.json first (box_colours), so
    a colour stored as a description stops the first art script."""
    box_colours(project)
    set_dpi(print_dpi(project))
    w, h = side_size(project, side)
    return Image.new("RGB", (mm(w + 2 * BLEED), mm(h + 2 * BLEED)), colour)


def safe_area(project: dict, side: str) -> tuple[float, float, float, float]:
    w, h = side_size(project, side)
    m = BLEED + SAFE
    return (m, m, BLEED + w - SAFE, BLEED + h - SAFE)


def font(size_mm: float, weight: int = 700) -> ImageFont.FreeTypeFont:
    """Liberation Sans: Bold for weight >= 600, Regular otherwise."""
    name = "LiberationSans-Bold.ttf" if weight >= 600 else "LiberationSans-Regular.ttf"
    return ImageFont.truetype(str(FONTS / name), max(1, mm(size_mm)))


def text_of(project: dict, key: str) -> str | None:
    """The user's wording, or None when not decided yet (the caller then draws a placeholder)."""
    value = project.get("texts", {}).get(key)
    if value is None or not str(value).strip():
        return None
    return str(value)


def _wrap(draw: ImageDraw.ImageDraw, text: str, f: ImageFont.FreeTypeFont, width: int) -> list[str]:
    lines = []
    for paragraph in text.split("\n"):
        line = ""
        for word in paragraph.split():
            trial = f"{line} {word}".strip()
            if line and draw.textlength(trial, font=f) > width:
                lines.append(line)
                line = word
            else:
                line = trial
        lines.append(line)
    return lines


def fit_text(draw: ImageDraw.ImageDraw, box_mm: tuple, text: str, weight: int, fill, align: str = "left") -> None:
    """Draws the text, wrapped, at the largest size whose ink stays inside the box."""
    x0, y0, x1, y1 = (mm(v) for v in box_mm)
    width, height = x1 - x0, y1 - y0
    name = "LiberationSans-Bold.ttf" if weight >= 600 else "LiberationSans-Regular.ttf"

    def layout(px: int) -> tuple[ImageFont.FreeTypeFont, list[str], int]:
        f = ImageFont.truetype(str(FONTS / name), px)
        lines = _wrap(draw, text, f, width)
        step = round(px * 1.2)
        fits = len(lines) * step - (step - px) <= height and all(draw.textlength(s, font=f) <= width for s in lines)
        return f, lines, step if fits else 0

    low, high = 1, height
    while low < high:
        mid = (low + high + 1) // 2
        if layout(mid)[2]:
            low = mid
        else:
            high = mid - 1
    f, lines, step = layout(low)
    step = step or round(low * 1.2)
    for i, line in enumerate(lines):
        w = draw.textlength(line, font=f)
        x = x0 if align == "left" else x1 - w if align == "right" else x0 + (width - w) / 2
        draw.text((x, y0 + i * step), line, font=f, fill=fill, anchor="la")


def placeholder(img: Image.Image, box_mm: tuple, label: str) -> None:
    """Magenta box that says what is missing; preflight rejects art that still contains it."""
    draw = ImageDraw.Draw(img)
    draw.rectangle([mm(v) for v in box_mm], fill=MAGENTA)
    x0, y0, x1, y1 = box_mm
    pad = min(x1 - x0, y1 - y0) * 0.1
    fit_text(draw, (x0 + pad, y0 + pad, x1 - pad, y1 - pad), label, 700, "white", align="center")


def logo_slot(img: Image.Image, box_mm: tuple, user_logo: Path | None, preview: bool) -> None:
    """The user's own image if given; a dashed grey outline in preview mode; otherwise nothing."""
    x0, y0, x1, y1 = (mm(v) for v in box_mm)
    if user_logo is not None:
        logo = Image.open(user_logo).convert("RGBA")
        scale = min((x1 - x0) / logo.width, (y1 - y0) / logo.height)
        logo = logo.resize((max(1, round(logo.width * scale)), max(1, round(logo.height * scale))), Image.LANCZOS)
        img.paste(logo, (x0 + (x1 - x0 - logo.width) // 2, y0 + (y1 - y0 - logo.height) // 2), logo)
    elif preview:
        draw = ImageDraw.Draw(img)
        dash, width = mm(2), max(1, mm(0.3))
        for a in range(x0, x1, 2 * dash):
            draw.line((a, y0, min(a + dash, x1), y0), fill="#999999", width=width)
            draw.line((a, y1, min(a + dash, x1), y1), fill="#999999", width=width)
        for a in range(y0, y1, 2 * dash):
            draw.line((x0, a, x0, min(a + dash, y1)), fill="#999999", width=width)
            draw.line((x1, a, x1, min(a + dash, y1)), fill="#999999", width=width)


def _rgb(colour) -> np.ndarray:
    return np.array(Image.new("RGB", (1, 1), colour).getpixel((0, 0)), dtype=float)


def band(img: Image.Image, y0_mm: float, y1_mm: float, colour, gradient: float = 0.15) -> None:
    """Full-width horizontal band, lighter at the top by `gradient` (0 = flat)."""
    y0, y1 = mm(y0_mm), mm(y1_mm)
    base = _rgb(colour)
    t = np.linspace(gradient, 0, y1 - y0)[:, None, None]
    rows = base + (255 - base) * t
    strip = np.broadcast_to(rows, (y1 - y0, img.width, 3)).astype(np.uint8)
    img.paste(Image.fromarray(strip), (0, y0))


def gradient(img: Image.Image, top, bottom) -> None:
    """Fills the whole image with a vertical gradient."""
    t = np.linspace(0, 1, img.height)[:, None, None]
    rows = _rgb(top) * (1 - t) + _rgb(bottom) * t
    img.paste(Image.fromarray(np.broadcast_to(rows, (img.height, img.width, 3)).astype(np.uint8)))


WORDMARK_FONT = "LilitaOne-Regular.ttf"   # heavy rounded display face, SIL OFL (fonts/LilitaOne-OFL.txt)


def wordmark(img: Image.Image, text: str, xy_mm: tuple, height_mm: float, fill="white", outline=None,
             shadow="#061c50", anchor: str = "ls", font_file: str = WORDMARK_FONT) -> tuple:
    """The theme word of a play look in the bundled heavy display face: capitals `height_mm` tall in `fill`, by
    default clean with no outline and a short soft drop shadow in `shadow` (45 % opacity, offset about 3.5 % of the
    cap height down and right, blur about 3 %; None for none). `outline` adds a keyline of about 6 % of the cap
    height, for a busy picture behind the word. `xy_mm` is the anchor point (default "ls": the left end of the
    baseline). Returns the pixel box of the lettering."""
    ref = ImageFont.truetype(str(FONTS / font_file), 200)
    cap = -ref.getbbox("H", anchor="ls")[1]
    cap_px = mm(height_mm)
    f = ImageFont.truetype(str(FONTS / font_file), max(1, round(200 * cap_px / cap)))
    stroke = max(1, round(0.06 * cap_px)) if outline is not None else 0
    x, y = mm(xy_mm[0]), mm(xy_mm[1])
    box = ImageDraw.Draw(img).textbbox((x, y), text, font=f, anchor=anchor, stroke_width=stroke)
    if shadow is not None:
        off, blur = max(1, round(0.035 * cap_px)), max(1, round(0.03 * cap_px))
        pad = 3 * blur + off
        mask = Image.new("L", (box[2] - box[0] + 2 * pad, box[3] - box[1] + 2 * pad), 0)
        ImageDraw.Draw(mask).text((x - box[0] + pad + off, y - box[1] + pad + off), text, font=f, anchor=anchor,
                                  fill=115, stroke_width=stroke, stroke_fill=115)
        x0, y0 = box[0] - pad, box[1] - pad
        img.paste(shadow, (x0, y0, x0 + mask.width, y0 + mask.height), mask.filter(ImageFilter.GaussianBlur(blur)))
    ImageDraw.Draw(img).text((x, y), text, font=f, anchor=anchor, fill=fill, stroke_width=stroke, stroke_fill=outline)
    return box


def _soft_shadow(img: Image.Image, box: list | tuple, radius: int | None) -> None:
    """A blurred dark shape a little below the pixel box: a rounded rectangle, or an ellipse when radius is None.
    The mask covers only the box and the blur around it, not the whole canvas."""
    offset, blur = mm(0.8), mm(1)
    pad = 3 * blur + offset
    x0, y0 = box[0] - pad, box[1] - pad
    mask = Image.new("L", (box[2] - box[0] + 2 * pad, box[3] - box[1] + 2 * pad), 0)
    shape = (pad, pad + offset, box[2] - x0, box[3] - y0 + offset)
    if radius is None:
        ImageDraw.Draw(mask).ellipse(shape, fill=110)
    else:
        ImageDraw.Draw(mask).rounded_rectangle(shape, radius, fill=110)
    img.paste((0, 0, 0), (x0, y0, x0 + mask.width, y0 + mask.height), mask.filter(ImageFilter.GaussianBlur(blur)))


def rounded_panel(img: Image.Image, box_mm: tuple, fill, radius_mm: float = 3, shadow: bool = True) -> None:
    box = [mm(v) for v in box_mm]
    if shadow:
        _soft_shadow(img, box, mm(radius_mm))
    ImageDraw.Draw(img).rounded_rectangle(box, mm(radius_mm), fill=fill)


def badge(img: Image.Image, portrait: Image.Image, centre_mm: tuple, d_mm: float, ring_colour) -> None:
    """Round picture with a ring around it."""
    d, ring = mm(d_mm), max(1, mm(d_mm * 0.04))
    cx, cy = mm(centre_mm[0]), mm(centre_mm[1])
    side = min(portrait.size)
    left, top = (portrait.width - side) // 2, (portrait.height - side) // 2
    pic = portrait.convert("RGB").crop((left, top, left + side, top + side)).resize((d, d), Image.LANCZOS)
    mask = Image.new("L", (d * 4, d * 4), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, d * 4 - 1, d * 4 - 1), fill=255)
    mask = mask.resize((d, d), Image.LANCZOS)
    draw = ImageDraw.Draw(img)
    draw.ellipse((cx - d // 2 - ring, cy - d // 2 - ring, cx + d // 2 + ring, cy + d // 2 + ring), fill=ring_colour)
    img.paste(pic, (cx - d // 2, cy - d // 2), mask)


def trim(picture: Image.Image, margin: float = 0.02,
         with_offset: bool = False) -> Image.Image | tuple[Image.Image, tuple[int, int]]:
    """Crops a transparent render to what is drawn in it (the model and its shadow), plus a margin as a fraction of
    the size, so paste_render fills its box with the model and not with empty pixels. With with_offset=True it
    returns (picture, (left, top)): the crop's corner in the original render, so a `PX x y` position of the render
    is (x - left, y - top) in the trimmed picture."""
    picture = picture.convert("RGBA")
    box = picture.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox()
    if box is None:
        return (picture, (0, 0)) if with_offset else picture
    pad = round(max(box[2] - box[0], box[3] - box[1]) * margin)
    left, top = max(0, box[0] - pad), max(0, box[1] - pad)
    cropped = picture.crop((left, top, min(picture.width, box[2] + pad), min(picture.height, box[3] + pad)))
    return (cropped, (left, top)) if with_offset else cropped


def retail_grade(img: Image.Image, strength: float = 1.0) -> Image.Image:
    """The post-production a retail box picture gets, for renders and composited scenes (never for type, logos or
    flat colour areas). Subtle on purpose, like a product photographer's finish that nobody notices: clean whites
    and deep but not crushed blacks, a gentle S-curve, mild vibrance (dull colours gain more than saturated ones;
    yellow and skin tones less, so minifigure faces do not turn orange), a wide, weak local contrast on the midtones
    only (no halos round hair or edges) and a hint of warmth. Print-safe: very strong colours roll off softly towards
    a cap that a CMYK press can still print, and no large area clips. strength 0 returns the picture unchanged;
    alpha is kept."""
    if strength <= 0:
        return img.copy()
    alpha = img.getchannel("A") if img.mode in ("RGBA", "LA") else None
    a = np.asarray(img.convert("RGB")).astype(float) / 255
    s = float(strength)
    weights = np.array([0.2126, 0.7152, 0.0722])
    lum = a @ weights
    lo, hi = np.percentile(lum, 0.5), np.percentile(lum, 99.6)
    lo, hi = min(lo, 0.04), max(hi, 0.92)                     # only stretch a little: whites cleaner, blacks deeper
    floor = 0.02                                              # deep, not crushed
    a = np.clip((a - lo * s) / (1 - lo * s - (1 - hi) * s), 0, 1) * (1 - floor * s) + floor * s
    curve = a * a * (3 - 2 * a)                               # smoothstep: an S-curve that keeps 0 and 1
    a = a + (curve - a) * 0.10 * s
    lum = a @ weights
    mx, mn = a.max(axis=2), a.min(axis=2)
    chroma = mx - mn
    sat = chroma / np.maximum(mx, 1e-6)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    safe = np.maximum(chroma, 1e-6)
    hue = np.where(mx == r, ((g - b) / safe) % 6, np.where(mx == g, (b - r) / safe + 2, (r - g) / safe + 4)) / 6
    skin = np.clip(1 - np.abs(hue - 0.11) / 0.07, 0, 1)      # orange-yellow (about 25-55 degrees)
    boost = 1 + 0.22 * s * (1 - sat) ** 1.5 * (1 - 0.7 * skin)
    knee, cap = 0.62, 0.86                                    # soft roll-off of very strong chroma (print gamut)
    new_chroma = chroma * boost
    over = np.maximum(new_chroma - knee, 0)
    new_chroma = np.where(new_chroma > knee, knee + (cap - knee) * over / (over + (cap - knee)), new_chroma)
    new_chroma = np.maximum(new_chroma, np.minimum(chroma, cap))      # never duller than before
    a = lum[..., None] + (a - lum[..., None]) * (new_chroma / safe)[..., None]
    a[..., 0] *= 1 + 0.008 * s                                # a hint of warmth
    a[..., 2] *= 1 - 0.008 * s
    lum = a @ weights
    radius = max(4, round(max(img.size) * 0.04))              # wide and weak: depth, not crunchy edges
    blurred = np.asarray(Image.fromarray(np.clip(lum * 255, 0, 255).astype(np.uint8)).filter(
        ImageFilter.GaussianBlur(radius))).astype(float) / 255
    mid = np.clip(4 * lum * (1 - lum), 0, 1)                  # leave whites and blacks alone
    a = a + (np.clip(lum - blurred, -0.08, 0.08) * 0.12 * s * mid)[..., None]
    out = Image.fromarray(np.clip(a * 255 + 0.5, 0, 255).astype(np.uint8))
    if alpha is not None:
        out.putalpha(alpha)
    return out


def paste_render(img: Image.Image, render: Image.Image, box_mm: tuple, anchor: str = "bottom",
                 cover: bool = False, grade: float = 0.3) -> tuple[float, float, float]:
    """Fits the render into the box keeping its shape; anchor is top, centre or bottom. With cover=True the render
    fills the whole box and is cropped (centred) instead. `grade` is the strength of `retail_grade` applied to the
    picture (default 0.3, a light finishing touch: the colour comes from the render's lighting; 0 for a picture that
    is already graded, a drawing or a logo). Returns (x_mm, y_mm,
    mm_per_pixel) of the pasted render, so a point of the render (e.g. a `PX` line of a Blender render) maps to
    x_mm + px * mm_per_pixel on the canvas."""
    x0, y0, x1, y1 = (mm(v) for v in box_mm)
    render = render.convert("RGBA")
    pick = max if cover else min
    scale = pick((x1 - x0) / render.width, (y1 - y0) / render.height)
    render = render.resize((max(1, round(render.width * scale)), max(1, round(render.height * scale))), Image.LANCZOS)
    render = retail_grade(render, grade)
    x = x0 + (x1 - x0 - render.width) // 2
    y = {"top": y0, "centre": y0 + (y1 - y0 - render.height) // 2, "bottom": y1 - render.height}[anchor]
    if cover:
        part = render.crop((x0 - x, y0 - y, x1 - x, y1 - y))      # the part inside the box (the render covers it)
        img.paste(part, (x0, y0), part)
    else:
        img.paste(render, (x, y), render)
    return x / PX_PER_MM, y / PX_PER_MM, scale / PX_PER_MM


def backdrop(img: Image.Image, sky_top, sky_bottom, ground, horizon_mm: float, seed: int = 1) -> None:
    """A themed background for the hero picture, painted over the whole image: a sky gradient with a soft sun glow
    and a few blurred clouds, then three rolling hills that darken towards the front, then the ground colour. The
    model render (transparent, with its floor shadow) goes on top. Same seed, same hills."""
    rng = np.random.default_rng(seed)
    w, h = img.size
    gradient(img, sky_top, sky_bottom)
    r, blur = mm(45), mm(18)
    gx, gy, reach = round(w * 0.78), mm(10), r + 3 * blur          # the glow, blurred, fades out within `reach`
    glow_box = (max(0, gx - reach), max(0, gy - reach), min(w, gx + reach), min(h, gy + reach))
    glow = Image.new("L", (glow_box[2] - glow_box[0], glow_box[3] - glow_box[1]), 0)
    ImageDraw.Draw(glow).ellipse((gx - r - glow_box[0], gy - r - glow_box[1], gx + r - glow_box[0],
                                  gy + r - glow_box[1]), fill=150)
    img.paste((255, 250, 228), glow_box, glow.filter(ImageFilter.GaussianBlur(blur)))
    clouds = Image.new("L", img.size, 0)
    draw = ImageDraw.Draw(clouds)
    for _ in range(4):
        cx, cy = rng.uniform(0.05, 0.95) * w, rng.uniform(0.15, 0.45) * mm(horizon_mm)
        for _ in range(5):
            rx, ry = rng.uniform(6, 14), rng.uniform(3, 6)
            dx, dy = rng.uniform(-12, 12), rng.uniform(-2, 2)
            draw.ellipse((cx + mm(dx - rx), cy + mm(dy - ry), cx + mm(dx + rx), cy + mm(dy + ry)), fill=200)
    img.paste((255, 255, 255), (0, 0, w, h), clouds.filter(ImageFilter.GaussianBlur(mm(2.5))))
    base = _rgb(ground)
    x = np.arange(w)
    for i, (lift, shade) in enumerate(((-14, 0.55), (-6, 0.3), (2, 0.0))):
        phase, wave = rng.uniform(0, 2 * np.pi), rng.uniform(1.2, 2.2)
        top = mm(horizon_mm + lift) + mm(5) * np.sin(x / w * wave * np.pi + phase) + mm(2) * np.sin(x / w * 7 + phase)
        colour = tuple(int(c) for c in base + (_rgb(sky_bottom) - base) * shade)
        hill = Image.new("L", img.size, 0)
        ImageDraw.Draw(hill).polygon([(0, h), *zip(x[::8].tolist(), top[::8].tolist()), (w, top[-1]), (w, h)], fill=255)
        img.paste(colour, (0, 0, w, h), hill.filter(ImageFilter.GaussianBlur(mm(0.6 * (2 - i)))))


def callout(img: Image.Image, picture: Image.Image, centre_mm: tuple, d_mm: float, fill, ring,
            ring_mm: float = 1.2, name: str | None = None, tag_fill="#1d2b3a", tag_ink="white") -> None:
    """Round call-out of a transparent render (a minifigure, the cat): a coloured disc with a ring and a soft
    shadow, the trimmed picture fitted inside and cut to the circle. `name` adds a small rounded name tag
    (capitals, `tag_ink` on `tag_fill`, with a ring-coloured edge) across the bottom of the disc."""
    d, ring_px = mm(d_mm), mm(ring_mm)
    cx, cy = mm(centre_mm[0]), mm(centre_mm[1])
    box = (cx - d // 2 - ring_px, cy - d // 2 - ring_px, cx + d // 2 + ring_px, cy + d // 2 + ring_px)
    _soft_shadow(img, box, None)
    ImageDraw.Draw(img).ellipse(box, fill=ring)
    disc = Image.new("RGBA", (d, d), fill)
    pic = trim(picture)
    scale = min(d * 0.9 / pic.width, d * 0.92 / pic.height)
    pic = pic.resize((max(1, round(pic.width * scale)), max(1, round(pic.height * scale))), Image.LANCZOS)
    disc.alpha_composite(pic, ((d - pic.width) // 2, d - pic.height))
    mask = Image.new("L", (d * 4, d * 4), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, d * 4 - 1, d * 4 - 1), fill=255)
    img.paste(disc.convert("RGB"), (cx - d // 2, cy - d // 2), mask.resize((d, d), Image.LANCZOS))
    if name:
        size = d_mm * 0.13
        f = font(size, 700)
        tw = ImageDraw.Draw(img).textlength(name.upper(), font=f)
        h, pad, edge = mm(size * 1.55), mm(size * 0.55), max(1, mm(ring_mm * 0.6))
        ty = cy + d // 2 - h // 2
        tag = (round(cx - tw / 2 - pad), ty, round(cx + tw / 2 + pad), ty + h)
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle((tag[0] - edge, tag[1] - edge, tag[2] + edge, tag[3] + edge), h // 2 + edge, fill=ring)
        draw.rounded_rectangle(tag, h // 2, fill=tag_fill)
        draw.text((cx, ty + h / 2), name.upper(), font=f, fill=tag_ink, anchor="mm")


def info_column(img: Image.Image, x_mm: float, y_mm: float, width_mm: float, age: str, name: str, pieces: str,
                ink="white", rule=None, age_mm: float = 13, name_mm: float = 5.2) -> float:
    """The text column of a retail front: the age mark big ("6+"), a thin rule, the set name (wrapped), another
    rule, the piece count; all left-aligned from (x_mm, y_mm), `width_mm` wide, in `ink` (`rule` colour defaults to
    `ink`). Returns the y (mm) under the piece count."""
    draw = ImageDraw.Draw(img)
    rule = rule or ink
    lw = max(1, mm(0.35))
    x0, x1 = mm(x_mm), mm(x_mm + width_mm)
    big = font(age_mm, 700)
    draw.text((x0, mm(y_mm)), age, font=big, fill=ink, anchor="lt")
    y = y_mm + age_mm * 1.0 + 3
    draw.line((x0, mm(y), x1, mm(y)), fill=rule, width=lw)
    y += 2.4
    f = font(name_mm, 700)
    for line in _wrap(draw, name, f, x1 - x0):
        draw.text((x0, mm(y)), line, font=f, fill=ink, anchor="lt")
        y += name_mm * 1.25
    y += 1.2
    draw.line((x0, mm(y), x1, mm(y)), fill=rule, width=lw)
    y += 2.4
    draw.text((x0, mm(y)), pieces, font=font(name_mm * 0.95, 700), fill=ink, anchor="lt")
    return y + name_mm * 1.2


def starburst(img: Image.Image, centre_mm: tuple, r_mm: float, fill="#ffd21f", ring="#e8401c", points: int = 12,
              inner: float = 0.55, ring_mm: float = 1.6, seed: int = 3, text: str | None = None, ink="#e8401c",
              angle: float = 0) -> None:
    """A comic impact burst (where a ball hits, where a theft happens): a jagged star of `points` irregular spikes,
    `fill` inside a `ring` coloured border, optionally a short word ("!", "Hey!") in the middle."""
    rng = np.random.default_rng(seed)
    cx, cy = centre_mm
    n = points * 2
    a = np.radians(angle) + np.arange(n) / n * 2 * np.pi + rng.uniform(-0.12, 0.12, n)
    r = np.where(np.arange(n) % 2 == 0, r_mm * rng.uniform(0.85, 1.1, n), r_mm * inner * rng.uniform(0.9, 1.1, n))
    draw = ImageDraw.Draw(img)
    outer = [(mm(cx + (rr + ring_mm) * np.cos(t)), mm(cy + (rr + ring_mm) * np.sin(t))) for rr, t in zip(r, a)]
    draw.polygon(outer, fill=ring)
    draw.polygon([(mm(cx + rr * np.cos(t)), mm(cy + rr * np.sin(t))) for rr, t in zip(r, a)], fill=fill)
    if text:
        draw.text((mm(cx), mm(cy)), text, font=font(r_mm * 0.62, 700), fill=ink, anchor="mm",
                  stroke_width=max(1, mm(r_mm * 0.04)), stroke_fill="white")


def thought_bubble(img: Image.Image, box_mm: tuple, tail_mm: tuple, picture: Image.Image | None = None,
                   fill="white", ink="#1d2b3a", line_mm: float = 0.9, seed: int = 5) -> None:
    """A comic thought bubble: a cloud of overlapping round puffs filling `box_mm` with a dark outline and a soft
    shadow, two or three shrinking puffs trailing to `tail_mm` (the thinker's head), and `picture` (what they think
    of: a transparent render or drawing) fitted inside."""
    rng = np.random.default_rng(seed)
    x0, y0, x1, y1 = box_mm
    cx, cy, rx, ry = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
    k = 11
    puffs = []
    for i in range(k):
        t = i / k * 2 * np.pi + rng.uniform(-0.1, 0.1)
        pr = min(rx, ry) * rng.uniform(0.32, 0.42)
        puffs.append((cx + (rx - pr) * np.cos(t), cy + (ry - pr) * np.sin(t), pr))
    puffs.append((cx, cy, min(rx, ry) * 0.8))
    tx, ty = tail_mm
    reach = 1 / max(np.hypot((tx - cx) / rx, (ty - cy) / ry), 1e-6)      # where the line to the tail leaves the cloud
    ex, ey = cx + (tx - cx) * reach, cy + (ty - cy) * reach
    trail = [(ex + (tx - ex) * f, ey + (ty - ey) * f, min(rx, ry) * s)
             for f, s in ((0.3, 0.14), (0.62, 0.09), (0.9, 0.055))]
    lw = mm(line_mm)
    mask = Image.new("L", img.size, 0)
    md = ImageDraw.Draw(mask)
    for px, py, pr in puffs + trail:
        md.ellipse((mm(px - pr), mm(py - pr), mm(px + pr), mm(py + pr)), fill=255)
    off = mm(0.9)
    shadow = Image.new("L", img.size, 0)
    shadow.paste(mask.point(lambda v: v * 90 // 255), (off, off))
    img.paste((0, 0, 0), (0, 0), shadow.filter(ImageFilter.GaussianBlur(mm(1))))
    img.paste(ink, (0, 0), mask.filter(ImageFilter.MaxFilter(2 * (lw // 2) + 1)))
    img.paste(fill, (0, 0), mask)
    if picture is not None:
        pic = trim(picture)
        scale = min(rx * 1.15 / pic.width, ry * 1.15 / pic.height) * PX_PER_MM
        pic = pic.resize((max(1, round(pic.width * scale)), max(1, round(pic.height * scale))), Image.LANCZOS)
        img.paste(pic.convert("RGB"), (mm(cx) - pic.width // 2, mm(cy) - pic.height // 2), pic.getchannel("A"))


def number_badge(img: Image.Image, centre_mm: tuple, d_mm: float, number: str, fill, ink) -> None:
    """A round numbered marker with a white ring, as on play-feature panels."""
    cx, cy, r = mm(centre_mm[0]), mm(centre_mm[1]), mm(d_mm / 2)
    ring = max(1, mm(d_mm * 0.08))
    draw = ImageDraw.Draw(img)
    draw.ellipse((cx - r - ring, cy - r - ring, cx + r + ring, cy + r + ring), fill="white")
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=fill)
    draw.text((cx, cy), str(number), font=font(d_mm * 0.62, 700), fill=ink, anchor="mm")


def feature_panel(img: Image.Image, picture: Image.Image, box_mm: tuple, number: str | None, accent, ink,
                  border_mm: float = 1.0, radius_mm: float = 3) -> None:
    """A play-feature picture for the back of the box: the render fills a rounded panel with a white border and a
    soft shadow; `number` (1, 2, 3 ...) sits in a round marker on its top-left corner."""
    x0, y0, x1, y1 = box_mm
    rounded_panel(img, box_mm, "white", radius_mm)
    ix0, iy0, ix1, iy1 = (mm(v) for v in (x0 + border_mm, y0 + border_mm, x1 - border_mm, y1 - border_mm))
    layer = Image.new("RGB", (ix1 - ix0, iy1 - iy0), "white")         # a transparent render sits on white
    paste_render(layer, picture, (0, 0, layer.width / PX_PER_MM, layer.height / PX_PER_MM), "centre", cover=True)
    mask = Image.new("L", layer.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, layer.width - 1, layer.height - 1),
                                           mm(max(0.5, radius_mm - border_mm)), fill=255)
    img.paste(layer, (ix0, iy0), mask)
    if number is not None:
        d = min(x1 - x0, y1 - y0) * 0.22
        number_badge(img, (x0 + d * 0.45, y0 + d * 0.45), d, number, accent, ink)


def arrow(img: Image.Image, start_mm: tuple, end_mm: tuple, colour, width_mm: float = 1.2, bend: float = 0.25) -> None:
    """A curved arrow from start to end (e.g. from a feature panel to the spot in the big picture) with a white
    outline so it reads on any background. `bend` bows the curve sideways as a fraction of its length."""
    (ax, ay), (bx, by) = start_mm, end_mm
    nx, ny = -(by - ay), bx - ax
    cx, cy = (ax + bx) / 2 + nx * bend, (ay + by) / 2 + ny * bend
    t = np.linspace(0, 1, 40)[:, None]
    pts = (1 - t) ** 2 * np.array([ax, ay]) + 2 * (1 - t) * t * np.array([cx, cy]) + t ** 2 * np.array([bx, by])
    head = width_mm * 3.2
    dx, dy = pts[-1] - pts[-4]
    length = max(np.hypot(dx, dy), 1e-6)
    ux, uy = dx / length, dy / length
    base = (bx - ux * head, by - uy * head)
    tri = [(bx, by), (base[0] - uy * head * 0.6, base[1] + ux * head * 0.6), (base[0] + uy * head * 0.6, base[1] - ux * head * 0.6)]
    keep = np.hypot(*(pts - np.array([bx, by])).T) >= head * 0.8
    keep[:2] = keep[:2] | (keep.sum() < 2)       # a very short arrow is nearly all head: keep a stub of the line
    line = [(mm(x), mm(y)) for x, y in pts[keep]]
    draw = ImageDraw.Draw(img)
    for fill, extra in (("white", width_mm * 0.9), (colour, 0)):
        draw.line(line, fill=fill, width=max(1, mm(width_mm + extra)), joint="curve")
        grow = 1 + extra / head * 2.2
        tip = [(mm(bx + (x - bx) * grow + ux * extra * 0.6), mm(by + (y - by) * grow + uy * extra * 0.6)) for x, y in tri]
        draw.polygon(tip, fill=fill)


def info_box(img: Image.Image, box_mm: tuple, big: str, small: str, fill, ink) -> None:
    """The age-and-pieces box of a retail front: a big line ("6+") over a small one ("71 pcs")."""
    x0, y0, x1, y1 = box_mm
    rounded_panel(img, box_mm, fill, min(x1 - x0, y1 - y0) * 0.12)
    split = y0 + (y1 - y0) * 0.64
    pad = (x1 - x0) * 0.1
    draw = ImageDraw.Draw(img)
    fit_text(draw, (x0 + pad, y0 + pad * 0.6, x1 - pad, split), big, 700, ink, align="center")
    fit_text(draw, (x0 + pad, split + pad * 0.2, x1 - pad, y1 - pad * 0.6), small, 700, ink, align="center")


def vertical_text(img: Image.Image, box_mm: tuple, text: str, weight: int, fill, clockwise: bool = False) -> None:
    """fit_text turned by 90 degrees (reading bottom to top, or top to bottom with clockwise=True), for the set
    name along a narrow side of the box."""
    x0, y0, x1, y1 = (mm(v) for v in box_mm)
    layer = Image.new("RGBA", (y1 - y0, x1 - x0), (0, 0, 0, 0))
    fit_text(ImageDraw.Draw(layer), (0, 0, (y1 - y0) / PX_PER_MM, (x1 - x0) / PX_PER_MM), text, weight, fill,
             align="center")
    layer = layer.rotate(-90 if clockwise else 90, expand=True)
    img.paste(layer, (x0, y0), layer)


def edge_strip(img: Image.Image, colour, top_mm: float, side_mm: float, side: str = "left", line=None,
               line_mm: float = 1.0) -> None:
    """The theme colour as an L-shaped frame: a strip along the top edge (`top_mm` high, from the outer edge of the
    bleed) and one down the left or right edge (`side_mm` wide). `line` adds a thin accent line along the inner edges.
    Either width may be 0 (top strip only, or side strip only)."""
    if side not in ("left", "right"):
        raise ValueError(f"side must be left or right, not {side!r}")
    draw = ImageDraw.Draw(img)
    w, top, wide = img.width, mm(top_mm), mm(side_mm)
    x0, x1 = (0, wide) if side == "left" else (w - wide, w)
    if line is not None:
        lw = mm(line_mm)
        if top:
            draw.rectangle((0, 0, w, top + lw - 1), fill=line)
        if wide:
            draw.rectangle((x0 - lw if side == "right" else x0, 0, x1 + lw - 1 if side == "left" else x1, img.height),
                           fill=line)
    if top:
        draw.rectangle((0, 0, w, top - 1), fill=colour)
    if wide:
        draw.rectangle((x0, 0, x1 - 1, img.height), fill=colour)


def corner_wedge(img: Image.Image, colour, corner: str = "top-left", w_mm: float = 60, h_mm: float = 40, line=None,
                 line_mm: float = 1.5) -> None:
    """A right-angled triangle of theme colour in one corner of the canvas, `w_mm` along the horizontal edge and
    `h_mm` along the vertical one, with an optional accent line along its long side."""
    corners = {"top-left": (0, 0), "top-right": (1, 0), "bottom-left": (0, 1), "bottom-right": (1, 1)}
    if corner not in corners:
        raise ValueError(f"corner must be one of {', '.join(corners)}, not {corner!r}")
    fx, fy = corners[corner]
    cx, cy = fx * img.width, fy * img.height
    sx, sy = (1 if fx == 0 else -1), (1 if fy == 0 else -1)
    draw = ImageDraw.Draw(img)
    if line is not None:
        grow = mm(line_mm) * 1.5
        draw.polygon([(cx, cy), (cx + sx * (mm(w_mm) + grow), cy), (cx, cy + sy * (mm(h_mm) + grow))], fill=line)
    draw.polygon([(cx, cy), (cx + sx * mm(w_mm), cy), (cx, cy + sy * mm(h_mm))], fill=colour)


def top_band(img: Image.Image, colour, depth_mm: float | tuple, line=None, line_mm: float = 1.6, sag_mm: float = 0,
             gradient: float = 0.15, reach: float = 1.0) -> None:
    """A band along the top edge that can run on round the box: its lower edge is `depth_mm` below the canvas top
    (like `band`), or `(left, right)` depths at the two trim edges with a smooth curve between them that is flat at
    both corners, so it meets the neighbouring sides' bands level (see `end_band_depths`). `sag_mm` bows the middle
    down (0 at the corners). `line` adds a thin accent line of `line_mm` under the band, following its edge.
    `reach` (0-1) ends the curve that share of the width from the left; past it the edge stays at the right depth:
    a deep left depth with reach about 0.6 gives the sweeping header that runs down the left side into the text
    column (look `sweep`)."""
    left, right = (depth_mm, depth_mm) if isinstance(depth_mm, (int, float)) else depth_mm
    if not 0 < reach <= 1:
        raise ValueError(f"reach must be above 0 and at most 1, not {reach!r}")
    w = img.width
    xs = np.linspace(0, w, 400)
    trim_w = (w / PX_PER_MM - 2 * BLEED) * reach
    t = np.clip((xs / PX_PER_MM - BLEED) / trim_w, 0, 1)
    edge = left + (right - left) * t * t * (3 - 2 * t) + sag_mm * np.sin(t * np.pi)
    edge_px = edge * PX_PER_MM
    if line is not None:
        ImageDraw.Draw(img).polygon([(0, 0), *zip(xs, edge_px + mm(line_mm)), (w, 0)], fill=line)
    layer = Image.new("RGB", img.size)
    band(layer, 0, float(edge.max()) + 1, colour, gradient)
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).polygon([(0, 0), *zip(xs, edge_px), (w, 0)], fill=255)
    img.paste(layer, (0, 0), mask)


def end_band_depths(side: str, front_mm: float, back_mm: float) -> tuple[float, float]:
    """The `(left, right)` depths of `top_band` on an end so it carries the band from the back's depth to the front's:
    seen from outside, the left end has the back at its left edge and the front at its right, the right end the
    other way round. Use the depths the front and back bands have at their corners."""
    if side == "left":
        return back_mm, front_mm
    if side == "right":
        return front_mm, back_mm
    raise ValueError(f"only the ends (left, right) join front and back, not {side!r}")


def step_corner(img: Image.Image, colour, top_mm: float, side_mm: float, depth_mm: float, step_mm: float = 5,
                run_mm: float | None = None, line=None, line_mm: float = 1.2) -> None:
    """The theme colour as a corner with a stepped brick edge (look `sweep`): a strip along the top (`top_mm` high)
    and a column down the left (`side_mm` wide) to `depth_mm`, joined by a staircase of `step_mm` steps that climbs
    from the column's right edge to the strip over `run_mm` (default `side_mm`); the column's foot steps down to the
    left edge the same way. `line` adds a thin accent line along the stepped edge."""
    run = side_mm if run_mm is None else run_mm
    rise = max(depth_mm - top_mm, step_mm) * 0.35
    n_in = max(1, round(run / step_mm))
    n_foot = max(1, round(side_mm / step_mm))
    pts = [(0, 0), (img.width / PX_PER_MM, 0), (img.width / PX_PER_MM, top_mm)]
    for i in range(n_in):                       # down the inner staircase, right to left
        x = side_mm + run * (n_in - i) / n_in
        y = top_mm + rise * i / n_in
        pts += [(x, y), (x, top_mm + rise * (i + 1) / n_in)]
    foot = depth_mm - max(depth_mm - top_mm, step_mm) * 0.25
    pts += [(side_mm, top_mm + rise), (side_mm, foot)]
    for i in range(n_foot):                     # the column's foot steps down to the left edge
        x = side_mm * (n_foot - i - 1) / n_foot
        y = foot + (depth_mm - foot) * (i + 1) / n_foot
        pts += [(side_mm * (n_foot - i) / n_foot, y), (x, y)]
    pts.append((0, depth_mm))
    poly = [(mm(x), mm(y)) for x, y in pts]
    draw = ImageDraw.Draw(img)
    if line is not None:
        draw.line(poly[2:] + [poly[-1]], fill=line, width=max(1, 2 * mm(line_mm)), joint="curve")
    draw.polygon(poly, fill=colour)


def cloud_edge(img: Image.Image, colour, y_mm: float, puff_mm: float = 8, side: str = "top", cloud="white",
               outline=None, outline_mm: float = 0.6, seed: int = 1) -> None:
    """A frame edge made of clouds (look `dream`): the theme colour from the top (or bottom) edge of the canvas to
    `y_mm`, and a row of puffy `cloud` circles about `puff_mm` in radius along that line, between the colour and the
    picture. `outline` draws a thin rim round each puff."""
    if side not in ("top", "bottom"):
        raise ValueError(f"side must be top or bottom, not {side!r}")
    rng = np.random.default_rng(seed)
    draw = ImageDraw.Draw(img)
    y = mm(y_mm)
    draw.rectangle((0, 0, img.width, y) if side == "top" else (0, y, img.width, img.height), fill=colour)
    x, puffs = -mm(puff_mm) / 2, []
    while x < img.width + mm(puff_mm):
        r = mm(puff_mm) * rng.uniform(0.7, 1.2)
        puffs.append((x, y + (rng.uniform(-0.2, 0.2) * r), r))
        x += r * 1.3
    if outline is not None:
        o = mm(outline_mm)
        for cx, cy, r in puffs:
            draw.ellipse((cx - r - o, cy - r - o, cx + r + o, cy + r + o), fill=outline)
    for cx, cy, r in puffs:
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=cloud)


def pixel_edge(img: Image.Image, colour, depth_mm: float, cell_mm: float = 4, rough: int = 2, side: str = "top",
               shade=None, seed: int = 1) -> None:
    """A frame strip with a blocky pixel edge (look `pixel`): the colour `depth_mm` in from the top, left or bottom
    edge, and each `cell_mm` column of the edge reaching 0 to `rough` cells further in at random, a stepped pixel-art
    edge. `shade` paints a darker cell here and there inside the strip."""
    if side not in ("top", "left", "bottom"):
        raise ValueError(f"side must be top, left or bottom, not {side!r}")
    rng = np.random.default_rng(seed)
    draw = ImageDraw.Draw(img)
    cell, depth = mm(cell_mm), mm(depth_mm)
    length = img.height if side == "left" else img.width
    for i in range(0, length, cell):
        reach = depth + cell * int(rng.integers(0, rough + 1))
        for j in range(0, reach, cell):
            fill = shade if shade is not None and rng.random() < 0.15 else colour
            if side == "top":
                box = (i, j, i + cell - 1, min(j + cell, reach) - 1)
            elif side == "bottom":
                box = (i, img.height - min(j + cell, reach), i + cell - 1, img.height - j - 1)
            else:
                box = (j, i, min(j + cell, reach) - 1, i + cell - 1)
            draw.rectangle(box, fill=fill)


def cutout_head(img: Image.Image, portrait: Image.Image, centre_mm: tuple, height_mm: float, name: str | None = None,
                ink="white", name_outline="#222222", outline="white", outline_mm: float = 0.8, share: float = 0.5,
                name_mm: float | None = None) -> tuple[float, float, float, float]:
    """A character as a cut-out: the top `share` of a transparent standing-figure render (head and shoulders), scaled
    to `height_mm`, with a white outline and a soft shadow, centred on `centre_mm`; the name in capitals just below
    (`ink` with a dark outline, so it reads on a photo). Returns the box it covers in mm (without the name)."""
    pic = trim(portrait, 0.0)
    pic = pic.crop((0, 0, pic.width, max(1, round(pic.height * share))))
    h = mm(height_mm)
    pic = pic.resize((max(1, round(pic.width * h / pic.height)), h), Image.LANCZOS)
    pad = mm(outline_mm) + mm(1.5)
    alpha = Image.new("L", (pic.width + 2 * pad, pic.height + 2 * pad), 0)
    alpha.paste(pic.getchannel("A"), (pad, pad))
    ring = alpha.filter(ImageFilter.MaxFilter(2 * max(1, mm(outline_mm) // 2) + 1)) if outline_mm else alpha
    shadow = ring.filter(ImageFilter.GaussianBlur(mm(0.8))).point(lambda a: a * 120 // 255)
    x = mm(centre_mm[0]) - alpha.width // 2
    y = mm(centre_mm[1]) - alpha.height // 2
    off = mm(0.6)
    img.paste((0, 0, 0), (x + off, y + off, x + off + alpha.width, y + off + alpha.height), shadow)
    if outline_mm:
        img.paste(outline, (x, y, x + alpha.width, y + alpha.height), ring)
    img.paste(pic.convert("RGB"), (x + pad, y + pad), pic.getchannel("A"))
    box = ((x + pad) / PX_PER_MM, (y + pad) / PX_PER_MM, (x + pad + pic.width) / PX_PER_MM, (y + pad + pic.height) / PX_PER_MM)
    if name:
        size = name_mm or height_mm * 0.16
        draw = ImageDraw.Draw(img)
        draw.text((mm(centre_mm[0]), mm(box[3] + size * 0.3)), name.upper(), font=font(size, 700), fill=ink,
                  anchor="ma", stroke_width=max(1, mm(size * 0.09)), stroke_fill=name_outline)
    return box


def save_side(img: Image.Image, project_dir: Path, side: str) -> Path:
    """Writes art/<side>.png; raises when the image is not exactly the side's size with bleed."""
    data = load(project_dir)
    set_dpi(print_dpi(data))
    w, h = side_size(data, side)
    expected = (mm(w + 2 * BLEED), mm(h + 2 * BLEED))
    if img.size != expected:
        raise ValueError(f"{side} art is {img.size[0]}x{img.size[1]} px, expected {expected[0]}x{expected[1]}")
    target = Path(project_dir) / "art" / f"{side}.png"
    target.parent.mkdir(exist_ok=True)
    img.save(target, dpi=(DPI, DPI))
    return target
