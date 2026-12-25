"""Rendering on another computer: ssh and rsync are faked by a local folder standing for the host's home, the
generated shell scripts really run (with a fake Blender), so the skip, resume and failure logic is tested."""
import ast
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import remote_render
import render

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="the fake host runs POSIX shell scripts")

REAL_RUN = subprocess.run
FAKE_BLENDER = """#!/bin/sh
case "$1" in --version) echo "Blender ${FAKE_VERSION:-4.0.2}"; exit 0;; esac
while [ "$1" != "--" ]; do shift; done; shift
[ "$1" = "--probe" ] && { [ -n "$FAKE_PROBE_SILENT" ] && exit 1; echo "RENDER_DEVICE CPU"; exit "${FAKE_PROBE_RC:-0}"; }
echo "Fra:1 | Remaining:00:01.00 | Sample 32/32"
case "$2" in *"$FAKE_FAIL"*) [ -n "$FAKE_FAIL" ] && exit 1;; esac
[ -f "$2" ] && [ -f "$1" ] || exit 1
printf 'picture of %s' "$2" > "$3"
echo "$2" >> "$HOME/calls"
"""


class FakeHost:
    """subprocess.run for ssh/rsync against `home`; everything else runs for real."""

    def __init__(self, tmp: Path, monkeypatch):
        self.home = tmp / "home"
        self.bin = tmp / "bin"
        self.home.mkdir()
        self.bin.mkdir()
        self.reachable = True
        for name, text in (("blender", FAKE_BLENDER), ("tmux", "#!/bin/sh\nexit 1\n"),
                           ("systemd-run", "#!/bin/sh\nexit 1\n")):
            (self.bin / name).write_text(text)
            (self.bin / name).chmod(0o755)
        self.env = {**os.environ, "HOME": str(self.home), "PATH": f"{self.bin}:{os.environ['PATH']}"}
        self.env.pop("FAKE_FAIL", None)
        self.env.pop("FAKE_PROBE_RC", None)
        self.env.pop("FAKE_PROBE_SILENT", None)
        monkeypatch.setattr(remote_render.subprocess, "run", self.run)
        monkeypatch.setattr(remote_render.shutil, "which", lambda name: f"/usr/bin/{name}")
        monkeypatch.setattr(remote_render, "POLL_SECONDS", 0.05)

    def local(self, path: str) -> Path:
        return self.home / path.split(":", 1)[1] if path.startswith("box:") else Path(path)

    def run(self, cmd: list, input: str = None, **kwargs) -> subprocess.CompletedProcess:
        if cmd[0] == "ssh":
            if "-O" in cmd:
                return subprocess.CompletedProcess(cmd, 0, "", "")
            assert cmd[-2:] == ["box", "sh -s"]
            if not self.reachable:
                return subprocess.CompletedProcess(cmd, 255, "", "ssh: connect to host box: No route to host")
            return REAL_RUN(["sh", "-s"], input=input, capture_output=True, text=True, env=self.env, cwd=self.home)
        assert cmd[0] == "rsync" and "--files-from=-" in cmd
        source, target = self.local(cmd[-2]), self.local(cmd[-1])
        for rel in input.split():
            (target / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source / rel, target / rel)
        return subprocess.CompletedProcess(cmd, 0, "", "")


@pytest.fixture
def host(tmp_path, monkeypatch) -> FakeHost:
    return FakeHost(tmp_path, monkeypatch)


def make_project(tmp: Path) -> Path:
    proj = tmp / "my park"
    (proj / "renders" / "textures").mkdir(parents=True)
    (proj / "art").mkdir()
    (proj / "renders" / "scene.json").write_text(json.dumps({"textures": ["face.png"]}))
    (proj / "renders" / "textures" / "face.png").write_bytes(b"face")
    (proj / "renders" / "textures" / "unused.png").write_bytes(b"unused")
    (proj / "art" / "ground.png").write_bytes(b"ground")
    (proj / "photos").mkdir()
    (proj / "photos" / "private.jpg").write_bytes(b"private")
    for name, extra in (("cam_front", {"ground": {"image": "art/ground.png"}}), ("cam_back", {})):
        cam = {"eye": [0, -100, -400], "at": [0, 0, 0], "fov": 30, "sun_from": [0, -1, 0], **extra}
        (proj / "renders" / f"{name}.json").write_text(json.dumps(cam))
    return proj


