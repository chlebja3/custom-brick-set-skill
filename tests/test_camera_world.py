import json
import math

import pytest

import camera_world
import render

CAM = {"eye": [160, -150, -1000], "at": [0, -40, 0], "fov": 26, "sun_from": [-300, -500, -400]}


def test_no_ground_no_world_is_none(tmp_path):
    assert camera_world.ground_spec(CAM, tmp_path / "c.json") is None
    assert camera_world.world_spec(CAM, tmp_path / "c.json") is None
    assert camera_world.ground_spec({**CAM, "ground": False}, tmp_path / "c.json") is None


def test_ground_true_gets_defaults(tmp_path):
    g = camera_world.ground_spec({**CAM, "ground": True}, tmp_path / "c.json")
    assert g["colour"] == camera_world.DEFAULT_GROUND and g["image"] is None
    assert g["size"] >= camera_world.MIN_GROUND and g["y"] is None and g["bounce"] is True


def test_ground_colour_hex_and_list(tmp_path):
    g = camera_world.ground_spec({**CAM, "ground": {"colour": "#ff0000", "size": 3000, "y": 8}}, tmp_path / "c.json")
    assert g["colour"] == (1, 0, 0) and g["size"] == 3000 and g["y"] == 8
    g = camera_world.ground_spec({**CAM, "ground": {"colour": [0, 255, 0]}}, tmp_path / "c.json")
    assert g["colour"] == (0, 1, 0)


def test_ground_reaches_the_world_backdrop(tmp_path):
    g = camera_world.ground_spec({**CAM, "ground": {}, "world": {"distance": 4000}}, tmp_path / "c.json")
    assert g["size"] >= 2 * (math.dist(CAM["eye"], CAM["at"]) + 4000)


@pytest.mark.parametrize("ground, message", [
    ({"colour": "green"}, "colour"),
    ({"colour": "#00ff00", "image": "a.png"}, "not both"),
    ({"size": -5}, "size"),
    ({"tile": "big"}, "tile"),
    ({"rough": 3}, "rough"),
    ({"bounce": "no"}, "bounce"),
    ({"colur": "#00ff00"}, "unknown keys colur"),
    ("grass", "true or an object"),
])
def test_bad_ground_fails_plainly(tmp_path, ground, message):
    with pytest.raises(SystemExit, match=message):
        camera_world.ground_spec({**CAM, "ground": ground}, tmp_path / "c.json")


def test_images_found_next_to_camera_or_in_project(tmp_path):
    (tmp_path / "renders").mkdir()
    (tmp_path / "art").mkdir()
    (tmp_path / "art" / "ground.png").write_bytes(b"x")
    (tmp_path / "renders" / "sky.png").write_bytes(b"x")
    cam_file = tmp_path / "renders" / "cam.json"
    g = camera_world.ground_spec({**CAM, "ground": {"image": "art/ground.png", "tile": 80}}, cam_file)
    assert g["image"] == str((tmp_path / "art" / "ground.png").resolve()) and g["tile"] == 80
    w = camera_world.world_spec({**CAM, "world": {"image": "sky.png"}}, cam_file)
    assert w["image"] == str((tmp_path / "renders" / "sky.png").resolve()) and w["sky"] is None
    with pytest.raises(SystemExit, match="not found"):
        camera_world.world_spec({**CAM, "world": {"image": "art/missing.png"}}, cam_file)


def test_world_defaults_and_errors(tmp_path):
    w = camera_world.world_spec({**CAM, "world": True}, tmp_path / "c.json")
    assert w["distance"] == camera_world.DEFAULT_DISTANCE and w["strength"] == 1 and len(w["sky"]) == 2
    top, horizon = w["sky"]
    assert top[2] > 0.8 and top[0] < 0.2 and top[1] < 0.5            # a deep blue top for the theme lettering
    assert min(horizon) > 0.6 and horizon[2] > horizon[0]             # paling to a light blue at the horizon
    w = camera_world.world_spec({**CAM, "world": {"sky": ["#000000", "#ffffff"], "distance": 900}}, tmp_path / "c.json")
    assert w["sky"] == ((0, 0, 0), (1, 1, 1)) and w["distance"] == 900
    with pytest.raises(SystemExit, match="two colours"):
        camera_world.world_spec({**CAM, "world": {"sky": "#000000"}}, tmp_path / "c.json")
    with pytest.raises(SystemExit, match="not both"):
        camera_world.world_spec({**CAM, "world": {"sky": ["#000000", "#ffffff"], "image": "a.png"}}, tmp_path / "c.json")


def test_check_camera_needs_eye_for_ground(tmp_path):
    camera_world.check_camera({"size": [10, 10]}, tmp_path / "c.json")       # nothing to check
    with pytest.raises(SystemExit, match="eye, at and fov"):
        camera_world.check_camera({"ground": True}, tmp_path / "c.json")


