# Rendering (Phase 5): pictures of the model

Pictures come from Blender, driven by two tools: `ldraw_scene.py` turns `model/set.mpd` into a scene file, and
`render.py` renders it with a **camera file** you write. You do not run `blender_render.py` yourself; `render.py` calls
it. Everything is plain text in `PROJECT/renders/`.

```
PY SKILL_DIR/tools/render.py PROJECT renders/cam_front.json --preset draft
PY SKILL_DIR/tools/render.py PROJECT renders/cam_front.json --preset final --size 2400x1600 [--out renders/box_front.png]
```

The scene is rebuilt automatically when `set.mpd` is newer. Without `--out`, the file is
`renders/<camera file name>-<preset>.png`. `ldraw_scene.py PROJECT` alone is only needed for options such as `--hide`
or `--fine` (smoother curves, used for close-ups).

## Camera file fields

A JSON file; all lengths are LDU (1 LDU = 0.4 mm), `y` points down (see `modeling.md`).

| field        | meaning |
|--------------|---------|
| `eye`        | `[x, y, z]` where the camera is. Required. |
| `at`         | `[x, y, z]` the point it looks at. Required. |
| `fov`        | horizontal field of view in degrees. Required. |
| `sun_from`   | `[x, y, z]` where the sun is (direction of the main light). Required. |
| `sun`        | sun strength (default 3.0), warm white. |
| `areas`      | extra lights: a list of `[energy, dx, dy, dz, size]`, each placed relative to `at`. Left out, one small strong fill light sits beside the camera, away from the sun (the product-shot light for box pictures); `[]` for none. |
| `sky`        | brightness of the bluish-white sky light (default 0.5). Raise for a flatter look. |
| `exposure`   | overall brightness in stops (default 0). For box pictures as bright as possible without blowing out: about -0.4 for a model with many white bricks, checked with `review.py look` (under 1% blown out); see `box-art.md`. |
| `look`       | contrast curve, e.g. `"Medium High Contrast"` (default none; box pictures need none). |
| `view`       | colour transform `"standard"` (default, keeps the plastic colours), `"agx"` or `"filmic"` (softer highlights). |
| `rim`        | strength of a soft back light behind the model, opposite the camera (default 0; about 300 for the dark display looks, none for bright box pictures). It lights the edges and separates the model from the background. More than about 600 blows out light bricks. |
| `shift`      | `[x, y]` lens shift, as a fraction of the picture width. Keeps vertical lines straight. |
| `roll`       | tilt of the camera in degrees (default 0). |
| `fstop`      | optional depth of field (for example 4 gives a blurred background); focus is on `at`. |
| `floor`      | `true` adds an invisible floor that catches shadows (use with a transparent background). |
| `ground`     | a **visible** ground under the model, out to the edges of the picture, catching the model's shadows (see below). Replaces `floor`. |
| `world`      | a distant backdrop far behind the model: a picture (`art/world.png`) or a sky gradient (see below). |
| `background` | `"studio"` (a soft bluish-white sky, default) or `"transparent"`. |
| `hide`       | list of sub-build names to leave out of this picture. |
| `track`      | list of part-name prefixes; their picture position is printed as `PX key x y`, for placing labels. |
| `bevel`      | `true` (default) rounds the edges a little, as real plastic has. |
| `round`      | part files to soften further. |
| `size`       | optional `[width, height]` for a final render when `--size` is not given (default 1920 x 1080). |

The park example's camera files are in `SKILL_DIR/../../examples/park/renders/cam_*.json` (hero, back,
play close-ups, figures, left and right). A small example for the park set (looking at the bench from the front, a little above):

```json
{"eye": [160, -150, -420], "at": [0, -20, 0], "fov": 28, "sun_from": [-300, -500, -400],
 "background": "studio", "size": [2400, 1600]}
```

## One picture: the model, its ground and its world

A box front where the model is cut out and pasted onto a separately painted background looks pasted on: the ground
in the picture and the ground in the background never share a perspective, and there is an edge around the model.
Render the ground and the world **in the same picture**, with the same camera:

```json
{"eye": [160, -150, -1000], "at": [0, -40, 0], "fov": 26, "sun_from": [-300, -500, -400], "fstop": 4,
 "ground": {"image": "art/ground.png", "tile": 80},
 "world": {"image": "art/world.png", "distance": 2500},
 "background": "studio", "size": [2400, 1600]}
```

