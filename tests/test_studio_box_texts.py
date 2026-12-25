"""Box texts edited in the Box tab: registering the rebuild, POST /api/box-texts, the rebuild run and the summary."""
import json
import sys
import threading
import time
from pathlib import Path

import pytest

import studio
import studio_data
from test_studio_server import request

PROJECT_JSON = """{
  "name": "park",
  "box": {"w": 230, "h": 170, "d": 60},
  "texts": {
    "set_name": "Sunny Park",
    "tagline": "A bench and a cat.",
    "age": null,
    "pieces_note": 71
  }
}
"""
# a fake art script: writes the set name it reads from project.json into art/front.txt
FAKE_ART = """import json, pathlib, sys
texts = json.loads(pathlib.Path("project.json").read_text(encoding="utf-8"))["texts"]
pathlib.Path("art").mkdir(exist_ok=True)
pathlib.Path("art/front.txt").write_text(texts["set_name"], encoding="utf-8")
print("front painted:", texts["set_name"])
"""


@pytest.fixture
def project(tmp_path, monkeypatch) -> Path:
    root = tmp_path / "proj"
    (root / "scripts").mkdir(parents=True)
    (root / "studio").mkdir()
    (root / "project.json").write_text(PROJECT_JSON)
    (root / "scripts" / "make_front.py").write_text(FAKE_ART)
    (root / "scripts" / "fail.py").write_text("print('step one')\nraise SystemExit('the hero picture is missing')\n")
    (root / "scripts" / "slow.py").write_text("import time\nprint('started', flush=True)\ntime.sleep(4)\n")
    monkeypatch.setattr(studio, "_memory_capped", lambda cmd: cmd)       # tests run without systemd scopes
    monkeypatch.setattr(studio, "_python_for", lambda project: sys.executable)
    return root


@pytest.fixture
def server(project) -> int:
    srv = studio.make_server(project, 0)
    port = srv.server_address[1]
    srv.RequestHandlerClass.port = port
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield port
    srv.shutdown()
    srv.server_close()
    deadline = time.monotonic() + 30      # let a rebuild started by the test finish before tmp_path goes
    while studio._rebuild_lock.locked() and time.monotonic() < deadline:
        time.sleep(0.05)


def post(port: int, body, headers: dict | None = None):
    data = json.dumps(body).encode("utf-8")
    status, _, answer = request(port, "POST", "/api/box-texts", data,
                                {"Content-Length": str(len(data)), "Content-Type": "application/json", **(headers or {})})
    return status, json.loads(answer) if answer.startswith(b"{") else answer


def info(port: int) -> dict:
    return json.loads(request(port, "GET", "/api/box-texts")[2])


def wait_done(port: int, seconds: float = 20) -> dict:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        job = info(port)["job"]
        if job and job["state"] != "running":
            return job
        time.sleep(0.05)
    raise AssertionError("the rebuild did not finish")


def register(project: Path, *commands: str) -> int:
    return studio.main([str(project), "box-rebuild", *commands])


def config(project: Path) -> dict:
    return json.loads((project / "project.json").read_text())


def summary(project: Path, capsys) -> list[str]:
    capsys.readouterr()
    studio.main([str(project), "state"])
    return capsys.readouterr().out.splitlines()


# ---------------------------------------------------------------------- registering


def test_register_show_and_clear(project, capsys):
    assert register(project, "scripts/make_front.py", "box_net.py . --draft") == 0
    assert config(project)["box"]["rebuild"] == [["scripts/make_front.py"], ["box_net.py", ".", "--draft"]]
    assert config(project)["texts"]["set_name"] == "Sunny Park"          # the rest of project.json stays
    assert register(project) == 0
    assert "1. scripts/make_front.py\n  2. box_net.py . --draft" in capsys.readouterr().out
    assert studio.main([str(project), "box-rebuild", "--clear"]) == 0
    assert "rebuild" not in config(project)["box"]


def test_register_warns_without_box_net(project, capsys):
    register(project, "scripts/make_front.py")
    assert "no box_net.py" in capsys.readouterr().err


@pytest.mark.parametrize("command, message", [
    ("rm -rf /", "is no Python script"),
    ("/usr/bin/python3 -c x", "is no Python script"),
    ("../outside.py", "must be a path inside the project"),
    ("/tmp/x.py", "must be a path inside the project"),
    ("scripts/missing.py", "does not exist"),
    ("render.py camera.json", "is no Python script"),           # a plugin tool not on the list counts as a project path
])
def test_register_refuses_other_commands(project, tmp_path, command, message):
    (tmp_path / "outside.py").write_text("print(1)")
    (project / "render.py").unlink(missing_ok=True)
    with pytest.raises(SystemExit) as stop:
        register(project, command)
    assert "was not registered" in str(stop.value) and (message in str(stop.value) or "does not exist" in str(stop.value))
    assert "rebuild" not in config(project)["box"]


