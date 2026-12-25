"""Render on another computer over SSH: project.json "render_host", used by render.py (never run by hand).

"render_host": "workbox"                      an SSH host alias the user named and approved
"render_host": {"host": "workbox", "blender": "/opt/blender-4.2/blender", "threads": 8, "memory_gb": 16}

render.py copies only what Blender needs (the scene, its textures, the cameras, their ground and world pictures and
three tools) with rsync to ~/clset-render/<project>-<id>/ on the host, keeping the project's folder layout, starts
Blender there detached (tmux, else nohup) so a dropped connection does not stop it, with nice 19, a fixed number of
threads and a memory cap when the host allows one, waits with a progress line, copies the pictures back and the
studio shows them. A picture whose inputs and settings did not change since it was rendered there is not rendered
again, so running the same command again resumes an interrupted batch. Nothing is ever installed on the host.
"""
import hashlib
import json
import re
import shlex
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import camera_world

TOOLS_DIR = Path(__file__).resolve().parent
REMOTE_TOOLS = ("blender_render.py", "camera_world.py", "px_project.py")
REMOTE_ROOT = "clset-render"
HOST_KEYS = {"host", "blender", "threads", "memory_gb"}
MIN_BLENDER = (4, 0)
MIN_FREE_GB = 2
POLL_SECONDS = 30
QUIET_POLLS = 10            # while one picture renders, a progress line only every this many polls (5 min)
MAX_LOST_POLLS = 10

PROBE = r"""
for c in "$BLENDER_WANTED" "$(command -v blender 2>/dev/null)" /snap/bin/blender /opt/blender*/blender \
         "$HOME"/blender*/blender; do
  [ -n "$c" ] && [ -x "$c" ] && [ -f "$c" ] || continue
  echo "CANDIDATE $("$c" --version 2>/dev/null | grep -m1 '^Blender [0-9]' | cut -d' ' -f2)|$c"
done
echo "RSYNC $(command -v rsync 2>/dev/null)"
echo "TMUX $(command -v tmux 2>/dev/null)"
echo "NPROC $(nproc 2>/dev/null || getconf _NPROCESSORS_ONLN)"
echo "MEMKB $(awk '/^MemTotal/ {print $2}' /proc/meminfo 2>/dev/null)"
echo "AVAILKB $(awk '/^MemAvailable/ {print $2}' /proc/meminfo 2>/dev/null)"
echo "FREEKB $(df -Pk "$HOME" | awk 'NR==2 {print $4}')"
systemd-run --user --scope -q true >/dev/null 2>&1 && echo "SCOPE yes"
echo "LINGER $(loginctl show-user "$(id -un)" -p Linger --value 2>/dev/null)"
"""

RUN_HEAD = """#!/bin/sh
# Written by render.py: renders the pictures below one at a time; a picture whose .key file matches is skipped.
cd "$(dirname "$0")" || exit 1
echo $$ > run.pid
mkdir -p logs
echo START > status.txt
job() {
  i=$1; out=$2; key=$3; part="${out%.png}.part.png"
  if [ -f "project/$out" ] && [ "$(cat "project/$out.key" 2>/dev/null)" = "$key" ]; then
    echo "SKIP $i $out" >> status.txt; return
  fi
  echo "JOB $i $out" >> status.txt
  rm -f "project/$out.key" "project/$part"
  mkdir -p "$(dirname "project/$out")"
  (cd project && nice -n 19 $CAP "$BLENDER" -b --factory-startup -t "$THREADS" -P ../tools/blender_render.py \\
      -- "$4" "$5" "$part" "$6" "$7" "$8") > "logs/$i.log" 2>&1
  if [ -f "project/$part" ] && mv "project/$part" "project/$out"; then
    echo "$key" > "project/$out.key"; echo "DONE $i $out" >> status.txt
  else
    echo "FAILED $i $out" >> status.txt
  fi
}
"""

POLL = """cd "$HOME/{root}" 2>/dev/null || {{ echo "STATE NOFOLDER"; exit 0; }}
cat status.txt 2>/dev/null
i=$(awk '$1=="JOB" {{i=$2}} END {{print i}}' status.txt 2>/dev/null)
[ -n "$i" ] && tail -n 3 "logs/$i.log" 2>/dev/null | tr '\\r' '\\n' | sed 's/^/LOG /'
if [ -f run.pid ] && kill -0 "$(cat run.pid)" 2>/dev/null; then echo "STATE ALIVE"; else echo "STATE GONE"; fi
"""

