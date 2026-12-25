"""Render the project's model with Blender.

    python render.py PROJECT CAMERA [CAMERA ...] --preset draft|final [--out PNG] [--size WxH] [--local] [--no-wait]
    python render.py PROJECT --cleanup-remote

Several cameras render one after another (--out only with one camera). With "render_host" in project.json (an SSH
host the user approved) Blender runs on that computer and the pictures come back here (remote_render.py); --local
renders here anyway, --no-wait only starts the remote run (the same command again collects it), --cleanup-remote
deletes the project's folder on that host (only after the user's OK).

draft: 960 px wide, 32 samples. final: --size (or "size" in the camera file, default 1920x1080),
512 samples on a GPU, 256 on the CPU. The scene JSON is rebuilt when the MPD is newer.
The camera file may name another model to render instead of model/set.mpd: "model": "renders/figures/her.ldr"
(a standing figure from minifig_parts.py preview, for portraits) or any other MPD/LDR inside the project.
The camera's "ground" and "world" fields are checked here (camera_world.py) before Blender starts.
"""
import argparse
import json
import re
import shutil
import subprocess
import time
from pathlib import Path

import camera_world
import ldraw_scene
import remote_render
import studio_data
from legoset import project
from legoset.memory import memory_capped
from web_copies import web_copies

BLENDER_SCRIPT = Path(__file__).resolve().with_name("blender_render.py")
DRAFT_WIDTH = 960
DRAFT_SAMPLES = 32
FINAL_SAMPLES = {"GPU": 512, "CPU": 256}
DEFAULT_SIZE = (1920, 1080)
MIN_FREE_GB = 2
# rough throughput in pixel-samples per second, only used for the printed estimate
SPEED = {"GPU": 60e6, "CPU": 3e6}


def samples_for(preset: str, device: str) -> int:
    if preset == "draft":
        return DRAFT_SAMPLES
    return FINAL_SAMPLES["CPU" if device == "CPU" else "GPU"]


def build_command(settings: dict, scene: Path, camera: Path, out: Path, preset: str, size: tuple, device: str) -> list:
    """The Blender command line as an argument list (no shell, so paths with spaces are safe)."""
    width, height = render_size(preset, size)
    return [settings["blender"], "-b", "--factory-startup", "-P", str(BLENDER_SCRIPT), "--",
            str(scene), str(camera), str(out), str(width), str(height), str(samples_for(preset, device))]


def render_size(preset: str, size: tuple) -> tuple:
    width, height = size
    if preset == "draft":
        return DRAFT_WIDTH, round(DRAFT_WIDTH * height / width)
    return width, height


def estimate(size: tuple, samples: int, device: str) -> str:
    pixels = size[0] * size[1] * samples
    speed = SPEED["CPU" if device == "CPU" else "GPU"]
    return f"{size[0]}x{size[1]} on {device}: roughly {max(1, round(pixels / speed / 60))} minutes (very rough guess)."


def check_disk(path: Path, need_gb: float) -> None:
    free_gb = shutil.disk_usage(path).free / 2**30
    if free_gb < need_gb:
        raise SystemExit(f"Only {free_gb:.1f} GB of disk space is free next to {path}; "
                         f"a final render needs at least {need_gb:g} GB. Free some space and try again.")


def wrap_memory_limit(cmd: list) -> list:
    """On Linux, run under a memory cap of 60% of RAM (where systemd scopes work) so a huge scene cannot freeze the
    computer."""
    return memory_capped(cmd)


def pick_size(camera: Path, size_arg: str | None) -> tuple:
    if size_arg:
        match = re.fullmatch(r"(\d+)x(\d+)", size_arg)
        if not match:
            raise SystemExit(f"--size must look like 1920x1080, not {size_arg!r}")
        return int(match[1]), int(match[2])
    size = json.loads(camera.read_text(encoding="utf-8")).get("size")
    return tuple(size) if size else DEFAULT_SIZE


def detect_device(settings: dict) -> str:
    """Ask Blender which device really renders (a tiny test render, a few seconds): e.g. OPTIX or CPU."""
    cmd = [settings["blender"], "-b", "--factory-startup", "-P", str(BLENDER_SCRIPT), "--", "--probe"]
    done = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace")
    return remote_render.probe_device(done.stdout, done.stderr)



def ensure_scene(project_dir: Path, model: str = "model/set.mpd") -> Path:
    """The scene JSON of a model inside the project, rebuilt when the model (or a custom part) is newer."""
    path = (project_dir / model).resolve()
    if not path.is_file() or project_dir.resolve() not in path.parents:
        raise SystemExit(f"Camera model {model} is not a file inside the project")
    name = "scene.json" if model == "model/set.mpd" else f"scene_{path.stem}.json"
    scene = project_dir / "renders" / name
    files = [p for p in (project_dir / "model").rglob("*") if p.is_file()] + [path]
    newest = max(p.stat().st_mtime for p in files)
    if not scene.is_file() or scene.stat().st_mtime < newest:
        ldraw_scene.main([str(project_dir), "--model", model, "--out", f"renders/{name}"])
    return scene


