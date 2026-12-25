import json
import math
import os
import shutil
import subprocess
import time
from collections import namedtuple
from pathlib import Path

import pytest
from PIL import Image

import ldraw_scene
import render
import studio
from legoset import memory
from px_project import project_px
import setup as legoset_setup

FIX = Path(__file__).parent / "fixtures"
SETTINGS = {"blender": "/opt/blender/blender", "ldraw": "/x/ldraw"}


def args_after_dashes(cmd: list) -> list:
    return cmd[cmd.index("--") + 1:]


def test_command_is_list_and_paths_with_spaces(tmp_path):
    base = tmp_path / "Jiří Novák"
    cmd = render.build_command(SETTINGS, base / "scene.json", base / "cam.json", base / "out.png",
                               "draft", (1920, 1080), "CPU")
    assert isinstance(cmd, list) and all(isinstance(c, str) for c in cmd)
    assert cmd[0] == "/opt/blender/blender"
    assert args_after_dashes(cmd)[:3] == [str(base / "scene.json"), str(base / "cam.json"), str(base / "out.png")]
    assert str(render.BLENDER_SCRIPT) in cmd


def test_draft_preset_values(tmp_path):
    cmd = render.build_command(SETTINGS, tmp_path / "s.json", tmp_path / "c.json", tmp_path / "o.png",
                               "draft", (1920, 1080), "GPU")
    assert args_after_dashes(cmd)[3:] == ["960", "540", "32"]


def test_final_cpu_uses_256(tmp_path):
    cmd = render.build_command(SETTINGS, tmp_path / "s.json", tmp_path / "c.json", tmp_path / "o.png",
                               "final", (2400, 1600), "CPU")
    assert args_after_dashes(cmd)[3:] == ["2400", "1600", "256"]


def test_final_gpu_uses_512(tmp_path):
    cmd = render.build_command(SETTINGS, tmp_path / "s.json", tmp_path / "c.json", tmp_path / "o.png",
                               "final", (2400, 1600), "OPTIX")
    assert args_after_dashes(cmd)[-1] == "512"


def test_low_disk_refuses_final(tmp_path, monkeypatch):
    usage = namedtuple("usage", "total used free")
    monkeypatch.setattr(shutil, "disk_usage", lambda p: usage(100 * 2**30, 99 * 2**30, 1 * 2**30))
    with pytest.raises(SystemExit) as err:
        render.check_disk(tmp_path, 2)
    assert "disk" in str(err.value).lower()
    monkeypatch.setattr(shutil, "disk_usage", lambda p: usage(100 * 2**30, 90 * 2**30, 10 * 2**30))
    render.check_disk(tmp_path, 2)


def test_memory_wrapper_only_where_scopes_work(monkeypatch):
    monkeypatch.setattr(memory.os, "sysconf", lambda name: 4096, raising=False)
    monkeypatch.setattr(memory, "scopes_work", lambda: True)
    wrapped = render.wrap_memory_limit(["blender", "-b"])
    assert wrapped[:4] == ["systemd-run", "--user", "--scope", "-q"]
    assert wrapped[-2:] == ["blender", "-b"]
    assert any(w.startswith("MemoryMax=") for w in wrapped)
    monkeypatch.setattr(memory, "scopes_work", lambda: False)
    assert render.wrap_memory_limit(["blender", "-b"]) == ["blender", "-b"]


@pytest.mark.parametrize("platform, found, code, works", [
    ("linux", "/usr/bin/systemd-run", 0, True),
    ("linux", "/usr/bin/systemd-run", 1, False),     # systemd-run there, but no user session manager (container, WSL)
    ("linux", None, 0, False),
    ("darwin", "/usr/bin/systemd-run", 0, False)])
def test_scopes_work_probes_once(monkeypatch, platform, found, code, works):
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, code)
    monkeypatch.setattr(memory.sys, "platform", platform)
    monkeypatch.setattr(memory.shutil, "which", lambda name: found)
    monkeypatch.setattr(memory.subprocess, "run", fake_run)
    memory.scopes_work.cache_clear()
    try:
        assert memory.scopes_work() is works and memory.scopes_work() is works
    finally:
        memory.scopes_work.cache_clear()
    assert calls == ([["systemd-run", "--user", "--scope", "-q", "true"]] if platform == "linux" and found else [])


