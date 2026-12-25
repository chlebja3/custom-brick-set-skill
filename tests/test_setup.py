import ast
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

import setup as lego_setup
import uninstall


LISTING = """
<a href="blender-4.5.0-linux-x64.tar.xz">a</a>
<a href="blender-4.5.9-linux-x64.tar.xz">a</a>
<a href="blender-4.5.10-linux-x64.tar.xz">a</a>
<a href="blender-4.5.10-linux-x64.tar.xz.sha256">a</a>
<a href="blender-4.5.10-windows-x64.zip">a</a>
<a href="blender-4.5.10-windows-arm64.zip">a</a>
<a href="blender-4.5.10-windows-x64.msi">a</a>
<a href="blender-4.5.10-macos-arm64.dmg">a</a>
<a href="blender-4.5.9-macos-x64.dmg">a</a>
"""


@pytest.fixture
def root(tmp_path):
    return tmp_path / "Jiří Novák" / "sets"


def blender(version):
    return {"path": "/opt/blender/blender", "version": version}


def test_plan_lists_sizes_and_dest_inside_root(root, monkeypatch):
    monkeypatch.setattr(lego_setup, "find_blender", lambda: None)
    steps = lego_setup.plan(root)
    assert [s["id"] for s in steps] == ["uv", "python", "venv", "blender", "ldraw", "settings"]
    for s in steps:
        assert s["size_mb"] > 0
        assert root in lego_setup.Path(s["dest"]).parents


def test_plan_skips_present_blender(root, monkeypatch):
    monkeypatch.setattr(lego_setup, "find_blender", lambda: blender("4.5.3"))
    assert "blender" not in [s["id"] for s in lego_setup.plan(root)]
    monkeypatch.setattr(lego_setup, "find_blender", lambda: blender("4.0.2"))
    assert "blender" not in [s["id"] for s in lego_setup.plan(root)]
    monkeypatch.setattr(lego_setup, "find_blender", lambda: blender("3.6.5"))
    assert "blender" in [s["id"] for s in lego_setup.plan(root)]


def test_install_settings_records_in_installed_json(root, monkeypatch):
    monkeypatch.setattr(lego_setup, "find_blender", lambda: blender("4.5.3"))
    monkeypatch.setattr(lego_setup, "detect_gpu", lambda: {"kind": "none", "name": ""})
    lego_setup.install(root, "settings")
    settings = json.loads((root / "tools" / "settings.json").read_text(encoding="utf-8"))
    assert set(settings) == {"python", "blender", "ldraw", "gpu", "root"}
    assert settings["blender"] == "/opt/blender/blender"
    assert settings["gpu"] == "none" and settings["root"] == str(root)
    assert settings["ldraw"] == str(root / "tools" / "ldraw" / "ldraw")
    items = json.loads((root / "tools" / "installed.json").read_text(encoding="utf-8"))["items"]
    assert items == [{"id": "settings", "paths": [str(root / "tools" / "settings.json")]}]
    lego_setup.install(root, "settings")
    items = json.loads((root / "tools" / "installed.json").read_text(encoding="utf-8"))["items"]
    assert len(items) == 1


def test_settings_warns_when_venv_or_ldraw_missing(root, monkeypatch, capsys):
    monkeypatch.setattr(lego_setup, "find_blender", lambda: None)
    monkeypatch.setattr(lego_setup, "detect_gpu", lambda: {"kind": "none", "name": ""})
    lego_setup.install(root, "settings")
    out = capsys.readouterr().out
    assert "Warning: the Python packages (step venv) and the LDraw parts library (step ldraw) are not installed" in out
    lego_setup.venv_python(root).parent.mkdir(parents=True)
    lego_setup.venv_python(root).write_text("")
    (root / "tools" / "ldraw" / "ldraw").mkdir(parents=True)
    lego_setup.install(root, "settings")
    assert "Warning" not in capsys.readouterr().out


def test_record_replaces_entry_and_reused_blender_never_recorded(root):
    lego_setup.record(root, "uv", [root / "tools" / "uv"])
    lego_setup.record(root, "ldraw", [root / "tools" / "ldraw"])
    lego_setup.record(root, "uv", [root / "tools" / "uv2"])
    items = lego_setup.read_installed(root)["items"]
    assert [i["id"] for i in items] == ["ldraw", "uv"]
    assert items[1]["paths"] == [str(root / "tools" / "uv2")]


def test_unknown_step_exits(root):
    with pytest.raises(SystemExit):
        lego_setup.install(root, "nonsense")


def test_detect_gpu_never_raises(monkeypatch):
    monkeypatch.setattr(lego_setup, "run_text", lambda args: "")
    monkeypatch.setattr(lego_setup.platform, "system", lambda: "Linux")
    assert lego_setup.detect_gpu()["kind"] == "none"
    monkeypatch.setattr(lego_setup.platform, "system", lambda: "Windows")
    assert lego_setup.detect_gpu()["kind"] == "none"