def plan(project_dir: Path, camera_arg: Path, preset: str, out_arg: Path | None, size_arg: str | None) -> dict:
    """One picture to render: its camera, output, scene (rebuilt when needed) and size; the camera is checked."""
    camera = camera_arg if camera_arg.is_file() else project_dir / camera_arg
    if not camera.is_file():
        raise SystemExit(f"Camera file {camera_arg} not found (relative to {project_dir} or as a path).")
    cam = json.loads(camera.read_text(encoding="utf-8"))
    camera_world.check_camera(cam, camera)
    out = out_arg or project_dir / "renders" / f"{camera.stem}-{preset}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    width, height = render_size(preset, pick_size(camera, size_arg))
    return {"camera": camera, "out": out, "scene": ensure_scene(project_dir, cam.get("model", "model/set.mpd")),
            "width": width, "height": height}


def render_host(project_dir: Path) -> dict | None:
    """project.json "render_host" (an SSH host the user approved), or None to render here."""
    path = project_dir / "project.json"
    value = json.loads(path.read_text(encoding="utf-8")).get("render_host") if path.is_file() else None
    return remote_render.host_config(value) if value else None


def main(argv: list = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    ap.add_argument("cameras", type=Path, nargs="*", help="camera JSONs (relative to PROJECT, or paths)")
    ap.add_argument("--preset", choices=["draft", "final"])
    ap.add_argument("--out", type=Path, help="output PNG (default renders/<camera name>-<preset>.png in PROJECT)")
    ap.add_argument("--size", help="final size WxH, e.g. 2400x1600")
    ap.add_argument("--local", action="store_true", help="render on this computer even with a render_host")
    ap.add_argument("--no-wait", action="store_true", help="only start the run on the render_host")
    ap.add_argument("--cleanup-remote", action="store_true", help="delete this project's folder on the render_host")
    args = ap.parse_args(argv)
    project_dir = args.project
    host = None if args.local else render_host(project_dir)
    if args.cleanup_remote:
        if host is None:
            raise SystemExit("project.json has no render_host, so there is nothing to clean up.")
        remote_render.cleanup(project_dir, host)
        return
    if not args.cameras or not args.preset:
        ap.error("give at least one camera file and --preset")
    if args.out and len(args.cameras) > 1:
        ap.error("--out works only with one camera")
    if host:
        jobs = [plan(project_dir, c, args.preset, args.out, args.size) for c in args.cameras]
        done, failed = remote_render.render(project_dir, host, jobs, args.preset, samples_for, estimate,
                                            wait_for_end=not args.no_wait)
        for out in done:
            print(f"Saved {out}")
            publish_render(project_dir, out, args.preset, next(j["camera"].stem for j in jobs if j["out"] == out))
        if failed:
            raise SystemExit(f"{len(failed)} picture(s) failed on {host['host']}: {', '.join(p.name for p in failed)}")
        return
    settings = project.settings(project.root_of(project_dir))
    if not settings["blender"]:
        raise SystemExit("Blender is not installed; run setup.py install --step blender, render on another computer "
                         "(reference/rendering.md), or use the raster preview, see reference/box-art.md.")
    jobs = [plan(project_dir, c, args.preset, args.out, args.size) for c in args.cameras]
    if args.preset == "final":
        check_disk(jobs[0]["out"].parent, MIN_FREE_GB)
    device = detect_device(settings) if args.preset == "final" else "CPU"
    for job in jobs:
        size = (job["width"], job["height"])
        if args.preset == "final":
            print(f"Rendering {estimate(size, samples_for('final', device), device)}")
        cmd = build_command(settings, job["scene"], job["camera"], job["out"], args.preset, size, device)
        started = time.time()
        done = subprocess.run(wrap_memory_limit(cmd))
        run_ok(done.returncode, job["out"], started)
        print(f"Saved {job['out']}")
        publish_render(project_dir, job["out"], args.preset, job["camera"].stem)


def run_ok(returncode: int, out: Path, started: float) -> None:
    """A render counts as done when Blender wrote a new picture; the exit code alone is not trusted either way."""
    if out.is_file() and out.stat().st_mtime >= started - 1:
        return
    raise SystemExit(f"Blender wrote no picture {out} (exit code {returncode}); see its output above.")


def publish_render(project_dir: Path, out: Path, preset: str, camera: str) -> None:
    """List the render in the studio's Scene tab (newest first) with web-size copies in studio/renders/ (`thumb` for
    the strip, `screen` for the still): a final render is too big for a page. The copies of the renders listed before
    are kept (and added to entries that lack them); other copies in that folder are removed. A render outside the
    folders the studio serves is not listed."""
    file = studio_data.served_path(project_dir, out)
    if file is None:
        print(f"The studio shows only renders inside the project's {', '.join(studio_data.SERVED)} folders, so {out} "
              "is not in its Scene tab.")
        return

    def publish() -> None:
        listed = studio_data.manifest(project_dir)["tabs"]["scene"].get("renders", [])
        older = [r for r in listed if r.get("file") != file and studio_data.served_path(project_dir, project_dir / r["file"])
                 and (project_dir / r["file"]).is_file()]
        copies = web_copies(project_dir, [out, *(project_dir / r["file"] for r in older)], "renders")
        new = {"file": file, "preset": preset, "camera": camera, "time": studio_data.now()}
        items = [{**r, "thumb": c["thumb"], "screen": c["screen"]} for r, c in zip([new, *older], copies, strict=True)]
        studio_data.publish_items(project_dir, "scene", "renders", items, newest_first=True)

    studio_data.try_publish(publish)


if __name__ == "__main__":
    main()
