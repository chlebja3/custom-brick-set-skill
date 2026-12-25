"""Create a project folder from the template.

    python new_project.py NAME [--root DIR]

Creates ROOT/projects/NAME from template/ and writes at the top of STATUS.md which plugin and version made it and
how to continue. Without --root, the install root is found by walking up from the
current folder to tools/settings.json (the same way every other tool finds it).
"""
import argparse
import shutil
from pathlib import Path

from legoset.project import root_of

SKILL_DIR = Path(__file__).resolve().parent.parent
TEMPLATE = SKILL_DIR / "template"
# Empty folders cannot live in git, so they are created here instead of being kept in the template.
FOLDERS = ["model", "photos", "renders", "art", "print", "scripts", "orders", "notes"]


def create(root: Path, name: str) -> Path:
    if Path(name).name != name or name in ("", ".", ".."):
        raise SystemExit(f"Project name {name!r} must be a plain folder name (no slashes), e.g. birthday-set.")
    target = Path(root) / "projects" / name
    if target.exists() and any(target.iterdir()):
        raise SystemExit(f"{target} already exists and is not empty. Choose another name or continue that project.")
    shutil.copytree(TEMPLATE, target, dirs_exist_ok=True)
    for folder in FOLDERS:
        (target / folder).mkdir(exist_ok=True)
    status = target / "STATUS.md"
    status.write_text(status.read_text(encoding="utf-8").replace("{{MADE_WITH}}", made_with_line()), encoding="utf-8")
    return target


def made_with_line() -> str:
    version = (SKILL_DIR / "VERSION").read_text(encoding="utf-8").strip()
    return (f"Made with the custom-brick-set plugin (version {version}). To continue, open Claude Code in this folder "
            "and say: continue my brick set.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("name")
    parser.add_argument("--root", type=Path, default=None, help="install folder (default: found from the current folder)")
    args = parser.parse_args()
    root = args.root if args.root else root_of(Path.cwd())
    print(create(root, args.name))


if __name__ == "__main__":
    main()