def jobs_of(proj: Path, names: tuple = ("cam_front", "cam_back")) -> list:
    return [{"camera": proj / "renders" / f"{n}.json", "out": proj / "renders" / f"{n}-draft.png",
             "scene": proj / "renders" / "scene.json", "width": 96, "height": 64} for n in names]


def config(host: FakeHost) -> dict:
    """The fake Blender by path, so a real Blender on this computer is never picked."""
    return {"host": "box", "blender": str(host.bin / "blender")}


def run(proj: Path, jobs: list, host: FakeHost, preset: str = "draft") -> tuple:
    return remote_render.render(proj, config(host), jobs, preset, render.samples_for, render.estimate)


def calls(host: FakeHost) -> list:
    path = host.home / "calls"
    return path.read_text().split() if path.is_file() else []


def test_round_trip_copies_only_needed_files_and_brings_pictures_back(tmp_path, host, capsys):
    proj = make_project(tmp_path)
    done, failed = run(proj, jobs_of(proj), host)
    assert failed == [] and sorted(p.name for p in done) == ["cam_back-draft.png", "cam_front-draft.png"]
    assert (proj / "renders" / "cam_front-draft.png").read_text() == "picture of renders/cam_front.json"
    root = host.home / remote_render.remote_root(proj)
    copied = sorted(p.relative_to(root / "project").as_posix() for p in (root / "project").rglob("*") if p.is_file()
                    and not p.name.endswith((".png.key", "-draft.png")))
    assert copied == ["art/ground.png", "renders/cam_back.json", "renders/cam_front.json", "renders/scene.json",
                      "renders/textures/face.png"]
    assert sorted(p.name for p in (root / "tools").iterdir()) == sorted(remote_render.REMOTE_TOOLS)
    out = capsys.readouterr().out
    assert "2/2 pictures finished" in out and "nice 19" in out


def test_second_run_skips_unchanged_pictures_and_redoes_changed_ones(tmp_path, host):
    proj = make_project(tmp_path)
    run(proj, jobs_of(proj), host)
    assert len(calls(host)) == 2
    (proj / "renders" / "cam_front-draft.png").unlink()        # lost locally: copied back again, not re-rendered
    done, _ = run(proj, jobs_of(proj), host)
    assert len(calls(host)) == 2 and len(done) == 2 and (proj / "renders" / "cam_front-draft.png").is_file()
    (proj / "art" / "ground.png").write_bytes(b"new ground")   # an input of cam_front only
    run(proj, jobs_of(proj), host)
    assert calls(host)[2:] == ["renders/cam_front.json"]
    jobs = jobs_of(proj)
    jobs[1]["width"] = 120                                     # other settings: rendered again
    run(proj, jobs, host)
    assert calls(host)[3:] == ["renders/cam_back.json"]


def test_a_failed_picture_is_reported_and_the_others_come_back(tmp_path, host, capsys):
    proj = make_project(tmp_path)
    host.env["FAKE_FAIL"] = "cam_back"
    done, failed = run(proj, jobs_of(proj), host)
    assert [p.name for p in done] == ["cam_front-draft.png"] and [p.name for p in failed] == ["cam_back-draft.png"]
    assert "cam_back-draft.png failed on box" in capsys.readouterr().out
    assert not (proj / "renders" / "cam_back-draft.png").exists()


def test_unreachable_host_fails_plainly(tmp_path, host):
    proj = make_project(tmp_path)
    host.reachable = False
    with pytest.raises(SystemExit, match="Cannot reach box over SSH"):
        run(proj, jobs_of(proj), host)


def test_old_or_missing_blender_stops_without_installing(tmp_path, host):
    proj = make_project(tmp_path)
    host.env["FAKE_VERSION"] = "3.6.5"
    with pytest.raises(SystemExit, match="too old.*4.0 or newer.*without their yes"):
        run(proj, jobs_of(proj), host)
    with pytest.raises(SystemExit, match="has no Blender"):
        remote_render.pick_blender("box", {"candidates": []}, None)
    info = remote_render.parse_probe("CANDIDATE 4.0.2|/usr/bin/blender\nCANDIDATE 4.2.1|/opt/blender-4.2/blender\n")
    assert remote_render.pick_blender("box", info, None) == "/opt/blender-4.2/blender"
    assert remote_render.pick_blender("box", info, "/usr/bin/blender") == "/usr/bin/blender"


