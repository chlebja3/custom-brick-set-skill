"""Part catalog: maps LDraw part/colour ids to Rebrickable/BrickLink/BrickOwl ids and availability.

    python catalog.py PROJECT check [--model model/set.mpd] [--all]
    python catalog.py PROJECT download

`download` fetches Rebrickable's public CSV catalog fresh (about 2 MB). Claude must ask the user first. A catalog
older than STALE_DAYS still works; the tools then print a note to suggest refreshing it.

Uses the Rebrickable API when ROOT/tools/rebrickable_key.txt exists, otherwise (or offline, or after
HTTP 429) the Rebrickable CSV dumps in ROOT/tools/cache/rebrickable/ (see Catalog.download_csv).
The CSV dumps are enough to check availability while designing and for the Pick a Brick lists (element ids); only
the API gives BrickLink part and colour ids (`external_ids`, e.g. LDraw 6141 = BrickLink 4073, LDraw colour 2 =
BrickLink 6), so parts.py writes the BrickLink wanted list only with the key. The colour table is fetched once and
cached in colours.json. Without the API, LDraw colours are matched to Rebrickable's by name (LDraw 57 Trans_Orange is
Rebrickable 182 Trans-Orange), else by the same number; set `ldraw_names` for that (parts.py and check do).
"""
import argparse
import csv
import gzip
import json
import os
import re
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Callable

from legoset import project
from legoset.ldraw import library, norm
from legoset.mpd import Model
from legoset.polite import Blocked, Polite

API = "https://rebrickable.com/api/v3/lego/"
CSV_URL = "https://cdn.rebrickable.com/media/downloads/{}.csv.gz"
CSV_NAMES = ("colors", "elements", "parts")
STALE_DAYS = 90             # older catalogs miss the newest parts and colours: suggest a refresh


def part_id(ldraw_part: str) -> str:
    name = norm(ldraw_part)
    return name[:-4] if name.endswith(".dat") else name