def test_run_text_missing_program_is_empty():
    assert lego_setup.run_text(["definitely-not-a-program-xyz"]) == ""


def test_detect_gpu_nvidia(monkeypatch):
    monkeypatch.setattr(lego_setup, "run_text", lambda args: "RTX 4070\n" if args[0] == "nvidia-smi" else "")
    assert lego_setup.detect_gpu() == {"kind": "nvidia", "name": "RTX 4070"}


def test_find_blender_parses_version(monkeypatch, tmp_path):
    fake = tmp_path / "blender"
    fake.write_text("")
    monkeypatch.setattr(lego_setup.shutil, "which", lambda name: str(fake))
    monkeypatch.setattr(lego_setup, "STANDARD_BLENDERS", lambda: [])
    monkeypatch.setattr(lego_setup, "run_text", lambda args: "Blender 4.5.3 LTS\n\tbuild date: x")
    assert lego_setup.find_blender() == {"path": str(fake), "version": "4.5.3"}
    monkeypatch.setattr(lego_setup.shutil, "which", lambda name: None)
    assert lego_setup.find_blender() is None


@pytest.mark.parametrize("system,machine,expected", [
    ("Linux", "x86_64", "uv-x86_64-unknown-linux-gnu.tar.gz"),
    ("Linux", "aarch64", "uv-aarch64-unknown-linux-gnu.tar.gz"),
    ("Darwin", "arm64", "uv-aarch64-apple-darwin.tar.gz"),
    ("Darwin", "x86_64", "uv-x86_64-apple-darwin.tar.gz"),
    ("Windows", "AMD64", "uv-x86_64-pc-windows-msvc.zip"),
    ("Windows", "ARM64", "uv-aarch64-pc-windows-msvc.zip"),
])
def test_uv_asset(system, machine, expected):
    assert lego_setup.uv_asset(system, machine) == expected


def test_uv_asset_unsupported():
    with pytest.raises(SystemExit):
        lego_setup.uv_asset("Plan9", "mips")


@pytest.mark.parametrize("system,machine,expected", [
    ("Linux", "x86_64", "blender-4.5.10-linux-x64.tar.xz"),
    ("Windows", "AMD64", "blender-4.5.10-windows-x64.zip"),
    ("Windows", "ARM64", "blender-4.5.10-windows-arm64.zip"),
    ("Darwin", "arm64", "blender-4.5.10-macos-arm64.dmg"),
    ("Darwin", "x86_64", "blender-4.5.9-macos-x64.dmg"),
])
def test_pick_blender_asset(system, machine, expected):
    assert lego_setup.pick_blender_asset(LISTING, system, machine) == expected


def test_pick_blender_asset_linux_arm_tells_to_use_system_blender():
    with pytest.raises(SystemExit, match="system Blender"):
        lego_setup.pick_blender_asset(LISTING, "Linux", "aarch64")


def test_check_root_and_fields(root, monkeypatch):
    monkeypatch.setattr(lego_setup, "find_blender", lambda: None)
    info = lego_setup.check(root)
    assert info["root"] is None and info["blender"] is None
    assert info["disk_free_gb"] > 0 and info["os"] and info["python"]
    (root / "tools").mkdir(parents=True)
    (root / "tools" / "settings.json").write_text("{}")
    assert lego_setup.check(root)["root"] == str(root)
    assert lego_setup.check(None)["root"] is None


def make_install(root):
    tools = root / "tools"
    (tools / "uv").mkdir(parents=True)
    (tools / "uv" / "uv").write_text("x")
    lego_setup.record(root, "uv", [tools / "uv"])
    ro = tools / "venv"
    ro.mkdir()
    (ro / "locked.txt").write_text("x")
    os.chmod(ro / "locked.txt", stat.S_IREAD)
    lego_setup.record(root, "venv", [ro])
    (root / "projects" / "mine").mkdir(parents=True)
    (root / "projects" / "mine" / "project.json").write_text("{}")


def test_uninstall_dry_run_removes_nothing(root, capsys):
    make_install(root)
    uninstall.run(root, include_projects=False, yes=False)
    assert (root / "tools" / "uv" / "uv").exists()
    assert str(root / "tools" / "uv") in capsys.readouterr().out


def test_uninstall_removes_recorded_keeps_projects_by_default(root):
    make_install(root)
    uninstall.run(root, include_projects=False, yes=True)
    assert not (root / "tools").exists()
    assert (root / "projects" / "mine" / "project.json").exists()


def test_uninstall_include_projects(root):
    make_install(root)
    uninstall.run(root, include_projects=True, yes=True)
    assert not (root / "projects").exists() and not (root / "tools").exists()


def test_uninstall_keeps_tools_if_not_empty(root):
    make_install(root)
    (root / "tools" / "other.txt").write_text("user file")
    uninstall.run(root, include_projects=False, yes=True)
    assert [p.name for p in (root / "tools").iterdir()] == ["other.txt"]


