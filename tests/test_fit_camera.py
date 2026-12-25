import json
import math
import os

import numpy as np
import pytest

import fit_camera
from px_project import project_px

CUBE = [[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
CAM = {"eye": [300, -400, -1200], "at": [0, -40, 0], "fov": 30, "size": [1600, 1000]}


def scene_of(groups: dict) -> dict:
    """One unit cube mesh placed as a box of `size` at `centre` for each sub-build name."""
    inst = []
    for owner, (centre, size) in groups.items():
        mat = np.diag([size[0] / 2, size[1] / 2, size[2] / 2, 1.0])
        mat[:3, 3] = centre
        inst.append(["cube", mat.tolist(), owner])
    return {"meshes": {"cube": {"v": CUBE}}, "inst": inst}


def pixel_box(cam: dict, pts: np.ndarray) -> tuple:
    """The outline in pixels, projected independently with px_project (the render's own maths)."""
    eye, at = np.array(cam["eye"], float), np.array(cam["at"], float)
    fwd = (at - eye) / np.linalg.norm(at - eye)
    right = np.cross(fwd, (0, -1, 0))
    right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    w, h = cam["size"]
    xy = np.array([project_px(((p - eye) @ right, (p - eye) @ up, -((p - eye) @ fwd)), math.radians(cam["fov"]),
                              cam["shift"], w, h) for p in pts])
    return xy[:, 0].min() / w, xy[:, 1].min() / h, xy[:, 0].max() / w, xy[:, 1].max() / h


@pytest.mark.parametrize("rect", [(0.05, 0.3, 0.6, 0.95), (0.4, 0.1, 0.95, 0.5), (-0.2, 0.2, 0.7, 1.3)])
def test_fit_fills_the_rectangle(rect):
    pts = fit_camera.model_points(scene_of({"house": ([0, -60, 0], [320, 240, 160])}))
    cam = fit_camera.fit(CAM, pts, rect, CAM["size"])
    assert cam["eye"] == CAM["eye"] and cam["at"] == CAM["at"]
    box = pixel_box(cam, pts)
    tol = 0.003
    assert all(box[i] >= rect[i] - tol for i in (0, 1)) and all(box[i] <= rect[i] + tol for i in (2, 3))
    fills_x = abs(box[0] - rect[0]) < tol and abs(box[2] - rect[2]) < tol
    fills_y = abs(box[1] - rect[1]) < tol and abs(box[3] - rect[3]) < tol
    assert fills_x or fills_y
    centre = [(box[0] + box[2]) / 2, (box[1] + box[3]) / 2]
    assert centre == pytest.approx([(rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2], abs=tol)
    assert fit_camera.picture_box(cam, pts, CAM["size"]) == pytest.approx(box, abs=tol)


def test_only_one_group_of_a_pose_model():
    scene = scene_of({"a.ldr": ([-1500, -40, 0], [40, 80, 40]), "b.ldr": ([0, -40, 0], [80, 80, 40]),
                      "c.ldr": ([1500, -40, 0], [120, 80, 40])})
    assert len(fit_camera.model_points(scene, only=["b.ldr"])) == 8
    assert len(fit_camera.model_points(scene, x_range=(1000, 2000))) == 8
    assert len(fit_camera.model_points(scene, hide=["a.ldr"])) == 16
    with pytest.raises(SystemExit, match="No parts"):
        fit_camera.model_points(scene, only=["nothing.ldr"])
    with pytest.raises(SystemExit, match="range"):
        fit_camera.model_points(scene, x_range=(5000, 6000))


def test_refuses_points_behind_the_camera_and_roll():
    pts = fit_camera.model_points(scene_of({"m": ([0, 0, -1500], [40, 40, 40])}))
    with pytest.raises(SystemExit, match="behind"):
        fit_camera.fit(CAM, pts, (0, 0, 1, 1), CAM["size"])
    with pytest.raises(SystemExit, match="roll"):
        fit_camera.fit({**CAM, "roll": 5}, pts, (0, 0, 1, 1), CAM["size"])


def test_cli_fits_the_camera_of_the_project(tmp_path, capsys):
    proj = tmp_path / "p"
    (proj / "model").mkdir(parents=True)
    (proj / "renders").mkdir()
    (proj / "model" / "set.mpd").write_text("0 x\n")
    os.utime(proj / "model" / "set.mpd", (100, 100))
    (proj / "renders" / "scene.json").write_text(json.dumps(scene_of({"set.mpd": ([0, -60, 0], [320, 240, 160])})))
    (proj / "renders" / "hero.json").write_text(json.dumps({**CAM, "look": "x"}))
    fit_camera.main([str(proj), "renders/hero.json", "--rect", "0.1", "0.3", "0.9", "0.9", "--out", "renders/fit.json"])
    fitted = json.loads((proj / "renders" / "fit.json").read_text())
    assert fitted["look"] == "x" and fitted["fov"] != CAM["fov"] and len(fitted["shift"]) == 2
    assert json.loads((proj / "renders" / "hero.json").read_text())["fov"] == CAM["fov"]
    assert "fov" in capsys.readouterr().out
