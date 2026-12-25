"""Remove what setup.py installed: the paths recorded in DIR/tools/installed.json, plus what the tools made inside
DIR/tools (the parts catalog cache, the Rebrickable key file, uv's cache, leftover downloads).

    python3 uninstall.py --root DIR [--include-projects] [--yes]      (on Windows: python)
Without --yes it only prints what would be removed. Stdlib only: run it with the computer's own Python, not the
venv's Python (the venv is one of the things it deletes).
"""
from __future__ import annotations      # old system Pythons (macOS has 3.9) run this file

import argparse
import os
import shutil
import stat
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from setup import DEFAULT_ROOT, read_installed, tools_dir  # noqa: E402

# Made by the tools after setup, never recorded in installed.json: (relative to DIR/tools)
GENERATED = ("cache", "rebrickable_key.txt", "uv-cache", "downloads")


def make_writable_and_retry(func, path, *_) -> None:
    if os.path.islink(path):
        os.unlink(path)
    else:
        os.chmod(path, stat.S_IWRITE)
        func(path)


def remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        handler = {"onexc": make_writable_and_retry} if sys.version_info >= (3, 12) \
            else {"onerror": make_writable_and_retry}
        shutil.rmtree(path, **handler)
    elif path.is_symlink():
        path.unlink()
    elif path.exists():
        os.chmod(path, stat.S_IWRITE)
        path.unlink()


def run(root: Path, include_projects: bool, yes: bool) -> list:
    root = Path(root).resolve()
    installed = tools_dir(root) / "installed.json"
    if not installed.is_file():
        raise SystemExit(f"Nothing to uninstall: {installed} does not exist.")
    targets = [Path(p) for item in read_installed(root)["items"] for p in item["paths"]]
    outside = [p for p in targets if p.resolve() == root or root not in p.resolve().parents]
    if outside:
        raise SystemExit("Refusing to remove paths outside the install folder, nothing was deleted: "
                         + ", ".join(str(p) for p in outside))
    targets += [tools_dir(root) / name for name in GENERATED
                if (tools_dir(root) / name).exists() and tools_dir(root) / name not in targets]
    if include_projects:
        targets.append(root / "projects")
    targets.append(installed)
    verb = "Removing" if yes else "Would remove"
    for path in targets:
        print(f"{verb}: {path}")
    if not yes:
        print("Nothing was deleted. Run again with --yes to remove these.")
        return []
    for path in targets:
        remove(path)
    if tools_dir(root).is_dir() and not any(tools_dir(root).iterdir()):
        tools_dir(root).rmdir()
    return targets


def main(argv: list | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT, help=f"install folder (default {DEFAULT_ROOT})")
    parser.add_argument("--include-projects", action="store_true", help="also delete DIR/projects")
    parser.add_argument("--yes", action="store_true", help="really delete (otherwise dry run)")
    args = parser.parse_args(argv)
    run(args.root, args.include_projects, args.yes)


if __name__ == "__main__":
    main()
