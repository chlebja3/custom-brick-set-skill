"""Studio state: validation, atomic writes and a plain-language summary. Standard library only."""
import contextlib
import hashlib
import http.client
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import unicodedata
from datetime import datetime
from pathlib import Path

if os.name == "nt":
    import msvcrt
else:
    import fcntl

STATE_SCHEMA_VERSION = 1
MAX_STATE_BYTES = 256_000
MANIFEST_SCHEMA_VERSION = 1
SERVED = ("studio", "renders", "photos", "art", "print", "model/versions")    # project folders the studio serves
SUMMARY_CHARS = 80      # longest text from state.json that the summary quotes (longer ends in "…")
HINTS = {
    "choices": "Nothing to choose right now.",
    "figures": "Comes in phase 2: minifigures from your photos.",
    "scene": "Comes in phase 3: your model in 3D.",
    "box": "Comes in phase 6: the box in 3D.",
    "tutorial": "Comes in phase 7: the building instructions.",
    "print": "Comes in phase 8: what goes to the print shop.",
}
TABS = tuple(HINTS)
PHOTO_TYPES = (".jpg", ".jpeg", ".png", ".webp")     # what a scene reference photo may be (the browser shows them)
MODEL_TYPES = (".ldr", ".mpd")                       # a choice option shown in the 3D viewer
CHOICE_ID = re.compile(r"[A-Za-z0-9_-]{1,60}")
DECISION_KEYS = {"id", "question", "many", "own", "options"}
OPTION_KEYS = {"id", "label", "text", "note", "files"}
MAX_OPTIONS = 8
MAX_COMMENT = 2000      # characters of the user's comment on a decision
COMMENT_CHARS = 300     # how much of the comment the summary quotes

MAX_TEXT = 300          # characters of one box text edited on the page, of a text option, of the user's own wording
REBUILD_TOOLS = ("box_net.py", "box_preview.py", "fit_check.py")    # plugin tools a box rebuild may run by name
TEXT_EDITS = "studio/text_edits.json"       # the box texts the user changed on the page: {key: {old, new, time}}
REBUILD_STATUS = "studio/box_rebuild.json"  # the last box rebuild: {state, time, keys, output, error}

AUTOSTART_ENV = "STUDIO_AUTOSTART"     # "0": publishing never starts the studio (the tests set it)
STUDIO_PY = Path(__file__).resolve().parent / "studio.py"
SERVER_RECORD = "studio/server.json"    # {pid, port, started} while it runs; {port} after a stop (the port to reuse)
START_SECONDS = 30

_ID = (str, int)
_autostart_tried = set()                # projects this process already made sure of (once per tool run)


def _is_dict(value) -> bool:
    return isinstance(value, dict)


def _check_combo(combo, where: str, errors: list[str]) -> None:
    if not _is_dict(combo):
        errors.append(f"{where} must be an object of slot: id")
        return
    for slot, ident in combo.items():
        if not isinstance(ident, _ID) or isinstance(ident, bool):
            errors.append(f"{where}.{slot} must be a string or number")


def _check_figures(figures, errors: list[str]) -> None:
    if not _is_dict(figures):
        errors.append("figures must be an object")
        return
    for name, figure in figures.items():
        where = f"figures.{name}"
        if not _is_dict(figure):
            errors.append(f"{where} must be an object")
            continue
        if "combo" in figure:
            _check_combo(figure["combo"], f"{where}.combo", errors)
        if "stars" in figure:
            if not isinstance(figure["stars"], list):
                errors.append(f"{where}.stars must be a list")
            else:
                for i, combo in enumerate(figure["stars"]):
                    _check_combo(combo, f"{where}.stars[{i}]", errors)