LAUNCH = """cd "$HOME/{root}" || exit 1
rm -f run.pid status.txt
if command -v tmux >/dev/null 2>&1 && tmux new-session -d -s {session} "sh run.sh > run.log 2>&1"; then :
elif command -v setsid >/dev/null 2>&1; then nohup setsid sh run.sh > run.log 2>&1 < /dev/null &
else nohup sh run.sh > run.log 2>&1 < /dev/null &
fi
n=0; while [ ! -f status.txt ] && [ $n -lt 50 ]; do sleep 0.2; n=$((n+1)); done
if [ -f status.txt ]; then echo STARTED; else echo NOSTART; cat run.log; fi
"""


def host_config(value) -> dict:
    """project.json "render_host" as a dict with at least "host"."""
    if isinstance(value, str):
        value = {"host": value}
    if not isinstance(value, dict) or not isinstance(value.get("host"), str) or not value["host"].strip():
        raise SystemExit('project.json key render_host must be an SSH host name such as "workbox", or an object '
                         f'such as {{"host": "workbox", "threads": 8}}, got {value!r}.')
    unknown = set(value) - HOST_KEYS
    if unknown:
        raise SystemExit(f"project.json render_host has unknown keys {sorted(unknown)}; known: {sorted(HOST_KEYS)}.")
    if value["host"].startswith("-") or any(c.isspace() for c in value["host"]):
        raise SystemExit(f"project.json render_host {value['host']!r} is not a host name.")
    for key in ("threads", "memory_gb"):
        if key in value and (not isinstance(value[key], int) or isinstance(value[key], bool) or value[key] < 1):
            raise SystemExit(f"project.json render_host.{key} must be a whole number of at least 1, got {value[key]!r}.")
    return value


def remote_root(project_dir: Path) -> str:
    """The project's folder on the host, relative to the home folder: clset-render/<name>-<id of the local path>."""
    path = Path(project_dir).resolve()
    name = re.sub(r"[^A-Za-z0-9_-]+", "-", path.name).strip("-")[:40] or "project"
    return f"{REMOTE_ROOT}/{name}-{hashlib.sha1(str(path).encode()).hexdigest()[:8]}"


def inside(project_dir: Path, path: Path, what: str) -> str:
    """`path` relative to the project (posix), or a clear stop: only files inside the project are copied."""
    full, base = Path(path).resolve(), Path(project_dir).resolve()
    if base not in full.parents:
        raise SystemExit(f"Rendering on another computer copies only files inside the project, and the {what} "
                         f"{path} is outside it. Move it into the project (e.g. renders/ or art/) and try again.")
    return full.relative_to(base).as_posix()


def camera_images(camera: Path) -> list:
    cam = json.loads(camera.read_text(encoding="utf-8"))
    specs = [camera_world.ground_spec(cam, camera), camera_world.world_spec(cam, camera)]
    return [Path(s["image"]) for s in specs if s and s.get("image")]


def job_files(project_dir: Path, job: dict, scene_textures: dict) -> list:
    """Every project file (relative path) the remote Blender reads for this job."""
    scene = Path(job["scene"])
    if scene not in scene_textures:
        names = json.loads(scene.read_text(encoding="utf-8"))["textures"]
        scene_textures[scene] = [scene.parent / "textures" / n for n in names]
    files = [(scene, "scene"), (job["camera"], "camera file")]
    files += [(t, "texture") for t in scene_textures[scene]]
    files += [(p, "ground or world picture") for p in camera_images(Path(job["camera"]))]
    return [inside(project_dir, p, what) for p, what in files]


def job_key(project_dir: Path, files: list, args: list) -> str:
    """Changes when any input, the tools or the picture settings change."""
    digest = hashlib.sha256(json.dumps(args).encode())
    for rel in sorted(files):
        digest.update(rel.encode() + b"\0" + (Path(project_dir) / rel).read_bytes())
    for name in REMOTE_TOOLS:
        digest.update((TOOLS_DIR / name).read_bytes())
    return digest.hexdigest()[:32]


def run_script(blender: str, threads: int, cap: str, lines: list) -> str:
    head = f"BLENDER={shlex.quote(blender)}\nTHREADS={threads}\nCAP={shlex.quote(cap)}\n"
    return RUN_HEAD + head + "".join(lines) + "rm -f run.pid\necho FINISHED >> status.txt\n"


