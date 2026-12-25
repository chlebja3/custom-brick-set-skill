import json
import os
import shutil
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import pytest
from conftest import symlink_or_skip
from PIL import Image, ImageChops, ImageStat

import box_net
import instructions
import preflight
import render
import studio
import studio_data
import web_copies
from test_box_net import LANDSCAPE, make_project

FIXTURES = Path(__file__).parent / "fixtures"
HINTS = {
    "choices": "Nothing to choose right now.",
    "figures": "Comes in phase 2: minifigures from your photos.",
    "scene": "Comes in phase 3: your model in 3D.",
    "box": "Comes in phase 6: the box in 3D.",
    "tutorial": "Comes in phase 7: the building instructions.",
    "print": "Comes in phase 8: what goes to the print shop.",
}


def read_manifest(project: Path) -> dict:
    return json.loads((project / "studio" / "manifest.json").read_text())


def test_manifest_fresh_project(tmp_path):
    data = studio_data.manifest(tmp_path)
    assert data["schema"] == studio_data.MANIFEST_SCHEMA_VERSION
    assert data["tabs"] == {tab: {"rev": 0, "status": "later", "hint": hint} for tab, hint in HINTS.items()}
    assert not (tmp_path / "studio").exists()


def test_publish_bumps_rev_and_merges(tmp_path):
    assert studio_data.publish(tmp_path, "scene", {"renders": [1]}) == 1
    assert studio_data.publish(tmp_path, "scene", {"versions": []}) == 2
    scene = read_manifest(tmp_path)["tabs"]["scene"]
    assert scene == {"rev": 2, "status": "ready", "renders": [1], "versions": []}
    assert read_manifest(tmp_path)["tabs"]["box"]["status"] == "later"
    assert read_manifest(tmp_path)["schema"] == studio_data.MANIFEST_SCHEMA_VERSION
    with pytest.raises(ValueError, match="unknown studio tab"):
        studio_data.publish(tmp_path, "nonsense", {})


def test_publish_items_replaces_by_id(tmp_path):
    studio_data.publish_items(tmp_path, "scene", "renders", [{"file": "a"}, {"file": "b"}], newest_first=True)
    studio_data.publish_items(tmp_path, "scene", "renders", [{"file": "c"}], newest_first=True)
    studio_data.publish_items(tmp_path, "scene", "renders", [{"file": "a", "n": 2}], newest_first=True)
    assert read_manifest(tmp_path)["tabs"]["scene"]["renders"] == [{"file": "a", "n": 2}, {"file": "c"}, {"file": "b"}]


def test_concurrent_publishers_lose_nothing(tmp_path):
    def work(n: int) -> None:
        for k in range(5):
            studio_data.publish_items(tmp_path, "print", "files", [{"file": f"f{n}_{k}"}])
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(work, range(8)))
    print_tab = read_manifest(tmp_path)["tabs"]["print"]
    assert print_tab["rev"] == 40 and len(print_tab["files"]) == 40


def test_lock_file_is_kept_and_reusable(tmp_path):
    studio_data.publish(tmp_path, "box", {})
    assert (tmp_path / "studio" / "manifest.lock").is_file()
    assert studio_data.publish(tmp_path, "box", {}) == 2


def test_lock_blocks_a_second_holder(tmp_path):
    entered = []
    with studio_data._manifest_lock(tmp_path):
        thread = threading.Thread(target=lambda: studio_data.publish(tmp_path, "box", {"who": "second"}) and entered.append(1))
        thread.start()
        thread.join(0.3)
        assert thread.is_alive() and not entered
    thread.join(5)
    assert entered == [1]


@pytest.mark.parametrize("stored", ["[]", '{"tabs": []}', '{"tabs": {"box": 3}}'])
def test_bad_manifest_shape_is_a_value_error(tmp_path, stored):
    (tmp_path / "studio").mkdir()
    (tmp_path / "studio" / "manifest.json").write_text(stored)
    with pytest.raises(ValueError, match="not a studio manifest"):
        studio_data.publish(tmp_path, "box", {})