- **`ground`**: a large flat plane at the height of the lowest brick (the underside of the baseplate), centred
  under `at`. `true` is a plain grey ground; or an object with
  `colour` (`"#a8a49c"` or `[168, 164, 156]`) **or** `image` (a picture of the surface: paving, grass, a wooden
  table top, a floor), `tile` (LDU that one copy of the picture covers; it repeats; leave out to stretch one copy
  over the whole plane), `size` (LDU, default: far enough to reach the world backdrop), `y` (height in LDU, y down;
  default the lowest brick), `rough` (0-1, default 0.75: matte) and `bounce` (default `true`; `false` stops a
  strongly coloured ground, such as a lawn, from tinting faces and white shirts). The model's own shadows fall on
  it. Paint the ground picture yourself in a small script (Pillow: slabs with joints, a lawn with noise, planks) or
  use a photo the user owns; it must look right when seen at a slant, so keep its pattern small (one slab 30-60
  LDU, about the size of a 2 x 2 to 4 x 4 plate).
- **`world`**: an upright picture far behind the model (`distance` LDU behind `at`, default 2500), facing the camera
  and sized to fill the picture; its bottom edge stands on the ground (raise it with `lift`, LDU). `image` (any
  picture: houses across a street, a forest, mountains, a room) **or** `sky` (`["#top", "#bottom"]`, a gradient;
  `true` alone is a deep blue sky, `#1c70d6` to `#a8d6f6`, so white lettering reads on it). `strength` (default 1) brightens or darkens it. **The camera must see the horizon:** a camera
  looking down steeply sees only ground up to the top edge, and render.py stops with a message. For a picture with a
  world, put `eye` lower (a little above the figures' heads) so the horizon sits in the upper third, where the sky
  also leaves room for the texts. It is shown as it is: it casts no
  shadow and lights nothing, so its colours stay vivid. Paint the world picture in the same spirit as the scene
  (Pillow; in the style of a printed studio backdrop), or use a photo the user owns. Never a picture from the
  internet whose rights are unclear.
- **Sharp near, soft far**: with `fstop` (about 4-5.6 for a box front) the focus is on `at`: the model and the ground
  around it are sharp, the world is soft, like a real product photo. Nothing is blurred at the edge of the model,
  because nothing is cut out.
- Images are looked up next to the camera file first, then in the project folder (`art/ground.png` works from
  `renders/cam_hero.json`). `render.py` checks the fields before Blender starts and says plainly what is wrong.
- Without `world`, the sky is the studio colour (or transparent with `"background": "transparent"`: the ground still
  renders, so a painted sky can go behind it later; the horizon then must match, so prefer `world`).
- A **plain studio look** (dark or white background, some looks in `box-art.md`) uses `ground` with a dark or white
  `colour` and no `world`, or `world` with two equal `sky` colours.
- The narrow sides and the back's big picture use the same `ground` and `world` fields with their own cameras.

## Framing for the box front

The defaults below suit the `band` look; each look's **Camera** line in `box-art.md` ("Box looks") overrides them.
The front of a retail box looks like a calm product photo, not a close-up:
- Camera at about **eye height of the minifigures** (a little above the table), looking slightly down at the scene.
  A camera that is too high turns the set into a map; too low hides the path.
- **fov 20-30 degrees**: a long lens, so the model is not distorted. Wider than 35 looks fish-eyed. To fit the model
  with a narrow fov, move `eye` farther away.
- Leave empty space where the **text goes** (header band on top, set name, badges): use `shift` to move the model
  down and to the side instead of tilting the camera. The model may run off the bottom edge.
- **Fit the camera to the free space**: once the side's text blocks are placed, measure the free rectangle (as
  fractions of the picture: 0 0 top left, 1 1 bottom right; below 0 or above 1 lets the model run off that edge)
  and let `PY SKILL_DIR/tools/fit_camera.py PROJECT renders/cam_front.json --rect X0 Y0 X1 Y1` set `fov` and
  `shift` (eye and at stay) so the model's outline fills it. `--only SUB-BUILD ...` or `--x MIN MAX` / `--z MIN MAX`
  (LDU) fit only part of the model (one group of a pose model, below); `--out` writes another camera file.
- Light from the upper left, soft shadow to the lower right; box pictures use the product-shot light of `box-art.md`
  (leave `areas` out: one small fill beside the camera), never extra big soft fills.
- Keep the box's picture proportion in `size` (the front is landscape, e.g. 2400 x 1600).
- Alternate scenes for the back of the box: different angle, closer, one figure group, a built detail.
- Character portraits for badges: low fov (about 15), eye at face height, `shift` to centre the face, a transparent
  background, small `size` (800 x 800). **A portrait shows the figure standing normally**, facing the camera with
  the head straight, arms in the usual pose, holding its accessory if it has one, not in its pose from the scene
  (sitting, turned, reaching, half hidden behind the table). Render the standing figure that `minifig_parts.py
  preview` writes: put `"model": "renders/figures/NAME.ldr"` in the portrait's camera file (render.py then renders
  that file instead of `model/set.mpd`). Use the scene pose only if the user asks for it.

