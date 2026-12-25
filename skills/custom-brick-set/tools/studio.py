"""Studio: a local web page that shows the project live and records what the user has on screen.

    python studio.py PROJECT start    start the server (detached) and print its address; the port the project used
                                      last is used again when free (so an open tab keeps working), else it says so
    python studio.py PROJECT stop     stop it
    python studio.py PROJECT status   say whether it is running
    python studio.py PROJECT state    summarise what the user has on screen, in plain language
    python studio.py PROJECT publish TAB FILE      merge a JSON file into a tab of the manifest
    python studio.py PROJECT snapshot "note"       keep the live model as model/versions/v<N>.mpd, pack it and list it in the scene tab
    python studio.py PROJECT variant ID FILE "note"    list an already written model/versions/<ID>.mpd in the scene tab
    python studio.py PROJECT scene-photos [PHOTO ...]  show the user's photos of the scene (files in PROJECT/photos/)
                                                       next to the model in the scene tab; none clears the list
    python studio.py PROJECT choice FILE      show a decision in the Choices tab (FILE is JSON, - reads stdin):
        {"id": "bench-colour", "question": "Which colour for the bench?", "many": false,
         "options": [{"id": "brown", "label": "Brown", "files": ["renders/bench_brown.png"], "note": "as in the photo"},
                     {"id": "green", "label": "Dark green", "files": ["renders/bench_green.png", "model/bench_green.ldr"]}]}
        2-8 options; "many": true lets the user pick several; option "id" defaults to 1, 2, ...; "files" are pictures
        (.png .jpg .jpeg .webp) or one model (.ldr .mpd, shown in 3D) inside the project. The same id again replaces the
        decision; the user's answer stays unless the options (ids, labels, files, texts) changed. The answer: `state`.
        Text options (box names, taglines, descriptions): {"id": "a", "text": "A bench, a tree\nand one polite cat."}
        (the wording itself, at most 300 characters, line breaks allowed; no files; "label" optional). "own": true on
        the decision adds a "My own wording" field; the user's text is kept verbatim in state.json -> choices.<id>.own.
    python studio.py PROJECT choice --remove ID   take a decision off the Choices tab
    python studio.py PROJECT box-rebuild "scripts/make_front.py" "box_net.py . --draft"
        register what redraws the box after the user edits a box text in the Box tab (project.json -> box.rebuild;
        replaces the list): each argument is one command, a .py file inside the project or one of the plugin tools
        box_net.py, box_preview.py, fit_check.py, with its arguments; run in that order with the project as the
        current folder and the project's Python, never through a shell, at most 5 minutes in all.
        No commands: show the registered ones; --clear removes them; --run runs them now (to test them).

snapshot and variant also run build_check.py on the version and list its problems with it (scene.versions[].problems,
null when the check could not run); a version with problems is still saved, with a warning.

Every tool that publishes to the studio (this one, render.py, box_net.py, instructions.py, minifig_parts.py, ...)
starts it in the background when it is not running (once per run; STUDIO_AUTOSTART=0 turns that off).

The server listens on 127.0.0.1 only. The page itself is a display: it saves its choices to PROJECT/studio/state.json.
The one exception are the box texts: the Box tab's Texts panel writes the texts the user edits into project.json ->
texts (only keys already there), records them in studio/text_edits.json and runs the registered box rebuild
(studio/box_rebuild.json says how it went); `state` lists the edits.
"""
import argparse
import faulthandler
import hashlib
import json
import mimetypes
import os
import re
import shutil
import signal
import socket
import socketserver
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from email.utils import formatdate
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

import studio_data
from legoset.memory import memory_capped
from legoset.project import box_colours

HOST = "127.0.0.1"
DEFAULT_PORT = 8765
LAST_PORT = 8795
ALLOWED = studio_data.SERVED
PAGE_DIR = Path(os.environ.get("STUDIO_PAGE_DIR") or Path(__file__).resolve().parent.parent / "studio")
STARTUP_SECONDS = 10
LOG_LINES = 20          # lines of server.log quoted when the server does not start
PACKER = Path(__file__).resolve().parent / "studio_pack.py"
BUILD_CHECK = Path(__file__).resolve().parent / "build_check.py"
BUILD_CHECK_SECONDS = 300
PHASES = 9
MANIFEST_URL = "/project/studio/manifest.json"
STATE_URL = "/project/studio/state.json"
TOOLS_DIR = Path(__file__).resolve().parent
REBUILD_SECONDS = 300   # the whole box rebuild, all commands together
OUTPUT_LINES = 20       # lines of the rebuild's output kept for the page and for Claude
MAX_TEXTS_BYTES = 64_000