def test_files_outside_the_project_are_refused(tmp_path, host):
    proj = make_project(tmp_path)
    jobs = jobs_of(proj, ("cam_back",))
    jobs[0]["out"] = tmp_path / "elsewhere.png"
    with pytest.raises(SystemExit, match="outside it"):
        run(proj, jobs, host)


def test_cleanup_deletes_only_the_project_folder(tmp_path, host):
    proj = make_project(tmp_path)
    run(proj, jobs_of(proj, ("cam_back",)), host)
    (host.home / "clset-render" / "other").mkdir()
    remote_render.cleanup(proj, config(host))
    assert not (host.home / remote_render.remote_root(proj)).exists()
    assert (host.home / "clset-render" / "other").is_dir()


def test_host_config():
    assert remote_render.host_config("box") == {"host": "box"}
    assert remote_render.host_config({"host": "box", "threads": 4})["threads"] == 4
    for bad in ({"host": "-oProxyCommand=x"}, {"host": "box", "password": "x"}, {"host": "box", "threads": 0}, 3):
        with pytest.raises(SystemExit):
            remote_render.host_config(bad)


def test_memory_cap_needs_scope_and_linger():
    info = {"scope": "yes", "linger": "yes", "memkb": str(64 * 2**20)}
    assert remote_render.memory_cap("box", info, {}) == "systemd-run --user --scope -q -p MemoryMax=32G"
    assert remote_render.memory_cap("box", info, {"memory_gb": 8}).endswith("MemoryMax=8G")
    assert remote_render.memory_cap("box", {**info, "availkb": str(8 * 2**20)}, {}).endswith("MemoryMax=6G")
    assert remote_render.memory_cap("box", {**info, "linger": "no"}, {}) == ""


def test_remote_tools_cover_what_blender_render_imports(skill_dir):
    tree = ast.parse((skill_dir / "tools" / "blender_render.py").read_text())
    local = {f"{a.name}.py" for node in ast.walk(tree) if isinstance(node, ast.Import) for a in node.names}
    local |= {f"{node.module}.py" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
    needed = {name for name in local if (skill_dir / "tools" / name).is_file()}
    assert needed <= set(remote_render.REMOTE_TOOLS)


def test_main_dispatches_to_the_host_and_publishes(tmp_path, monkeypatch):
    proj = make_project(tmp_path)
    (proj / "project.json").write_text(json.dumps({"render_host": "box"}))
    seen, published = {}, []

    def fake_render(project_dir, config, jobs, preset, samples_for, estimate, wait_for_end):
        seen.update(config=config, outs=[j["out"].name for j in jobs], wait=wait_for_end)
        return [jobs[0]["out"]], []

    monkeypatch.setattr(render, "ensure_scene", lambda p, model="model/set.mpd": p / "renders" / "scene.json")
    monkeypatch.setattr(render.remote_render, "render", fake_render)
    monkeypatch.setattr(render, "publish_render", lambda *a: published.append(a))
    render.main([str(proj), "renders/cam_front.json", "renders/cam_back.json", "--preset", "draft"])
    assert seen == {"config": {"host": "box"}, "outs": ["cam_front-draft.png", "cam_back-draft.png"], "wait": True}
    assert published == [(proj, proj / "renders" / "cam_front-draft.png", "draft", "cam_front")]
    with pytest.raises(SystemExit):
        render.main([str(proj), "renders/cam_front.json", "renders/cam_back.json", "--preset", "draft",
                     "--out", "x.png"])
    (proj / "project.json").write_text("{}")
    with pytest.raises(SystemExit, match="no render_host"):
        render.main([str(proj), "--cleanup-remote"])


def test_final_render_accepts_a_probe_that_fell_back_to_the_cpu_with_exit_code_1(tmp_path, host, capsys):
    """Blender 4.0 quits with 1 after a GPU without kernels fell back to the CPU; the RENDER_DEVICE line decides."""
    proj = make_project(tmp_path)
    host.env["FAKE_PROBE_RC"] = "1"
    done, failed = run(proj, jobs_of(proj), host, preset="final")
    assert failed == [] and len(done) == 2
    assert "on CPU" in capsys.readouterr().out


def test_a_probe_without_a_device_line_stops(tmp_path, host):
    proj = make_project(tmp_path)
    host.env["FAKE_PROBE_SILENT"] = "1"
    with pytest.raises(SystemExit, match="did not report a render device"):
        run(proj, jobs_of(proj), host, preset="final")