## A pose model for the ends, top and back
The ends and the top show the characters on their own or another moment, not the front's scene again
(`box-art.md`). Build that as a **pose model**: `model/poses.mpd`, a separate MPD made only of the set's own figures
and parts (nothing new to buy), with one **group per picture**, for example A: one figure alone (left end), B: the
others (right end), C: everyone in a row (top).
- Each group is its own sub-build that holds its parts **directly** (copy the figure's part lines into it rather than
  referencing a figure sub-build): `hide` and `fit_camera.py --only` work on the sub-build that holds the parts.
- Stand every group on the same height (feet at y 0, or set `ground.y`) and put the groups **1500 LDU or more apart
  along x**; turn the figures inside a group rather than looking along the row of groups.
- One camera per group with `"model": "model/poses.mpd"`, `at` on its group and `"hide": [the other groups]`, so
  nothing else shows or casts a shadow. `ground` is centred under `at` and `world` stands behind `at`, so the
  group's ground and backdrop follow it wherever it stands; use the same `ground` and `world` as the front.
- Fit each camera to its panel's free space with `fit_camera.py ... --only GROUP`.

## Close-ups of play features
Each close-up shows **one** clear subject or moment (a figure at the counter, a door that opens, the car) with
nothing in front of it: no wall, plant or other figure between the camera and the subject. Render it at the
**panel's own proportion** (`size`) so nothing important is cropped when it goes into the frame. A vehicle or a
product is shot like a product photo: three-quarter view at its own height (eye just above its roof), a long lens
(fov 20-30). Keep the background gently soft (`fstop` 2.8-4) but recognisable. If a part of the set stands in the
way, move the camera or `hide` that sub-build for this picture only.

## Draft versus final

| preset  | pixels                 | quality                | when |
|---------|------------------------|------------------------|------|
| `draft` | 960 px wide            | 32 samples, rough, noisy | composition, colours, every new camera. A few seconds to a minute. |
| `final` | `--size` (or `size` in the camera file, default 1920 x 1080) | 512 samples on a GPU, 256 on a CPU | only after the user said "yes" to the draft |

**Approve the look, not only the angle, before any final.** A camera angle approved on a grey draft says nothing
about light. Before the first final of a picture:
1. Render the draft with its `ground` and `world` and lay the box's texts and colour blocks over it (the look from
   `box-art.md`); for a look that pastes a transparent model onto a plain background, paste it (with its alpha)
   onto that background, at least onto its colour.
2. Check the highlights: the share of clipped pixels (any channel at 255 on the model) should be near zero; lower
   `exposure` or `sun` if white parts or shiny tops burn out.
3. Publish it in the studio (a Choice when there are variants of light or brightness) and get a yes on light,
   brightness and colours. Then run the finals.
