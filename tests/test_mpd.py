import numpy as np
import pytest

from legoset.mpd import Model

FIXTURES = __import__("pathlib").Path(__file__).parent / "fixtures"


def test_flatten_counts(lib):
    model = Model.load(FIXTURES / "simple.mpd")
    placements = model.placements(lib)
    assert len(placements) == 5
    assert model.main == "main.ldr"
    nested = [p for p in placements if p[3] == ("main.ldr", "tree.ldr")]
    assert len(nested) == 2
    # colour 2 given inside tree, 16 inherits the parent's colour 1; matrices compose
    assert sorted(p[1] for p in nested) == ["1", "2"]
    inherited = [p for p in nested if p[0] == "plate1x1.dat" and p[2][0, 3] == 60][0]
    assert inherited[1] == "1"
    assert np.allclose(inherited[2][:3, 3], [60, 0, 0])


def test_studio_export_parses(lib):
    raw = (FIXTURES / "studio_export.mpd").read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf") and b"\r\n" in raw and b"0 NOFILE" in raw
    model = Model.load(FIXTURES / "studio_export.mpd")
    assert model.main == "main.ldr"
    assert [p[0] for p in model.placements(lib)] == ["plate1x1.dat", "box2x2.dat"]


def test_unknown_part_error_names_submodel(lib, tmp_path):
    path = tmp_path / "bad.mpd"
    path.write_text("0 FILE main.ldr\n1 4 0 0 0 1 0 0 0 1 0 0 0 1 tree.ldr\n"
                    "0 FILE tree.ldr\n1 4 0 0 0 1 0 0 0 1 0 0 0 1 xyz.dat\n")
    with pytest.raises(FileNotFoundError, match="unknown part 'xyz.dat' in submodel 'tree.ldr'"):
        Model.load(path).placements(lib)


def test_steps_order_subbuild_first(lib):
    steps = Model.load(FIXTURES / "steps.mpd").steps(lib)
    assert [(s["model"], s["index"]) for s in steps] == [("sub.ldr", 0), ("sub.ldr", 1), ("main", 0), ("main", 1)]
    assert steps[2]["sub_builds"] == ["sub.ldr"]
    assert steps[3]["sub_builds"] == []
    assert sorted(p[0] for p in steps[2]["new"]) == ["plate1x1.dat", "sub.ldr"]
    assert [p[0] for p in steps[3]["new"]] == ["box2x2.dat"]
    assert [p[0] for p in steps[3]["so_far"]] == ["plate1x1.dat", "sub.ldr", "box2x2.dat"]


def test_no_step_lines_is_one_step(lib):
    steps = Model.load(FIXTURES / "simple.mpd").steps(lib)
    assert [(s["model"], s["index"]) for s in steps] == [("tree.ldr", 0), ("main.ldr", 0)]
    assert len(steps[1]["new"]) == 4


@pytest.mark.parametrize("method", ["placements", "steps"])
def test_submodel_cycle_fails_fast(lib, method):
    model = Model.load(FIXTURES / "cycle.mpd")
    with pytest.raises(ValueError, match=r"submodel cycle: a\.ldr -> b\.ldr -> a\.ldr"):
        getattr(model, method)(lib)


def test_arms_and_hands_join_the_torso_step(lib):
    steps = Model.load(FIXTURES / "figure.mpd").steps(lib)
    assert [(s["model"], s["index"]) for s in steps] == [("fig.ldr", 0), ("fig.ldr", 1), ("main.ldr", 0), ("main.ldr", 1)]
    assert [p[0] for p in steps[0]["new"]] == ["9004.dat", "9003.dat", "3818.dat", "3819.dat", "3820.dat", "3820.dat"]
    assert steps[0]["units"] == [[1, 2, 3, 4, 5]]
    assert [p[0] for p in steps[1]["new"]] == ["9002.dat"] and steps[1]["units"] == []
    assert [p[0] for p in steps[3]["new"]] == ["3820.dat"] and steps[3]["units"] == []     # a loose hand stays a part


def test_sub_build_steps_take_the_colour_that_places_them(lib, tmp_path):
    path = tmp_path / "scooter.mpd"
    path.write_text("0 FILE main.ldr\n1 4 0 0 0 1 0 0 0 1 0 0 0 1 scooter.ldr\n1 2 40 0 0 1 0 0 0 1 0 0 0 1 scooter.ldr\n"
                    "0 FILE scooter.ldr\n1 16 0 0 0 1 0 0 0 1 0 0 0 1 plate1x1.dat\n1 1 0 -8 0 1 0 0 0 1 0 0 0 1 plate1x1.dat\n"
                    "0 STEP\n1 16 0 -16 0 1 0 0 0 1 0 0 0 1 plate1x1.dat\n")
    steps = Model.load(path).steps(lib)
    assert [(s["model"], s["colour"]) for s in steps] == [("scooter.ldr", "4"), ("scooter.ldr", "4"), ("main.ldr", "16")]
    assert [p[1] for p in steps[1]["so_far"]] == ["4", "1", "4"]      # the first placement's colour wins
    assert [p[1] for p in steps[2]["new"]] == ["4", "2"]