class Catalog:
    def __init__(self, root: Path, offline: bool = False, opener: Callable | None = None):
        self.cache_dir = Path(root) / "tools" / "cache" / "rebrickable"
        key_file = Path(root) / "tools" / "rebrickable_key.txt"
        self.key = key_file.read_text(encoding="utf-8").strip() if key_file.is_file() else None
        self.use_api = self.key is not None and not offline
        self.blocked = False
        self.api = Polite(self.cache_dir, min_interval=1.1, opener=opener)
        self.results = self._read_json("results.json")
        self.colours = self._read_json("colours.json")
        self.api_unknown = set(self._read_json("api_unknown.json").get("keys", []))
        self.csv = None
        self.ldraw_names = {}  # LDraw colour code -> LDConfig name, for matching Rebrickable's CSV colours by name

    @classmethod
    def open(cls, root: Path, offline: bool = False, opener: Callable | None = None) -> "Catalog":
        return cls(root, offline, opener)

    def _read_json(self, name: str) -> dict:
        path = self.cache_dir / name
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}

    def _write_json(self, name: str, data: dict) -> None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        target = self.cache_dir / name
        temp = target.with_name(name + ".tmp")
        temp.write_text(json.dumps(data, indent=1, sort_keys=True), encoding="utf-8")
        os.replace(temp, target)

    def resolve(self, ldraw_part: str, ldraw_colour: str) -> dict:
        pid, colour = part_id(ldraw_part), str(ldraw_colour)
        key = f"{pid}|{colour}"
        cached = self.results.get(key)
        if cached and cached["verified"]:
            return cached
        if self.use_api and key not in self.api_unknown:
            try:
                result = self._resolve_api(pid, colour)
                self.results[key] = result
                self._write_json("results.json", self.results)
                return result
            except Blocked:
                self.use_api = False
                self.blocked = True
        # Only API answers are cached: the CSV is local and quick, and may be newer than an earlier answer.
        return self._fallback(pid, colour) if self.blocked or key in self.api_unknown else self._resolve_csv(pid, colour)

    def _get_json(self, path: str) -> dict:
        return json.loads(self.api.get(API + path, headers={"Authorization": f"key {self.key}"}))

    def _colour_table(self) -> dict:
        """{LDraw colour: {rb, bl, bl_name, lego_name}} from one API call, cached in colours.json."""
        if not self.colours:
            for row in self._get_json("colors/?page_size=1000")["results"]:
                external = row["external_ids"]
                bricklink = external.get("BrickLink", {})
                lego_names = external.get("LEGO", {}).get("ext_descrs", [])
                for ldraw in external.get("LDraw", {}).get("ext_ids", []):
                    self.colours[str(ldraw)] = {
                        "rb": row["id"], "bl": (bricklink.get("ext_ids") or [None])[0],
                        "bl_name": (bricklink.get("ext_descrs") or [[None]])[0][0],
                        "lego_name": lego_names[0][0] if lego_names else None}
            self._write_json("colours.json", self.colours)
        return self.colours

    def colour(self, ldraw_colour: str) -> dict | None:
        """The BrickLink/LEGO mapping of an LDraw colour (cached table, or the API with a key); None if unknown."""
        if not self.colours and self.use_api:
            try:
                self._colour_table()
            except Blocked:
                self.use_api = False
                self.blocked = True
        return self.colours.get(str(ldraw_colour))

    def _resolve_api(self, pid: str, colour: str) -> dict:
        found = self._get_json(f"parts/?ldraw_id={pid}")["results"]
        if not found:  # authoritative "not found": cached, never asked again
            self.api_unknown.add(f"{pid}|{colour}")
            self._write_json("api_unknown.json", {"keys": sorted(self.api_unknown)})
            return self._fallback(pid, colour)
        part = found[0]
        external = part["external_ids"]
        mapping = self._colour_table().get(colour)
        available, elements = None, []
        if mapping:
            rows = self._get_json(f"parts/{part['part_num']}/colors/?page_size=1000")["results"]
            match = [r for r in rows if r["color_id"] == mapping["rb"]]
            available = bool(match)
            elements = match[0]["elements"] if match else []
        return {"rebrickable": part["part_num"], "bricklink": (external.get("BrickLink") or [pid])[0],
                "brickowl": (external.get("BrickOwl") or [None])[0], "bl_colour": mapping["bl"] if mapping else None,
                "element_ids": elements, "available": available, "verified": True}

    def _load_csv(self) -> dict:
        if self.csv is None:
            tables = {}
            for name in CSV_NAMES:
                path = self.cache_dir / f"{name}.csv.gz"
                if not path.is_file():
                    raise FileNotFoundError(f"{path} is missing; fetch it with Catalog.download_csv() (ask the user first)")
                with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
                    tables[name] = list(csv.DictReader(handle))
            age = self.csv_age_days()
            if age > STALE_DAYS:
                print(f"Note: the parts catalog is {age:.0f} days old, so parts and colours released since then show "
                      "as unknown or not produced. Ask the user, then refresh it: catalog.py ROOT download (about "
                      "2 MB).", file=sys.stderr)
            elements = defaultdict(lambda: defaultdict(list))
            for row in tables["elements"]:
                elements[row["part_num"]][row["color_id"]].append(row["element_id"])
            self.csv = {"colours": {row["id"]: row["name"] for row in tables["colors"]}, "elements": elements,
                        "by_name": {colour_key(row["name"]): row["id"] for row in tables["colors"]}}
        return self.csv

    def csv_colour(self, ldraw_colour: str) -> str | None:
        """Rebrickable's colour id for an LDraw colour from the CSV: same name first (the numbers differ for some
        trans and newer colours), else the same number; None when the CSV has neither."""
        data = self._load_csv()
        name = self.ldraw_names.get(str(ldraw_colour))
        if name and colour_key(name) in data["by_name"]:
            return data["by_name"][colour_key(name)]
        return str(ldraw_colour) if str(ldraw_colour) in data["colours"] else None

    def _fallback(self, pid: str, colour: str) -> dict:
        """CSV result when the dumps are present, else an unverified result with unknown availability."""
        if self.has_csv():
            return self._resolve_csv(pid, colour)
        return {"rebrickable": pid, "bricklink": pid, "brickowl": None, "bl_colour": None,
                "element_ids": [], "available": None, "verified": False, "colour_name": None}

    def csv_age_days(self) -> float:
        """Age of the oldest CSV dump in days."""
        oldest = min((self.cache_dir / f"{name}.csv.gz").stat().st_mtime for name in CSV_NAMES)
        return (time.time() - oldest) / 86400

    def has_csv(self) -> bool:
        return all((self.cache_dir / f"{name}.csv.gz").is_file() for name in CSV_NAMES)

    def _resolve_csv(self, pid: str, colour: str) -> dict:
        """Elements from the CSV. A part number LDraw marks with a variant letter (3023b) that Rebrickable lists
        without it is tried as the plain number too."""
        data = self._load_csv()
        plain = re.sub(r"(?<=\d)[a-z]$", "", pid)
        part = pid if pid in data["elements"] or plain not in data["elements"] else plain
        by_colour = data["elements"].get(part)
        rb_colour = self.csv_colour(colour)
        elements, available = [], None
        if by_colour and rb_colour is not None:
            elements = by_colour.get(rb_colour, [])
            available = bool(elements)
        return {"rebrickable": part, "bricklink": pid, "brickowl": None, "bl_colour": None,
                "element_ids": elements, "available": available, "verified": False,
                "colour_name": data["colours"].get(rb_colour)}

    def download_csv(self) -> int:
        """Download the CSV dumps fresh (politely spaced, never from the cache); returns the bytes downloaded. Only
        call with the owner's permission."""
        polite = Polite(self.cache_dir, opener=self.api.opener)
        total = 0
        for name in CSV_NAMES:
            data = polite.get(CSV_URL.format(name), max_age_days=0)
            (self.cache_dir / f"{name}.csv.gz").write_bytes(data)
            total += len(data)
        self.csv = None
        return total