def _check_scene(scene, errors: list[str]) -> None:
    if not _is_dict(scene):
        errors.append("scene must be an object")
        return
    for key in ("version", "compare"):
        if key in scene and scene[key] is not None and not isinstance(scene[key], _ID):
            errors.append(f"scene.{key} must be a string, a number or null")
    if "selected" in scene:
        if not isinstance(scene["selected"], list):
            errors.append("scene.selected must be a list")
            return
        for i, item in enumerate(scene["selected"]):
            if not _is_dict(item):
                errors.append(f"scene.selected[{i}] must be an object")
                continue
            for key in ("version", "submodel", "line", "part", "colour"):
                if key in item and not isinstance(item[key], _ID):
                    errors.append(f"scene.selected[{i}].{key} must be a string or number")
            for key, kind in (("n", int), ("title", str), ("colour_name", str)):
                if key in item and (not isinstance(item[key], kind) or isinstance(item[key], bool)):
                    errors.append(f"scene.selected[{i}].{key} must be of type {kind.__name__}")


def _check_box(box, errors: list[str]) -> None:
    if not _is_dict(box):
        errors.append("box must be an object")
        return
    if "styles" in box:
        styles = box["styles"]
        if not isinstance(styles, list) or len(styles) != 2 or not all(s is None or isinstance(s, _ID) for s in styles):
            errors.append("box.styles must be a list of two styles (the second may be null)")
    if "open" in box and not isinstance(box["open"], bool):
        errors.append("box.open must be true or false")


def _check_choices(choices, errors: list[str]) -> None:
    if not _is_dict(choices):
        errors.append("choices must be an object of decision id: answer")
        return
    for ident, answer in choices.items():
        where = f"choices.{ident}"
        if not _is_dict(answer):
            errors.append(f"{where} must be an object")
            continue
        picked = answer.get("picked", [])
        if not isinstance(picked, list) or not all(isinstance(p, str) for p in picked):
            errors.append(f"{where}.picked must be a list of option ids")
        comment = answer.get("comment", "")
        if not isinstance(comment, str) or len(comment) > MAX_COMMENT:
            errors.append(f"{where}.comment must be a text of at most {MAX_COMMENT} characters")
        own = answer.get("own", "")
        if not isinstance(own, str) or len(own) > MAX_TEXT:
            errors.append(f"{where}.own must be a text of at most {MAX_TEXT} characters")
        for key in ("key", "time"):
            if key in answer and not isinstance(answer[key], str):
                errors.append(f"{where}.{key} must be a string")


def validate_state(obj) -> list[str]:
    """Return the problems found in a state object (an empty list means valid)."""
    if not _is_dict(obj):
        return ["state must be a JSON object"]
    errors = []
    if "schema" in obj and obj["schema"] != STATE_SCHEMA_VERSION:
        errors.append(f"schema must be {STATE_SCHEMA_VERSION}")
    if "figures" in obj:
        _check_figures(obj["figures"], errors)
    if "scene" in obj:
        _check_scene(obj["scene"], errors)
    if "box" in obj:
        _check_box(obj["box"], errors)
    if "choices" in obj:
        _check_choices(obj["choices"], errors)
    if "tutorial" in obj:
        tutorial = obj["tutorial"]
        if not _is_dict(tutorial) or ("page" in tutorial and (not isinstance(tutorial["page"], int) or isinstance(tutorial["page"], bool))):
            errors.append("tutorial must be an object with an integer page")
    if "print" in obj:
        printed = obj["print"]
        if not _is_dict(printed) or ("file" in printed and not isinstance(printed["file"], str)):
            errors.append("print must be an object with a file name")
    return errors


