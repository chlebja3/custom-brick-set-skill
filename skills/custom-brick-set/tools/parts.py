"""Bill of materials and order exports.

    python parts.py PROJECT [--no-spares] [--unverified-ok]

Writes PROJECT/orders/bricklink_wanted.xml (BrickLink wanted list, Brick Owl imports it too; only with a Rebrickable
key), orders/pick_a_brick_upload.csv (elementId,quantity for Pick a Brick's "Upload list"),
orders/pick_a_brick_checklist.csv (the same with part, colour names and other element ids, for checking) and
orders/parts_report.md, seeds the items of orders/quotes.json (keys "BrickLink part|BrickLink colour", for
compare.py), and updates project.json -> pieces (the piece count without spares, a minifig torso with its
arms and hands counted as one piece; the order files list arms and hands as their own parts, as the shops sell them).

With a Rebrickable API key (ROOT/tools/rebrickable_key.txt, optional) every list is written: only the API gives
BrickLink part and colour ids, and a wanted list without colours matches any colour. With a key nothing is written
after a 403/429 from Rebrickable, when a part has no BrickLink colour, or (without --unverified-ok) when Rebrickable
does not know a part.
Without a key the public CSV catalog (catalog.py ROOT download) gives the element ids: the Pick a Brick lists, the
report and the quotes.json items (keys "Rebrickable part|colour name") are written, the BrickLink wanted list is not
(an old one is removed, it would no longer match the model), and the tool says so.
"""
import argparse
import csv
import io
import json
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree

from catalog import Catalog
from legoset import project, torso
from legoset.ldraw import Library, base_part, library
from legoset.mpd import Model

SMALL_MM = 8
MM_PER_LDU = 0.4


def bom(placements: list, lib: Library = None) -> dict:
    """{(ldraw part, ldraw colour): quantity} of every part to order (minifig arms and hands included); custom parts
    are counted as their base part."""
    counts = Counter()
    for part, colour, _matrix, _path in placements:
        counts[(base_part(part, lib) if lib else part, colour)] += 1
    return dict(counts)


def piece_count(parts: dict) -> int:
    """The number of parts in a bom (to order)."""
    return sum(parts.values())


def _torso_items(placements: list) -> list:
    return [(part, m, path) for part, _, m, path in placements]


def model_pieces(placements: list, lib: Library) -> int:
    """The piece count of the model (for the box and project.json): a minifig torso with the arms and hands on it is
    one piece, as a real torso comes assembled."""
    return len(placements) - len(torso.attach(lib, _torso_items(placements)))


def torso_notes(placements: list, lib: Library) -> list:
    """One line per kind of minifig torso unit: the torso and the arm and hand parts and colours that go with it."""
    count = Counter()
    for unit in torso.units(lib, _torso_items(placements)):
        names = [f"{base_part(placements[k][0], lib)} colour {placements[k][1]}" for k in unit]
        count[(names[0], tuple(sorted(Counter(names[1:]).items())))] += 1
    return [f"- {n}x torso {head} with " + ", ".join(f"{q}x {name}" for name, q in rest)
            for (head, rest), n in sorted(count.items())]


def spares(parts: dict, lib: Library) -> dict:
    """Quantities to order: +1 for parts no bigger than 8 mm (+2 from 10 pieces up), others unchanged."""
    out = {}
    for (part, colour), qty in parts.items():
        size = (lib.bbox(part)[1] - lib.bbox(part)[0]).max() * MM_PER_LDU
        extra = (2 if qty >= 10 else 1) if size <= SMALL_MM else 0
        out[(part, colour)] = qty + extra
    return out


KEYLESS_NOTE = (
    "Made without a Rebrickable API key: the Pick a Brick lists and this report come from Rebrickable's public CSV "
    "catalog (LEGO element ids). There is no BrickLink / Brick Owl wanted list: it needs BrickLink part and colour "
    "ids, which only the Rebrickable API gives (a list without colours matches any colour). For BrickLink or Brick "
    "Owl either search each part there by its element id or part number and colour, or, if the user wants, they "
    "create a free Rebrickable account themselves and give you the API key (Settings -> API); saved in {path}, "
    "parts.py then writes the wanted list too.")
NO_CATALOG = (
    "Neither a Rebrickable API key ({path}) nor the public CSV catalog is here, so there are no part data to make "
    "order lists from. Download the catalog (ask the user first, about 2 MB): `catalog.py ROOT download`; the key "
    "is optional. Nothing was written.")


def key_file(root: Path) -> Path:
    return Path(root) / "tools" / "rebrickable_key.txt"


def has_key(root: Path) -> bool:
    path = key_file(root)
    return path.is_file() and bool(path.read_text(encoding="utf-8").strip())


def rows_for(parts: dict, catalog: Catalog) -> list:
    """One dict per (part, colour): ldraw ids, qty, the catalog's resolved fields and the LEGO colour name. A missing
    bl_colour is filled from the catalog's colour table."""
    rows = []
    for (part, colour), qty in sorted(parts.items()):
        got = catalog.resolve(part, colour)
        mapping = catalog.colour(colour) or {}
        bl_colour = got["bl_colour"] if got["bl_colour"] is not None else mapping.get("bl")
        rows.append({"part": part, "colour": colour, "qty": qty, **got, "bl_colour": bl_colour,
                     "lego_colour": mapping.get("lego_name") or got.get("colour_name")})
    return rows


