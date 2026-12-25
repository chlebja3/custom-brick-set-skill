# Setup (Phase 0): what gets installed, and how to ask

Read this at the start of a new computer. Everything is installed **inside one folder the user chooses**
(`ROOT`, default `CustomBrickSets` in their home folder, the same on Windows, macOS and Linux). Nothing goes into
system folders, nothing needs administrator rights, nothing is added to PATH. Removing the folder (or running
`uninstall.py`) removes everything.

## What gets installed

Run `python3 SKILL_DIR/tools/setup.py plan --root DIR` (on Windows `python`) for the exact list. The steps, in order:

| step id    | what                                                         | size (about) | goes to                 |
|------------|--------------------------------------------------------------|--------------|-------------------------|
| `uv`       | uv, a small program that installs Python (from github.com/astral-sh/uv) | 25 MB  | `ROOT/tools/uv`         |
| `python`   | Python 3.12 for these tools only (the user's own Python is not touched) | 60 MB  | `ROOT/tools/python`     |
| `venv`     | the packages the tools need (numpy, pillow, scipy, ...)      | 300 MB       | `ROOT/tools/venv`       |
| `blender`  | Blender 4.5 LTS, portable copy (download.blender.org)        | 400 MB       | `ROOT/tools/blender`    |
| `ldraw`    | the LDraw parts library (library.ldraw.org), about 100 MB download | 650 MB on disk | `ROOT/tools/ldraw`      |
| `settings` | one small file telling the tools where everything is         | under 1 MB   | `ROOT/tools/settings.json` |

In total about 1.5 GB while installing, and a little less afterwards (downloaded archives are deleted after each
step). Add the parts catalog later (about 2 MB, Phase 0 step 5). Projects, renders and print files come on top:
plan for several GB of free space for final renders and 600 dpi print files.

Every step is recorded in `ROOT/tools/installed.json`; that file is what the uninstaller reads.

## What Claude says before installing (the consent script)

Check first: `python3 SKILL_DIR/tools/setup.py check` (add `--root DIR` if known) prints the operating system, Python
version, free disk space, the graphics card kind, and any Blender already installed. Then say, in your own plain words,
something like this, and wait for a clear yes:

> "To make renders and instructions I need a few free programs on your computer: Blender (the 3D program, about
> 400 MB), the LDraw parts library (about 100 MB to download, 650 MB on disk), and Python with some packages (about 400 MB). Together about
> 1.5 GB on disk. I'd put them all in one folder, `~/CustomBrickSets`, and nothing outside it. You can delete that folder any time,
> and I can remove everything for you with one command. Is that folder OK, or would you like another place? Shall I
> go ahead?"

Rules:
- Always name **what, how big, and where**. Ask where; do not assume the default is fine on a small disk.
- Install one step at a time (`setup.py install --root DIR --step uv`, then `python`, `venv`, `blender`, `ldraw`,
  `settings`) and report each result in one line. Stop on the first error and explain it in plain words.
- If the user says no to some part, do not install it; say what then does not work (without Blender there are no
  photo-style renders, only the quick instruction-style pictures).
- Never use `sudo`, never install into system folders, never change the user's own Python.

## Reusing a Blender that is already there

`check` and `plan` look for Blender on PATH and in the usual places (macOS `/Applications/Blender.app`, Windows
`C:\Program Files\Blender Foundation\Blender*`, Linux `/usr/bin`, `/snap/bin`, `/opt/blender`). A copy that is
version **4.0 or newer** is reused: the `blender` step disappears from the plan, nothing is downloaded, and the
settings file points at it. Such a Blender is never modified or removed by the uninstaller. Older Blender (below 4.0)
is ignored; install the portable copy next to it instead. (The portable download is 4.5 LTS; the render script also
handles the 4.0 API, and a Blender 4.0.2 from a Linux package manager has rendered a whole set.)

Linux on an ARM processor has no official Blender build: ask the user to install Blender 4.0 or newer from their
package manager (they run the install; you do not install system packages), then run the `settings` step (it finds
that copy). Such a build may render on the CPU only; that is fine, only slower.

On macOS the portable copy is unpacked from the official disk image into `ROOT/tools/blender/Blender.app`.

## Graphics card (GPU) kinds

Detected automatically and stored as `"gpu"` in `settings.json`: `nvidia`, `amd`, `apple`, or `none`.
- `nvidia`, `amd`, `apple`: renders use the card (Blender's OPTIX, CUDA, HIP or METAL back ends).
- `none`: the processor (CPU) renders. Final renders take much longer (hours instead of minutes) but give the same
  picture. Tell the user the estimate that `render.py` prints; nothing to configure.

`render.py --preset final` asks Blender which device really renders, so the label in `settings.json` can be wrong
and the render still does the right thing. If Blender does not see the GPU (the message says `Rendering ... on CPU`
although the computer has a card):
1. NVIDIA: the graphics driver must be installed and recent (`nvidia-smi` must work in a terminal). Ask the user to
   update the driver from the card maker's site, then retry.
2. AMD on Linux needs the ROCm/HIP packages; on Windows a current Adrenalin driver. Many AMD cards are simply not
   supported by Blender.
3. Intel or very old cards: not supported; use the CPU.
4. Do not spend long on it. The CPU result is identical; offer to run the final render overnight instead.

## Uninstalling

Tell the user how, offer it, never run `--yes` on your own:
- `python3 SKILL_DIR/tools/uninstall.py --root DIR` (on Windows `python`) is a dry run that lists what would be
  removed. Run it with the computer's own Python, as for `setup.py`, never with `PY`: the venv is one of the things
  it deletes. It also removes what the tools made in `ROOT/tools` (the parts catalog cache, a saved Rebrickable key,
  uv's cache).
- `... --yes` really removes it. Projects (`ROOT/projects`) are kept unless `--include-projects` is added; say
  clearly that this deletes their set.
- It refuses to touch anything outside the install folder, and never touches a Blender it did not install.