_state_lock = threading.Lock()
_rebuild_lock = threading.Lock()        # held while the box is redrawn: one rebuild at a time (one project per server)


def _not_built_page() -> bytes:
    return (b"<!doctype html><meta charset=utf-8><title>Studio</title>"
            b"<p>The studio page is not built yet. Ask Claude to set it up.</p>")


def _resolve_inside(base: Path, rel: str, root: Path | None = None) -> Path | None:
    """The file `rel` below `base`, or None when it does not exist or leaves `base` or `root` (symlinks included)."""
    if "\x00" in rel:
        return None
    base = base.resolve()
    root = (root or base).resolve()
    target = (base / rel).resolve()
    if base.is_relative_to(root) and target.is_relative_to(base) and target.is_file():
        return target
    return None


def _project_file(project: Path, rel: str) -> Path | None:
    parts = [p for p in rel.replace("\\", "/").split("/") if p]
    for allowed in ALLOWED:
        prefix = allowed.split("/")
        if parts[:len(prefix)] == prefix and len(parts) > len(prefix):
            return _resolve_inside(project / allowed, "/".join(parts[len(prefix):]), project)
    return None


def project_info(project: Path) -> dict:
    """The set's name and the phase the project is in (the first unticked phase in STATUS.md, None without one)."""
    config_path = project / "project.json"
    config = json.loads(config_path.read_text(encoding="utf-8")) if config_path.is_file() else {}
    name = (config.get("texts") or {}).get("set_name") or config.get("name") or project.resolve().name
    status = project / "STATUS.md"
    ticks = re.findall(r"^- \[([ xX])\] (\d+)\b", status.read_text(encoding="utf-8"), re.M) if status.is_file() else []
    open_phases = [int(n) for mark, n in ticks if mark == " "]
    phase = min(open_phases) if open_phases else max((int(n) for _, n in ticks), default=None)
    return {"name": name, "phase": phase, "phases": PHASES}


def _config(project: Path) -> dict:
    path = project / "project.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def _python_for(project: Path) -> str:
    """The project's Python: "python" in the install root's tools/settings.json, else the one running this server."""
    for folder in [project.resolve(), *project.resolve().parents]:
        settings = folder / "tools" / "settings.json"
        if settings.is_file():
            python = json.loads(settings.read_text(encoding="utf-8")).get("python")
            return python if python and Path(python).is_file() else sys.executable
    return sys.executable


def _memory_capped(cmd: list) -> list:
    """On Linux, run under a memory cap of 60% of RAM where systemd scopes work (as render.py does), so a runaway
    script cannot freeze the computer."""
    return memory_capped(cmd)


def _rebuild_command(project: Path, argv: list[str]) -> list[str]:
    script = TOOLS_DIR / argv[0] if argv[0] in studio_data.REBUILD_TOOLS else (project / argv[0]).resolve()
    return _memory_capped([_python_for(project), str(script), *argv[1:]])