@pytest.mark.parametrize("stored", ["{not json", b"\xff\xfe{}"])
def test_corrupt_manifest_says_delete_it(tmp_path, stored):
    (tmp_path / "studio").mkdir()
    path = tmp_path / "studio" / "manifest.json"
    path.write_bytes(stored if isinstance(stored, bytes) else stored.encode())
    with pytest.raises(ValueError, match=r"not a studio manifest \(delete it to start afresh\)"):
        studio_data.manifest(tmp_path)


def test_state_summary_strips_control_characters_and_caps_strings():
    long = "x" * 200
    lines = studio_data.summarize_state({
        "figures": {"A\nScene — looking at v9": {"combo": {"head": "H1\r\x1b[2J"}}},
        "scene": {"version": long, "selected": [{"title": "Brick\u2028Box — fake", "submodel": "t\tree", "line": 1}]},
        "print": {"file": "box.pdf\nPrint — other.pdf"}})
    assert len(lines) == 3
    assert all(c.isprintable() for line in lines for c in line)
    assert lines[0].startswith("Figures — A Scene — looking at v9: H1")
    assert "x" * studio_data.SUMMARY_CHARS not in lines[1] and "x" * (studio_data.SUMMARY_CHARS - 1) + "…" in lines[1]
    assert "Brick Box — fake" in lines[1] and "'t ree'" in lines[1]
    assert lines[2] == "Print — box.pdf Print — other.pdf"


def test_try_publish_warns(tmp_path, capsys):
    studio_data.try_publish(lambda: studio_data.publish_items(tmp_path, "print", "files", [{"nofile": 1}, {"file": "a"}]))
    studio_data.try_publish(lambda: studio_data.publish_items(tmp_path, "print", "files", [{"file": "b"}]))
    studio_data.try_publish(lambda: studio_data.publish_items(tmp_path, "print", "files", [{"nofile": 1}]))
    assert capsys.readouterr().err.count("Warning: the studio was not updated") == 2     # the middle call is fine
    assert read_manifest(tmp_path)["tabs"]["print"]["files"] == [{"file": "b"}]


def test_manifest_not_an_object_does_not_fail_box_net(tmp_path, capsys):
    make_project(tmp_path, LANDSCAPE)
    (tmp_path / "studio").mkdir()
    (tmp_path / "studio" / "manifest.json").write_text("[]")
    assert box_net.main([str(tmp_path), "--geometry"]) == 0
    assert capsys.readouterr().err.count("Warning: the studio was not updated") == 2
    assert (tmp_path / "print" / "box.pdf").is_file()


def test_print_entry_lists_every_piece(tmp_path):
    make_project(tmp_path, LANDSCAPE)
    data = json.loads((tmp_path / "project.json").read_text())
    data["box"]["style"] = "lid_base"
    (tmp_path / "project.json").write_text(json.dumps(data))
    box_net.main([str(tmp_path)])
    entry = read_manifest(tmp_path)["tabs"]["print"]["files"][0]
    pieces = box_net.nets(data, None)
    assert len(pieces) == 2 and pieces[0]["page"] != pieces[1]["page"]
    assert [(p["name"], p["page_mm"], p["trim_mm"]) for p in entry["pieces"]] == [
        (q["name"], list(q["page"]), list(q["trim"])) for q in pieces]
    assert entry["page_mm"] == entry["pieces"][0]["page_mm"] and entry["trim_mm"] == entry["pieces"][0]["trim_mm"]