def test_backdrop_plane_behind_target_and_facing_camera():
    p = camera_world.backdrop_plane(CAM, 1600, 1000, 2000, None, None)
    eye, at = CAM["eye"], CAM["at"]
    flat = (at[0] - eye[0], 0, at[2] - eye[2])
    behind = sum((c - a) * f for c, a, f in zip(p["centre"], at, flat)) / math.hypot(flat[0], flat[2])
    assert behind == pytest.approx(2000)
    assert sum(a * b for a, b in zip(p["facing"], flat)) < 0          # faces back towards the camera
    assert p["facing"][1] == 0 and p["right"][1] == 0                 # upright


def test_backdrop_plane_covers_the_view_and_keeps_picture_shape():
    plain = camera_world.backdrop_plane(CAM, 1600, 1000, 2000, None, None)
    dist = math.dist(CAM["eye"], CAM["at"]) + 2000
    view_w = 2 * dist * math.tan(math.radians(CAM["fov"]) / 2)
    assert plain["width"] > view_w * 0.98
    wide = camera_world.backdrop_plane(CAM, 1600, 1000, 2000, 4.0, None)
    assert wide["width"] / wide["height"] == pytest.approx(4.0)
    assert wide["width"] >= plain["width"] - 1e-6 and wide["height"] >= plain["height"] - 1e-6


def test_backdrop_plane_stands_on_the_ground():
    p = camera_world.backdrop_plane(CAM, 1600, 1000, 2000, 2.0, 8.0)
    assert p["centre"][1] + p["height"] / 2 == pytest.approx(8.0)
    lifted = camera_world.backdrop_plane(CAM, 1600, 1000, 2000, 2.0, 8.0, lift=50)
    assert lifted["centre"][1] + lifted["height"] / 2 == pytest.approx(-42.0)


def test_backdrop_plane_refuses_a_camera_looking_straight_down():
    with pytest.raises(SystemExit, match="steeply"):
        camera_world.backdrop_plane({"eye": [0, -1000, 0], "at": [0, 0, 1], "fov": 30}, 100, 100, 500, None, None)


def test_render_checks_ground_before_blender(tmp_path, monkeypatch):
    (tmp_path / "cam.json").write_text(json.dumps({**CAM, "ground": {"colour": "grass"}}))
    monkeypatch.setattr(render.project, "root_of", lambda p: p)
    monkeypatch.setattr(render.project, "settings", lambda root: {"blender": "blender"})
    monkeypatch.setattr(render.subprocess, "run", lambda *a, **k: pytest.fail("Blender started"))
    with pytest.raises(SystemExit, match="ground.colour"):
        render.main([str(tmp_path), "cam.json", "--preset", "draft"])


def test_backdrop_hidden_by_the_ground_fails_clearly():
    steep = {"eye": [460, -400, -1000], "at": [0, -50, 0], "fov": 25}
    with pytest.raises(SystemExit, match="world behind it is hidden"):
        camera_world.backdrop_plane(steep, 1600, 960, 2500, None, 8)
    low = {"eye": [460, -170, -1000], "at": [0, -70, 0], "fov": 25}
    assert camera_world.backdrop_plane(low, 1600, 960, 2500, None, 8)["height"] > 0


def test_backdrop_follows_a_pose_group_far_from_the_origin():
    near = camera_world.backdrop_plane(CAM, 1600, 1000, 2000, 2.0, 8.0)
    moved = {**CAM, "eye": [CAM["eye"][0] + 3000, *CAM["eye"][1:]], "at": [CAM["at"][0] + 3000, *CAM["at"][1:]]}
    far = camera_world.backdrop_plane(moved, 1600, 1000, 2000, 2.0, 8.0)
    assert far["centre"] == pytest.approx([near["centre"][0] + 3000, *near["centre"][1:]])
    assert far["width"] == pytest.approx(near["width"]) and far["height"] == pytest.approx(near["height"])


def test_default_fill_sits_beside_the_camera_away_from_the_sun():
    c = {"eye": [-205, -200, 455], "at": [2, -92, 18], "sun_from": [300, -620, 420]}
    energy, dx, dy, dz, size = camera_world.default_fill(c)
    assert (energy, dy, size) == (60, -300, 4)
    assert abs(dx + 300) < 2 and abs(dz - 249) < 2                 # in front, on the side opposite the sun
    mirrored = camera_world.default_fill({"eye": [205, -200, 455], "at": [-2, -92, 18], "sun_from": [-300, -620, 420]})
    assert abs(mirrored[1] - 300) < 2 and abs(mirrored[3] - 249) < 2