def run_rebuild(project: Path, keys: list[str]) -> dict:
    """Run project.json -> box.rebuild, command after command (the first failure stops it), within REBUILD_SECONDS in
    all; the result is written to studio/box_rebuild.json and returned: {state: done | failed, time, keys, output (the
    last OUTPUT_LINES lines), error}."""
    project = project.resolve()
    rebuild = _config(project).get("box", {}).get("rebuild")
    errors = studio_data.check_rebuild(project, rebuild)
    output, error = [], "; ".join(errors) or None
    env = {**os.environ, "SKILL_DIR": str(TOOLS_DIR.parent), "PYTHONIOENCODING": "utf-8"}
    deadline = time.monotonic() + REBUILD_SECONDS
    for argv in [] if errors else rebuild:
        what = " ".join(argv)
        try:
            done = subprocess.run(_rebuild_command(project, argv), cwd=project, env=env, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace",
                                  timeout=max(1.0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired as late:
            text = late.output.decode("utf-8", "replace") if isinstance(late.output, bytes) else late.output or ""
            output += text.splitlines()
            error = f"{what} was stopped: the box rebuild took longer than {REBUILD_SECONDS} seconds"
            break
        output += done.stdout.splitlines()
        if done.returncode != 0:
            last = next((line.strip() for line in reversed(done.stdout.splitlines()) if line.strip()), "")
            error = f"{what} failed (exit code {done.returncode})" + (f": {last}" if last else "")
            break
    job = {"state": "failed" if error else "done", "time": studio_data.now(), "keys": keys,
           "output": output[-OUTPUT_LINES:], "error": error}
    studio_data.write_json_atomic(project / studio_data.REBUILD_STATUS, job)
    return job


def rebuild_job(project: Path) -> dict | None:
    """The last box rebuild; one still marked running while this server runs none was cut off (server restarted)."""
    job = studio_data.read_json(project / studio_data.REBUILD_STATUS, None)
    if isinstance(job, dict) and job.get("state") == "running" and not _rebuild_lock.locked():
        job = {**job, "state": "failed", "error": "interrupted (the studio was stopped while the box was redrawn)"}
    return job


def box_texts_info(project: Path) -> dict:
    """What the Box tab's Texts panel shows: the texts, their optional labels (project.json -> texts_labels), whether a
    rebuild is registered and the last rebuild."""
    config = _config(project)
    labels = config.get("texts_labels")
    return {"texts": studio_data.editable_texts(config),
            "labels": {k: v for k, v in labels.items() if isinstance(v, str)} if isinstance(labels, dict) else {},
            "rebuild": "rebuild" in config.get("box", {}), "job": rebuild_job(project),
            "max": studio_data.MAX_TEXT}


def _rebuild_in_background(project: Path, keys: list[str]) -> None:
    try:
        run_rebuild(project, keys)
    finally:
        _rebuild_lock.release()


def _etag(body: bytes) -> str:
    return '"' + hashlib.sha1(body).hexdigest()[:20] + '"'


class Handler(BaseHTTPRequestHandler):
    server_version = "Studio"
    project: Path
    port: int

    def log_message(self, format, *args) -> None:
        pass

    def _send(self, code: int, body: bytes, ctype: str = "text/plain; charset=utf-8", no_store: bool = False) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if no_store:
            self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj: dict) -> None:
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json")

    def _host_ok(self) -> bool:
        origin = self.headers.get("Origin")
        if origin is not None and origin not in (f"http://{HOST}:{self.port}", f"http://localhost:{self.port}"):
            return False
        return self.headers.get("Host", "") in (f"{HOST}:{self.port}", f"localhost:{self.port}")

    def _read_json(self, limit: int) -> tuple:
        """(True, the request's JSON body), or (False, None) after answering with the error."""
        length = self.headers.get("Content-Length", "")
        if not length.isdigit():
            self._json(411, {"errors": ["Content-Length required"]})
        elif int(length) > limit:
            self._json(413, {"errors": [f"body larger than {limit} bytes"]})
        else:
            try:
                return True, json.loads(self.rfile.read(int(length)))
            except ValueError:
                self._json(400, {"errors": ["body is not valid JSON"]})
        return False, None

    def _send_file(self, path: Path, no_store: bool = False) -> None:
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/json", "application/javascript"):
            ctype += "; charset=utf-8"
        if not no_store:
            return self._send(200, path.read_bytes(), ctype)
        stat = path.stat()
        self._send_validated(path.read_bytes(), ctype, f'"{stat.st_mtime_ns:x}-{stat.st_size:x}"', stat.st_mtime)

    def _send_validated(self, body: bytes, ctype: str, etag: str, mtime: float | None) -> None:
        """A project file the page polls: no-store, but with an ETag so an unchanged file costs a bodyless 304."""
        if self.headers.get("If-None-Match") == etag:
            self.send_response(304)
            self.send_header("ETag", etag)
            self.send_header("Cache-Control", "no-store")
            return self.end_headers()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("ETag", etag)
        if mtime is not None:
            self.send_header("Last-Modified", formatdate(mtime, usegmt=True))
        self.end_headers()
        self.wfile.write(body)

    def _send_manifest(self) -> None:
        """The manifest with every tab filled in (a fresh project has no file yet, but the page still needs the hints)."""
        try:
            body = json.dumps(studio_data.manifest(self.project), ensure_ascii=False).encode("utf-8")
        except ValueError as error:
            return self._send(500, str(error).encode("utf-8"), no_store=True)
        path = studio_data.manifest_path(self.project)
        self._send_validated(body, "application/json; charset=utf-8", _etag(body),
                             path.stat().st_mtime if path.is_file() else None)

    def do_GET(self) -> None:
        if not self._host_ok():
            return self._send(403, b"forbidden")
        path = unquote(urlsplit(self.path).path)
        if path == "/api/ping":
            return self._json(200, {"project": str(self.project)})
        if path == "/api/project":
            return self._json(200, project_info(self.project))
        if path == "/api/box-texts":
            return self._json(200, box_texts_info(self.project))
        if path == MANIFEST_URL:
            return self._send_manifest()
        if path == STATE_URL and not (self.project / "studio" / "state.json").is_file():
            body = json.dumps({"schema": studio_data.STATE_SCHEMA_VERSION}).encode("utf-8")
            return self._send_validated(body, "application/json; charset=utf-8", _etag(body), None)
        if path == "/":
            index = _resolve_inside(PAGE_DIR, "index.html") if PAGE_DIR.is_dir() else None
            if index is None:
                return self._send(503, _not_built_page(), "text/html; charset=utf-8")
            # never cached: after a plugin update the page must name the new assets (those are hashed, so cacheable)
            return self._send(200, index.read_bytes(), "text/html; charset=utf-8", no_store=True)
        if path.startswith("/assets/"):
            target = _resolve_inside(PAGE_DIR / "assets", path[len("/assets/"):])
            if target:
                return self._send_file(target)
        elif path.startswith("/project/"):
            target = _project_file(self.project, path[len("/project/"):])
            if target:
                return self._send_file(target, no_store=True)
        self._send(404, b"not found")

    def do_PUT(self) -> None:
        if not self._host_ok():
            return self._send(403, b"forbidden")
        if urlsplit(self.path).path != "/api/state":
            return self._send(404, b"not found")
        ok, state = self._read_json(studio_data.MAX_STATE_BYTES)
        if not ok:
            return
        errors = studio_data.validate_state(state)
        if errors:
            return self._json(400, {"errors": errors})
        with _state_lock:
            studio_data.write_json_atomic(self.project / "studio" / "state.json", state)
        self._json(200, {"ok": True})

    def do_POST(self) -> None:
        """POST /api/box-texts {"texts": {key: text}}: save the edited box texts and redraw the box in the background
        (when a rebuild is registered). 409 while a rebuild runs."""
        if not self._host_ok():
            return self._send(403, b"forbidden")
        if urlsplit(self.path).path != "/api/box-texts":
            return self._send(404, b"not found")
        ok, body = self._read_json(MAX_TEXTS_BYTES)
        if not ok:
            return
        if not _rebuild_lock.acquire(blocking=False):
            return self._json(409, {"errors": ["The box is still being redrawn. Try again when it is done."]})
        started = False
        try:
            config = _config(self.project)
            changes = body.get("texts") if isinstance(body, dict) else None
            errors = studio_data.check_text_changes(config, changes)
            if errors:
                return self._json(400, {"errors": errors})
            changed = studio_data.write_texts(self.project, changes)
            if not changed:
                return self._json(200, {"changed": [], "job": rebuild_job(self.project)})
            keys = list(changed)
            if "rebuild" in config.get("box", {}):
                job = {"state": "running", "time": studio_data.now(), "keys": keys, "output": [], "error": None}
                studio_data.write_json_atomic(self.project / studio_data.REBUILD_STATUS, job)
                threading.Thread(target=_rebuild_in_background, args=(self.project, keys), daemon=True).start()
                started = True
            else:
                job = {"state": "saved", "time": studio_data.now(), "keys": keys, "output": [], "error": None}
                studio_data.write_json_atomic(self.project / studio_data.REBUILD_STATUS, job)
            self._json(202 if started else 200, {"changed": keys, "job": job})
        finally:
            if not started:
                _rebuild_lock.release()


class StudioServer(ThreadingHTTPServer):
    """The stdlib server without its name lookup: HTTPServer.server_bind asks DNS for this computer's full name
    (socket.getfqdn), which on some Macs and networks hangs for many seconds, and the studio never uses the name."""

    def server_bind(self) -> None:
        socketserver.TCPServer.server_bind(self)
        self.server_name = HOST
        self.server_port = self.server_address[1]


def make_server(project: Path, port: int) -> ThreadingHTTPServer:
    handler = type("BoundHandler", (Handler,), {"project": project.resolve(), "port": port})
    return StudioServer((HOST, port), handler)


def _port_free(port: int) -> bool:
    """Whether the server could listen on `port` (it sets SO_REUSEADDR too, so connections of a stopped server that
    are still closing do not count)."""
    with socket.socket() as sock:
        if os.name != "nt":         # on Windows the option would let two servers share a port
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((HOST, port))
        except OSError:
            return False
    return True


def _ping(port: int) -> str | None:
    return studio_data.ping(port)


def _url(port: int) -> str:
    return f"http://{HOST}:{port}/"


def _record_path(project: Path) -> Path:
    return project / studio_data.SERVER_RECORD


def _record(project: Path) -> dict:
    """studio/server.json: {pid, port, started} while the server runs, {port} after a stop (the port to use again)."""
    record = studio_data.read_json(_record_path(project), {})
    return record if isinstance(record, dict) else {}


def _live_port(project: Path) -> int | None:
    """The port of this project's running server, or None."""
    port = _record(project).get("port")
    return port if isinstance(port, int) and _ping(port) == str(project.resolve()) else None


def cmd_serve(project: Path, port: int) -> int:
    if hasattr(signal, "SIGUSR1"):
        faulthandler.register(signal.SIGUSR1)       # `start` asks for a stack dump in server.log when this hangs
    print(f"serve: binding {HOST}:{port} for {project.resolve()}", flush=True)
    server = make_server(project, port)
    print(f"serve: listening on {server.server_address}", flush=True)
    server.serve_forever()
    return 0


def _pick_port(project: Path) -> int:
    """The port this project used last when it is free (so the user's open tab keeps working), else the first free one
    from DEFAULT_PORT, saying that the address changed."""
    remembered = _record(project).get("port")
    if isinstance(remembered, int) and _port_free(remembered):
        return remembered
    port = next((p for p in range(DEFAULT_PORT, LAST_PORT + 1) if p != remembered and _port_free(p)), None)
    if port is None:
        sys.exit(f"No free port between {DEFAULT_PORT} and {LAST_PORT}.")
    if isinstance(remembered, int):
        print(f"Port {remembered}, which this project used before, is taken by another program, so the studio has a "
              f"NEW address. Give the user the new address: a tab still open on the old one will not update.")
    return port


def cmd_start(project: Path) -> int:
    """Start the server unless it runs; one start at a time per project (studio/start.lock), so two tools starting it
    together get one server."""
    (project / "studio").mkdir(exist_ok=True)
    with studio_data.file_lock(project / "studio" / "start.lock"):
        port = _live_port(project)
        if port is None:
            port = _start_server(project)
    print(f"Studio: {_url(port)}")
    return 0


def _start_server(project: Path) -> int:
    port = _pick_port(project)
    studio_dir = project / "studio"
    flags = {}
    if os.name == "nt":
        flags["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS
    else:
        flags["start_new_session"] = True
    with open(studio_dir / "server.log", "w", encoding="utf-8") as log:
        child = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), str(project), "serve", "--port", str(port)],
                                 stdin=subprocess.DEVNULL, stdout=log, stderr=log, **flags)
    deadline = time.monotonic() + STARTUP_SECONDS
    while _ping(port) != str(project.resolve()):
        if child.poll() is not None or time.monotonic() > deadline:
            exit_code = child.poll()
            if exit_code is None and hasattr(signal, "SIGUSR1"):
                child.send_signal(signal.SIGUSR1)
                time.sleep(0.5)
            child.kill()
            child.wait()
            log_tail = (studio_dir / "server.log").read_text(encoding="utf-8", errors="replace").strip().splitlines()
            why = "\n".join(log_tail[-LOG_LINES:]) or "(the log is empty)"
            sys.exit(f"The studio server did not start (exit code {exit_code}, ping answered {_ping(port)!r}); "
                     f"see {studio_dir / 'server.log'}:\n{why}")
        time.sleep(0.1)
    studio_data.write_json_atomic(_record_path(project), {
        "pid": child.pid, "port": port, "started": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    return port


def cmd_stop(project: Path) -> int:
    info = _record(project)
    if "pid" not in info:
        print("Studio is not running.")
        return 0
    if _ping(info["port"]) == str(project.resolve()):
        os.kill(info["pid"], signal.SIGTERM)
        deadline = time.monotonic() + STARTUP_SECONDS
        while not _port_free(info["port"]) and time.monotonic() < deadline:     # gone, so a new start can reuse it
            time.sleep(0.1)
    studio_data.write_json_atomic(_record_path(project), {"port": info["port"]})      # the next start reuses it
    print("Studio stopped.")
    return 0


def cmd_status(project: Path) -> int:
    port = _live_port(project)
    print(f"Studio is running: {_url(port)}" if port else "Studio is not running.")
    return 0 if port else 1


def cmd_state(project: Path) -> int:
    path = project / "studio" / "state.json"
    state = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    decisions = studio_data.manifest(project)["tabs"]["choices"].get("decisions", [])
    config = _config(project)
    box_texts = {"edits": studio_data.read_json(project / studio_data.TEXT_EDITS, {}),
                 "texts": studio_data.editable_texts(config),
                 "job": studio_data.read_json(project / studio_data.REBUILD_STATUS, None),
                 "registered": "rebuild" in config.get("box", {})}
    print("\n".join(studio_data.summarize_state(state, decisions, box_texts)))
    return 0


def cmd_box_rebuild(project: Path, commands: list[str], clear: bool, run: bool) -> int:
    path = project / "project.json"
    config = _config(project)
    box = config.get("box")
    if not isinstance(box, dict):
        sys.exit(f"{path} has no box yet: set box.w, box.h and box.d first.")
    box_colours(config)         # a colour stored as a description would fail every rebuild the user starts
    if clear or commands:
        if clear:
            box.pop("rebuild", None)
        else:
            rebuild = studio_data.parse_rebuild(commands)
            errors = studio_data.check_rebuild(project, rebuild)
            if errors:
                sys.exit("The box rebuild was not registered:\n" + "\n".join(f"- {error}" for error in errors))
            box["rebuild"] = rebuild
            if not any(argv[0] == "box_net.py" for argv in rebuild):
                print("Note: no box_net.py command, so the Box tab will not change after an edit; add "
                      "\"box_net.py . --draft\" last.", file=sys.stderr)
        studio_data.write_json_atomic(path, config)
    rebuild = box.get("rebuild")
    if not rebuild:
        print("No box rebuild registered: the Texts panel saves the texts and the user asks you to redraw the box.")
        return 0
    print("Box rebuild:\n" + "\n".join(f"  {i + 1}. {' '.join(argv)}" for i, argv in enumerate(rebuild)))
    if run:
        if not _rebuild_lock.acquire(blocking=False):
            sys.exit("A rebuild is already running.")
        try:
            job = run_rebuild(project, [])
        finally:
            _rebuild_lock.release()
        print("\n".join(job["output"]))
        if job["error"]:
            sys.exit(f"The box rebuild failed: {job['error']}")
        print("The box rebuild worked.")
    return 0


def _packed(project: Path, model: Path) -> dict | None:
    """Pack the model for the 3D view with studio_pack.py (needs the venv's packages, so it runs as its own process);
    on failure print a warning and return None, so the version is listed anyway."""
    done = subprocess.run([sys.executable, str(PACKER), str(project), str(model)], capture_output=True,
                          encoding="utf-8", errors="replace")
    if done.returncode != 0:
        reason = (done.stderr.strip().splitlines() or [f"exit code {done.returncode}"])[-1]
        print(f"Warning: {model.name} was not packed for the 3D view ({reason}).", file=sys.stderr)
        return None
    try:
        packed = json.loads(done.stdout)
    except ValueError:
        packed = None
    if not isinstance(packed, dict) or not all(isinstance(packed.get(k), str) for k in ("file", "index")):
        print(f"Warning: {model.name} was not packed for the 3D view (unexpected packer output: "
              f"{done.stdout.strip()[:200]!r}).", file=sys.stderr)
        return None
    return packed


def _build_problems(project: Path, model: Path) -> list | None:
    """build_check.py's problems with the version (its own process, like the packer); on failure a warning and None."""
    rel = model.relative_to(project).as_posix()
    try:
        done = subprocess.run([sys.executable, str(BUILD_CHECK), str(project), "--model", rel, "--json"],
                              capture_output=True, encoding="utf-8", errors="replace", timeout=BUILD_CHECK_SECONDS)
    except subprocess.TimeoutExpired:
        print(f"Warning: {model.name} was not checked for building (no answer within {BUILD_CHECK_SECONDS} s); run "
              f"build_check.py by hand.", file=sys.stderr)
        return None
    try:
        problems = json.loads(done.stdout) if done.returncode in (0, 1) else None
    except ValueError:
        problems = None
    if not isinstance(problems, list):
        reason = (done.stderr.strip().splitlines() or [f"exit code {done.returncode}"])[-1]
        print(f"Warning: {model.name} was not checked for building ({reason}).", file=sys.stderr)
        return None
    if problems:
        print(f"Warning: {model.name} cannot be built as it is ({len(problems)} problem"
              f"{'s' if len(problems) > 1 else ''}); run build_check.py for the list.", file=sys.stderr)
    return problems


def _version_entry(project: Path, ident: str, note: str) -> dict:
    model = project / "model" / "versions" / f"{ident}.mpd"
    return {"id": ident, "note": note, "time": studio_data.now(), "file": f"model/versions/{ident}.mpd",
            "packed": _packed(project, model), "problems": _build_problems(project, model)}


def _list_version(project: Path, entry: dict) -> None:
    studio_data.publish_items(project, "scene", "versions", [entry], id_key="id")


def cmd_snapshot(project: Path, note: str) -> int:
    versions = project / "model" / "versions"
    versions.mkdir(parents=True, exist_ok=True)
    taken = [int(m[1]) for p in versions.glob("v*.mpd") if (m := re.fullmatch(r"v(\d+)\.mpd", p.name))]
    ident = f"v{max(taken, default=0) + 1}"
    shutil.copy2(project / json.loads((project / "project.json").read_text(encoding="utf-8"))["model"], versions / f"{ident}.mpd")
    _list_version(project, _version_entry(project, ident, note))
    print(f"Saved {ident}: {note}")
    return 0


def cmd_variant(project: Path, ident: str, file: Path, note: str) -> int:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", ident):
        sys.exit(f"The version id may only hold letters, digits, - and _, not {ident!r}.")
    if file.resolve() != (project / "model" / "versions" / f"{ident}.mpd").resolve() or not file.is_file():
        sys.exit(f"Write the variant to {project / 'model' / 'versions' / (ident + '.mpd')} first.")
    _list_version(project, _version_entry(project, ident, note))
    print(f"Listed {ident}: {note}")
    return 0


def cmd_scene_photos(project: Path, photos: list[Path]) -> int:
    rels = []
    for photo in photos:
        inside = project / photo        # photos/x.jpg; an absolute path stays as it is
        rel = studio_data.served_path(project, inside if inside.exists() else photo)
        if rel is None or not rel.startswith("photos/"):
            sys.exit(f"{photo} is not in {project / 'photos'}: copy it there first.")
        if rel not in rels:
            rels.append(rel)
    errors = studio_data.check_reference_photos(project, rels)
    if errors:
        sys.exit("\n".join(errors))
    rev = studio_data.publish(project, "scene", {"reference_photos": rels})
    print(f"Scene tab revision {rev}: {', '.join(rels) or 'no scene photos'}.")
    return 0


def _choice_image(project: Path, path: Path) -> str:
    """The served path of a picture: itself when the studio serves its folder, else a copy in studio/choices/ named by
    its content (so a re-rendered picture gets a new name and the browser cannot show a stale one)."""
    rel = studio_data.served_path(project, path)
    if rel is not None:
        return rel
    data = path.read_bytes()
    copy = project / "studio" / "choices" / f"{hashlib.sha1(data).hexdigest()[:16]}{path.suffix.lower()}"
    if not copy.is_file():
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.write_bytes(data)
    return copy.relative_to(project).as_posix()


def _choice_option(project: Path, index: int, option: dict) -> dict:
    images, model = [], None
    for name in option.get("files", []):
        path = studio_data.choice_file(project, name)
        if path.suffix.lower() in studio_data.MODEL_TYPES:
            packed = _packed(project, path)
            if packed is None:
                sys.exit(f"{name} could not be prepared for the 3D view (see the warning above); fix it or show a picture.")
            model = {"file": path.relative_to(project.resolve()).as_posix(), "packed": packed}
        else:
            images.append(_choice_image(project, path))
    entry = {"id": option.get("id", str(index + 1)), "label": (option.get("label") or option.get("text")).strip(),
             "note": option.get("note", "").strip(), "images": images, "model": model}
    if "text" in option:
        entry["text"] = option["text"].strip()      # the wording, verbatim (line breaks kept)
    return entry


def cmd_choice(project: Path, file: Path | None, remove: str | None) -> int:
    if remove is not None:
        listed = studio_data.manifest(project)["tabs"]["choices"].get("decisions", [])
        if remove not in [decision["id"] for decision in listed]:
            sys.exit(f"No decision {remove!r} in the Choices tab (listed: {', '.join(d['id'] for d in listed) or 'none'}).")
        rev = studio_data.remove_item(project, "choices", "decisions", remove)
        print(f"Choices tab revision {rev}: {remove} removed.")
        return 0
    if file is None:
        sys.exit("Give the decision's JSON file (or - for stdin), or --remove ID.")
    text = sys.stdin.read() if str(file) == "-" else file.read_text(encoding="utf-8")
    try:
        decision = json.loads(text)
    except ValueError as error:
        sys.exit(f"The decision is not valid JSON: {error}")
    errors = studio_data.check_decision(project, decision)
    if errors:
        sys.exit("The decision was not published:\n" + "\n".join(f"- {error}" for error in errors))
    entry = {"id": decision["id"], "question": decision["question"].strip(), "many": decision.get("many", False),
             "own": decision.get("own", False), "time": studio_data.now(), "key": studio_data.decision_key(decision),
             "options": [_choice_option(project, i, option) for i, option in enumerate(decision["options"])]}
    rev = studio_data.publish_items(project, "choices", "decisions", [entry], id_key="id", newest_first=True)
    print(f"Choices tab revision {rev}: {entry['id']} with {len(entry['options'])} options. "
          f"Read the answer with: studio.py PROJECT state")
    return 0


def cmd_publish(project: Path, tab: str, file: Path) -> int:
    content = json.loads(file.read_text(encoding="utf-8"))
    if not isinstance(content, dict):
        sys.exit(f"{file} must hold a JSON object.")
    print(f"{tab} is now revision {studio_data.publish(project, tab, content)}.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project", type=Path)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("start", "stop", "status", "state"):
        sub.add_parser(name)
    publish = sub.add_parser("publish")
    publish.add_argument("tab", choices=studio_data.TABS)
    publish.add_argument("file", type=Path)
    snapshot = sub.add_parser("snapshot")
    snapshot.add_argument("note")
    variant = sub.add_parser("variant")
    variant.add_argument("id")
    variant.add_argument("file", type=Path)
    variant.add_argument("note")
    scene_photos = sub.add_parser("scene-photos")
    scene_photos.add_argument("photos", type=Path, nargs="*")
    choice = sub.add_parser("choice")
    choice.add_argument("file", type=Path, nargs="?")
    choice.add_argument("--remove", metavar="ID")
    box_rebuild = sub.add_parser("box-rebuild")
    box_rebuild.add_argument("commands", nargs="*")
    box_rebuild.add_argument("--clear", action="store_true")
    box_rebuild.add_argument("--run", action="store_true")
    serve = sub.add_parser("serve")      # internal: what `start` runs detached
    serve.add_argument("--port", type=int, required=True)
    args = parser.parse_args(argv)
    if not args.project.is_dir():
        sys.exit(f"Project folder not found: {args.project}")
    if args.command == "serve":
        return cmd_serve(args.project, args.port)
    if args.command == "publish":
        return cmd_publish(args.project, args.tab, args.file)
    if args.command == "snapshot":
        return cmd_snapshot(args.project, args.note)
    if args.command == "scene-photos":
        return cmd_scene_photos(args.project, args.photos)
    if args.command == "choice":
        return cmd_choice(args.project, args.file, args.remove)
    if args.command == "box-rebuild":
        if args.clear and args.commands:
            sys.exit("Give commands or --clear, not both.")
        return cmd_box_rebuild(args.project, args.commands, args.clear, args.run)
    if args.command == "variant":
        return cmd_variant(args.project, args.id, args.file, args.note)
    return {"start": cmd_start, "stop": cmd_stop, "status": cmd_status, "state": cmd_state}[args.command](args.project)


if __name__ == "__main__":
    sys.exit(main())