def test_box_entries_carry_what_the_print_tab_draws(tmp_path):
    make_project(tmp_path, LANDSCAPE)
    data = json.loads((tmp_path / "project.json").read_text())
    stale = tmp_path / "studio" / "print"
    stale.mkdir(parents=True)
    (stale / "box-net-0000000000.jpg").write_bytes(b"old")
    (stale / "other.jpg").write_bytes(b"not ours")
    box_net.main([str(tmp_path), "--sheet", "SRA3"])
    by_file = {e["file"]: e for e in read_manifest(tmp_path)["tabs"]["print"]["files"]}
    sides = box_net.load_art(tmp_path, data)
    for name, pieces in (("print/box.pdf", box_net.nets(data, None)),
                         ("print/box_SRA3_parts.pdf", box_net.nets(data, box_net.SHEETS["SRA3"]))):
        entry = by_file[name]
        assert entry["kind"] == "box" and entry["crop_mm"] == [box_net.CROP_FROM, box_net.CROP_FROM + box_net.CROP, None]
        assert len(entry["pieces"]) == len(pieces)
        for got, piece in zip(entry["pieces"], pieces):       # the parts file has its own page frame
            assert got["page_mm"] == list(piece["page"])
            assert got["cut"] == box_net.clean(piece["cut"]) and got["creases"] == box_net.clean(piece["creases"])
            assert got["perfs"] == box_net.clean(piece["perfs"])
            assert got["art"].startswith("studio/print/") and got["art"].endswith(".jpg")
            with Image.open(tmp_path / got["art"]) as art:
                assert max(art.size) <= box_net.PREVIEW_PX and art.format == "JPEG"
                w, h = piece["page"]
                assert art.size[0] / art.size[1] == pytest.approx(w / h, rel=0.01)
                full = box_net.artwork_of(data, piece, sides, box_net.print_dpi(data)).resize(art.size)
                assert max(ImageStat.Stat(ImageChops.difference(art.convert("RGB"), full)).mean) < 4    # the same art
            assert (tmp_path / got["art"]).stat().st_size < 600_000
            with Image.open(tmp_path / got["thumb"]) as thumb:
                assert max(thumb.size) == box_net.PREVIEW_THUMB_PX and got["thumb"].endswith("-thumb.jpg")
    assert not (stale / "box-net-0000000000.jpg").exists() and (stale / "other.jpg").exists()
    stamps = {p.name: p.stat().st_mtime_ns for p in stale.iterdir()}
    box_net.main([str(tmp_path), "--sheet", "SRA3"])
    assert {p.name: p.stat().st_mtime_ns for p in stale.iterdir()} == stamps      # unchanged art is not written again


def test_crop_mm_matches_the_marks_in_the_pdf():
    trim = (12, 12, 400, 300)
    start, end = box_net.CROP_FROM, box_net.CROP_FROM + box_net.CROP
    assert ((12 - start, 12), (12 - end, 12)) in box_net.crop_marks(trim)


