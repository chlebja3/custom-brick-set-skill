"""Print preflight: checks the print PDFs before they go to the print shop and explains problems in plain language.

    python preflight.py PROJECT

Checks PROJECT/print/box.pdf, instructions.pdf and instructions_imposed.pdf (and box_<sheet>_parts.pdf when present):
page sizes, trim boxes (crop marks) on the box pages, picture sharpness (300 dpi or more), leftover magenta
placeholders and the booklet page count. When project.json names a model, it also runs build_check.py on it (no parts
inside each other or floating).
Exit code 1 with the list of problems, 0 with "ready to send".
"""
import argparse
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from pypdf import Configuration, PdfReader, apply_configuration
from pypdf.generic import ContentStream

import box_net
import build_check
import studio_data
from boxkit import MAGENTA
from fit_check import booklet_size
from instructions import BLEED, pick_sheet
from legoset import project

MM_PER_PT = 25.4 / 72
TOLERANCE = 0.5                 # mm
MIN_DPI = 300
MAGENTA_TOLERANCE = 8
MAGENTA_PIXELS = 200
STRIP = 500                     # pixel rows per magenta-check step
IMAGE_MARGIN = 1.25             # pypdf may decode a picture with this much more memory than its pixels need
CHECKS = {                      # every check, by key, as it reads when it passes (the studio's Print tab lists these)
    "buildable": "The model can be built: no parts inside each other or floating",
    "perforation": "The print shop can perforate the push-tab lids",
    "built": "Every print file is built",
    "sizes": "The box sheet and booklet pages have the right size",
    "trim": "Every box page has a trim box (where to cut)",
    "sharp": f"Pictures are sharp enough, {MIN_DPI} dpi or more",
    "magenta": "No magenta placeholder colour is left",
    "count": "The booklet has a multiple of 4 pages",
}


def page_size(page) -> tuple:
    return float(page.mediabox.width) * MM_PER_PT, float(page.mediabox.height) * MM_PER_PT


def placements(page) -> dict:
    """Width and height in points of every image drawn on the page, by name, from the transformation matrices."""
    found = {}
    stack = []
    ctm = np.eye(3)
    for operands, operator in ContentStream(page.get_contents(), page.pdf).operations:
        if operator == b"q":
            stack.append(ctm)
        elif operator == b"Q" and stack:
            ctm = stack.pop()
        elif operator == b"cm":
            a, b, c, d, e, f = (float(v) for v in operands)
            ctm = np.array([[a, b, 0], [c, d, 0], [e, f, 1]]) @ ctm
        elif operator == b"Do":
            found[str(operands[0]).lstrip("/")] = (math.hypot(ctm[0, 0], ctm[0, 1]), math.hypot(ctm[1, 0], ctm[1, 1]))
    return found