def job_line(index: int, out: str, key: str, scene: str, camera: str, width: int, height: int, samples: int) -> str:
    return shlex.join(["job", str(index), out, key, scene, camera, str(width), str(height), str(samples)]) + "\n"


def probe_device(stdout: str, stderr: str) -> str:
    """The last RENDER_DEVICE line of the probe. Its exit code is not trusted (a GPU that fails its test can leave
    Blender quitting with 1 after a correct fall back to the CPU); no such line at all means the probe failed."""
    found = re.findall(r"^RENDER_DEVICE (\w+)", stdout, re.M)
    if not found:
        raise SystemExit("Blender did not report a render device:\n" + stdout[-3000:] + stderr[-3000:])
    return found[-1]


def parse_probe(text: str) -> dict:
    info = {"candidates": []}
    for line in text.splitlines():
        word, _, rest = line.partition(" ")
        if word == "CANDIDATE":
            version, _, path = rest.partition("|")
            numbers = tuple(int(n) for n in re.findall(r"\d+", version)[:2])
            info["candidates"].append((numbers, version, path))
        elif word in ("RSYNC", "TMUX", "NPROC", "MEMKB", "AVAILKB", "FREEKB", "SCOPE", "LINGER"):
            info[word.lower()] = rest.strip()
    return info


def pick_blender(host: str, info: dict, wanted: str | None) -> str:
    found = info["candidates"]
    if wanted:
        found = [c for c in found if c[2] == wanted]
        if not found:
            raise SystemExit(f"Blender {wanted} (project.json render_host.blender) is not there on {host}. Ask the "
                             "user where Blender is on that computer; do not install it without their yes.")
    if not found:
        raise SystemExit(f"{host} has no Blender (looked for `blender` on the PATH, /snap/bin, /opt/blender*, "
                         "~/blender*). Tell the user; Blender 4.0 or newer must be installed there by them or with "
                         'their yes, or name its path in project.json render_host {"blender": ...}.')
    good = [c for c in found if c[0] >= MIN_BLENDER]
    if not good:
        versions = ", ".join(f"{v or 'unknown version'} at {p}" for _, v, p in found)
        raise SystemExit(f"Blender on {host} is too old ({versions}); 4.0 or newer is needed. Tell the user; do not "
                         "install anything there without their yes.")
    return max(good)[2]


def memory_cap(host: str, info: dict, config: dict) -> str:
    """A systemd scope with MemoryMax when the host allows one and keeps it after logout (linger); else none.
    Default: half the RAM, but at most three quarters of what is free now (others may be using the computer)."""
    if info.get("scope") != "yes" or info.get("linger") != "yes":
        print(f"Note: no memory cap on {host} (systemd user scopes with linger are not available there); "
              "the render runs with the lowest priority and a fixed number of threads.")
        return ""
    total, free = int(info.get("memkb") or 0), int(info.get("availkb") or info.get("memkb") or 0)
    gb = config.get("memory_gb") or max(1, int(min(total * 0.5, free * 0.75) / 2**20))
    return f"systemd-run --user --scope -q -p MemoryMax={gb}G"


class Host:
    """One SSH host, reached through a shared connection (one login for many short calls)."""

    def __init__(self, host: str):
        self.host = host
        self.control = tempfile.mkdtemp(prefix="clset-ssh-")
        self.options = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=15", "-o", "ControlMaster=auto",
                        "-o", f"ControlPath={self.control}/%C", "-o", "ControlPersist=120"]

    def __enter__(self) -> "Host":
        return self

    def __exit__(self, *exc) -> None:
        subprocess.run(["ssh", *self.options, "-O", "exit", self.host], capture_output=True)
        shutil.rmtree(self.control, ignore_errors=True)

    def sh(self, script: str, check: bool = True) -> subprocess.CompletedProcess:
        """Run a POSIX sh script on the host (sent on stdin, so no quoting through the remote login shell)."""
        done = subprocess.run(["ssh", *self.options, self.host, "sh -s"], input=script, capture_output=True,
                              text=True)
        if check and done.returncode == 255:
            raise SystemExit(f"Cannot reach {self.host} over SSH: {done.stderr.strip()}\nCheck with the user that "
                             f"`ssh {self.host}` works in a terminal without a password prompt (their key, VPN).")
        if check and done.returncode != 0:
            raise SystemExit(f"A command on {self.host} failed:\n{done.stdout}{done.stderr}")
        return done

    def rsync(self, files: list, source: str, target: str) -> None:
        """Copy the listed relative paths from source to target (one of them HOST:path), keeping times."""
        ssh = shlex.join(["ssh", *self.options])
        done = subprocess.run(["rsync", "-a", "--files-from=-", "-e", ssh, source, target],
                              input="\n".join(files) + "\n", capture_output=True, text=True)
        if done.returncode != 0:
            raise SystemExit(f"Copying files with rsync ({source} -> {target}) failed:\n{done.stderr.strip()}")


