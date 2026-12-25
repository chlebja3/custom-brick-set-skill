"""Whole classes of minifig parts in a real LDraw library: every hair and headwear part the tools can suggest is worn
with its face opening to the front, and every accessory is held by its grip with its up kept up when its bulk lies
above or below the bar. Needs LDRAW_DIR (the folder holding parts/ and p/); skipped without it, as on CI."""
import os
from pathlib import Path

import numpy as np
import pytest

LDRAW_DIR = os.environ.get("LDRAW_DIR")
if not LDRAW_DIR:
    pytest.skip("LDRAW_DIR is not set; the sweep needs an LDraw library", allow_module_level=True)

import minifig_parts as mp  # noqa: E402
from legoset.ldraw import Library  # noqa: E402


@pytest.fixture(scope="module")
def real() -> tuple:
    lib = Library([Path(LDRAW_DIR)])
    return lib, mp.build_index(lib)


def _kind(index: dict, *kinds: str) -> list:
    return [part for part, v in sorted(index.items()) if v["kind"] in kinds]


def test_every_hair_and_headwear_faces_front(real):
    """Worn as figure() wears it, no hair or headwear with a face opening has that opening more than FACE_TURN_MIN
    off the front (the library draws a few turned: 2644, 2640)."""
    lib, index = real
    wrong = []
    for part in _kind(index, "hair", "headwear"):
        m = mp.worn(lib, part)
        pts = mp.surface(lib, part) @ m[:3, :3].T
        pts = pts[np.hypot(pts[:, 0], pts[:, 2]) > mp.FACE_CORE]
        centres = []
        for low, high in mp.FACE_BANDS:
            width, centre = mp._opening(pts[(pts[:, 1] > low) & (pts[:, 1] < high)])
            if mp.FACE_OPEN[0] <= width <= mp.FACE_OPEN[1]:
                centres.append(centre)
        if len(centres) == 2 and min(map(abs, centres)) > mp.FACE_TURN_MIN and max(map(abs, centres)) <= mp.FACE_TURN_MAX \
                and np.sign(centres[0]) == np.sign(centres[1]):
            wrong.append((part, centres))
        assert abs(mp.face_turn(lib, part)) <= mp.FACE_TURN_MAX
    assert not wrong
    if "2644.dat" in index:
        assert mp.face_turn(lib, "2644.dat") > mp.FACE_TURN_MIN


def test_every_accessory_is_held_by_its_grip_and_upright(real):
    """For every accessory: its grip lands in the hand's clip with its bar along the clip's axis, and a part whose
    bulk is above its bar (a guitar's neck, a violin) keeps it above in the hand."""
    lib, index = real
    centre, axis = mp.GRIP_M[:3, 3], mp.GRIP_M[:3, 1]
    off_clip, upside_down = [], []
    for part in _kind(index, "accessory"):
        m = mp.GRIP_M @ mp.held(lib, part)
        point, bar = mp.grip(lib, part)
        if np.linalg.norm((m @ np.r_[point, 1])[:3] - centre) > 0.01 or abs((m[:3, :3] @ bar) @ axis) < 0.999:
            off_clip.append(part)
        if mp.bulk_side(lib, part) == 1 and (m[:3, :3] @ np.array([0.0, -1.0, 0.0]))[1] > 0:   # the part's up (LDraw -y) points down
            upside_down.append(part)
    assert not off_clip
    assert not upside_down


@pytest.mark.parametrize("part", ["11640.dat", "25975.dat", "69947.dat", "80716.dat"])
def test_string_instruments_neck_up(real, part):
    """Guitars, the violin and the banjo are drawn with a bar on the back and the neck up: held, the neck points up."""
    lib, index = real
    if part not in index:
        pytest.skip(f"{part} is not in this library")
    m = mp.GRIP_M @ mp.held(lib, part)
    assert (m[:3, :3] @ np.array([0.0, -1.0, 0.0]))[1] < -0.3