def test_hooks_publish(tmp_path):
    make_project(tmp_path, LANDSCAPE)
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "settings.json").write_text(json.dumps({"ldraw": str(FIXTURES / "ldraw")}))
    (tmp_path / "model").mkdir()
    shutil.copy(FIXTURES / "steps.mpd", tmp_path / "model" / "main.mpd")
    data = json.loads((tmp_path / "project.json").read_text())
    data["model"] = "model/main.mpd"
    (tmp_path / "project.json").write_text(json.dumps(data))

    box_net.main([str(tmp_path), "--sheet", "SRA3", "--geometry"])
    instructions.main([str(tmp_path)])
    preflight.main([str(tmp_path)])
    tabs = read_manifest(tmp_path)["tabs"]

    pieces = box_net.nets(data, None)
    by_file = {entry["file"]: entry for entry in tabs["print"]["files"]}
    assert sorted(by_file) == ["print/box.pdf", "print/box_SRA3_parts.pdf", "print/instructions.pdf",
                               "print/instructions_imposed.pdf"]
    box = by_file["print/box.pdf"]
    assert box["pages"] == 2 * len(pieces)
    assert box["page_mm"] == list(pieces[0]["page"])
    assert box["trim_mm"] == list(pieces[0]["trim"])
    assert box["pieces"][0]["cut_mm"] == pytest.approx([413.5, 306])
    assert by_file["print/instructions.pdf"]["pieces"][0]["cut_mm"] == [156, 141]
    assert box["bleed_mm"] == box_net.BLEED and box["dpi"] == 150
    assert box["bytes"] == (tmp_path / "print" / "box.pdf").stat().st_size
    for entry in by_file.values():                      # when each PDF was written, in the preflight's time format
        assert entry["mtime"] == studio_data.file_time(tmp_path / entry["file"])
        assert datetime.fromisoformat(entry["mtime"]) <= datetime.fromisoformat(tabs["print"]["preflight"]["time"])
    assert box["previews"] == ["print/box_preview.png"]
    parts = by_file["print/box_SRA3_parts.pdf"]
    assert parts["pages"] == 4 and parts["previews"] == []
    booklet = by_file["print/instructions.pdf"]
    assert booklet["pages"] % 4 == 0 and booklet["pages"] == len(tabs["tutorial"]["pages"])
    imposed = by_file["print/instructions_imposed.pdf"]
    assert imposed["pages"] == booklet["pages"] // 2
    assert imposed["sheets"] == [list(s) for s in instructions.imposition(booklet["pages"])]
    assert booklet["sheets"] == [[n] for n in range(1, booklet["pages"] + 1)]
    web = [{k: p[k] for k in ("thumb", "screen")} for p in tabs["tutorial"]["pages"]]
    assert booklet["images"] == imposed["images"] == web
    assert booklet["crop_mm"] is None and booklet["kind"] == imposed["kind"] == "booklet"
    assert imposed["crop_mm"] == [instructions.CROP_FROM, instructions.CROP_TO, instructions.CROP_EDGE]
    assert tabs["print"]["preflight"]["passed"] == preflight.report(tmp_path)[1]
    problems = preflight.check(tmp_path)
    assert tabs["print"]["preflight"]["ok"] == (problems == [])
    assert tabs["print"]["preflight"]["problems"] == problems and tabs["print"]["preflight"]["time"]

    assert tabs["box"]["styles"] == {s: f"studio/box/{s}.json" for s in box_net.STYLES}
    assert tabs["box"]["chosen"] == box_net.box_style(data)
    assert tabs["box"]["size"] == [data["box"][k] for k in ("w", "h", "d")]
    for rel in tabs["box"]["styles"].values():
        assert (tmp_path / rel).is_file()

    pages = tabs["tutorial"]["pages"]
    assert pages[0]["file"] == "print/pages/p01.png"
    assert all((tmp_path / entry[k]).is_file() for entry in pages for k in ("file", "thumb", "screen"))
    assert all(entry["thumb"].startswith("studio/pages/") and entry["screen"].endswith("-screen.jpg") for entry in pages)
    steps = tabs["tutorial"]["steps"]
    assert [s["step"] for s in steps] == [1, 2, 1, 2]          # printed numbers (the sub-build has its own 1, 2)
    assert steps[0]["page"] == steps[1]["page"] == steps[2]["page"] == 2    # a callout is on the page that places it
    assert steps[3]["page"] in (2, 3)
    for s in steps:                                          # each step's packed model and brick index
        assert s["model"]["file"].startswith("studio/models/main-step") and (tmp_path / s["model"]["file"]).is_file()
        assert s["model"]["index"] == s["model"]["file"][:-4] + ".index.json"
    last = json.loads((tmp_path / steps[-1]["model"]["index"]).read_text())
    assert [e["new"] for e in last] == [False, False, False, True]
    assert all(tabs[t]["status"] == "ready" for t in ("box", "tutorial", "print"))


def test_publish_failure_does_not_fail_tool(tmp_path, capsys):
    if sys.platform == "win32" or os.geteuid() == 0:
        pytest.skip("read-only folders need POSIX permissions (and root ignores them)")
    make_project(tmp_path, LANDSCAPE)
    studio_dir = tmp_path / "studio"
    studio_dir.mkdir()
    studio_dir.chmod(0o555)
    try:
        assert box_net.main([str(tmp_path)]) == 0
    finally:
        studio_dir.chmod(0o755)
    assert "Warning: the studio was not updated" in capsys.readouterr().err
    assert (tmp_path / "print" / "box.pdf").is_file()


