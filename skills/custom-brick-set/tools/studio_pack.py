"""Pack an LDraw model into one self-contained file the studio page can load (it cannot read the LDraw library).

    python studio_pack.py PROJECT MODEL_FILE

Writes PROJECT/studio/models/<stem>-<hash>.ldr and <stem>-<hash>.index.json and prints both paths (relative to
PROJECT) with the counts as JSON. studio.py runs this for every snapshot and variant.

A packed file starts with `0 FILE <main>` (three.js LDrawLoader only takes a FILE on line 0 as the model), then the
colour definitions of LDConfig.ldr and the main section's lines, then the model's other `0 FILE` sections, then
every library file they use, primitives included, each as a `0 FILE <name>` section. File names are written
normalised (lower case, forward slashes) in the FILE lines and in every reference. The index lists the placed parts
in placement order: {"n", "submodel", "line", "part", "colour", "colour_name", "title"}, plus "new" in step files.
The pictures of printed parts (!TEXMAP) are copied beside the packed file as textures/<name>-<hash>.png and the
TEXMAP lines name those copies (relative to the packed file), so the page can draw the prints.
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

from legoset import torso
from legoset.ldraw import Library, library, norm, parse_ref, parse_texmap

TEXTURES = "textures"            # folder beside the packed files that holds their pictures

STEP_FILE = "studio-step.ldr"


def sections(path: Path) -> tuple:
    """(main name, {name: [(line number, text)]}) read like Model.load, keeping the 1-based source line numbers."""
    text = Path(path).read_text(encoding="utf-8-sig", errors="replace")
    files, cur, main = {}, None, None
    for number, raw in enumerate(text.splitlines(), 1):
        t = raw.split(None, 2)
        if t[:2] == ["0", "FILE"]:
            cur = norm(t[2])
            main = main or cur
            files[cur] = []
        elif t[:2] == ["0", "NOFILE"]:
            cur = None
        elif raw.strip():
            if cur is None and main is None:
                main = cur = norm(Path(path).name)
                files[cur] = []
            if cur is not None:
                files[cur].append((number, raw.strip()))
    return main, files


def _ref(raw: str) -> tuple:
    """(colour, normalised file name) of a type-1 line, or None for any other line."""
    t = raw.split()
    if t[:1] != ["1"]:
        return None
    return t[1], norm(" ".join(t[14:]))


def _normalised(raw: str) -> str:
    """The line with its file reference written normalised, so it matches the `0 FILE` name."""
    t = raw.split()
    return " ".join(t[:14] + [norm(" ".join(t[14:]))]) if t[:1] == ["1"] else raw.rstrip()


def _index(files: dict, lib: Library, top: list) -> list:
    """Brick index entries for the type-1 lines `top` = [(submodel, line number, text, new or None)]."""
    colours, out = lib.colours(), []

    def walk(items: list, colour: str, path: tuple) -> None:
        for name, number, raw, new in items:
            ref = _ref(raw)
            if ref is None:
                continue
            col = colour if ref[0] == "16" else ref[0]
            child = ref[1]
            if child in files:
                if child in path:
                    raise ValueError("submodel cycle: " + " -> ".join(path[path.index(child):] + (child,)))
                walk([(child, n, r, new) for n, r in files[child]], col, path + (child,))
                continue
            try:
                title = lib.title(child)
            except FileNotFoundError:
                raise FileNotFoundError(f"unknown part '{child}' in submodel '{name}'") from None
            entry = {"n": len(out) + 1, "submodel": name, "line": number, "part": child, "colour": col,
                     "colour_name": colours.get(col, {}).get("name", col), "title": title}
            if new is not None:
                entry["new"] = new
            out.append(entry)

    walk(top, "16", tuple(dict.fromkeys(name for name, _, _, _ in top)))
    return out


def _colour_lines(lib: Library) -> list:
    """The `0 !COLOUR` lines of every root's LDConfig.ldr; an earlier root wins for a colour code."""
    out, seen = [], set()
    for root in lib.roots:
        config = root / "LDConfig.ldr"
        if not config.is_file():
            continue
        for raw in config.read_text(encoding="utf-8", errors="replace").splitlines():
            t = raw.split()
            if t[:2] == ["0", "!COLOUR"] and t[4] not in seen:
                seen.add(t[4])
                out.append(raw.strip())
    return out