def test_uninstall_removes_what_the_tools_made(root, capsys):
    make_install(root)
    tools = root / "tools"
    (tools / "cache" / "rebrickable").mkdir(parents=True)
    (tools / "cache" / "rebrickable" / "parts.csv.gz").write_bytes(b"gz")
    (tools / "rebrickable_key.txt").write_text("key", encoding="utf-8")
    (tools / "uv-cache" / "x").mkdir(parents=True)
    (tools / "downloads").mkdir()
    uninstall.run(root, include_projects=False, yes=False)
    out = capsys.readouterr().out
    for name in ("cache", "rebrickable_key.txt", "uv-cache", "downloads"):
        assert str(tools / name) in out
    assert (tools / "rebrickable_key.txt").is_file()             # dry run
    uninstall.run(root, include_projects=False, yes=True)
    assert not tools.exists() and (root / "projects" / "mine").is_dir()


def test_uninstall_refuses_path_outside_root(root, tmp_path):
    make_install(root)
    outside = tmp_path / "precious"
    outside.mkdir()
    lego_setup.record(root, "evil", [outside])
    with pytest.raises(SystemExit, match="outside"):
        uninstall.run(root, include_projects=False, yes=True)
    assert outside.exists() and (root / "tools" / "uv" / "uv").exists()


def test_uninstall_refuses_root_itself(root):
    make_install(root)
    lego_setup.record(root, "evil", [root])
    with pytest.raises(SystemExit):
        uninstall.run(root, include_projects=False, yes=True)
    assert (root / "tools" / "uv" / "uv").exists()


def test_uninstall_without_installed_json_exits(root):
    root.mkdir(parents=True)
    with pytest.raises(SystemExit):
        uninstall.run(root, include_projects=False, yes=True)


def test_uv_commands_stay_inside_root():
    py = lego_setup.uv_python_install_args("uv")
    assert "--no-bin" in py and "--no-registry" in py
    assert "--managed-python" in lego_setup.uv_venv_args("uv", lego_setup.Path("v"))
    assert "latest" not in lego_setup.UV_URL and lego_setup.UV_VERSION in lego_setup.UV_URL


@pytest.mark.parametrize("found", [None, blender("3.6.5")])
def test_settings_without_usable_blender_writes_null(root, monkeypatch, found):
    monkeypatch.setattr(lego_setup, "find_blender", lambda: found)
    monkeypatch.setattr(lego_setup, "detect_gpu", lambda: {"kind": "none", "name": ""})
    lego_setup.install(root, "settings")
    settings = json.loads((root / "tools" / "settings.json").read_text(encoding="utf-8"))
    assert settings["blender"] is None


def test_setup_and_uninstall_run_without_numpy(tmp_path):
    block = tmp_path / "block"
    (block / "numpy").mkdir(parents=True)
    (block / "numpy" / "__init__.py").write_text("raise ImportError('numpy is blocked in this test')\n")
    env = {**os.environ, "PYTHONPATH": str(block)}
    tools = Path(lego_setup.__file__).resolve().parent
    for args in (["setup.py", "--help"], ["uninstall.py", "--help"],
                 ["setup.py", "plan", "--root", str(tmp_path / "root")]):
        done = subprocess.run([sys.executable, str(tools / args[0]), *args[1:]], env=env, cwd=tmp_path,
                              capture_output=True, text=True)
        assert done.returncode == 0, done.stderr


def test_install_needs_safe_tarfile(root, monkeypatch):
    monkeypatch.delattr(lego_setup.tarfile, "data_filter")
    with pytest.raises(SystemExit, match="update Python"):
        lego_setup.install(root, "settings")


SYSTEM_PYTHON_FILES = ("setup.py", "uninstall.py", "legoset/__init__.py", "legoset/project.py")


@pytest.mark.parametrize("name", SYSTEM_PYTHON_FILES)
def test_files_the_system_python_runs_parse_as_python_3_9(name):
    """setup.py and uninstall.py run with the computer's own Python (macOS ships 3.9): they must at least start and
    say plainly that the Python is too old, so no newer syntax and no `X | None` evaluated at import."""
    path = Path(lego_setup.__file__).resolve().parent / name
    tree = ast.parse(path.read_text(encoding="utf-8"), feature_version=(3, 9))
    annotated = any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and (n.returns or n.args.args)
                    for n in ast.walk(tree))
    future = any(isinstance(n, ast.ImportFrom) and n.module == "__future__"
                 and "annotations" in [a.name for a in n.names] for n in tree.body)
    assert future or not annotated, f"{name}: add `from __future__ import annotations`"


def test_main_says_plainly_when_python_is_too_old(monkeypatch):
    monkeypatch.delattr(lego_setup.tarfile, "data_filter")
    with pytest.raises(SystemExit, match="too old for the installer.*python.org"):
        lego_setup.main(["check"])
