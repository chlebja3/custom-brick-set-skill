import json
import re
import subprocess
import sys

import pytest

import box_net
import box_preview
import boxkit
import studio
from legoset import project
from legoset.ldraw import library


def make_root(root):
    (root / "tools").mkdir(parents=True)
    (root / "tools" / "settings.json").write_text(json.dumps({"python": "p"}))


def test_save_load_roundtrip_keeps_order(tmp_path):
    data = {"zeta": 1, "alpha": {"č": "Ř"}, "mid": [1, 2]}
    project.save(tmp_path, data)
    text = (tmp_path / "project.json").read_text(encoding="utf-8")
    assert text.endswith("\n") and "Ř" in text
    assert list(project.load(tmp_path)) == ["zeta", "alpha", "mid"]
    assert project.load(tmp_path) == data
    assert [p.name for p in tmp_path.iterdir()] == ["project.json"]


def test_root_of_walks_up(tmp_path):
    root = tmp_path / "Jiří Novák" / "sets"
    make_root(root)
    proj = root / "projects" / "a" / "deep"
    proj.mkdir(parents=True)
    assert project.root_of(proj) == root
    assert project.root_of(root) == root
    assert project.settings(root) == {"python": "p"}


def test_root_of_without_settings_exits(tmp_path):
    with pytest.raises(SystemExit, match="setup.py"):
        project.root_of(tmp_path)


def test_library_finds_the_projects_own_parts(tmp_path):
    ldraw = tmp_path / "ldraw"
    (ldraw / "parts").mkdir(parents=True)
    (ldraw / "parts" / "3001.dat").write_text("0 Brick 2 x 4\n")
    root = tmp_path / "install"
    (root / "tools").mkdir(parents=True)
    (root / "tools" / "settings.json").write_text(json.dumps({"ldraw": str(ldraw)}))
    proj = root / "projects" / "a"
    (proj / "model" / "parts").mkdir(parents=True)
    (proj / "model" / "parts" / "x.dat").write_text("0 My part\n")
    lib = library(proj)
    assert lib.find("x.dat") == proj / "model" / "parts" / "x.dat"
    assert lib.find("3001.dat") == ldraw / "parts" / "3001.dat"


def run_new_project(skill_dir, *args):
    return subprocess.run([sys.executable, str(skill_dir / "tools" / "new_project.py"), *map(str, args)],
                          capture_output=True, text=True)


def test_new_project_creates_all_folders(tmp_path, skill_dir):
    make_root(tmp_path)
    result = run_new_project(skill_dir, "park", "--root", tmp_path)
    assert result.returncode == 0, result.stderr
    target = tmp_path / "projects" / "park"
    assert str(target) in result.stdout
    for name in ["model", "photos", "renders", "art", "print", "scripts", "orders", "notes"]:
        assert (target / name).is_dir(), name
    data = project.load(target)
    assert list(data)[:8] == ["name", "for", "box", "pieces", "booklet", "model", "sheet", "print_dpi"]
    assert "version" not in data              # the plugin version is written into STATUS.md instead
    assert data["sheet"] == "SRA3" and data["print_dpi"] == 600 and data["fit"] == {"flat": []}
    assert project.print_dpi(data) == 600
    status = (target / "STATUS.md").read_text(encoding="utf-8")
    for heading in ["Phase", "Decisions", "Open questions", "Next step", "Log"]:
        assert f"## {heading}" in status
    assert "- [ ] 0" in status and "- [ ] 9" in status and "print_dpi" in status
    version = (skill_dir / "VERSION").read_text().strip()
    first = [line for line in status.splitlines() if line.strip()][1]
    assert first.startswith(f"Made with the custom-brick-set plugin (version {version}).")
    assert "continue my brick set" in first and "{{" not in status and "## Permissions" in status