def write_json_atomic(path: Path, obj: dict) -> None:
    """Write JSON so that readers see either the old or the new file, never a partial one."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(obj, handle, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def manifest_path(project_dir: Path) -> Path:
    return Path(project_dir) / "studio" / "manifest.json"


def served_path(project_dir: Path, path: Path) -> str | None:
    """`path` relative to the project (posix) when the studio serves it, i.e. it lies inside one of the SERVED folders
    (symlinks resolved, as the server resolves them); None otherwise."""
    root = Path(project_dir).resolve()
    target = Path(path).resolve()
    for folder in SERVED:
        base = (root / folder).resolve()
        if base.is_relative_to(root) and target.is_relative_to(base) and target != base:
            return target.relative_to(root).as_posix()
    return None


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def file_time(path: Path) -> str:
    """When a file was last written, in the format of now()."""
    return datetime.fromtimestamp(Path(path).stat().st_mtime).astimezone().isoformat(timespec="seconds")


def manifest(project_dir: Path) -> dict:
    """What the studio page shows: every tab with its revision; tabs nobody has published yet say when they will come."""
    path = manifest_path(project_dir)
    try:
        stored = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except ValueError:      # not JSON, or not UTF-8
        stored = None
    if not isinstance(stored, dict) or not isinstance(stored.get("tabs", {}), dict) \
            or not all(isinstance(tab, dict) for tab in stored.get("tabs", {}).values()):
        raise ValueError(f"{path} is not a studio manifest (delete it to start afresh)")
    tabs = {tab: {"rev": 0, "status": "later", "hint": HINTS[tab]} for tab in TABS}
    tabs.update(stored.get("tabs", {}))
    return {"schema": MANIFEST_SCHEMA_VERSION, "tabs": tabs}


@contextlib.contextmanager
def file_lock(lock: Path):
    """One holder at a time, across processes: an OS lock on an open lock file (released when closed, even if the
    holder dies). The file stays; every call opens its own descriptor."""
    lock = Path(lock)
    lock.parent.mkdir(parents=True, exist_ok=True)
    with open(lock, "a+b") as handle:
        if os.name == "nt":
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
        else:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            if os.name == "nt":
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


def _manifest_lock(project_dir: Path):
    """One publisher at a time (studio/manifest.lock)."""
    return file_lock(manifest_path(project_dir).with_name("manifest.lock"))


def ping(port: int) -> str | None:
    """The project folder a studio server on `port` serves, or None when none answers there. Asks the port directly:
    urllib would send the request through a proxy set in the environment (http_proxy) or in the macOS network
    settings, and a proxy never reaches this computer's 127.0.0.1, so a running server would look dead."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
    try:
        conn.request("GET", "/api/ping")
        response = conn.getresponse()
        answer = json.loads(response.read()) if response.status == 200 else None
    except (OSError, ValueError, http.client.HTTPException):
        return None
    finally:
        conn.close()
    return answer.get("project") if isinstance(answer, dict) else None


def studio_running(project_dir: Path) -> bool:
    record = read_json(Path(project_dir) / SERVER_RECORD, {})
    port = record.get("port") if isinstance(record, dict) else None
    return isinstance(port, int) and ping(port) == str(Path(project_dir).resolve())


def ensure_studio(project_dir: Path) -> None:
    """Start the project's studio in the background when it is not running, so the user's tab keeps updating; once per
    process, never when STUDIO_AUTOSTART is "0" or outside a project. Never fails: a problem is one printed line.
    Two tools doing this at once start one server (`studio.py start` holds studio/start.lock)."""
    project = Path(project_dir).resolve()
    if os.environ.get(AUTOSTART_ENV) == "0" or project in _autostart_tried or not (project / "project.json").is_file():
        return
    _autostart_tried.add(project)
    try:
        if studio_running(project):
            return
        done = subprocess.run([sys.executable, str(STUDIO_PY), str(project), "start"], stdin=subprocess.DEVNULL,
                              capture_output=True, encoding="utf-8", errors="replace", timeout=START_SECONDS)
        if done.returncode != 0:
            reason = (done.stderr.strip().splitlines() or [f"exit code {done.returncode}"])[-1]
            print(f"Note: the studio is not running and could not be started ({reason}); run studio.py PROJECT start.",
                  file=sys.stderr)
            return
        print("The studio was not running, so it was started: " + " ".join(done.stdout.split()))
    except Exception as reason:
        print(f"Note: the studio is not running and could not be started ({type(reason).__name__}: {reason}); run "
              f"studio.py PROJECT start.", file=sys.stderr)