def _packed_text(main: str, files: dict, lib: Library) -> tuple:
    """(text, number of FILE sections): colours, the model sections reachable from main, then the library files."""
    own, queue = [], [main]
    while queue:
        name = queue.pop(0)
        if name in own:
            continue
        own.append(name)
        queue += [ref[1] for _, raw in files[name] if (ref := _ref(raw)) and ref[1] in files]
    used = {}            # library file -> the file that first references it
    for name in own:
        for _, raw in files[name]:
            ref = _ref(raw)
            if ref and ref[1] not in files:
                used.setdefault(ref[1], name)
    parts, texts = list(used), {}
    while parts:
        name = parts.pop(0)
        if name in texts:
            continue
        try:
            texts[name] = [line.rstrip() for line in lib.lines(name) if line.strip()]
        except FileNotFoundError:
            raise FileNotFoundError(f"LDraw file '{name}' not found (used by '{used[name]}')") from None
        for raw in texts[name]:
            ref = _ref(raw)
            if ref and ref[1] not in files and ref[1] not in used:
                used[ref[1]] = name
                parts.append(ref[1])
    out = []
    for name in own:          # LDrawLoader takes only a FILE on line 0 as the model, so main and its colours lead
        out += [f"0 FILE {name}"] + (_colour_lines(lib) if name == main else []) + [_normalised(raw) for _, raw in files[name]]
    for name, lines in texts.items():
        out += [f"0 FILE {name}"] + [_normalised(raw) for raw in lines]
    return "\n".join(out) + "\n", len(own) + len(texts)


def _with_textures(text: str, lib: Library, out: Path) -> str:
    """The packed text with every !TEXMAP picture copied to out/textures/<stem>-<hash><suffix> (once per content) and
    named by that relative path. A picture the library does not have stops the packing (FileNotFoundError)."""
    lines, copies = text.split("\n"), {}
    for i, raw in enumerate(lines):
        t = raw.split()
        if t[:2] != ["0", "!TEXMAP"] or len(t) < 4 or t[2].upper() not in ("START", "NEXT"):
            continue
        got = parse_texmap(t[3:])
        if got is None:
            continue
        name = got[2]
        if name not in copies:
            source = lib.texture_path(name)
            data = source.read_bytes()
            target = out / TEXTURES / f"{Path(name).stem.lower().replace(" ", "_")}-{hashlib.sha1(data).hexdigest()[:10]}{source.suffix.lower()}"
            if not target.is_file():
                target.parent.mkdir(parents=True, exist_ok=True)
                temp = target.with_name(f".{target.name}.tmp")
                shutil.copyfile(source, temp)
                os.replace(temp, target)
            copies[name] = f"{TEXTURES}/{target.name}"
        rest = " ".join(t[3 + got[3]:])
        glossmap = rest[rest.find(" GLOSSMAP "):] if " GLOSSMAP " in rest else ""
        lines[i] = " ".join(t[:3 + got[3]] + [copies[name]]) + glossmap
    return "\n".join(lines)


def _write_text_atomic(path: Path, text: str) -> None:
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(text, encoding="utf-8")
    os.replace(temp, path)


def pack_files(main: str, files: dict, lib: Library, out: Path, stem: str, top: list = None) -> dict:
    """Pack in-memory sections {name: [(line, text)]} with main first; `top` overrides the main section's index lines.

    Returns {"parts", "files", "bytes", "path", "index"}; an unchanged result is not written again."""
    index = _index(files, lib, top if top is not None else [(main, n, raw, None) for n, raw in files[main]])
    text, n_files = _packed_text(main, files, lib)
    text = _with_textures(text, lib, Path(out))
    index_text = json.dumps(index, ensure_ascii=False, indent=1)
    digest = hashlib.sha1((text + index_text).encode("utf-8")).hexdigest()[:10]
    out = Path(out)
    path = out / f"{stem}-{digest}.ldr"
    index_path = path.with_suffix(".index.json")
    if not (path.is_file() and index_path.is_file()):
        out.mkdir(parents=True, exist_ok=True)
        _write_text_atomic(index_path, index_text)
        _write_text_atomic(path, text)
    return {"parts": len(index), "files": n_files, "bytes": path.stat().st_size, "path": path, "index": index_path}


