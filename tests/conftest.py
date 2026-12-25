import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / "skills" / "custom-brick-set"
sys.path.insert(0, str(SKILL_DIR / "tools"))
os.environ["STUDIO_AUTOSTART"] = "0"        # publishing in a test never starts a studio server (tests opt in)

from legoset.ldraw import Library  # noqa: E402  (needs the sys.path entry above)


def symlink_or_skip(link: Path, target: Path, is_dir: bool = False) -> None:
    """Make a symlink, or skip the test where the system does not allow them (Windows without developer mode)."""
    try:
        link.symlink_to(target, target_is_directory=is_dir)
    except OSError as err:
        pytest.skip(f"symlinks are not available here: {err}")


@pytest.fixture
def skill_dir() -> Path:
    return SKILL_DIR


@pytest.fixture
def lib() -> Library:
    return Library([Path(__file__).parent / "fixtures" / "ldraw"])