def _update(project_dir: Path, tab: str, change) -> int:
    """Read the manifest, let `change(tab_dict)` edit one tab, bump its rev and write atomically; returns the rev."""
    if tab not in TABS:
        raise ValueError(f"unknown studio tab {tab!r}; tabs are {', '.join(TABS)}")
    with _manifest_lock(project_dir):
        data = manifest(project_dir)
        entry = data["tabs"][tab]
        change(entry)
        entry["status"] = "ready"
        entry.pop("hint", None)
        entry["rev"] = entry.get("rev", 0) + 1
        write_json_atomic(manifest_path(project_dir), data)
    ensure_studio(project_dir)
    return entry["rev"]


def check_reference_photos(project_dir: Path, photos) -> list[str]:
    """Problems with scene.reference_photos: a list of project-relative paths of existing pictures in photos/."""
    if not isinstance(photos, list):
        return ["scene.reference_photos must be a list of paths like photos/scene.jpg"]
    errors = []
    for i, photo in enumerate(photos):
        where = f"scene.reference_photos[{i}]"
        if not isinstance(photo, str):
            errors.append(f"{where} must be a path like photos/scene.jpg")
        elif served_path(project_dir, Path(project_dir) / photo) != photo or not photo.startswith("photos/"):
            errors.append(f"{where} ({photo}) must be a project-relative path inside photos/, like photos/scene.jpg")
        elif not (Path(project_dir) / photo).is_file():
            errors.append(f"{where} ({photo}) does not exist")
        elif Path(photo).suffix.lower() not in PHOTO_TYPES:
            errors.append(f"{where} ({photo}) must be a {', '.join(PHOTO_TYPES)} picture")
    return errors


def choice_file(project_dir: Path, name) -> Path | None:
    """The existing file `name` (relative to the project, or absolute) when it lies inside the project, else None."""
    if not isinstance(name, str) or not name or "\x00" in name:
        return None
    root = Path(project_dir).resolve()
    target = (root / name).resolve()
    return target if target.is_relative_to(root) and target.is_file() else None