def pack(model_path: Path, lib: Library, out: Path) -> dict:
    """Pack the model file into out/<stem>-<hash>.ldr with its brick index beside it."""
    main, files = sections(model_path)
    return pack_files(main, files, lib, out, Path(model_path).stem)


def brick_index(model_path: Path, lib: Library) -> list:
    """One entry per placed part, in placement order (as Model.placements), with its source submodel and line."""
    main, files = sections(model_path)
    return _index(files, lib, [(main, n, raw, None) for n, raw in files[main]])


def _chunks(lines: list) -> list:
    """A submodel's numbered lines split at `0 STEP`; chunks without a type-1 line are dropped (as in mpd)."""
    out, cur = [], []
    for number, raw in lines:
        if raw.split()[:2] == ["0", "STEP"]:
            out.append(cur)
            cur = []
        else:
            cur.append((number, raw))
    out.append(cur)
    return [c for c in out if any(_ref(raw) for _, raw in c)]


def steps(main: str, files: dict, lib: Library) -> list:
    """(submodel, lines built before, lines new in this step, colour) per step, in Model.steps order (sub-builds
    first, minifig arms and hands moved into their torso's step); colour is what colour 16 means in the submodel (the
    colour of its first placement, as Model.steps)."""
    out, done = [], set()

    def part_ref(item: tuple) -> tuple | None:
        ref = _ref(item[1])
        return None if ref is None or ref[1] in files else (ref[1], parse_ref(item[1].split())[1], None)

    def walk(name: str, path: tuple, colour: str) -> None:
        if name in done:
            return
        done.add(name)
        so_far = []
        chunks = torso.regroup(_chunks(files[name]), lib, part_ref)
        for chunk in (c for c in chunks if any(_ref(raw) for _, raw in c)):
            new = []
            for number, raw in chunk:
                ref = _ref(raw)
                if ref is None:
                    continue
                if ref[1] in files:
                    if ref[1] in path:
                        raise ValueError("submodel cycle: " + " -> ".join(path[path.index(ref[1]):] + (ref[1],)))
                    walk(ref[1], path + (ref[1],), colour if ref[0] == "16" else ref[0])
                new.append((number, raw))
            out.append((name, so_far, new, colour))
            so_far = so_far + new

    walk(main, (main,), "16")
    return out


def _coloured(lines: list, colour: str) -> list:
    """The numbered lines with colour 16 of their type-1 lines replaced by colour."""
    out = []
    for number, raw in lines:
        t = raw.split()
        out.append((number, " ".join(["1", colour] + t[2:]) if t[:2] == ["1", "16"] and colour != "16" else raw))
    return out


def pack_steps(model_path: Path, lib: Library, out_dir: Path) -> list:
    """One packed file per instruction step: what is built so far in that step's submodel, the new parts flagged
    "new": true in the index, colour-16 parts of a sub-build in the colour that places it. Same order as Model.steps."""
    main, files = sections(model_path)
    if STEP_FILE in files:
        raise ValueError(f"the model may not have a submodel named {STEP_FILE}")
    paths = []
    for k, (name, before, new, colour) in enumerate(steps(main, files, lib)):
        before, new = _coloured(before, colour), _coloured(new, colour)
        step_files = {STEP_FILE: before + new, **files}
        top = [(name, n, raw, False) for n, raw in before] + [(name, n, raw, True) for n, raw in new]
        paths.append(pack_files(STEP_FILE, step_files, lib, out_dir, f"{Path(model_path).stem}-step{k + 1:03d}", top)["path"])
    return paths


def relative(got: dict, project_dir: Path) -> dict:
    """A pack result as the manifest stores it: paths relative to the project."""
    root = Path(project_dir).resolve()
    return {"file": got["path"].resolve().relative_to(root).as_posix(),
            "index": got["index"].resolve().relative_to(root).as_posix(),
            "parts": got["parts"], "files": got["files"], "bytes": got["bytes"]}


def models_dir(project_dir: Path) -> Path:
    return Path(project_dir) / "studio" / "models"


def main(argv: list = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    ap.add_argument("model", type=Path)
    args = ap.parse_args(argv)
    lib = library(args.project)
    try:
        got = pack(args.model, lib, models_dir(args.project))
    except (FileNotFoundError, ValueError) as reason:
        sys.exit(f"Could not pack {args.model.name}: {reason}")
    print(json.dumps(relative(got, args.project)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
