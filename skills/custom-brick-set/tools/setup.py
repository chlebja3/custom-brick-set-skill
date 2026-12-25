"""Consent-per-step installer. Stdlib only, Python 3.10.12, 3.11.4 or newer (runs before the venv exists; older
Pythons get a plain message, not a crash).

    python setup.py check [--root DIR]
    python setup.py plan --root DIR
    python setup.py install --root DIR --step ID
"""
from __future__ import annotations      # old system Pythons (macOS has 3.9) run this file

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from legoset import project  # noqa: E402

SKILL_DIR = Path(__file__).resolve().parent.parent
DEFAULT_ROOT = Path.home() / "CustomBrickSets"
UV_VERSION = "0.12.0"
UV_URL = f"https://github.com/astral-sh/uv/releases/download/{UV_VERSION}/"
BLENDER_URL = "https://download.blender.org/release/Blender4.5/"
LDRAW_URL = "https://library.ldraw.org/library/updates/complete.zip"
MIN_BLENDER = (4, 0)            # blender_render.py handles the 4.0 API; 4.0.2 from apt rendered a whole set

# (id, what, size_mb, dest relative to DIR/tools)
STEPS = [
    ("uv", "uv, the Python package manager (from github.com/astral-sh/uv)", 25, "uv"),
    ("python", "Python 3.12 for this tool only (via uv)", 60, "python"),
    ("venv", "Python packages the tools need (numpy, pillow, scipy, ...)", 300, "venv"),
    ("blender", "Blender 4.5 LTS, portable copy (from download.blender.org)", 400, "blender"),
    ("ldraw", "LDraw parts library (from library.ldraw.org, about 100 MB download)", 650, "ldraw"),
    ("settings", "A small settings file that tells the tools where everything is", 1, "settings.json"),
]


def tools_dir(root: Path) -> Path:
    return Path(root) / "tools"


def exe(name: str) -> str:
    return name + ".exe" if platform.system() == "Windows" else name


def venv_python(root: Path) -> Path:
    venv = tools_dir(root) / "venv"
    return venv / "Scripts" / "python.exe" if platform.system() == "Windows" else venv / "bin" / "python"


