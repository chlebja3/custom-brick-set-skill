import json
import subprocess

from conftest import ROOT

# this file lists the banned words itself
THIS_FILE = "tests/test_repo.py"
SKIPPED_PREFIXES = (".superpowers/",)


def tracked_files():
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, check=True, capture_output=True, text=True).stdout
    return [ROOT / n for n in out.splitlines() if not n.startswith(SKIPPED_PREFIXES) and n != THIS_FILE]


def test_versions_match(skill_dir):
    plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text())
    assert plugin["name"] == "custom-brick-set" and plugin["license"] == "MIT"
    assert plugin["version"] == (skill_dir / "VERSION").read_text().strip() == "1.0.0"
    assert "Current version: 1.0.0 (released " in (ROOT / "README.md").read_text()
    assert (ROOT / "CHANGELOG.md").read_text().startswith("# Changelog") and "## 1.0.0 " in (ROOT / "CHANGELOG.md").read_text()


def test_marketplace_lists_plugin():
    market = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())
    assert market["name"] == "custom-brick-set"
    assert [p["name"] for p in market["plugins"]] == ["custom-brick-set"]
    assert market["plugins"][0]["source"] == "./"


def test_fonts_bundled_with_license(skill_dir):
    for name in ("LiberationSans-Regular.ttf", "LiberationSans-Bold.ttf", "OFL.txt"):
        assert (skill_dir / "fonts" / name).stat().st_size > 1000
    assert "SIL OPEN FONT LICENSE Version 1.1" in (skill_dir / "fonts/OFL.txt").read_text()
    assert (skill_dir / "fonts" / "URWGothic-Demi.otf").stat().st_size > 1000       # the booklet's numbers
    assert (skill_dir / "fonts" / "LilitaOne-Regular.ttf").stat().st_size > 1000    # the play looks' theme word
    assert "SIL OPEN FONT LICENSE Version 1.1" in (skill_dir / "fonts/LilitaOne-OFL.txt").read_text()
    licence = (skill_dir / "fonts" / "URW-base35-LICENSE.txt").read_text()
    assert "GNU AFFERO GENERAL PUBLIC LICENSE" in licence and "special exception" in licence


def test_no_personal_details_or_logos():
    """Words that must never be published (one per line) live in an untracked, git-ignored `.personal-words` file
    at the repository root, so the list itself is never published; without that file only the logo check runs.
    Allowed: the GitHub handle chlebja3 and the author's email (README Contact, plugin.json author)."""
    words = ROOT / ".personal-words"
    banned = [w.strip().lower() for w in words.read_text().splitlines() if w.strip()] if words.exists() else []
    files = tracked_files()
    assert files
    assert ".personal-words" not in {p.name for p in files}
    for p in files:
        text = p.read_bytes().decode("utf-8", "ignore").lower()
        assert not any(b in text for b in banned), p
    assert not [p for p in files if "logo" in p.name.lower() and p.suffix.lower() == ".png"]


def test_example_renders_are_web_size():
    """The park example keeps only web-size Blender renders (plus their camera files) in the repository."""
    renders = [p for p in tracked_files() if p.parent.name == "renders" and "examples" in p.parts]
    pictures = [p for p in renders if p.suffix in (".jpg", ".png")]
    assert len(pictures) >= 9
    assert all(p.suffix in (".jpg", ".png", ".json") for p in renders)
    assert all(p.stat().st_size < 400_000 for p in pictures), [p.name for p in pictures if p.stat().st_size >= 400_000]
    assert sum(p.stat().st_size for p in pictures) < 2_600_000


def test_example_small_print_uses_the_default_legal_line(skill_dir):
    """The park box carries the default legal line from legal.md and no mark that suggests official origin."""
    legal = (skill_dir / "reference" / "legal.md").read_text()
    assert "## Legal line on the box (default)" in legal
    small_print = json.loads((ROOT / "examples/park/project.json").read_text())["texts"]["small_print"]
    for sentence in ("Not a LEGO® product.", "LEGO® is a trademark of the LEGO Group, which does not",
                     "Warning: small parts. Not for children under 3 years."):
        assert sentence in legal.replace("\n> ", " ") and sentence in small_print
    assert "©" not in small_print and "CE" not in small_print.split()