def test_studio_rebuild_uses_the_same_probe(monkeypatch):
    monkeypatch.setattr(memory, "scopes_work", lambda: False)
    assert studio._memory_capped(["python", "x.py"]) == ["python", "x.py"]
    monkeypatch.setattr(memory, "scopes_work", lambda: True)
    assert studio._memory_capped(["python", "x.py"])[0] == "systemd-run"


def test_main_without_blender_fails_plainly(tmp_path, monkeypatch):
    root = tmp_path / "root"
    (root / "tools").mkdir(parents=True)
    (root / "tools" / "settings.json").write_text(json.dumps({"blender": None, "ldraw": "/x"}))
    proj = tmp_path / "root" / "p"
    proj.mkdir()
    with pytest.raises(SystemExit, match="Blender is not installed"):
        render.main([str(proj), "cam.json", "--preset", "draft"])


def test_ensure_scene_rebuilds_when_a_custom_part_changes(tmp_path, monkeypatch):
    proj = tmp_path / "p"
    (proj / "model" / "parts").mkdir(parents=True)
    (proj / "renders").mkdir()
    (proj / "model" / "set.mpd").write_text("0 x\n")
    part = proj / "model" / "parts" / "custom.dat"
    part.write_text("0 y\n")
    scene = proj / "renders" / "scene.json"
    scene.write_text("{}")
    os.utime(proj / "model" / "set.mpd", (100, 100))
    os.utime(part, (100, 100))
    os.utime(scene, (200, 200))
    calls = []
    monkeypatch.setattr(ldraw_scene, "main", lambda argv: calls.append(argv))
    render.ensure_scene(proj)
    assert not calls
    os.utime(part, (300, 300))
    render.ensure_scene(proj)
    assert calls


def test_camera_size_and_cli_size(tmp_path):
    cam = tmp_path / "c.json"
    cam.write_text(json.dumps({"size": [1200, 800]}))
    assert render.pick_size(cam, None) == (1200, 800)
    assert render.pick_size(cam, "640x480") == (640, 480)
    cam.write_text("{}")
    assert render.pick_size(cam, None) == (1920, 1080)


def find_blender() -> str | None:
    found = legoset_setup.find_blender()
    return found["path"] if found else None


@pytest.mark.blender
def test_smoke_render_fixture(tmp_path, lib):
    blender = find_blender()
    if blender is None:
        pytest.skip("no Blender installed")
    scene = tmp_path / "scene.json"
    ldraw_scene.export_scene(FIX / "simple.mpd", scene, lib)
    cam = tmp_path / "cam.json"
    cam.write_text(json.dumps({"eye": [200, -150, 250], "at": [30, -5, 40], "fov": 40,
                               "sun_from": [300, -500, 300], "background": "transparent"}))
    out = tmp_path / "out.png"
    cmd = render.build_command({"blender": blender}, scene, cam, out, "draft", (160, 120), "CPU")
    cmd[-3:] = ["160", "120", "4"]
    done = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    assert out.is_file(), done.stdout + done.stderr
    assert "RENDER_DEVICE" in done.stdout
    assert Image.open(out).convert("RGBA").getchannel("A").getbbox() is not None


def fake_probe(monkeypatch, stdout: str) -> None:
    done = subprocess.CompletedProcess([], 0, stdout, "")
    monkeypatch.setattr(render.subprocess, "run", lambda *a, **k: done)


def test_detect_device_takes_what_blender_finally_reports(monkeypatch):
    fake_probe(monkeypatch, "RENDER_DEVICE CPU\n")
    device = render.detect_device(SETTINGS)
    assert device == "CPU" and render.samples_for("final", device) == 256
    fake_probe(monkeypatch, "RENDER_DEVICE OPTIX\n")
    assert render.samples_for("final", render.detect_device(SETTINGS)) == 512


def test_detect_device_trusts_the_device_line_not_the_exit_code(monkeypatch):
    done = subprocess.CompletedProcess([], 1, "Error: Failed to execute compilation command\n"
                                       "The CUDA graphics card cannot render here; using the processor instead.\n"
                                       "RENDER_DEVICE CPU\n", "")
    monkeypatch.setattr(render.subprocess, "run", lambda *a, **k: done)
    assert render.detect_device(SETTINGS) == "CPU"
    done = subprocess.CompletedProcess([], 0, "Blender quit\n", "segfault")
    monkeypatch.setattr(render.subprocess, "run", lambda *a, **k: done)
    with pytest.raises(SystemExit, match="did not report a render device"):
        render.detect_device(SETTINGS)