def _listed(rows: list) -> str:
    return "\n".join(f"- {r['part']} colour {r['colour']} (qty {r['qty']})" for r in rows)


def order_problems(rows: list, blocked: bool, unverified_ok: bool = False) -> str:
    """'' when the rows can be ordered, else the message to stop with. A block stops the export even for rows that
    have a colour: their part ids are LDraw guesses (6141 instead of BrickLink 4073)."""
    if blocked:
        return ("Rebrickable stopped answering (HTTP 403/429) part-way, so some part ids would be LDraw guesses. "
                "Wait an hour and run parts.py again (answers so far are cached). Nothing was written.")
    no_colour = [r for r in rows if r["bl_colour"] is None]
    if no_colour:
        return ("No BrickLink colour for:\n" + _listed(no_colour) + "\nRebrickable knows no BrickLink colour for "
                "these LDraw colours: change the colour in the model, or check it on rebrickable.com/colors. "
                "Nothing was written.")
    unverified = [r for r in rows if not r["verified"]]
    if unverified and not unverified_ok:
        return ("Rebrickable does not know these parts, so their BrickLink ids are unchecked LDraw numbers:\n"
                + _listed(unverified) + "\nSwap them for known parts, or look each one up on bricklink.com with the "
                "user and, once the user has checked them by hand, run parts.py again with --unverified-ok. "
                "Nothing was written.")
    return ""


def item_key(row: dict) -> str:
    """The quotes.json item key of a row: BrickLink part id | BrickLink colour id (for example 4073|34); without
    BrickLink ids (no key) Rebrickable part | colour name (for example 3001|Red)."""
    if row["bl_colour"] is None:
        return f"{row['rebrickable']}|{row.get('lego_colour') or 'LDraw colour ' + str(row['colour'])}"
    return f"{row['bricklink']}|{row['bl_colour']}"


def quote_items(rows: list) -> dict:
    items = {}
    for row in rows:
        items[item_key(row)] = items.get(item_key(row), 0) + row["qty"]
    return dict(sorted(items.items()))


def seed_quotes(path: Path, rows: list) -> None:
    """Write the part items into orders/quotes.json: replaces the part keys, keeps job: keys, prices and shops."""
    quotes = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"currency": None, "rates": {}, "items": {},
                                                                    "shops": []}
    jobs = {k: v for k, v in quotes.get("items", {}).items() if k.startswith("job:")}
    quotes["items"] = {**quote_items(rows), **jobs}
    path.write_text(json.dumps(quotes, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def bricklink_xml(rows: list) -> str:
    root = ElementTree.Element("INVENTORY")
    for row in rows:
        if row["bl_colour"] is None:
            raise ValueError(f"{row['part']} colour {row['colour']} has no BrickLink colour")
        item = ElementTree.SubElement(root, "ITEM")
        ElementTree.SubElement(item, "ITEMTYPE").text = "P"
        ElementTree.SubElement(item, "ITEMID").text = row["bricklink"]
        ElementTree.SubElement(item, "COLOR").text = str(row["bl_colour"])
        ElementTree.SubElement(item, "MINQTY").text = str(row["qty"])
    ElementTree.indent(root)
    return ElementTree.tostring(root, encoding="unicode") + "\n"


def element_for(row: dict) -> str:
    """The newest element id Rebrickable knows (the highest number), the most likely one still sold; '' if none.
    Pick a Brick may sell yet another one: confirm each on the shop."""
    return max(row["element_ids"], key=lambda e: (len(e), e)) if row["element_ids"] else ""


def pick_a_brick_upload_csv(rows: list) -> str:
    """The file for Pick a Brick's "Upload list": elementId,quantity. Parts without an element id are left out
    (the checklist shows them)."""
    quantities = Counter()
    for row in rows:
        if element_for(row):
            quantities[element_for(row)] += row["qty"]
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["elementId", "quantity"])
    for element, qty in sorted(quantities.items()):
        writer.writerow([element, qty])
    return out.getvalue()


def pick_a_brick_csv(rows: list) -> str:
    """Checklist for LEGO's Pick a Brick; found_on_pab is left empty for the person to tick."""
    lines = [(element_for(row), row["rebrickable"], row["colour"], row.get("lego_colour") or "", row["qty"],
              " ".join(e for e in row["element_ids"] if e != element_for(row)), item_key(row)) for row in rows]
    lines.sort(key=lambda r: (r[0] == "", r[0]))
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["element_id", "part", "colour", "lego_colour", "qty", "other_element_ids", "item",
                     "found_on_pab"])
    for line in lines:
        writer.writerow([*line, ""])
    return out.getvalue()