def check_host(conn: Host, config: dict, preset: str) -> dict:
    if not shutil.which("rsync") or not shutil.which("ssh"):
        raise SystemExit("Rendering on another computer needs ssh and rsync on this computer; one is missing. "
                         "Tell the user (installing it is their decision), or render here with --local.")
    info = parse_probe(conn.sh(f"BLENDER_WANTED={shlex.quote(config.get('blender') or '')}\n" + PROBE).stdout)
    info["blender"] = pick_blender(conn.host, info, config.get("blender"))
    if not info.get("rsync"):
        raise SystemExit(f"{conn.host} has no rsync. Tell the user; do not install it there without their yes.")
    free_gb = int(info.get("freekb") or 0) / 2**20
    if preset == "final" and free_gb < MIN_FREE_GB:
        raise SystemExit(f"Only {free_gb:.1f} GB are free in the home folder on {conn.host}; a final render needs at "
                         f"least {MIN_FREE_GB} GB. Tell the user.")
    return info


def poll_once(conn: Host, root: str) -> dict | None:
    done = conn.sh(POLL.format(root=root), check=False)
    if done.returncode != 0:
        return None
    status = {"lines": [], "log": [], "state": None}
    for line in done.stdout.splitlines():
        if line.startswith("STATE "):
            status["state"] = line[6:]
        elif line.startswith("LOG "):
            status["log"].append(line[4:])
        elif line.strip():
            status["lines"].append(line)
    return status


def results(lines: list) -> dict:
    """{"done": [out], "failed": [out], "current": out | None, "finished": bool} from status.txt."""
    found = {"done": [], "failed": [], "current": None, "finished": False}
    for line in lines:
        parts = line.split(" ", 2)
        if parts[0] in ("DONE", "SKIP"):
            found["done"].append(parts[2])
        elif parts[0] == "FAILED":
            found["failed"].append(parts[2])
        elif parts[0] == "JOB":
            found["current"] = parts[2]
        elif parts[0] == "FINISHED":
            found["finished"] = True
    return found


def progress_line(host: str, total: int, found: dict, log: list) -> str:
    finished = len(found["done"]) + len(found["failed"])
    text = f"{host}: {finished}/{total} pictures finished"
    if found["current"] and not found["finished"]:
        text += f", rendering {Path(found['current']).name}"
        for line in reversed(log):
            sample = re.search(r"Sample (\d+)/(\d+)", line)
            if sample:
                left = re.search(r"Remaining:([\d:.]+)", line)
                text += f" (sample {sample[1]}/{sample[2]}" + (f", {left[1].split('.')[0]} left)" if left else ")")
                break
    return text


def wait(conn: Host, root: str, total: int) -> dict:
    """Poll until the run on the host ends; returns its results."""
    lost, last, quiet = 0, None, 0
    while True:
        status = poll_once(conn, root)
        if status is None:
            lost += 1
            print(f"Lost the connection to {conn.host} ({lost}/{MAX_LOST_POLLS}); the render keeps running there.")
            if lost >= MAX_LOST_POLLS:
                raise SystemExit(f"No connection to {conn.host}. The render keeps running there; run the same "
                                 "render.py command again later to collect the pictures.")
            time.sleep(POLL_SECONDS)
            continue
        lost = 0
        found = results(status["lines"])
        line = progress_line(conn.host, total, found, status["log"])
        step = (len(found["done"]), len(found["failed"]), found["current"])   # a picture started or ended
        quiet += 1
        if step != last or quiet >= QUIET_POLLS:      # the sample count alone changes every poll: not every line
            print(time.strftime("[%H:%M] ") + line, flush=True)
            last, quiet = step, 0
        if status["state"] != "ALIVE":
            return found
        time.sleep(POLL_SECONDS)