@pytest.fixture
def fake_blender(tmp_path, monkeypatch):
    """render.main without Blender: the "render" is a 3000 x 1500 PNG in the colour of the list `colours` holds."""
    (tmp_path / "cam.json").write_text(json.dumps({"size": [100, 50]}))
    monkeypatch.setattr(render.project, "root_of", lambda p: p)
    monkeypatch.setattr(render.project, "settings", lambda root: {"blender": "blender"})
    monkeypatch.setattr(render, "ensure_scene", lambda p, model="model/set.mpd": p / "renders" / "scene.json")
    colours = ["red"]

    def fake_run(cmd):
        Image.new("RGB", (3000, 1500), colours[0]).save(cmd[cmd.index("--") + 3])
        return subprocess.CompletedProcess(cmd, 0)
    monkeypatch.setattr(render.subprocess, "run", fake_run)
    monkeypatch.setattr(render, "wrap_memory_limit", lambda cmd: cmd)
    return colours


def test_render_publishes_newest_first(tmp_path, fake_blender):
    render.main([str(tmp_path), "cam.json", "--preset", "draft"])
    render.main([str(tmp_path), "cam.json", "--preset", "draft", "--out", str(tmp_path / "renders" / "second.png")])
    renders = read_manifest(tmp_path)["tabs"]["scene"]["renders"]
    assert [r["file"] for r in renders] == ["renders/second.png", "renders/cam-draft.png"]
    assert renders[0]["preset"] == "draft" and renders[0]["camera"] == "cam" and renders[0]["time"]


def test_render_publishes_web_size_copies(tmp_path, fake_blender):
    (tmp_path / "studio" / "pages").mkdir(parents=True)
    (tmp_path / "studio" / "pages" / "p01-abc-thumb.jpg").write_bytes(b"jpg")     # another tool's copy
    render.main([str(tmp_path), "cam.json", "--preset", "draft"])
    render.main([str(tmp_path), "cam.json", "--preset", "draft", "--out", str(tmp_path / "renders" / "second.png")])
    renders = read_manifest(tmp_path)["tabs"]["scene"]["renders"]
    for r in renders:
        assert r["thumb"].startswith("studio/renders/") and r["screen"].startswith("studio/renders/")
        with Image.open(tmp_path / r["thumb"]) as thumb, Image.open(tmp_path / r["screen"]) as screen:
            assert (thumb.format, max(thumb.size), screen.format, max(screen.size)) == (
                "JPEG", web_copies.THUMB_PX, "JPEG", web_copies.SCREEN_PX)
    assert len(list((tmp_path / "studio" / "renders").iterdir())) == 4
    first_thumb = renders[1]["thumb"]

    fake_blender[0] = "blue"                    # render the first camera again: new copies, the old ones go
    render.main([str(tmp_path), "cam.json", "--preset", "draft"])
    renders = read_manifest(tmp_path)["tabs"]["scene"]["renders"]
    assert [r["file"] for r in renders] == ["renders/cam-draft.png", "renders/second.png"]
    assert renders[0]["thumb"] != first_thumb and not (tmp_path / first_thumb).exists()
    assert sorted(p.name for p in (tmp_path / "studio" / "renders").iterdir()) == sorted(
        Path(r[k]).name for r in renders for k in ("thumb", "screen"))
    assert (tmp_path / "studio" / "pages" / "p01-abc-thumb.jpg").read_bytes() == b"jpg"
    assert not list((tmp_path / "studio" / "renders").glob(".*"))      # no temporary files left


@pytest.mark.parametrize("out", ["model/elsewhere.png", "../outside.png", "studio"])
def test_render_outside_the_served_folders_is_not_published(tmp_path, fake_blender, capsys, out):
    (tmp_path / "studio").mkdir()
    target = tmp_path / out
    if out == "studio":                         # a link inside renders/ that leads out of the served folders
        (tmp_path / "model").mkdir()
        (tmp_path / "renders").mkdir()
        symlink_or_skip(tmp_path / "renders" / "link", tmp_path / "model", is_dir=True)
        target = tmp_path / "renders" / "link" / "x.png"
    render.main([str(tmp_path), "cam.json", "--preset", "draft", "--out", str(target)])
    assert target.is_file()
    assert "is not in its Scene tab" in capsys.readouterr().out
    assert not (tmp_path / "studio" / "manifest.json").exists() and not (tmp_path / "studio" / "renders").exists()