def test_rebuild_never_runs_unchecked_commands(project, monkeypatch):
    """Even a box.rebuild written into project.json by hand is checked before anything runs."""
    data = config(project)
    data["box"]["rebuild"] = [["sh", "-c", "touch pwned"]]
    (project / "project.json").write_text(json.dumps(data))
    ran = []
    monkeypatch.setattr(studio.subprocess, "run", lambda *a, **k: ran.append(a))
    job = studio.run_rebuild(project, ["set_name"])
    assert job["state"] == "failed" and "is no Python script" in job["error"] and ran == []
    assert not (project / "pwned").exists()


def test_cli_run_tests_the_rebuild(project, capsys):
    register(project, "scripts/make_front.py")
    assert studio.main([str(project), "box-rebuild", "--run"]) == 0
    assert "front painted: Sunny Park" in capsys.readouterr().out
    assert (project / "art" / "front.txt").read_text() == "Sunny Park"


def test_rebuild_gives_scripts_the_current_plugin_folder(project, monkeypatch):
    """Scripts find the tools through SKILL_DIR, so a plugin update (a new folder) does not break them."""
    (project / "scripts" / "where.py").write_text(
        "import os, pathlib\npathlib.Path('where.txt').write_text(os.environ['SKILL_DIR'], encoding='utf-8')\n")
    monkeypatch.setenv("SKILL_DIR", "/an/old/plugin/version")
    register(project, "scripts/where.py")
    assert studio.run_rebuild(project, ["set_name"])["state"] == "done"
    assert Path((project / "where.txt").read_text(encoding="utf-8")) == studio.TOOLS_DIR.parent


# ---------------------------------------------------------------------- the endpoint


def test_get_lists_editable_texts(server, project):
    data = config(project)
    data["texts_labels"] = {"set_name": "Name on the box"}
    (project / "project.json").write_text(json.dumps(data))
    answer = info(server)
    assert answer["texts"] == {"set_name": "Sunny Park", "tagline": "A bench and a cat.", "age": None}
    assert answer["labels"] == {"set_name": "Name on the box"}
    assert answer["rebuild"] is False and answer["job"] is None and answer["max"] == studio_data.MAX_TEXT


def test_apply_runs_registered_rebuild(server, project, capsys):
    register(project, "scripts/make_front.py")
    status, answer = post(server, {"texts": {"set_name": "Sunny Garden", "tagline": "A bench and a cat."}})
    assert status == 202 and answer["changed"] == ["set_name"] and answer["job"]["state"] == "running"
    job = wait_done(server)
    assert job["state"] == "done" and job["error"] is None and job["keys"] == ["set_name"]
    assert job["output"] == ["front painted: Sunny Garden"]
    assert (project / "art" / "front.txt").read_text() == "Sunny Garden"
    assert config(project)["texts"]["set_name"] == "Sunny Garden"
    lines = summary(project, capsys)
    assert any(line.startswith('Box texts — set_name edited on the page: "Sunny Park" -> "Sunny Garden"') for line in lines)
    assert any("the box was redrawn" in line for line in lines)


def test_apply_keeps_formatting(server, project):
    status, _ = post(server, {"texts": {"tagline": "Two friends,\na pond"}})
    assert status == 200
    assert (project / "project.json").read_text() == PROJECT_JSON.replace(
        '"A bench and a cat."', '"Two friends,\\na pond"')


def test_apply_without_rebuild_saves_and_says_so(server, project, capsys):
    status, answer = post(server, {"texts": {"age": "6+"}})
    assert status == 200 and answer["job"]["state"] == "saved"
    assert config(project)["texts"]["age"] == "6+"
    edited = json.loads((project / "studio" / "text_edits.json").read_text())["age"]
    assert edited["old"] is None and edited["new"] == "6+"
    assert summary(project, capsys) == [
        f'Box texts — age edited on the page: (not decided) -> "6+" ({edited["time"]})',
        "Box texts — the box was not redrawn (no rebuild registered: run the art scripts and box_net.py yourself, "
        "or register them with studio.py PROJECT box-rebuild)"]


def test_edit_back_to_the_original_clears_the_record(server, project, capsys):
    post(server, {"texts": {"set_name": "Sunny Garden"}})
    post(server, {"texts": {"set_name": "Sunny Park"}})
    assert summary(project, capsys) == ["Nothing recorded yet."]


def test_edit_changed_again_by_claude_is_not_listed(server, project, capsys):
    post(server, {"texts": {"set_name": "Sunny Garden"}})
    (project / "project.json").write_text(PROJECT_JSON.replace("Sunny Park", "Sunny Meadow"))
    assert summary(project, capsys) == ["Nothing recorded yet."]