def test_refuses_existing(tmp_path, skill_dir):
    make_root(tmp_path)
    (tmp_path / "projects" / "park").mkdir(parents=True)
    (tmp_path / "projects" / "park" / "x.txt").write_text("keep")
    result = run_new_project(skill_dir, "park", "--root", tmp_path)
    assert result.returncode != 0 and "not empty" in result.stderr
    assert [p.name for p in (tmp_path / "projects" / "park").iterdir()] == ["x.txt"]
    (tmp_path / "projects" / "park" / "x.txt").unlink()
    assert run_new_project(skill_dir, "park", "--root", tmp_path).returncode == 0


def test_refuses_name_with_path(tmp_path, skill_dir):
    make_root(tmp_path)
    for bad in ["a/b", "..", "../x"]:
        result = run_new_project(skill_dir, bad, "--root", tmp_path)
        assert result.returncode != 0 and "plain folder name" in result.stderr, bad
    assert not (tmp_path / "projects").exists()


def test_old_project_defaults():
    old = {"version": "0.1.0", "box": {"w": 170, "h": 150, "d": 50}}
    assert project.box_style(old) == "end_flaps"
    assert project.box_look(old) == "band"
    assert project.perforation(old) is None
    assert project.perforation({"print": {"perforation": True}}) is True


def test_box_look_from_project_and_bad_look_rejected():
    assert project.box_look({"box": {"look": "collector"}}) == "collector"
    assert project.box_look({"box": {"look": "sweep"}}) == "sweep"
    assert project.box_look({"box": {"look": None}}) == "band"
    assert project.box_look({"box": {"look": "town"}}) == "sweep"          # dropped look, older projects keep working
    for look in ("art", "bricks", "dream", "pixel", "figure"):
        assert project.box_look({"box": {"look": look}}) == look
    with pytest.raises(SystemExit, match="box.look must be one of band, sweep"):
        project.box_look({"box": {"look": "fancy"}})


def test_template_look_is_a_known_look(skill_dir):
    template = json.loads((skill_dir / "template" / "project.json").read_text(encoding="utf-8"))
    assert project.box_look(template) == "band"


def test_bad_style_rejected():
    with pytest.raises(SystemExit, match="end_flaps.*push_tab.*lid_base"):
        project.box_style({"box": {"style": "flip"}})
    assert project.box_style({"box": {"style": "push_tab"}}) == "push_tab"


def test_box_colours_must_be_hex_codes(skill_dir):
    template = json.loads((skill_dir / "template" / "project.json").read_text(encoding="utf-8"))
    project.box_colours(template)                               # nothing chosen yet: fine
    project.box_colours({"box": {"flap_colour": "edge"}, "theme": {"band": "#7b3fae", "accent": "#F2B705"}})
    project.box_colours({"box": {}})
    for key, bad in (("theme.band", {"theme": {"band": "deep purple (my favourite)"}}),
                     ("theme.accent", {"theme": {"accent": "purple"}}),
                     ("theme.band", {"theme": {"band": "#7b3fa"}}),
                     ("box.flap_colour", {"box": {"flap_colour": "olive"}}),
                     ("theme", {"theme": "purple"})):
        with pytest.raises(SystemExit, match=rf"{re.escape(key)} must be .*#7b3fae") as caught:
            project.box_colours({"box": {}, **bad})
        if key == "box.flap_colour":
            assert "'band' or 'edge'" in str(caught.value)


def test_box_colours_checked_by_the_first_art_script_and_every_box_tool(tmp_path):
    bad = {"box": {"w": 170, "h": 150, "d": 50}, "print_dpi": 150, "theme": {"band": "deep purple (my favourite)"}}
    with pytest.raises(SystemExit, match="theme.band"):
        boxkit.canvas(bad, "front")
    (tmp_path / "project.json").write_text(json.dumps(bad))
    for args in ([str(tmp_path), "--draft"], [str(tmp_path)]):     # before any art is read or drawn
        with pytest.raises(SystemExit, match="theme.band"):
            box_net.main(args)
    with pytest.raises(SystemExit, match="theme.band"):
        box_preview.main([str(tmp_path)])
    with pytest.raises(SystemExit, match="theme.band"):
        studio.cmd_box_rebuild(tmp_path, ["box_net.py . --draft"], False, False)
    assert "rebuild" not in json.loads((tmp_path / "project.json").read_text())["box"]