def run_text(args: list) -> str:
    """Stdout of a probe command, or '' when it is missing or fails."""
    try:
        done = subprocess.run(args, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout if done.returncode == 0 else ""


def detect_gpu() -> dict:
    nvidia = run_text(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"]).strip()
    if nvidia:
        return {"kind": "nvidia", "name": nvidia.splitlines()[0]}
    system = platform.system()
    if system == "Darwin":
        shown = run_text(["system_profiler", "SPDisplaysDataType"])
        match = re.search(r"Chipset Model:\s*(.+)", shown)
        name = match.group(1).strip() if match else ""
        if "Apple" in name or (not name and platform.machine() == "arm64"):
            return {"kind": "apple", "name": name or "Apple silicon"}
        if name:
            return {"kind": "none", "name": name}
    rocm = re.search(r"Marketing Name:\s*(.*Radeon.*|.*AMD.*)", run_text(["rocminfo"]))
    if rocm:
        return {"kind": "amd", "name": rocm.group(1).strip()}
    for line in run_text(["lspci"]).splitlines():
        if re.search(r"VGA|3D controller", line):
            name = line.split(": ", 1)[-1].strip()
            if re.search(r"NVIDIA", line):
                return {"kind": "nvidia", "name": name}
            if re.search(r"AMD|ATI|Radeon", line):
                return {"kind": "amd", "name": name}
    return {"kind": "none", "name": ""}


def STANDARD_BLENDERS() -> list:
    system = platform.system()
    if system == "Darwin":
        return [Path("/Applications/Blender.app/Contents/MacOS/Blender")]
    if system == "Windows":
        base = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Blender Foundation"
        return sorted(base.glob("Blender*/blender.exe"))
    return [Path("/usr/bin/blender"), Path("/snap/bin/blender"), Path("/opt/blender/blender")]


def version_tuple(text: str) -> tuple:
    return tuple(int(part) for part in text.split("."))


def find_blender() -> dict | None:
    """Newest Blender found on PATH or in the standard places: {"path", "version"} or None."""
    candidates = [shutil.which("blender"), *STANDARD_BLENDERS()]
    found = []
    for path in dict.fromkeys(str(c) for c in candidates if c):
        match = re.search(r"Blender (\d+\.\d+(?:\.\d+)?)", run_text([path, "--version"]))
        if match:
            found.append({"path": path, "version": match.group(1)})
    return max(found, key=lambda b: version_tuple(b["version"]), default=None)


def blender_is_usable(found: dict | None) -> bool:
    return found is not None and version_tuple(found["version"]) >= MIN_BLENDER


def read_installed(root: Path) -> dict:
    path = tools_dir(root) / "installed.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"items": []}


def record(root: Path, step_id: str, paths: list) -> None:
    data = read_installed(root)
    data["items"] = [i for i in data["items"] if i["id"] != step_id]
    data["items"].append({"id": step_id, "paths": [str(Path(p).resolve()) for p in paths]})
    data["items"].sort(key=lambda i: i["id"])
    tools_dir(root).mkdir(parents=True, exist_ok=True)
    (tools_dir(root) / "installed.json").write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def normalize_machine(machine: str) -> str:
    machine = machine.lower()
    if machine in ("x86_64", "amd64"):
        return "x86_64"
    if machine in ("arm64", "aarch64"):
        return "aarch64"
    raise SystemExit(f"Unsupported processor type: {machine}")


def uv_asset(system: str, machine: str) -> str:
    arch = normalize_machine(machine)
    if system == "Linux":
        return f"uv-{arch}-unknown-linux-gnu.tar.gz"
    if system == "Darwin":
        return f"uv-{arch}-apple-darwin.tar.gz"
    if system == "Windows":
        return f"uv-{arch}-pc-windows-msvc.zip"
    raise SystemExit(f"Unsupported operating system: {system}")


def pick_blender_asset(listing_html: str, system: str, machine: str) -> str:
    arch = normalize_machine(machine)
    if system == "Linux" and arch == "x86_64":
        suffix = "linux-x64.tar.xz"
    elif system == "Linux":
        raise SystemExit("Blender has no official Linux ARM build. Ask the user to install "
                         "Blender 4.0 or newer from their package manager, then use that system Blender.")
    elif system == "Windows":
        suffix = "windows-x64.zip" if arch == "x86_64" else "windows-arm64.zip"
    elif system == "Darwin":
        suffix = "macos-x64.dmg" if arch == "x86_64" else "macos-arm64.dmg"
    else:
        raise SystemExit(f"Unsupported operating system: {system}")
    pattern = re.compile(r'blender-(4\.5\.\d+)-' + re.escape(suffix) + '"')
    versions = pattern.findall(listing_html.replace("'", '"'))
    if not versions:
        raise SystemExit(f"No Blender 4.5 download for {suffix} found in the listing.")
    return f"blender-{max(versions, key=version_tuple)}-{suffix}"


def download(url: str, root: Path, name: str) -> Path:
    """Stream url into DIR/tools/downloads/name via a temp file, printing progress."""
    folder = tools_dir(root) / "downloads"
    folder.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": "custom-brick-set-setup"})
    with urllib.request.urlopen(request, timeout=60) as response:
        total = int(response.headers.get("Content-Length") or 0)
        done = 0
        last = -1
        with tempfile.NamedTemporaryFile(dir=folder, suffix=".part", delete=False) as out:
            temp = Path(out.name)
            while chunk := response.read(1 << 20):
                out.write(chunk)
                done += len(chunk)
                percent = done * 100 // total if total else done >> 20
                if percent != last:
                    print(f"  {name}: {percent}{'%' if total else ' MB'}", flush=True)
                    last = percent
    target = folder / name
    os.replace(temp, target)
    return target


def extract(archive: Path, dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    if archive.suffix == ".zip":
        with zipfile.ZipFile(archive) as z:
            z.extractall(dest)
    else:
        with tarfile.open(archive) as t:
            t.extractall(dest, filter="data")


def uv_env(root: Path) -> dict:
    return {**os.environ,
            "UV_PYTHON_INSTALL_DIR": str(tools_dir(root) / "python"),
            "UV_CACHE_DIR": str(tools_dir(root) / "uv-cache")}


def uv_path(root: Path) -> str:
    path = tools_dir(root) / "uv" / exe("uv")
    if not path.is_file():
        raise SystemExit("uv is not installed yet. Run the uv step first.")
    return str(path)


def run_checked(args: list, env: dict) -> None:
    done = subprocess.run(args, env=env)
    if done.returncode:
        raise SystemExit(f"Command failed ({done.returncode}): {' '.join(args)}")


def uv_python_install_args(uv: str) -> list:
    return [uv, "python", "install", "--no-bin", "--no-registry", "3.12"]


def uv_venv_args(uv: str, venv: Path) -> list:
    return [uv, "venv", "--managed-python", "--python", "3.12", str(venv)]


def step_uv(root: Path) -> list:
    asset = uv_asset(platform.system(), platform.machine())
    archive = download(UV_URL + asset, root, asset)
    scratch = tools_dir(root) / "downloads" / "uv-extract"
    extract(archive, scratch)
    dest = tools_dir(root) / "uv"
    dest.mkdir(parents=True, exist_ok=True)
    shutil.move(str(next(scratch.rglob(exe("uv")))), dest / exe("uv"))
    return [dest]


def step_python(root: Path) -> list:
    run_checked(uv_python_install_args(uv_path(root)), uv_env(root))
    return [tools_dir(root) / "python"]


def step_venv(root: Path) -> list:
    venv = tools_dir(root) / "venv"
    env = uv_env(root)
    run_checked(uv_venv_args(uv_path(root), venv), env)
    run_checked([uv_path(root), "pip", "install", "--python", str(venv_python(root)),
                 "-r", str(SKILL_DIR / "tools" / "requirements.txt")], env)
    return [venv, tools_dir(root) / "uv-cache"]


def step_blender(root: Path) -> list:
    system, machine = platform.system(), platform.machine()
    request = urllib.request.Request(BLENDER_URL, headers={"User-Agent": "custom-brick-set-setup"})
    with urllib.request.urlopen(request, timeout=60) as response:
        asset = pick_blender_asset(response.read().decode("utf-8", "replace"), system, machine)
    archive = download(BLENDER_URL + asset, root, asset)
    dest = tools_dir(root) / "blender"
    if archive.suffix == ".dmg":
        mount = tools_dir(root) / "downloads" / "mnt"
        mount.mkdir(parents=True, exist_ok=True)
        run_checked(["hdiutil", "attach", "-nobrowse", "-readonly", "-mountpoint", str(mount), str(archive)], os.environ)
        try:
            dest.mkdir(parents=True, exist_ok=True)
            shutil.rmtree(dest / "Blender.app", ignore_errors=True)
            shutil.copytree(mount / "Blender.app", dest / "Blender.app", symlinks=True)
        finally:
            run_checked(["hdiutil", "detach", str(mount)], os.environ)
    else:
        shutil.rmtree(dest, ignore_errors=True)
        extract(archive, dest)
    return [dest]


def installed_blender(root: Path) -> str | None:
    base = tools_dir(root) / "blender"
    patterns = ["Blender.app/Contents/MacOS/Blender", "*/blender.exe", "*/blender"]
    for pattern in patterns:
        for path in base.glob(pattern):
            return str(path)
    return None


def step_ldraw(root: Path) -> list:
    archive = download(LDRAW_URL, root, "complete.zip")
    dest = tools_dir(root) / "ldraw"
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        z.extractall(dest)
    return [dest]


def step_settings(root: Path) -> list:
    reused = installed_blender(root)
    if not reused:
        found = find_blender()
        if blender_is_usable(found):
            reused = found["path"]
        else:
            print("No Blender 4.0 or newer found: settings.json gets \"blender\": null, so only the raster preview works.")
    data = {
        "python": str(venv_python(root)),
        "blender": str(reused) if reused else None,
        "ldraw": str(tools_dir(root) / "ldraw" / "ldraw"),
        "gpu": detect_gpu()["kind"],
        "root": str(root),
    }
    missing = [what for what, where in (("the Python packages (step venv)", data["python"]),
                                         ("the LDraw parts library (step ldraw)", data["ldraw"]))
               if not Path(where).exists()]
    if missing:
        verb = "is" if len(missing) == 1 else "are"
        print(f"Warning: {' and '.join(missing)} {verb} not installed yet, so the tools cannot run. Install the "
              "missing step, then run the settings step again.")
    path = project.settings_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return [path]


RUNNERS = {"uv": step_uv, "python": step_python, "venv": step_venv,
           "blender": step_blender, "ldraw": step_ldraw, "settings": step_settings}


def plan(root: Path) -> list:
    reuse = blender_is_usable(find_blender())
    steps = []
    for step_id, what, size_mb, dest in STEPS:
        if step_id == "blender" and reuse:
            continue
        steps.append({"id": step_id, "what": what, "size_mb": size_mb,
                      "dest": str(tools_dir(root) / dest)})
    return steps


def install(root: Path, step_id: str) -> None:
    if step_id not in RUNNERS:
        raise SystemExit(f"Unknown step '{step_id}'. Steps: {', '.join(RUNNERS)}")
    if not hasattr(tarfile, "data_filter"):
        raise SystemExit("This Python is too old for safe archive extraction. "
                         "Ask the user to update Python to 3.10.12, 3.11.4 or newer, then retry.")
    root = Path(root)
    tools_dir(root).mkdir(parents=True, exist_ok=True)
    paths = RUNNERS[step_id](root)
    shutil.rmtree(tools_dir(root) / "downloads", ignore_errors=True)
    record(root, step_id, paths)
    print(f"Step '{step_id}' done.")


def check(root: Path | None) -> dict:
    probe = Path(root) if root else Path.home()
    while not probe.exists():
        probe = probe.parent
    return {
        "os": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "python": platform.python_version(),
        "uv": shutil.which("uv"),
        "blender": find_blender(),
        "gpu": detect_gpu(),
        "disk_free_gb": round(shutil.disk_usage(probe).free / 1e9, 1),
        "root": str(root) if root and project.settings_path(root).is_file() else None,
    }


def python_too_old() -> str | None:
    """The message for a Python without safe archive extraction (tarfile.data_filter: 3.10.12, 3.11.4, 3.12 and
    newer), e.g. the python3 3.9 that comes with macOS; None when this Python is fine."""
    if hasattr(tarfile, "data_filter"):
        return None
    return (f"This computer's Python is {platform.python_version()}, too old for the installer (it needs 3.10.12, "
            "3.11.4 or newer). Ask the user to install the current Python from python.org (on macOS the "
            "installer from python.org, or `brew install python` if they use Homebrew), then run setup.py again "
            "with that Python.")


def main(argv: list | None = None) -> None:
    too_old = python_too_old()
    if too_old:
        raise SystemExit(too_old)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("check", "plan", "install"):
        p = sub.add_parser(name)
        p.add_argument("--root", type=Path, default=None if name == "check" else DEFAULT_ROOT,
                       help=f"install folder (default {DEFAULT_ROOT})" if name != "check" else "install folder, if known")
        if name == "install":
            p.add_argument("--step", required=True, choices=list(RUNNERS))
    args = parser.parse_args(argv)
    if args.command == "check":
        print(json.dumps(check(args.root), indent=2, ensure_ascii=False))
    elif args.command == "plan":
        print(json.dumps(plan(args.root), indent=2, ensure_ascii=False))
    else:
        install(args.root, args.step)


if __name__ == "__main__":
    main()