def test_a_render_counts_by_the_new_picture_not_the_exit_code(tmp_path):
    out = tmp_path / "out.png"
    with pytest.raises(SystemExit, match="wrote no picture"):
        render.run_ok(0, out, time.time())
    out.write_bytes(b"png")
    render.run_ok(1, out, time.time())                      # written now: done, whatever the exit code
    with pytest.raises(SystemExit, match="wrote no picture"):
        render.run_ok(0, out, time.time() + 60)              # an old picture from an earlier run does not count


def test_blender_render_quits_with_0_after_finished_work(skill_dir):
    """The root cause: a caught GPU error leaves Blender exiting with 1, so main() ends with sys.exit(0)."""
    text = (skill_dir / "tools" / "blender_render.py").read_text()
    main = text[text.index("def main("):]
    assert "sys.exit(0)" in main and main.index("verified_device") < main.index("sys.exit(0)")


def test_clear_plastic_is_transmissive_not_half_alpha(skill_dir):
    """LDraw's ALPHA 128 used as Alpha drew clear panes half white; trans colours are glass-like plastic instead."""
    text = (skill_dir / "tools" / "blender_render.py").read_text()
    body = text[text.index("def clear_plastic("):text.index("def soften(")]
    assert 'inputs["Transmission Weight"].default_value = 1.0' in body and "CLEAR_IOR" in body
    assert "Is Shadow Ray" in body                                  # light passes through: no solid black shadow
    assert 'inputs["Alpha"]' not in text
    assert "clear_plastic(nt, b," in text[text.index("def material("):text.index("def clear_plastic(")]


def test_project_px_centre_and_shift():
    angle = math.radians(60)
    assert project_px((0, 0, -10), angle, (0, 0), 800, 600) == (400, 300)
    f = 1 / math.tan(angle / 2)
    # a point right of the axis by one half-width lands on the right edge
    assert project_px((10 / f, 0, -10), angle, (0, 0), 800, 600) == (800, 300)
    # positive shift_x / shift_y move the view right / up, so the point moves left / down in the picture
    assert project_px((0, 0, -10), angle, (0.1, 0), 800, 600) == (320, 300)
    assert project_px((0, 0, -10), angle, (0, 0.1), 800, 600) == (400, 380)


def test_ensure_scene_of_another_model_gets_its_own_scene(tmp_path, monkeypatch):
    proj = tmp_path / "p"
    (proj / "model").mkdir(parents=True)
    (proj / "renders" / "figures").mkdir(parents=True)
    (proj / "model" / "set.mpd").write_text("0 x\n")
    (proj / "renders" / "figures" / "her.ldr").write_text("0 her\n")
    calls = []
    monkeypatch.setattr(ldraw_scene, "main", lambda argv: calls.append(argv))
    scene = render.ensure_scene(proj, "renders/figures/her.ldr")
    assert scene == proj / "renders" / "scene_her.json"
    assert calls == [[str(proj), "--model", "renders/figures/her.ldr", "--out", "renders/scene_her.json"]]
    with pytest.raises(SystemExit, match="inside the project"):
        render.ensure_scene(proj, "../elsewhere.ldr")


@pytest.mark.blender
def test_smoke_render_with_ground_and_world(tmp_path, lib):
    """A visible ground and a sky backdrop: the picture is opaque everywhere and the ground below the model is not
    the sky colour."""
    blender = find_blender()
    if blender is None:
        pytest.skip("no Blender installed")
    scene = tmp_path / "scene.json"
    ldraw_scene.export_scene(FIX / "simple.mpd", scene, lib)
    cam = tmp_path / "cam.json"
    cam.write_text(json.dumps({"eye": [200, -150, 250], "at": [30, -5, 40], "fov": 40, "fstop": 4,
                               "sun_from": [300, -500, 300], "background": "transparent",
                               "ground": {"colour": "#c03020"}, "world": {"sky": ["#2060c0", "#2060c0"]}}))
    out = tmp_path / "out.png"
    cmd = render.build_command({"blender": blender}, scene, cam, out, "draft", (160, 120), "CPU")
    cmd[-3:] = ["160", "120", "4"]
    done = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    assert out.is_file(), done.stdout + done.stderr
    picture = Image.open(out).convert("RGBA")
    assert picture.getchannel("A").getextrema() == (255, 255)
    r, g, b, _ = picture.getpixel((80, 118))
    assert r > b                                     # the red ground, not the blue sky