def _wording_problem(value) -> str | None:
    """Why `value` cannot be a text option's wording (None when it can): a text of 1 to MAX_TEXT characters, line
    breaks allowed, no other control characters."""
    if not isinstance(value, str) or not value.strip():
        return "must be a non-empty text"
    if len(value) > MAX_TEXT:
        return f"is longer than {MAX_TEXT} characters"
    if any(c != "\n" and unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp") for c in value):
        return "holds a control character (only line breaks are allowed)"
    return None


def check_decision(project_dir: Path, decision) -> list[str]:
    """Problems with a decision for the Choices tab (an empty list means it can be published):
    {"id", "question", "many"?, "own"?, "options": [{"id"?, "label", "text"?, "note"?, "files"?: [picture or
    .ldr/.mpd, ...]}]}. A text option has "text" (the wording itself, up to MAX_TEXT characters) and no files; its
    label may be left out. "own": true lets the user write their own wording instead."""
    if not _is_dict(decision):
        return ["the decision must be a JSON object"]
    errors = [f"unknown key {key!r} (keys are {', '.join(sorted(DECISION_KEYS))})" for key in decision if key not in DECISION_KEYS]
    if not isinstance(decision.get("id"), str) or not CHOICE_ID.fullmatch(decision["id"]):
        errors.append("id must be 1-60 letters, digits, - or _ (like bench-colour)")
    if not isinstance(decision.get("question"), str) or not decision["question"].strip():
        errors.append("question must be a non-empty text")
    for key in ("many", "own"):
        if key in decision and not isinstance(decision[key], bool):
            errors.append(f"{key} must be true or false")
    options = decision.get("options")
    if not isinstance(options, list) or not 2 <= len(options) <= MAX_OPTIONS:
        return errors + [f"options must be a list of 2 to {MAX_OPTIONS} options"]
    seen = set()
    for i, option in enumerate(options):
        where = f"options[{i}]"
        if not _is_dict(option):
            errors.append(f"{where} must be an object")
            continue
        errors += [f"{where}: unknown key {key!r} (keys are {', '.join(sorted(OPTION_KEYS))})" for key in option if key not in OPTION_KEYS]
        ident = option.get("id", str(i + 1))
        if not isinstance(ident, str) or not CHOICE_ID.fullmatch(ident):
            errors.append(f"{where}.id must be 1-60 letters, digits, - or _")
        elif ident in seen:
            errors.append(f"{where}.id {ident!r} is used twice")
        seen.add(ident)
        if "text" in option:
            problem = _wording_problem(option["text"])
            if problem:
                errors.append(f"{where}.text {problem}")
            if option.get("files"):
                errors.append(f"{where}: a text option shows no files (give the pictures their own option)")
        if ("label" in option or "text" not in option) and (not isinstance(option.get("label"), str)
                                                            or not option["label"].strip()):
            errors.append(f"{where}.label must be a non-empty text")
        if "note" in option and not isinstance(option["note"], str):
            errors.append(f"{where}.note must be a text")
        files = option.get("files", [])
        if not isinstance(files, list):
            errors.append(f"{where}.files must be a list of project files")
            continue
        models = 0
        for name in files:
            path = choice_file(project_dir, name)
            if path is None:
                errors.append(f"{where}: {name!r} is not an existing file inside the project {project_dir}")
            elif path.suffix.lower() in MODEL_TYPES:
                models += 1
            elif path.suffix.lower() not in PHOTO_TYPES:
                errors.append(f"{where}: {name} must be a picture ({', '.join(PHOTO_TYPES)}) or a model "
                              f"({', '.join(MODEL_TYPES)})")
        if models > 1:
            errors.append(f"{where} may have one model file at most (it has {models})")
    return errors


def decision_key(decision: dict) -> str:
    """A fingerprint of a decision's options (ids, labels, files; not the notes): an answer given to other options no
    longer counts."""
    options = [[o.get("id", str(i + 1)), o.get("label"), o.get("files", [])] + ([o["text"]] if "text" in o else [])
               for i, o in enumerate(decision["options"])]
    return hashlib.sha1(json.dumps(options, ensure_ascii=False).encode("utf-8")).hexdigest()[:12]


def publish(project_dir: Path, tab: str, content: dict) -> int:
    """Merge `content` into the tab (top-level keys are replaced), bump its rev and return it. The scene's
    reference_photos are checked first (ValueError listing every problem)."""
    if tab == "scene" and "reference_photos" in content:
        errors = check_reference_photos(project_dir, content["reference_photos"])
        if errors:
            raise ValueError("; ".join(errors))
    return _update(project_dir, tab, lambda entry: entry.update(content))


def publish_items(project_dir: Path, tab: str, key: str, items: list, id_key: str = "file", newest_first: bool = False) -> int:
    """Add `items` to the list tab[key]; an item whose id_key is already listed replaces it. Newest first or appended."""
    def change(entry: dict) -> None:
        ids = {item[id_key] for item in items}
        kept = [old for old in entry.get(key, []) if old[id_key] not in ids]
        entry[key] = items + kept if newest_first else kept + items
    return _update(project_dir, tab, change)


def remove_item(project_dir: Path, tab: str, key: str, ident, id_key: str = "id") -> int:
    """Remove the item whose id_key is `ident` from the list tab[key]; returns the new rev."""
    def change(entry: dict) -> None:
        entry[key] = [old for old in entry.get(key, []) if old[id_key] != ident]
    return _update(project_dir, tab, change)


def try_publish(action) -> None:
    """Run `action()`, a tool's whole publish step (building its content included): any failure prints a warning and
    never fails the tool."""
    try:
        action()
    except Exception as reason:
        print(f"Warning: the studio was not updated ({type(reason).__name__}: {reason}).", file=sys.stderr)


def _text(value, limit: int = SUMMARY_CHARS) -> str:
    """A value from state.json (which the page writes) as safe text for Claude: control characters and line breaks
    become spaces, so no value can start a line of its own, and anything longer than `limit` is cut with "…"."""
    text = "".join(" " if unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp") else c for c in str(value))
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _combo_text(combo: dict) -> str:
    return " ".join(_text(ident) for ident in combo.values())


def _brick_text(brick: dict) -> str:
    if "title" in brick:
        words = [f"#{_text(brick['n'])}"] if "n" in brick else []
        words += [_text(brick["title"])] + ([_text(brick["colour_name"])] if "colour_name" in brick else [])
        what = " ".join(words)
    else:
        what = f"{_text(brick.get('part', '?'))} colour {_text(brick.get('colour', '?'))}"
    return f"{what} in '{_text(brick.get('submodel', '?'))}' line {_text(brick.get('line', '?'))}"


def answer_of(decision: dict, answers) -> tuple:
    """(picked option ids, comment, own wording, stale) of the user's answer to a decision. An answer given to other
    options (its key differs) is stale: it counts as no answer. Ids that are no options are dropped; own wording
    counts only when the decision offers it ("own": true)."""
    answer = answers.get(decision["id"]) if _is_dict(answers) else None
    if not _is_dict(answer):
        return [], "", "", False
    if answer.get("key") != decision.get("key"):
        return [], "", "", bool(answer.get("picked") or answer.get("own"))
    ids = [option["id"] for option in decision["options"]]
    picked = [ident for ident in ids if ident in answer.get("picked", [])]
    own = answer.get("own") if decision.get("own") and isinstance(answer.get("own"), str) else ""
    return (picked, answer.get("comment", "") if isinstance(answer.get("comment"), str) else "",
            own if own.strip() else "", False)


def _verbatim(value) -> str:
    """A wording quoted for the summary as exactly as one line allows: line breaks as \\n, other control characters
    as spaces, at most MAX_TEXT characters (the exact text is in state.json or the manifest)."""
    text = str(value).replace("\n", "\\n")
    return f'"{_text(text, MAX_TEXT + 40)}"'


def _option_words(option: dict, limit: int = SUMMARY_CHARS) -> str:
    """An option as the summary names it: a text option by its wording in quotes, any other by its label."""
    if "text" in option:
        return _verbatim(option["text"]) if limit > SUMMARY_CHARS else f'"{_text(option["text"], limit)}"'
    return _text(option["label"], limit)


def _choice_lines(decisions: list, answers) -> list[str]:
    """Open decisions first, then answered ones, each newest first (the manifest's order)."""
    open_lines, done_lines = [], []
    for decision in decisions:
        picked, comment, own, stale = answer_of(decision, answers)
        options = {option["id"]: option for option in decision["options"]}
        said = f', comment: "{_text(comment, COMMENT_CHARS)}"' if comment.strip() else ""
        answered = ([f"picked {' + '.join(_option_words(options[i], MAX_TEXT) for i in picked)}"] if picked else []) \
            + ([f"own wording: {_verbatim(own)}"] if own else [])
        if answered:
            done_lines.append(f"Choices — {_text(decision['id'])}: {', '.join(answered)}{said}")
        else:
            extra = " (the options changed since the user's earlier pick)" if stale else ""
            mine = " / or own wording" if decision.get("own") else ""
            open_lines.append(f"Choices — {_text(decision['id'])} waiting: \"{_text(decision['question'])}\" "
                              f"({' / '.join(_option_words(o) for o in options.values())}{mine}){extra}{said}")
    return open_lines + done_lines


def summarize_state(state: dict, decisions: list = (), box_texts: dict | None = None) -> list[str]:
    """Describe what the user has on screen, one plain-language line per area, and the decisions of the Choices tab
    (`decisions`: the manifest's choices.decisions) with the user's answers, and the box texts edited on the page
    (`box_texts`: see box_text_lines). Every text from the state goes through _text: the page writes the state, and
    Claude reads this summary."""
    lines = _choice_lines(decisions, state.get("choices")) + box_text_lines(**(box_texts or {}))
    for name, figure in state.get("figures", {}).items():
        text = _combo_text(figure.get("combo", {})) or "nothing picked"
        stars = figure.get("stars", [])
        if stars:
            text += f" (starred: {'; '.join(_combo_text(c) for c in stars)})"
        lines.append(f"Figures — {_text(name)}: {text}")
    scene = state.get("scene")
    if scene:
        text = f"looking at {_text(scene['version'])}" if "version" in scene else "scene open"
        if scene.get("compare") is not None:
            text += f", comparing with {_text(scene['compare'])}"
        selected = scene.get("selected", [])
        if selected:
            noun = "brick" if len(selected) == 1 else "bricks"
            parts = [_brick_text(b) for b in selected]
            text += f", {len(selected)} {noun} selected: " + "; ".join(parts)
        lines.append(f"Scene — {text}")
    box = state.get("box")
    if box:
        styles = [_text(s) for s in box.get("styles", []) if s is not None]
        text = "styles " + ", ".join(styles) if styles else "no style picked"
        text += ", lid open" if box.get("open") else ", lid closed"
        lines.append(f"Box — {text}")
    if "tutorial" in state and "page" in state["tutorial"]:
        lines.append(f"Tutorial — page {_text(state['tutorial']['page'])}")
    if "print" in state and "file" in state["print"]:
        lines.append(f"Print — {_text(state['print']['file'])}")
    return lines or ["Nothing recorded yet."]


# ---------------------------------------------------------------------- box texts edited on the page


def read_json(path: Path, default):
    """A JSON file the studio keeps, or `default` when it does not exist."""
    path = Path(path)
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def editable_texts(config: dict) -> dict:
    """The texts of project.json the page may edit: every key of `texts` whose value is a text or null (not decided)."""
    texts = config.get("texts")
    if not _is_dict(texts):
        return {}
    return {key: value for key, value in texts.items() if value is None or isinstance(value, str)}


def check_text_changes(config: dict, changes) -> list[str]:
    """Problems with texts sent by the page ({key: new text}): only keys already in project.json -> texts, each a text
    of at most MAX_TEXT characters without control characters (line breaks allowed)."""
    if not _is_dict(changes) or not changes:
        return ["texts must be an object of key: text with at least one key"]
    allowed = editable_texts(config)
    errors = []
    for key, value in changes.items():
        if key not in allowed:
            errors.append(f"{_text(key)} is not one of the box texts ({', '.join(allowed) or 'none'})")
        elif not isinstance(value, str):
            errors.append(f"{key} must be a text")
        elif len(value) > MAX_TEXT:
            errors.append(f"{key} is longer than {MAX_TEXT} characters")
        elif any(c != "\n" and unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp") for c in value):
            errors.append(f"{key} holds a control character")
    return errors


def _replace_texts(raw: str, config: dict, changes: dict) -> str | None:
    """project.json's text with only the changed values rewritten in place (its formatting stays), or None when the
    values could not be found that way."""
    decoder = json.JSONDecoder()
    for match in re.finditer(r'"texts"\s*:\s*', raw):
        try:
            obj, end = decoder.raw_decode(raw, match.end())
        except ValueError:
            continue
        if obj != config["texts"]:
            continue
        start, block = match.end(), raw[match.end():end]
        for key, value in changes.items():
            found = re.search(re.escape(json.dumps(key, ensure_ascii=False)) + r"\s*:\s*", block) \
                or re.search(re.escape(json.dumps(key)) + r"\s*:\s*", block)
            if found is None:
                return None
            old, old_end = decoder.raw_decode(block, found.end())
            block = block[:found.end()] + json.dumps(value, ensure_ascii=False) + block[old_end:]
        return raw[:start] + block + raw[end:]
    return None


def write_texts(project_dir: Path, changes: dict) -> dict:
    """Write the changed box texts into project.json (atomically; other keys and the formatting stay) and record them
    in TEXT_EDITS for Claude; returns {key: (old, new)} of the texts that really changed. Check them first with
    check_text_changes."""
    path = Path(project_dir) / "project.json"
    raw = path.read_text(encoding="utf-8")
    config = json.loads(raw)
    changed = {key: (config["texts"][key], value) for key, value in changes.items() if config["texts"][key] != value}
    if not changed:
        return {}
    updated = {**config, "texts": {**config["texts"], **{key: new for key, (_, new) in changed.items()}}}
    text = _replace_texts(raw, config, {key: new for key, (_, new) in changed.items()})
    if text is None or json.loads(text) != updated:
        text = json.dumps(updated, ensure_ascii=False, indent=2) + "\n"
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix="project.json.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    edits = read_json(Path(project_dir) / TEXT_EDITS, {})
    for key, (old, new) in changed.items():
        first = edits.get(key, {}).get("old", old) if _is_dict(edits.get(key)) else old
        if first == new:
            edits.pop(key, None)
        else:
            edits[key] = {"old": first, "new": new, "time": now()}
    write_json_atomic(Path(project_dir) / TEXT_EDITS, edits)
    return changed


def parse_rebuild(commands: list[str]) -> list[list[str]]:
    """Each command line (`scripts/make_front.py`, `box_net.py . --draft`) as an argv list (split like a shell would,
    but nothing is ever run through a shell)."""
    return [shlex.split(command) for command in commands]


def check_rebuild(project_dir: Path, rebuild) -> list[str]:
    """Problems with project.json -> box.rebuild: a list of argv lists; each runs a Python script, either a .py file
    inside the project (path relative to it) or one of the plugin tools REBUILD_TOOLS by name."""
    if not isinstance(rebuild, list) or not rebuild:
        return ["box.rebuild must be a list of commands, each a list of words"]
    root = Path(project_dir).resolve()
    errors = []
    for i, argv in enumerate(rebuild):
        where = f"box.rebuild[{i}]"
        if not isinstance(argv, list) or not argv or not all(isinstance(word, str) and "\x00" not in word for word in argv):
            errors.append(f"{where} must be a non-empty list of words")
            continue
        script = argv[0]
        if script in REBUILD_TOOLS:
            continue
        if not script.endswith(".py"):
            errors.append(f"{where}: {script} is no Python script (a .py file in the project, or one of "
                          f"{', '.join(REBUILD_TOOLS)})")
        elif Path(script).is_absolute() or not (root / script).resolve().is_relative_to(root):
            errors.append(f"{where}: {script} must be a path inside the project, relative to it")
        elif not (root / script).is_file():
            errors.append(f"{where}: {script} does not exist in the project")
    return errors


def _quoted(value) -> str:
    return "(not decided)" if value is None else f'"{_text(value, MAX_TEXT)}"'


def box_text_lines(edits: dict | None = None, texts: dict | None = None, job: dict | None = None,
                   registered: bool = False) -> list[str]:
    """The box texts the user changed on the page (old -> new, still the current value in project.json), and what
    became of the box after the last change: redrawn, still redrawing, failed (with the last line of output), or not
    redrawn because no rebuild is registered."""
    texts = texts or {}
    lines = []
    for key, edit in (edits or {}).items():
        if not _is_dict(edit) or texts.get(key) != edit.get("new"):
            continue       # changed again since, by Claude or by hand: the record no longer says what is there
        lines.append(f"Box texts — {_text(key)} edited on the page: {_quoted(edit.get('old'))} -> "
                     f"{_quoted(edit.get('new'))} ({_text(edit.get('time'))})")
    if not lines:
        return []
    state = (job or {}).get("state")
    if state == "done":
        lines.append(f"Box texts — the box was redrawn ({_text(job.get('time'))}); check that the changed sides still "
                     f"look right, then preflight before printing")
    elif state == "running":
        lines.append("Box texts — the box is being redrawn right now")
    elif state == "failed":
        lines.append(f"Box texts — redrawing the box failed: {_text(job.get('error'), MAX_TEXT)}")
    else:
        lines.append("Box texts — the box was not redrawn"
                     + ("" if registered else " (no rebuild registered: run the art scripts and box_net.py yourself, "
                        "or register them with studio.py PROJECT box-rebuild)"))
    return lines
