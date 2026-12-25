import ast
import http.client
import json
import os
import socket
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from conftest import symlink_or_skip

import studio
import studio_data

TOOLS = Path(studio.__file__).resolve().parent
STATE = {"schema": 1, "figures": {"Anna": {"combo": {"head": "H3", "face": "F2", "torso": "T1", "legs": "L2"},
                                          "stars": [{"head": "H1", "face": "F1", "torso": "T1", "legs": "L1"}]}},
         "scene": {"version": "v5", "compare": None,
                   "selected": [{"version": "v5", "submodel": "tree", "line": 17, "part": "3001.dat", "colour": 70,
                                 "n": 42, "title": "Brick 2 x 4", "colour_name": "Reddish Brown"},
                                {"version": "v5", "submodel": "tree", "line": 18, "part": "3023.dat", "colour": 2}]},
         "box": {"styles": ["A", None], "open": True}, "tutorial": {"page": 3}, "print": {"file": "box.pdf"}}


def run_cli(project: Path, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(TOOLS / "studio.py"), str(project), *args],
                          capture_output=True, text=True, timeout=30, env=env)


def request(port: int, method: str, path: str, body: bytes | None = None, headers: dict | None = None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    conn.request(method, path, body=body, headers=headers or {})
    response = conn.getresponse()
    data = response.read()
    conn.close()
    return response.status, response.headers, data


@pytest.fixture
def page_dir(tmp_path, monkeypatch) -> Path:
    page = tmp_path / "page"
    (page / "assets").mkdir(parents=True)
    (page / "index.html").write_text("<h1>studio page</h1>")
    (page / "assets" / "app.js").write_text("console.log(1)")
    monkeypatch.setattr(studio, "PAGE_DIR", page)
    return page


@pytest.fixture
def project(tmp_path) -> Path:
    root = tmp_path / "proj"
    for sub in ("studio", "renders", "model/versions"):
        (root / sub).mkdir(parents=True)
    (root / "project.json").write_text("{}")
    (root / "model" / "set.mpd").write_text("secret")
    (root / "renders" / "a.png").write_bytes(b"png")
    return root


@pytest.fixture
def server(project, page_dir) -> int:
    srv = studio.make_server(project, 0)
    port = srv.server_address[1]
    srv.RequestHandlerClass.port = port
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield port
    srv.shutdown()
    srv.server_close()


@pytest.fixture
def detached(tmp_path):
    """Starts servers through the CLI and kills whatever they leave behind."""
    projects = []
    env = {**os.environ, "STUDIO_PAGE_DIR": str(tmp_path / "page")}
    (tmp_path / "page").mkdir()
    (tmp_path / "page" / "index.html").write_text("x")

    def start(project: Path) -> subprocess.CompletedProcess:
        projects.append(project)
        return run_cli(project, "start", env=env)

    yield start
    for project in projects:
        run_cli(project, "stop", env=env)


def port_of(output: str) -> int:
    return int(output.strip().rsplit(":", 1)[1].rstrip("/"))


def test_serves_page_and_allowed_files(server, project):
    assert request(server, "GET", "/")[2] == b"<h1>studio page</h1>"
    assert request(server, "GET", "/assets/app.js")[2] == b"console.log(1)"
    status, headers, data = request(server, "GET", "/project/renders/a.png")
    assert (status, data, headers["Cache-Control"]) == (200, b"png", "no-store")
    assert json.loads(request(server, "GET", "/api/ping")[2]) == {"project": str(project.resolve())}
    assert request(server, "GET", "/nothing")[0] == 404
    assert request(server, "GET", "/project/renders")[0] == 404          # no directory listings
    assert request(server, "PUT", "/api/other", b"{}", {"Content-Length": "2"})[0] == 404


def test_missing_page_dir_does_not_crash(server, monkeypatch, tmp_path):
    monkeypatch.setattr(studio, "PAGE_DIR", tmp_path / "absent")
    status, _, data = request(server, "GET", "/")
    assert status == 503 and b"not built" in data


@pytest.mark.parametrize("path", ["/project/../project.json", "/project/studio/%2e%2e/project.json",
                                  "/project/model/set.mpd", "/project/%2e%2e/project.json", "/project/project.json",
                                  "/project/studio/..%2f..%2fproject.json", "/assets/../index.html",
                                  "/assets/%2e%2e/index.html"])
def test_blocks_traversal(server, path):
    assert request(server, "GET", path)[0] == 404


def test_blocks_symlink_escape(server, project):
    symlink_or_skip(project / "renders" / "link.txt", project / "project.json")
    assert request(server, "GET", "/project/renders/link.txt")[0] == 404


def test_blocks_symlinked_allowed_dir(server, project, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("secret")
    symlink_or_skip(project / "photos", outside, is_dir=True)
    assert request(server, "GET", "/project/photos/secret.txt")[0] == 404


def test_rejects_foreign_host(server):
    assert request(server, "GET", "/api/ping", headers={"Host": "evil.example"})[0] == 403


def put(port: int, body: bytes):
    return request(port, "PUT", "/api/state", body, {"Content-Length": str(len(body))})


def test_state_put_valid_and_atomic(server, project):
    status, _, _ = put(server, json.dumps(STATE).encode())
    assert status == 200
    assert json.loads((project / "studio" / "state.json").read_text()) == STATE
    assert [p.name for p in (project / "studio").iterdir()] == ["state.json"]


def test_state_rejects_bad_json_schema_and_size(server, project):
    good = json.dumps(STATE).encode()
    put(server, good)
    before = (project / "studio" / "state.json").read_bytes()
    assert put(server, b"{nope")[0] == 400
    assert put(server, b'{"schema": 2}')[0] == 400
    assert put(server, b'{"box": {"open": "yes"}}')[0] == 400
    assert put(server, b"[]")[0] == 400
    big = json.dumps({"print": {"file": "x" * studio_data.MAX_STATE_BYTES}}).encode()
    assert put(server, big)[0] == 413
    assert (project / "studio" / "state.json").read_bytes() == before


def test_concurrent_puts_never_corrupt(server, project):
    bodies = [json.dumps({"schema": 1, "tutorial": {"page": i}, "print": {"file": "f" * 5000}}).encode() for i in range(20)]
    threads = [threading.Thread(target=put, args=(server, b)) for b in bodies]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert json.loads((project / "studio" / "state.json").read_text())["tutorial"]["page"] in range(20)


def test_start_reuses_live_server(project, detached):
    first = detached(project)
    assert first.returncode == 0, first.stderr
    record = json.loads((project / "studio" / "server.json").read_text())
    second = detached(project)
    assert second.stdout == first.stdout
    assert json.loads((project / "studio" / "server.json").read_text()) == record
    assert first.stdout.startswith("Studio: http://127.0.0.1:")


def test_start_replaces_stale_record(project, detached):
    studio_data.write_json_atomic(project / "studio" / "server.json", {"pid": 999999, "port": 8799, "started": "x"})
    result = detached(project)
    assert result.returncode == 0, result.stderr
    record = json.loads((project / "studio" / "server.json").read_text())
    assert record["port"] == port_of(result.stdout) and record["pid"] != 999999
    assert request(record["port"], "GET", "/api/ping")[0] == 200


def test_start_replaces_record_with_garbage_listener(project, detached):
    garbage = socket.socket()
    garbage.bind((studio.HOST, 0))
    garbage.listen()
    port = garbage.getsockname()[1]
    stop = threading.Event()

    def answer():
        garbage.settimeout(0.2)
        while not stop.is_set():
            try:
                conn, _ = garbage.accept()
            except OSError:
                continue
            conn.recv(1024)
            conn.sendall(b"GARBAGE\r\n\r\n")
            conn.close()

    thread = threading.Thread(target=answer, daemon=True)
    thread.start()
    try:
        studio_data.write_json_atomic(project / "studio" / "server.json", {"pid": 1, "port": port, "started": "x"})
        assert studio._ping(port) is None
        result = detached(project)
        assert result.returncode == 0, result.stderr
        assert port_of(result.stdout) != port
    finally:
        stop.set()
        thread.join()
        garbage.close()


def test_ping_ignores_non_object_json(monkeypatch):
    srv = studio.make_server(Path("."), 0)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        monkeypatch.setattr(studio.Handler, "_json", lambda self, code, obj: self._send(code, b"[]", "application/json"))
        srv.RequestHandlerClass.port = srv.server_address[1]
        assert studio._ping(srv.server_address[1]) is None
    finally:
        srv.shutdown()
        srv.server_close()


@pytest.fixture
def behind_proxy(monkeypatch) -> None:
    """An HTTP proxy that cannot reach this computer's 127.0.0.1 (as a proxy in the environment or in the macOS
    network settings never can); listed before `detached`, so the processes that one starts inherit it."""
    for name in ("http_proxy", "HTTP_PROXY"):
        monkeypatch.setenv(name, "http://127.0.0.1:9")
    for name in ("no_proxy", "NO_PROXY"):
        monkeypatch.delenv(name, raising=False)


def test_ping_never_goes_through_a_proxy(behind_proxy, server, project):
    assert studio._ping(server) == str(project.resolve())


def test_start_works_behind_a_proxy(behind_proxy, project, detached):
    result = detached(project)
    assert result.returncode == 0, result.stderr
    assert studio_data.studio_running(project)


def test_failed_start_quotes_the_server_log(project, tmp_path):
    """A server that crashes at once (a copy of studio.py whose serve raises): the error says why, not only where the
    log is, so a failure on a computer (or CI runner) nobody can look at is still readable."""
    fake = tmp_path / "studio_copy.py"
    fake.write_text((TOOLS / "studio.py").read_text(encoding="utf-8").replace(
        "def cmd_serve(project: Path, port: int) -> int:\n",
        "def cmd_serve(project: Path, port: int) -> int:\n    raise RuntimeError('serve broke here')\n"))
    env = {**os.environ, "PYTHONPATH": str(TOOLS)}
    done = subprocess.run([sys.executable, str(fake), str(project), "start"], capture_output=True, text=True,
                          timeout=30, env=env)
    assert done.returncode == 1
    assert "did not start" in done.stderr and "RuntimeError: serve broke here" in done.stderr


def test_stop_and_status(project, detached):
    port = port_of(detached(project).stdout)
    assert "running" in run_cli(project, "status").stdout
    assert run_cli(project, "stop").returncode == 0
    assert json.loads((project / "studio" / "server.json").read_text()) == {"port": port}     # remembered for later
    assert run_cli(project, "status").returncode == 1
    with pytest.raises(OSError):
        request(port, "GET", "/api/ping")


def test_port_fallback(project, detached):
    blockers = []
    for port in range(studio.DEFAULT_PORT, studio.LAST_PORT + 1):
        sock = socket.socket()
        try:
            sock.bind((studio.HOST, port))
        except OSError:
            sock.close()
            continue
        sock.listen()
        blockers.append((port, sock))
        if len(blockers) == 2:
            break
    try:
        free = [p for p in range(studio.DEFAULT_PORT, studio.LAST_PORT + 1) if studio._port_free(p)]
        assert free, "no free port left to test with"
        result = detached(project)
        assert result.returncode == 0, result.stderr
        assert port_of(result.stdout) == free[0]
    finally:
        for _, sock in blockers:
            sock.close()


def test_project_path_with_spaces_and_unicode(tmp_path, detached):
    project = tmp_path / "my set ěščř"
    (project / "studio").mkdir(parents=True)
    (project / "renders").mkdir()
    (project / "renders" / "č 1.png").write_bytes(b"png")
    port = port_of(detached(project).stdout)
    assert request(port, "GET", "/project/renders/%C4%8D%201.png")[2] == b"png"
    assert json.loads(request(port, "GET", "/api/ping")[2])["project"] == str(project.resolve())
    assert put(port, b'{"tutorial": {"page": 2}}')[0] == 200
    assert run_cli(project, "state").stdout.strip() == "Tutorial — page 2"


def test_state_summary_text(project):
    studio_data.write_json_atomic(project / "studio" / "state.json", STATE)
    assert run_cli(project, "state").stdout.splitlines() == [
        "Figures — Anna: H3 F2 T1 L2 (starred: H1 F1 T1 L1)",
        "Scene — looking at v5, 2 bricks selected: #42 Brick 2 x 4 Reddish Brown in 'tree' line 17; "
        "3023.dat colour 2 in 'tree' line 18",
        "Box — styles A, lid open",
        "Tutorial — page 3",
        "Print — box.pdf",
    ]
    (project / "studio" / "state.json").unlink()
    assert run_cli(project, "state").stdout.strip() == "Nothing recorded yet."


def test_studio_is_stdlib_only():
    for name in ("studio.py", "studio_data.py", "legoset/__init__.py", "legoset/project.py", "legoset/memory.py"):
        tree = ast.parse((TOOLS / name).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                modules = [node.module]
            else:
                continue
            for module in modules:
                top = module.split(".")[0]
                assert top in sys.stdlib_module_names or module in ("studio", "studio_data", "legoset.project",
                                                                     "legoset.memory"), (name, module)


def test_fresh_manifest_is_served_with_hints(server):
    status, headers, data = request(server, "GET", "/project/studio/manifest.json")
    assert status == 200 and headers["Cache-Control"] == "no-store" and headers["ETag"]
    manifest = json.loads(data)
    assert manifest["schema"] == studio_data.MANIFEST_SCHEMA_VERSION
    assert {tab: content["status"] for tab, content in manifest["tabs"].items()} == {tab: "later" for tab in studio_data.TABS}
    assert manifest["tabs"]["tutorial"]["hint"] == studio_data.HINTS["tutorial"]


def test_manifest_etag_answers_304_until_it_changes(server, project):
    studio_data.publish(project, "scene", {"renders": []})
    _, headers, _ = request(server, "GET", "/project/studio/manifest.json")
    etag = headers["ETag"]
    assert headers["Last-Modified"]
    status, _, data = request(server, "GET", "/project/studio/manifest.json", headers={"If-None-Match": etag})
    assert status == 304 and data == b""
    studio_data.publish(project, "scene", {"renders": [{"file": "renders/a.png"}]})
    status, headers, data = request(server, "GET", "/project/studio/manifest.json", headers={"If-None-Match": etag})
    assert status == 200 and headers["ETag"] != etag and json.loads(data)["tabs"]["scene"]["rev"] == 2


def test_project_files_answer_304(server):
    _, headers, _ = request(server, "GET", "/project/renders/a.png")
    status, _, _ = request(server, "GET", "/project/renders/a.png", headers={"If-None-Match": headers["ETag"]})
    assert status == 304


def test_broken_manifest_is_a_clear_500(server, project):
    (project / "studio" / "manifest.json").write_text("[]")
    status, _, data = request(server, "GET", "/project/studio/manifest.json")
    assert status == 500 and b"not a studio manifest" in data


def test_missing_state_is_an_empty_state(server, project):
    status, _, data = request(server, "GET", "/project/studio/state.json")
    assert status == 200 and json.loads(data) == {"schema": studio_data.STATE_SCHEMA_VERSION}
    (project / "studio" / "state.json").write_text(json.dumps(STATE))
    assert json.loads(request(server, "GET", "/project/studio/state.json")[2]) == STATE


def test_project_info(server, project):
    info = json.loads(request(server, "GET", "/api/project")[2])
    assert info == {"name": "proj", "phase": None, "phases": 9}
    (project / "project.json").write_text(json.dumps({"name": "park", "texts": {"set_name": "Sunny Park"}}))
    (project / "STATUS.md").write_text("# Project status\n\n## Phase\n\n- [x] 0 Setup\n- [x] 1 Idea and cast\n"
                                        "- [X] 2 Minifigures\n- [ ] 3 Model\n- [ ] 4 Parts and ordering\n")
    assert json.loads(request(server, "GET", "/api/project")[2]) == {"name": "Sunny Park", "phase": 3, "phases": 9}
    (project / "project.json").write_text(json.dumps({"name": "park", "texts": {}}))
    (project / "STATUS.md").write_text("".join(f"- [x] {n} Phase\n" for n in range(10)))
    assert json.loads(request(server, "GET", "/api/project")[2]) == {"name": "park", "phase": 9, "phases": 9}


def test_start_reuses_the_remembered_port(project, detached):
    port = port_of(detached(project).stdout)
    assert run_cli(project, "stop").returncode == 0
    again = detached(project)
    assert again.returncode == 0, again.stderr
    assert again.stdout == f"Studio: http://127.0.0.1:{port}/\n"                 # same address, nothing else said


def test_start_says_when_the_remembered_port_is_taken(project, detached):
    port = port_of(detached(project).stdout)
    assert run_cli(project, "stop").returncode == 0
    with socket.socket() as other:
        other.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)        # the old server's connections may linger
        other.bind((studio.HOST, port))
        other.listen()
        moved = detached(project)
        assert moved.returncode == 0, moved.stderr
        assert port_of(moved.stdout) != port
        assert f"Port {port}, which this project used before, is taken" in moved.stdout and "NEW address" in moved.stdout


def test_parallel_starts_make_one_server(project, detached):
    results = []
    threads = [threading.Thread(target=lambda: results.append(detached(project))) for _ in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert all(r.returncode == 0 for r in results), [r.stderr for r in results]
    assert len({r.stdout for r in results}) == 1
    record = json.loads((project / "studio" / "server.json").read_text())
    assert record["port"] == port_of(results[0].stdout)
    assert "Serving" not in (project / "studio" / "server.log").read_text()
    others = [p for p in range(studio.DEFAULT_PORT, studio.LAST_PORT + 1) if p != record["port"]
              and studio._ping(p) == str(project.resolve())]
    assert others == []                                                         # no second server of this project


class FakeRun:
    """Stands in for subprocess.run in studio_data: records the start commands instead of spawning a server."""
    def __init__(self, code: int = 0):
        self.calls, self.code = [], code

    def __call__(self, cmd, **kwargs):
        self.calls.append(cmd)
        return subprocess.CompletedProcess(cmd, self.code, stdout="Studio: http://127.0.0.1:8765/\n",
                                           stderr="" if self.code == 0 else "No free port between 8765 and 8795.")


@pytest.fixture
def autostart(monkeypatch):
    monkeypatch.delenv(studio_data.AUTOSTART_ENV, raising=False)
    monkeypatch.setattr(studio_data, "_autostart_tried", set())
    fake = FakeRun()
    monkeypatch.setattr(studio_data.subprocess, "run", fake)
    return fake


def test_publishing_starts_the_studio_once(project, autostart, capsys):
    studio_data.publish(project, "print", {"files": []})
    studio_data.publish(project, "box", {"x": 1})
    assert autostart.calls == [[sys.executable, str(TOOLS / "studio.py"), str(project.resolve()), "start"]]
    assert "The studio was not running, so it was started: Studio: http://127.0.0.1:8765/" in capsys.readouterr().out


def test_publishing_leaves_a_running_studio_alone(project, autostart, monkeypatch):
    monkeypatch.setattr(studio_data, "studio_running", lambda project_dir: True)
    studio_data.publish(project, "print", {"files": []})
    assert autostart.calls == []


def test_no_autostart_when_turned_off_or_outside_a_project(project, autostart, monkeypatch, tmp_path):
    monkeypatch.setenv(studio_data.AUTOSTART_ENV, "0")
    studio_data.publish(project, "print", {"files": []})
    monkeypatch.delenv(studio_data.AUTOSTART_ENV)
    loose = tmp_path / "not-a-project"
    loose.mkdir()
    studio_data.publish(loose, "print", {"files": []})                           # no project.json
    assert autostart.calls == []


def test_a_failed_autostart_never_fails_the_tool(project, monkeypatch, capsys):
    monkeypatch.delenv(studio_data.AUTOSTART_ENV, raising=False)
    monkeypatch.setattr(studio_data, "_autostart_tried", set())
    monkeypatch.setattr(studio_data.subprocess, "run", FakeRun(code=1))
    assert studio_data.publish(project, "print", {"files": []}) == 1
    err = capsys.readouterr().err
    assert "could not be started (No free port between 8765 and 8795.)" in err and len(err.splitlines()) == 1

    def boom(*args, **kwargs):
        raise OSError("no python")
    monkeypatch.setattr(studio_data, "_autostart_tried", set())
    monkeypatch.setattr(studio_data.subprocess, "run", boom)
    assert studio_data.publish(project, "print", {"files": []}) == 2
    assert "OSError: no python" in capsys.readouterr().err


def test_autostart_really_starts_a_server(project, tmp_path, monkeypatch, capsys):
    """End to end: a publish with auto-start on starts the server (then the test stops it)."""
    monkeypatch.delenv(studio_data.AUTOSTART_ENV, raising=False)
    monkeypatch.setattr(studio_data, "_autostart_tried", set())
    (tmp_path / "page").mkdir()
    (tmp_path / "page" / "index.html").write_text("x")
    monkeypatch.setenv("STUDIO_PAGE_DIR", str(tmp_path / "page"))
    try:
        studio_data.publish(project, "print", {"files": []})
        assert studio_data.studio_running(project)
        assert "The studio was not running, so it was started" in capsys.readouterr().out
    finally:
        run_cli(project, "stop")


def test_server_never_looks_up_the_computer_name(monkeypatch, project):
    """http.server asks DNS for the computer's full name when it binds; on GitHub's macOS machines that hangs, so a
    started studio never answered. The studio's server must not ask."""
    def hanging_lookup(*args):
        raise AssertionError("socket.getfqdn was called")
    monkeypatch.setattr(socket, "getfqdn", hanging_lookup)
    srv = studio.make_server(project, 0)
    try:
        assert srv.server_name == "127.0.0.1" and srv.server_port == srv.server_address[1]
    finally:
        srv.server_close()