Never show test renders on a background that will not be used (a grey or checkered test background looks wrong and
misleads the user's judgement).

Finals print an honest estimate first (very rough). Typical: a GPU takes a few minutes per picture; a CPU takes tens of
minutes to hours for a big picture. Tell the user the estimate and offer to run overnight. Before a final the tool
checks that at least 2 GB are free next to the output. Several cameras in one command render one after another;
never start two `render.py` runs at once. A slow laptop: offer a remote host (below). On Linux `render.py` applies a memory
cap by itself. Print resolution: a box front of 260 x 190 mm at 300 dpi needs about 3100 x 2300 pixels, so choose
`--size` from the real panel size plus bleed.

## Layers for compositing: model and environment

Prefer one picture with `ground` and `world` (above). When a layer really is needed (a figure cut-out, a play
close-up on white, a model on a plain band), render **pieces separately** and let the compositing scripts
(`box-art.md`) layer them:
- **Model layer**: `"background": "transparent"`, usually with `"floor": true` so the shadow on the ground is kept.
- **Environment layer**: the same camera with `"hide": ["figure sub-builds"]`, or a second camera file that hides the
  model and keeps only the park, when the user wants the scenery on its own.
- Keep the **same camera file** (copy it, change only `hide` and `background`) so the layers line up.
- Name layers clearly: `renders/front_model.png`, `renders/front_env.png`.
Transparent PNGs are large; keep the originals.

## Checks before showing

- Does it match the model (right colours, nothing floating)? Every figure, pet and main item the picture is for
  visible?
- Is the brightest part clipped (blown out)? Lower `exposure` or `sun`.
- **Green (or other tinted) skin and white parts.** Light bounces off a large coloured surface: a green baseplate or
  lawn turns yellow faces and white shirts greenish. For a portrait, `hide` the plate or move the camera so the
  figure is lit mostly by the sky; raise `sky` and the area lights so the bounce counts for less. Scenery you add in
  Blender yourself (a lawn plane, trees) must not bounce light: set `visible_diffuse = False` on those objects.
- **Coloured reflections on dark parts.** Black and dark grey parts are glossy and mirror what is around them; trees
  behind a black part can make it look green. On added scenery set `visible_glossy = False` for the model layer (keep
  it for the environment layer), or move the scenery out of the reflection.
- **Feet in the ground.** Figures and parts must stand *on* the surface, not sink into it (a few LDU is enough to
  look wrong in a low close-up). `build_check.py PROJECT` lists legs inside a plate as an overlap; for a ground added
  outside the model, look at a low draft close-up of the feet and move the ground or the figure until they touch.
- **Black sheets.** A transparent render (RGBA) pasted onto another picture without using its alpha turns the
  transparent parts black: comparison sheets and composites must paste with the alpha as the mask (in Pillow
  `sheet.paste(im, box, im)` or `Image.alpha_composite`). Drawn textures for figures have the same trap; see
  `minifigs.md`.
- Do not show a final to the user when the draft was not approved.

## Rendering on another computer (optional)

Final renders on a laptop CPU can take hours, and a weak laptop struggles even with drafts. **Offer** a remote host
when the laptop is slow (a draft takes minutes, the fan screams, the user says so) or many finals are coming (box
front, back scenes, portraits, end panels). Only offer; most users render locally. The host must be the user's
**own** stronger computer (a workstation, a home server, a machine at work they may use).
- **The user names and approves it.** Ask whether they have such a computer, whether `ssh HOST` already works for
  them (access is their job: an account, a key, a VPN), and which host name to use. Never ask for a password, and do
  not connect, not even to look around, before their yes. A host in their SSH config is not an invitation. Record the
  yes in `STATUS.md` "Permissions" (host, their words, date): it stands for this project, so in a later
  conversation say once "I'm rendering on HOST as you allowed on DATE" instead of asking again.
- **Turn it on** in `project.json`: `"render_host": "HOST"` (the SSH host alias), or with details
  `{"host": "HOST", "threads": 8, "memory_gb": 16, "blender": "/opt/blender-4.2/blender"}`. From then on the same
  `render.py` commands render there; `--local` renders on the laptop anyway.
- **What render.py does**: it copies only what Blender needs (the scene JSON, its textures, the camera files, their
  ground and world pictures and three tools; never `photos/` or anything else) with rsync to `~/clset-render/` on
  the host, starts Blender there detached (tmux, else nohup), so a dropped connection or a sleeping laptop does not
  stop it, with `nice 19`, half the cores (`threads`) and a memory cap when the host allows one (half its RAM, at most
  3/4 of what is free, or `memory_gb`), prints a progress line while it waits, copies the pictures back into `PROJECT/renders/` and
  **publishes them in the studio** like local renders: show them there, never open files on the user's desktop.
- **Batches**: give several cameras in one command; they render one after another in one remote run:
  ```
  PY SKILL_DIR/tools/render.py PROJECT renders/cam_front.json renders/cam_back.json renders/cam_left.json --preset final
  ```
  A picture whose inputs and settings did not change since it was rendered there is not rendered again, so the same
  command again **resumes** an interrupted batch (and only collects pictures already done). For an overnight batch
  add `--no-wait` and run the same command in the morning; if the connection drops while waiting, the render keeps
  going and the same command later collects it.
- **When something is missing** (the host is unreachable, has no Blender, an older Blender than 4.0, no rsync),
  `render.py` stops and says what. Tell the user; never install anything on that computer (Blender, packages,
  system updates) without their yes, and system packages need their own `sudo`. A Blender 4.0.2 from the Linux
  package manager on an ARM computer rendered a whole set, on the CPU only (its GPU path failed): the picture is the
  same, finals then use CPU samples (256). No secrets go to the host, and none are stored in `project.json`.
- **Shared computers**: others may be using it. Keep `threads` modest (the default is half the cores), check with
  the user before raising it, and run one batch at a time.
- **Clean up at the end** (after the last finals, when the project is done): ask the user, and only after their OK
  delete the project's folder on the host with `PY SKILL_DIR/tools/render.py PROJECT --cleanup-remote`. Then remove
  `render_host` from `project.json` if they will not render there again.