def report_md(rows: list, pieces: int, total: int, torsos: list = (), keyless_note: str = "") -> str:
    """torsos: torso_notes() lines; keyless_note: the KEYLESS_NOTE when made without a key (no BrickLink ids)."""
    out = ["# Parts report", "", f"- Distinct part/colour combinations: {len(rows)}",
           f"- Pieces in the model: {pieces}", f"- Parts to order (with spares): {total}", ""]
    if keyless_note:
        out += ["## Without a Rebrickable key", "", keyless_note, ""]
    if torsos:
        out += ["## Minifig torsos", "",
                "The piece count counts each torso with its arms and hands as one piece; the order lists the arms and "
                "hands as their own parts. Order them in these colours, or a torso that comes with them:", "",
                *torsos, ""]
    sections = (
        ("Not produced in this colour", [r for r in rows if r["available"] is False],
         "Rebrickable lists no element for this part in this colour; pick another colour or part."),
        ("Availability unknown", [r for r in rows if r["available"] is None],
         "The catalog has no data on this combination; check it on the shop."),
        ("Unverified ids", [] if keyless_note else [r for r in rows if not r["verified"]],
         "Ids come from the offline catalog or a guess; check them before ordering."),
    )
    for title, found, advice in sections:
        out += [f"## {title}", ""]
        if found:
            out += [advice, ""] + [f"- {r['part']} colour {r['colour']} ("
                                   + (f"BrickLink {r['bricklink']}" if r["bl_colour"] is not None
                                      else f"catalog part {r['rebrickable']}") + f", qty {r['qty']})" for r in found]
        else:
            out.append("None.")
        out.append("")
    out += ["## All parts", "",
            "Check the filled Pick a Brick bag and every arriving parcel against this list, line by line.", "",
            "| Part (LDraw) | BrickLink | Colour LDraw / BrickLink / LEGO | Element | Qty | quotes.json item |",
            "|---|---|---|---|---|---|"]
    out += [f"| {r['part']} | {r['bricklink'] if r['bl_colour'] is not None else '-'} | {r['colour']} / "
            f"{r['bl_colour'] if r['bl_colour'] is not None else '-'} / {r.get('lego_colour') or '?'} | "
            f"{element_for(r) or '-'} | {r['qty']} | {item_key(r)} |" for r in rows]
    out.append("")
    return "\n".join(out)


def export(project_dir: Path, with_spares: bool = True, catalog: Catalog = None, unverified_ok: bool = False) -> tuple:
    """Write the order files; returns (old pieces, new pieces). Stops before writing anything without a key, after a
    403/429 from Rebrickable, when a part has no BrickLink colour, or (unless unverified_ok) when Rebrickable does not
    know a part."""
    project_dir = Path(project_dir)
    root = project.root_of(project_dir)
    keyed = has_key(root)
    catalog = catalog or Catalog.open(root)
    if not keyed and not catalog.has_csv():
        raise SystemExit(NO_CATALOG.format(path=key_file(root)))
    lib = library(project_dir)
    catalog.ldraw_names = {code: c["name"] for code, c in lib.colours().items()}
    data = project.load(project_dir)
    placements = Model.load(project_dir / data["model"]).placements(lib)
    parts = bom(placements, lib)
    pieces = model_pieces(placements, lib)
    ordered = spares(parts, lib) if with_spares else parts
    rows = rows_for(ordered, catalog)
    problem = order_problems(rows, catalog.blocked, unverified_ok) if keyed else ""
    if problem:
        raise SystemExit(problem)
    orders = project_dir / "orders"
    orders.mkdir(exist_ok=True)
    seed_quotes(orders / "quotes.json", rows)
    wanted = orders / "bricklink_wanted.xml"
    if keyed:
        wanted.write_text(bricklink_xml(rows), encoding="utf-8")
    else:
        wanted.unlink(missing_ok=True)
    (orders / "pick_a_brick_upload.csv").write_text(pick_a_brick_upload_csv(rows), encoding="utf-8")
    (orders / "pick_a_brick_checklist.csv").write_text(pick_a_brick_csv(rows), encoding="utf-8")
    note = "" if keyed else KEYLESS_NOTE.format(path=key_file(root))
    (orders / "parts_report.md").write_text(report_md(rows, pieces, piece_count(ordered),
                                                      torso_notes(placements, lib), note), encoding="utf-8")
    if not keyed:
        missing = sum(1 for r in rows if not element_for(r))
        print("No Rebrickable key: wrote the Pick a Brick lists and the parts report from the public catalog; no "
              f"BrickLink wanted list (it needs the key). {missing} of {len(rows)} lines have no element id "
              "(orders/parts_report.md and the checklist list them).")
    old = data.get("pieces")
    data["pieces"] = pieces
    project.save(project_dir, data)
    return old, pieces


def main(argv: list = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    ap.add_argument("--no-spares", action="store_true", help="order exactly the pieces in the model")
    ap.add_argument("--unverified-ok", action="store_true",
                    help="write parts Rebrickable does not know with their LDraw number; only after the user has "
                    "checked each of them by hand on bricklink.com")
    args = ap.parse_args(argv)
    old, new = export(args.project, with_spares=not args.no_spares, unverified_ok=args.unverified_ok)
    print(f"pieces: {old} -> {new}")


if __name__ == "__main__":
    main()