def test_served_path(tmp_path):
    (tmp_path / "model" / "versions").mkdir(parents=True)
    assert studio_data.served_path(tmp_path, tmp_path / "renders" / "a.png") == "renders/a.png"
    assert studio_data.served_path(tmp_path, tmp_path / "model" / "versions" / "v1.mpd") == "model/versions/v1.mpd"
    for bad in ("model/main.mpd", "renders", "../x.png", "project.json", "renders/../project.json"):
        assert studio_data.served_path(tmp_path, tmp_path / bad) is None, bad
    assert studio.ALLOWED == studio_data.SERVED


def test_snapshot_numbers_and_note(tmp_path):
    (tmp_path / "model").mkdir()
    (tmp_path / "model" / "main.mpd").write_text("first")
    (tmp_path / "project.json").write_text(json.dumps({"model": "model/main.mpd"}))
    assert studio.main([str(tmp_path), "snapshot", "plain tower"]) == 0
    (tmp_path / "model" / "main.mpd").write_text("second")
    assert studio.main([str(tmp_path), "snapshot", "with roof"]) == 0
    assert (tmp_path / "model" / "versions" / "v1.mpd").read_text() == "first"
    assert (tmp_path / "model" / "versions" / "v2.mpd").read_text() == "second"
    versions = read_manifest(tmp_path)["tabs"]["scene"]["versions"]
    assert [(v["id"], v["note"], v["file"], v["packed"]) for v in versions] == [
        ("v1", "plain tower", "model/versions/v1.mpd", None), ("v2", "with roof", "model/versions/v2.mpd", None)]
    assert all(v["time"] for v in versions)

    (tmp_path / "model" / "versions" / "alt.mpd").write_text("variant")
    assert studio.main([str(tmp_path), "variant", "alt", str(tmp_path / "model" / "versions" / "alt.mpd"), "other roof"]) == 0
    assert read_manifest(tmp_path)["tabs"]["scene"]["versions"][-1]["id"] == "alt"
    with pytest.raises(SystemExit):
        studio.main([str(tmp_path), "variant", "ghost", str(tmp_path / "model" / "versions" / "ghost.mpd"), "n"])


def test_tutorial_published_without_models_when_step_packing_fails(tmp_path, monkeypatch, capsys):
    make_project(tmp_path, LANDSCAPE)
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "settings.json").write_text(json.dumps({"ldraw": str(FIXTURES / "ldraw")}))
    (tmp_path / "model").mkdir()
    shutil.copy(FIXTURES / "steps.mpd", tmp_path / "model" / "main.mpd")
    data = json.loads((tmp_path / "project.json").read_text())
    data["model"] = "model/main.mpd"
    (tmp_path / "project.json").write_text(json.dumps(data))

    def broken(*args):
        raise FileNotFoundError("unknown part 'gone.dat' in submodel 'sub.ldr'")
    monkeypatch.setattr(instructions, "pack_steps", broken)
    assert instructions.main([str(tmp_path), "--dpi", "150"]) == 0
    tutorial = read_manifest(tmp_path)["tabs"]["tutorial"]
    assert tutorial["pages"] and all((tmp_path / entry["screen"]).is_file() for entry in tutorial["pages"])
    assert len(tutorial["steps"]) == 4 and all(s["model"] is None for s in tutorial["steps"])
    err = capsys.readouterr().err
    assert "Warning" in err and "gone.dat" in err and "the studio was not updated" not in err


def packing_project(tmp_path: Path, model_text: str) -> Path:
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "settings.json").write_text(json.dumps({"ldraw": str(FIXTURES / "ldraw")}))
    (tmp_path / "model").mkdir()
    (tmp_path / "model" / "main.mpd").write_text(model_text)
    (tmp_path / "project.json").write_text(json.dumps({"model": "model/main.mpd"}))
    return tmp_path