@pytest.mark.parametrize("body, message", [
    ({"texts": {"tagline2": "x"}}, "is not one of the box texts"),
    ({"texts": {"pieces_note": "x"}}, "is not one of the box texts"),     # not a text: not editable
    ({"texts": {"set_name": 5}}, "must be a text"),
    ({"texts": {"set_name": "x" * (studio_data.MAX_TEXT + 1)}}, "longer than"),
    ({"texts": {"set_name": "a\x07b"}}, "control character"),
    ({"texts": {"set_name": "a‮b"}}, "control character"),
    ({"texts": {}}, "at least one key"),
    ({"set_name": "x"}, "at least one key"),
    ([], "at least one key"),
])
def test_bad_edits_are_refused(server, project, body, message):
    status, answer = post(server, body)
    assert status == 400 and any(message in error for error in answer["errors"]), answer
    assert (project / "project.json").read_text() == PROJECT_JSON


def test_foreign_origin_and_host_refused(server, project):
    assert post(server, {"texts": {"set_name": "X"}}, {"Origin": "http://evil.example"})[0] == 403
    assert post(server, {"texts": {"set_name": "X"}}, {"Host": "evil.example"})[0] == 403
    assert (project / "project.json").read_text() == PROJECT_JSON


def test_second_apply_while_running_is_refused(server, project):
    register(project, "scripts/slow.py")
    assert post(server, {"texts": {"set_name": "One"}})[0] == 202
    status, answer = post(server, {"texts": {"set_name": "Two"}})
    assert status == 409 and "still being redrawn" in answer["errors"][0]
    assert config(project)["texts"]["set_name"] == "One"
    assert info(server)["job"]["state"] == "running"
    studio._rebuild_lock.release()       # pretend the server restarted: the job no longer runs
    try:
        assert "interrupted" in info(server)["job"]["error"]
    finally:
        studio._rebuild_lock.acquire()   # the slow script's thread releases it when it ends


def test_failure_reports_last_lines(server, project):
    register(project, "scripts/make_front.py", "scripts/fail.py")
    post(server, {"texts": {"set_name": "Sunny Garden"}})
    job = wait_done(server)
    assert job["state"] == "failed"
    assert job["error"] == "scripts/fail.py failed (exit code 1): the hero picture is missing"
    assert job["output"] == ["front painted: Sunny Garden", "step one", "the hero picture is missing"]


def test_timeout_stops_the_rebuild(project, monkeypatch, capsys):
    register(project, "scripts/slow.py")
    monkeypatch.setattr(studio, "REBUILD_SECONDS", 1)
    started = time.monotonic()
    job = studio.run_rebuild(project, ["set_name"])
    assert time.monotonic() - started < 3.5
    assert job["state"] == "failed" and "took longer than" in job["error"]
    assert json.loads((project / "studio" / "box_rebuild.json").read_text())["state"] == "failed"
    (project / "studio" / "text_edits.json").write_text(json.dumps(
        {"set_name": {"old": "Old", "new": "Sunny Park", "time": "t"}}))
    lines = summary(project, capsys)
    assert lines[0] == 'Box texts — set_name edited on the page: "Old" -> "Sunny Park" (t)'
    assert lines[1].startswith("Box texts — redrawing the box failed: scripts/slow.py was stopped")


def test_project_python_comes_from_settings(tmp_path):
    root = tmp_path / "root"
    (root / "tools").mkdir(parents=True)
    (root / "projects" / "p").mkdir(parents=True)
    (root / "tools" / "settings.json").write_text(json.dumps({"python": sys.executable}))
    assert studio._python_for(root / "projects" / "p") == sys.executable
    (root / "tools" / "settings.json").write_text(json.dumps({"python": str(root / "missing")}))
    assert studio._python_for(root / "projects" / "p") == sys.executable


def test_rebuild_command_uses_plugin_tools_by_name(project, monkeypatch):
    monkeypatch.setattr(studio, "_python_for", lambda project: "PY")
    assert studio._rebuild_command(project, ["box_net.py", ".", "--draft"]) == \
        ["PY", str(studio.TOOLS_DIR / "box_net.py"), ".", "--draft"]
    assert studio._rebuild_command(project, ["scripts/make_front.py"]) == \
        ["PY", str((project / "scripts" / "make_front.py").resolve())]


def test_index_is_never_cached(server, project, tmp_path, monkeypatch):
    page = tmp_path / "page"
    (page / "assets").mkdir(parents=True)
    (page / "index.html").write_text("<h1>page</h1>")
    (page / "assets" / "app-1.js").write_text("x")
    monkeypatch.setattr(studio, "PAGE_DIR", page)
    status, headers, data = request(server, "GET", "/")
    assert (status, data, headers["Cache-Control"]) == (200, b"<h1>page</h1>", "no-store")
    assert headers["Content-Type"].startswith("text/html")
    assert request(server, "GET", "/assets/app-1.js")[1]["Cache-Control"] is None