def colour_key(name: str) -> str:
    """A colour name reduced for matching LDraw's and Rebrickable's spelling: Light_Bluish_Grey = Light Bluish Gray."""
    return re.sub(r"[^a-z0-9]", "", name.lower().replace("grey", "gray"))


def check(project_dir: Path, model: str) -> list:
    root = project.root_of(project_dir)
    lib = library(project_dir)
    pairs = sorted({(p[0], p[1]) for p in Model.load(project_dir / model).placements(lib)})
    catalog = Catalog.open(root)
    catalog.ldraw_names = {code: c["name"] for code, c in lib.colours().items()}
    rows = [(part, colour, catalog.resolve(part, colour)) for part, colour in pairs]
    order = {False: 0, None: 1, True: 2}
    return sorted(rows, key=lambda r: order[r[2]["available"]])


def main(argv: list = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    ap.add_argument("command", choices=["check", "download"],
                    help="check: list parts and availability; download: fetch Rebrickable's public CSV catalog "
                    "(about 2 MB, always fresh; Claude must ask the user first)")
    ap.add_argument("--model", default="model/set.mpd", help="MPD relative to PROJECT")
    ap.add_argument("--all", action="store_true", help="list every part, not only the problems and a summary")
    args = ap.parse_args(argv)
    if args.command == "download":
        catalog = Catalog.open(project.root_of(args.project))
        size = catalog.download_csv()
        print(f"Downloaded Rebrickable's parts catalog ({size / 1e6:.1f} MB) to {catalog.cache_dir}.")
        return
    for line in report(check(args.project, args.model), args.all):
        print(line)


def report(rows: list, everything: bool = False) -> list:
    """The lines to print: by default only parts not produced or unknown, then one summary line (short output keeps
    Claude's conversation small); with everything, one line per part/colour."""
    labels = {False: "NOT PRODUCED", None: "unknown", True: "ok"}
    lines = []
    for part, colour, got in rows:
        if everything or got["available"] is not True:
            note = "" if got["verified"] else " (unverified)"
            lines.append(f"{labels[got['available']]:<13} {part:<16} colour {colour:<5} {len(got['element_ids'])} "
                         f"elements{note}")
    count = {state: sum(1 for r in rows if r[2]["available"] is state) for state in labels}
    lines.append(f"{len(rows)} part/colour combinations: {count[True]} ok, {count[False]} not produced, "
                 f"{count[None]} unknown" + ("" if everything else " (--all lists every one)"))
    return lines


if __name__ == "__main__":
    main()