def render(project_dir: Path, config: dict, jobs: list, preset: str, samples_for, estimate, wait_for_end: bool = True) -> tuple:
    """Render `jobs` (dicts: camera, out, scene, width, height) on the host. Returns (finished outs, failed outs) as
    local paths; with wait_for_end False, returns ([], []) once the run has started."""
    host, root = config["host"], remote_root(project_dir)
    scene_textures = {}
    for job in jobs:
        job["files"] = job_files(project_dir, job, scene_textures)
        job["rel_out"] = inside(project_dir, job["out"], "output picture")
    with Host(host) as conn:
        info = check_host(conn, config, preset)
        status = poll_once(conn, root)
        if status and status["state"] == "ALIVE":
            print(f"A render started earlier is still running on {host}; waiting for it to end first.")
            wait(conn, root, sum(1 for line in status["lines"] if line.split(" ")[0] in ("JOB", "SKIP")) or 1)
        conn.sh(f'mkdir -p "$HOME/{root}/tools" "$HOME/{root}/project"')
        conn.rsync(list(REMOTE_TOOLS), f"{TOOLS_DIR}/", f"{host}:{root}/tools/")
        conn.rsync(sorted({f for job in jobs for f in job["files"]}), f"{Path(project_dir).resolve()}/",
                   f"{host}:{root}/project/")
        device = "CPU"
        if preset == "final":
            probe = conn.sh(f'cd "$HOME/{root}/project" && nice -n 19 {shlex.quote(info["blender"])} -b '
                            "--factory-startup -P ../tools/blender_render.py -- --probe", check=False)
            device = probe_device(probe.stdout, probe.stderr)
        threads = config.get("threads") or max(1, int(info.get("nproc") or 2) // 2)
        lines = []
        for index, job in enumerate(jobs, 1):
            samples = samples_for(preset, device)
            args = [job["width"], job["height"], samples]
            key = job_key(project_dir, job["files"], [job["files"][:2], *args])
            lines.append(job_line(index, job["rel_out"], key, job["files"][0], job["files"][1], *args))
            if preset == "final":
                print(f"{Path(job['out']).name}: {estimate((job['width'], job['height']), samples, device)}")
        script = run_script(info["blender"], threads, memory_cap(host, info, config), lines)
        with tempfile.TemporaryDirectory(prefix="clset-run-") as temp:
            (Path(temp) / "run.sh").write_text(script, encoding="utf-8")
            conn.rsync(["run.sh"], f"{temp}/", f"{host}:{root}/")
        session = "clset-" + root.rsplit("/", 1)[-1]
        started = conn.sh(LAUNCH.format(root=root, session=session)).stdout
        if "STARTED" not in started:
            raise SystemExit(f"The render did not start on {host}:\n{started}")
        print(f"Rendering {len(jobs)} picture(s) on {host} with {threads} threads, {device}, nice 19 "
              f"(folder ~/{root}; it keeps running if this connection drops).", flush=True)
        if not wait_for_end:
            print("Not waiting: run the same render.py command again later to collect the pictures.")
            return [], []
        found = wait(conn, root, len(jobs))
        done = [job for job in jobs if job["rel_out"] in found["done"]]
        if done:
            conn.rsync([job["rel_out"] for job in done], f"{host}:{root}/project/", f"{Path(project_dir).resolve()}/")
        failed = [job for job in jobs if job not in done]
        for index, job in enumerate(jobs, 1):
            if job in failed:
                tail = conn.sh(f'tail -n 25 "$HOME/{root}/logs/{index}.log" 2>/dev/null', check=False).stdout
                print(f"{Path(job['out']).name} failed on {host}. End of its Blender log:\n{tail}")
    return [job["out"] for job in done], [job["out"] for job in failed]


def cleanup(project_dir: Path, config: dict) -> None:
    """Delete the project's folder on the host (only after the user's OK)."""
    root = remote_root(project_dir)
    with Host(config["host"]) as conn:
        status = poll_once(conn, root)
        if status and status["state"] == "ALIVE":
            raise SystemExit(f"A render is still running in ~/{root} on {conn.host}; wait for it, then clean up.")
        conn.sh(f'rm -rf -- "$HOME/{root}"')
    print(f"Deleted ~/{root} on {config['host']}.")