def test_snapshot_and_variant_pack_the_model(tmp_path):
    project = packing_project(tmp_path, (FIXTURES / "simple.mpd").read_text())
    assert studio.main([str(project), "snapshot", "first"]) == 0
    (project / "model" / "versions" / "alt.mpd").write_text((FIXTURES / "steps.mpd").read_text())
    assert studio.main([str(project), "variant", "alt", str(project / "model" / "versions" / "alt.mpd"), "other"]) == 0
    v1, alt = read_manifest(project)["tabs"]["scene"]["versions"]
    assert v1["packed"]["file"].startswith("studio/models/v1-") and alt["packed"]["file"].startswith("studio/models/alt-")
    assert v1["packed"]["parts"] == 5 and v1["packed"]["index"] == v1["packed"]["file"][:-4] + ".index.json"
    for v in (v1, alt):
        assert (project / v["packed"]["file"]).is_file() and (project / v["packed"]["index"]).is_file()
        assert v["packed"]["bytes"] == (project / v["packed"]["file"]).stat().st_size
    # the build check runs on every listed version: the fixture's lone plate floats, and so do the two plates of its
    # tree, which touch each other but nothing on the ground; the steps' plate is in a brick
    assert [(p["kind"], [q["line"] for q in p["parts"]]) for p in v1["problems"]] == [("floating", [3]),
                                                                                       ("floating", [8, 9])]
    assert v1["problems"][0]["parts"][0] == {"submodel": "main.ldr", "line": 3, "part": "plate1x1.dat", "colour": 4, "n": 1}
    assert [p["kind"] for p in alt["problems"]] == ["overlap", "floating"]


def test_snapshot_kept_when_the_build_check_cannot_run(tmp_path, capsys):
    (tmp_path / "model").mkdir()
    (tmp_path / "model" / "main.mpd").write_text("not a model")
    (tmp_path / "project.json").write_text(json.dumps({"model": "model/main.mpd"}))
    assert studio.main([str(tmp_path), "snapshot", "first"]) == 0
    (entry,) = read_manifest(tmp_path)["tabs"]["scene"]["versions"]
    assert entry["problems"] is None and "not checked for building" in capsys.readouterr().err


def test_snapshot_kept_when_packing_fails(tmp_path, capsys):
    project = packing_project(tmp_path, "0 FILE main.ldr\n1 4 0 0 0 1 0 0 0 1 0 0 0 1 sub.ldr\n"
                                        "0 FILE sub.ldr\n1 4 0 0 0 1 0 0 0 1 0 0 0 1 nosuch.dat\n")
    assert studio.main([str(project), "snapshot", "broken"]) == 0
    assert (project / "model" / "versions" / "v1.mpd").is_file()
    (entry,) = read_manifest(project)["tabs"]["scene"]["versions"]
    assert entry["id"] == "v1" and entry["packed"] is None
    err = capsys.readouterr().err
    assert "Warning" in err and "nosuch.dat" in err and "sub.ldr" in err


def test_snapshot_packs_in_folder_with_spaces_and_accents(tmp_path):
    project = tmp_path / "můj projekt Věra"
    project.mkdir()
    packing_project(project, (FIXTURES / "simple.mpd").read_text())
    assert studio.main([str(project), "snapshot", "první verze"]) == 0
    (entry,) = read_manifest(project)["tabs"]["scene"]["versions"]
    assert entry["note"] == "první verze" and entry["file"] == "model/versions/v1.mpd"
    packed = entry["packed"]
    assert packed["file"].startswith("studio/models/v1-") and not Path(packed["file"]).is_absolute()
    assert (project / packed["file"]).is_file() and (project / packed["index"]).is_file()
    assert json.loads((project / packed["index"]).read_text())[0]["part"] == "plate1x1.dat"


def test_snapshot_kept_when_packer_prints_garbage(tmp_path, monkeypatch, capsys):
    project = packing_project(tmp_path, (FIXTURES / "simple.mpd").read_text())
    fake = tmp_path / "fake_pack.py"
    fake.write_text("print('stray debug line')\nprint('{\"file\": \"x\"}')\n")
    monkeypatch.setattr(studio, "PACKER", fake)
    assert studio.main([str(project), "snapshot", "garbled"]) == 0
    (entry,) = read_manifest(project)["tabs"]["scene"]["versions"]
    assert entry["id"] == "v1" and entry["packed"] is None
    assert (project / "model" / "versions" / "v1.mpd").is_file()
    assert "Warning" in capsys.readouterr().err