def image_limit(width: int, height: int, components: int = 3, bits: int = 8) -> int:
    """Bytes pypdf may use to decode one picture of width x height pixels: its pixels as Pillow holds them (4 bytes
    each for colour), one PNG predictor byte per row, and IMAGE_MARGIN; never below pypdf's own default limits. pypdf
    refuses bigger pictures (75 MB) to guard against hostile files, but a 600 dpi box net is one picture of several
    hundred MB, so each picture gets the room its own size needs, and no more."""
    raw = width * height * max(4 if components > 1 else 1, -(-components * bits // 8)) + height
    return max(int(raw * IMAGE_MARGIN), Configuration.image_maximum_buffer_size)


def picture_sizes(page) -> list:
    """(width, height, components, bits) of every image XObject of the page, read from its dictionary (no decoding)."""
    out = []
    xobjects = (page.get("/Resources") or {}).get("/XObject") or {}
    for ref in xobjects.values():
        obj = ref.get_object()
        if obj.get("/Subtype") != "/Image":
            continue
        space = obj.get("/ColorSpace")
        space = space.get_object() if space is not None else None
        name = space[0] if isinstance(space, list) else space
        components = {"/DeviceGray": 1, "/CalGray": 1, "/DeviceCMYK": 4}.get(name, 3)
        out.append((int(obj["/Width"]), int(obj["/Height"]), components, int(obj.get("/BitsPerComponent", 8))))
    return out


def check_images(path: Path, reader: PdfReader, blurry: list, magentas: list) -> None:
    """Sharpness and magenta placeholders, one page and one image at a time to keep memory modest. Each page's
    pictures are allowed exactly the decoding room their sizes need (image_limit): the skill's own big print pages
    pass, at any box size and print_dpi."""
    with apply_configuration(maximum_declared_stream_length=max(path.stat().st_size,
                                                                Configuration.maximum_declared_stream_length)):
        for n, page in enumerate(reader.pages, 1):
            sizes = picture_sizes(page)
            limit = max([image_limit(*size) for size in sizes] or [Configuration.image_maximum_buffer_size])
            pixels = max([w * h for w, h, _, _ in sizes] or [0])
            guard = Image.MAX_IMAGE_PIXELS              # Pillow's decompression-bomb limit: our own pictures pass
            Image.MAX_IMAGE_PIXELS = None if guard is None else max(guard, pixels)
            try:
                with apply_configuration(image_maximum_buffer_size=limit, zlib_maximum_output_length=limit,
                                         stream_decoding_work_maximum_length=max(
                                             2 * limit, Configuration.stream_decoding_work_maximum_length)):
                    check_page_images(path.name, n, page, blurry, magentas)
            finally:
                Image.MAX_IMAGE_PIXELS = guard


def check_page_images(name: str, n: int, page, blurry: list, magentas: list) -> None:
    """Adds (file, page, problem) to blurry and magentas; report() joins the pages of one problem into one line."""
    placed = placements(page)
    page_w, page_h = page_size(page)
    images = page.images
    for i in range(len(images)):
        image = images[i]
        w_pt, h_pt = placed.get(image.name.rsplit(".", 1)[0], (None, None))
        if w_pt is None and placed:     # matplotlib shares one image list between pages: drawn on another page
            continue
        if w_pt is None:                # placement unreadable: assume a full-page picture
            w_pt, h_pt = page_w / MM_PER_PT, page_h / MM_PER_PT
        pil = image.image
        dpi = min(pil.width / (w_pt / 72), pil.height / (h_pt / 72))
        if round(dpi) < MIN_DPI:        # a page size that is not a whole number of pixels rounds down a little
            blurry.append((name, n, f"a picture is only {dpi:.0f} dpi, below the {MIN_DPI} dpi a print shop needs, so "
                                    f"it would print blurry. Rebuild it from a larger source image or at a higher print "
                                    f"resolution."))
        magenta = 0
        for y in range(0, pil.height, STRIP):           # in strips, so no full-size copies of the picture are made
            strip = np.asarray(pil.crop((0, y, pil.width, min(pil.height, y + STRIP))).convert("RGB")).astype(np.int16)
            magenta += int((np.abs(strip - MAGENTA).max(axis=2) <= MAGENTA_TOLERANCE).sum())
        if magenta > MAGENTA_PIXELS:
            magentas.append((name, n, "bright magenta placeholder colour is still showing. Replace the placeholder "
                                      "(usually a missing logo or picture) with the real artwork and rebuild."))
        del pil


def check_sizes(path: Path, reader: PdfReader, expected: list, problems: list) -> None:
    """expected: one (w, h) in mm per page, in order. Adds a problem line, or (file, page, problem) per page."""
    if len(reader.pages) != len(expected):
        problems.append(f"{path.name} has {len(reader.pages)} pages but should have {len(expected)} pages. "
                        f"Rebuild the file; do not add or remove pages by hand.")
        return
    for n, (page, want) in enumerate(zip(reader.pages, expected), 1):
        w, h = page_size(page)
        if abs(w - want[0]) > TOLERANCE or abs(h - want[1]) > TOLERANCE:
            problems.append((path.name, n, f"page size is {w:.1f} x {h:.1f} mm but it should be {want[0]:.1f} x "
                                           f"{want[1]:.1f} mm. Rebuild the file; do not resize it by hand."))


def check_trim(path: Path, reader: PdfReader, problems: list) -> None:
    """Box pages need a TrimBox inside the page: it tells the print shop where to cut and comes with the crop marks."""
    for n, page in enumerate(reader.pages, 1):
        if [float(v) for v in page.trimbox] == [float(v) for v in page.mediabox]:
            problems.append((path.name, n, "no trim box and no crop marks, so the print shop cannot see where to cut. "
                                           "Rebuild it with box_net.py."))


def check_perforation(data: dict) -> list:
    """A push-tab box needs a perforated half circle in each end lid; the print shop must be able to do it. The problem
    starts with "box.pdf: " so that the studio's Print tab files it under the box."""
    if project.box_style(data) != "push_tab":
        return []
    answer = project.perforation(data)
    if answer is None:
        return ["box.pdf: The push-tab box needs perforation in the end lids, and nobody has asked the print shop yet: ask the "
                "print shop whether they can perforate, then set print.perforation to true or false in project.json."]
    if not answer:
        return ["box.pdf: The push-tab box needs perforation, but the print shop cannot perforate. Choose box.style end_flaps "
                "(or lid_base) instead."]
    return []


def check_buildable(project_dir: Path, data: dict) -> list:
    """build_check.py's problems of the live model, each line starting with the model's file name."""
    if not data.get("model"):
        return []
    path = project_dir / data["model"]
    if not path.is_file():
        return [f"{path.name} (the model) is missing, so it could not be checked."]
    return [f"{path.name}: {problem['text']}" for problem in build_check.check(project_dir)]


def pages_text(pages: list) -> str:
    """"page 3", "pages 1–32" or "pages 1, 3, 5–7": consecutive pages as a range."""
    runs = []
    for n in sorted(set(pages)):
        if runs and n == runs[-1][1] + 1:
            runs[-1][1] = n
        else:
            runs.append([n, n])
    listed = ", ".join(str(a) if a == b else f"{a}–{b}" for a, b in runs)
    return f"page {listed}" if len(runs) == 1 and runs[0][0] == runs[0][1] else f"pages {listed}"


def grouped(items: list) -> list:
    """Problem lines: a plain line stays as it is; (file, page, problem) items with the same file and problem become
    one line "file, pages 1–32: problem", in the order the problems were first found."""
    lines, pages = [], {}
    for item in items:
        if isinstance(item, str):
            lines.append(item)
            continue
        name, n, text = item
        if (name, text) not in pages:
            pages[(name, text)] = []
            lines.append((name, text))
        pages[(name, text)].append(n)
    return [line if isinstance(line, str) else f"{line[0]}, {pages_text(pages[line])}: {line[1]}" for line in lines]


def check(project_dir: Path) -> list:
    """Plain-language problems of the print files of a project (empty when they are ready to send)."""
    return report(project_dir)[0]


def report(project_dir: Path) -> tuple[list, list]:
    """(problems, passed): the problems as check() gives them, and the CHECKS texts of the checks that found nothing.
    When a print file is missing, its checks could not run, so then only the perforation and build checks can pass.
    The build check applies only when project.json names a model."""
    project_dir = Path(project_dir)
    data = project.load(project_dir)
    project.box_colours(data)
    box_pages = [piece["page"] for piece in box_net.nets(data, None)] * 2       # art pages, then line pages
    found = {key: [] for key in CHECKS}
    found["perforation"] = check_perforation(data)
    found["buildable"] = check_buildable(project_dir, data)
    booklet = data.get("booklet") or dict(zip("wh", booklet_size(data["box"]["w"], data["box"]["h"])))
    booklet_page = (booklet["w"] + 2 * BLEED, booklet["h"] + 2 * BLEED)
    sheet = pick_sheet(booklet["w"], booklet["h"])
    print_dir = project_dir / "print"
    required = [("box.pdf", box_pages, "box_net.py"), ("instructions.pdf", booklet_page, "instructions.py"),
                ("instructions_imposed.pdf", sheet[1:], "instructions.py")]
    for name, size, tool in required:
        path = print_dir / name
        if not path.exists():
            found["built"].append(f"{name} is not built yet. Run {tool} to build it.")
            continue
        reader = PdfReader(path)
        check_sizes(path, reader, size if name == "box.pdf" else [size] * len(reader.pages), found["sizes"])
        if name == "box.pdf":
            check_trim(path, reader, found["trim"])
        check_images(path, reader, found["sharp"], found["magenta"])
        if name == "instructions.pdf" and len(reader.pages) % 4:
            found["count"].append(f"{name} has {len(reader.pages)} pages, but a stapled booklet needs a multiple of 4. "
                                  f"Rebuild it with instructions.py, which adds the blank pages.")
    for path in sorted(print_dir.glob("box_*_parts.pdf")):
        reader = PdfReader(path)
        check_trim(path, reader, found["trim"])
        check_images(path, reader, found["sharp"], found["magenta"])
    problems = [p for key in CHECKS for p in grouped(found[key])]
    ran = ("buildable", "perforation") if found["built"] else tuple(CHECKS)
    applies = [key for key in ran if (key != "perforation" or project.box_style(data) == "push_tab")
               and (key != "buildable" or data.get("model"))]
    return problems, [CHECKS[key] for key in applies if not found[key]]


def main(argv: list = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    args = ap.parse_args(argv)
    problems, passed = report(args.project)
    pieces = project.load(args.project).get("pieces")
    studio_data.try_publish(lambda: studio_data.publish(args.project, "print", {
        "preflight": {"ok": not problems, "problems": problems, "passed": passed, "time": studio_data.now()}}))
    if problems:
        print("Not ready to send to the print shop:")
        for line in problems:
            print(f"  - {line}")
    else:
        print("Ready to send.")
    if pieces:
        print(f"Reminder: the project says {pieces} pieces. Check that the number printed on the box and booklet matches.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