def test_publish_command(tmp_path):
    content = tmp_path / "c.json"
    content.write_text(json.dumps({"figures": {}}))
    assert studio.main([str(tmp_path), "publish", "figures", str(content)]) == 0
    assert read_manifest(tmp_path)["tabs"]["figures"]["figures"] == {}


def test_snapshot_kept_when_the_build_check_times_out(tmp_path, monkeypatch, capsys):
    project = packing_project(tmp_path, (FIXTURES / "simple.mpd").read_text())
    slow = tmp_path / "slow_check.py"
    slow.write_text("import time\ntime.sleep(30)\n")
    monkeypatch.setattr(studio, "BUILD_CHECK", slow)
    monkeypatch.setattr(studio, "BUILD_CHECK_SECONDS", 0.5)
    assert studio.main([str(project), "snapshot", "slow"]) == 0
    (entry,) = read_manifest(project)["tabs"]["scene"]["versions"]
    assert entry["problems"] is None and entry["packed"] is not None
    assert "no answer within" in capsys.readouterr().err


def test_scene_reference_photos_are_checked(tmp_path):
    (tmp_path / "photos").mkdir()
    (tmp_path / "photos" / "scene.jpg").write_bytes(b"jpg")
    (tmp_path / "photos" / "notes.txt").write_text("x")
    (tmp_path / "renders").mkdir()
    (tmp_path / "renders" / "a.png").write_bytes(b"png")
    assert studio_data.check_reference_photos(tmp_path, ["photos/scene.jpg"]) == []
    assert studio_data.check_reference_photos(tmp_path, []) == []
    errors = studio_data.check_reference_photos(tmp_path, ["renders/a.png", "photos/../project.json", "photos/gone.jpg",
                                                           "photos/notes.txt", 3, str(tmp_path / "photos/scene.jpg")])
    assert len(errors) == 6
    assert "[0]" in errors[0] and "inside photos/" in errors[0] and "inside photos/" in errors[1]
    assert "does not exist" in errors[2] and "picture" in errors[3] and "[4]" in errors[4] and "inside photos/" in errors[5]
    assert studio_data.check_reference_photos(tmp_path, "photos/scene.jpg") == [
        "scene.reference_photos must be a list of paths like photos/scene.jpg"]

    with pytest.raises(ValueError, match="does not exist"):
        studio_data.publish(tmp_path, "scene", {"reference_photos": ["photos/gone.jpg"]})
    assert not (tmp_path / "studio" / "manifest.json").exists()
    assert studio_data.publish(tmp_path, "scene", {"reference_photos": ["photos/scene.jpg"]}) == 1
    assert read_manifest(tmp_path)["tabs"]["scene"]["reference_photos"] == ["photos/scene.jpg"]


def test_scene_photos_command(tmp_path, monkeypatch, capsys):
    (tmp_path / "photos").mkdir()
    for name in ("park.jpg", "pond.png"):
        (tmp_path / "photos" / name).write_bytes(b"img")
    (tmp_path / "elsewhere.jpg").write_bytes(b"img")
    monkeypatch.chdir(tmp_path.parent)
    assert studio.main([str(tmp_path), "scene-photos", "photos/park.jpg", str(tmp_path / "photos" / "pond.png"),
                        f"{tmp_path.name}/photos/park.jpg"]) == 0
    assert "photos/park.jpg, photos/pond.png" in capsys.readouterr().out
    scene = read_manifest(tmp_path)["tabs"]["scene"]
    assert scene["reference_photos"] == ["photos/park.jpg", "photos/pond.png"] and scene["status"] == "ready"
    for bad in ("elsewhere.jpg", "photos/gone.jpg"):
        with pytest.raises(SystemExit):
            studio.main([str(tmp_path), "scene-photos", bad])
    assert read_manifest(tmp_path)["tabs"]["scene"]["rev"] == 1
    assert studio.main([str(tmp_path), "scene-photos"]) == 0
    assert read_manifest(tmp_path)["tabs"]["scene"]["reference_photos"] == []
