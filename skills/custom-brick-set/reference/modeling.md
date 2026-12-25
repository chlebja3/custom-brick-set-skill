# Modeling (Phase 3): writing the set as an LDraw file

You write the model as text. The user never sees this file; they see pictures of it. The model lives in
`PROJECT/model/set.mpd`. Everything below uses the invented "park" set (a bench, a tree, a cat, two figures on a path).

## LDraw in five minutes

- **Units.** One LDU = 0.4 mm. A stud-to-stud step is **20 LDU** (8 mm). A brick is **24 LDU** tall (9.6 mm), a plate
  is **8 LDU** tall (3.2 mm); three plates equal one brick. A stud sticks up 4 LDU.
- **Axes.** `y` points **down**, so going up means a smaller (negative) `y`. The ground of the park is `y = 0`.
  The origin of a brick or plate is the **top face of its body** (the studs stick up above it) and the body extends
  downwards: 8 LDU for a plate, 24 for a brick. So a plate lying on the ground has `y = -8`, and a brick placed on
  top of it has `y = -8 - 24 = -32`. Rule: new origin = origin of the part below minus the new part's own height.
- **A line that places a part:** `1 COLOUR x y z a b c d e f g h i PART.dat`. `x y z` is the position in LDU; the nine
  numbers `a..i` are a 3x3 rotation matrix. The "do nothing" matrix is `1 0 0  0 1 0  0 0 1`. A quarter turn
  around the vertical axis is `0 0 -1  0 1 0  1 0 0` (or its mirror `0 0 1  0 1 0  -1 0 0`).
- **Colours** are numbers. Common ones: 0 black, 1 blue, 2 green, 4 red, 14 yellow (minifig skin), 15 white, 25 orange,
  70 reddish brown, 71 light bluish grey, 72 dark bluish grey, 19 tan, 28 dark tan, 320 dark red (check the
  library's `LDConfig.ldr` when in doubt). **16** means "take the colour of the parent" (useful in sub-builds that
  get coloured where they are placed). Use plain numbers; never invent one.
- **Comments** start with `0 `. A part's title is on the first line of its `.dat` file.

## Part sizes: measure them, never type them

A model script needs each part's footprint and height. Do not write a table of sizes by hand (a slope's origin is
not the middle of its footprint, some slopes have their origin at the bottom, a seat's backrest rises 40 LDU above
its origin): ask the library.

```
PY SKILL_DIR/tools/part_size.py PROJECT 3001 3039 4079 85984
3001         4 x 2 studs, 24 LDU tall (origin at its top, 24 below), studs on top   Brick  2 x  4
3039         2 x 2 studs, 24 LDU tall (origin at its top, 24 below), footprint middle at x 0, z -10 from the origin, ...
4079         2 x 2 studs, 48 LDU tall (40 above the origin, 8 below), footprint middle at x 0, z 2.5 from the origin ...
85984        2 x 1 studs, 15.6 LDU tall (15.6 above the origin, 0 below)   Slope Brick 31  1 x  2 x  0.667
```

Studs are along x, then along z, in the part's own frame (swap them for a part turned a quarter). The height leaves
the studs on top out (a brick is 24, a plate or a tile 8). To rest a part's bottom at height `h` above the ground,
place its origin at `y = -(h + below)`, and at `x, z` = the footprint's middle minus `centre`. A generator script
can use it directly: `--json` prints `{part: {"studs", "ldu", "height", "below", "above", "centre", ...}}`, or in
Python `sys.path.insert(0, str(SKILL_DIR / "tools"))` (`SKILL_DIR` from the environment, as in `box-art.md`, "Writing a
per-project compositing script"), `from legoset.sizes import size`, `size(library, "3001")`.

## MPD: one file, several models

An MPD file holds several models, each starting with `0 FILE name.ldr`. The **first** one is the main model; the
others are **sub-builds** that the main model places like parts:

```
0 FILE park.ldr
0 Park set
1 71  0 0 0   1 0 0 0 1 0 0 0 1   path.ldr             <- a sub-build, placed like a part
0 STEP
1 70 -60 -8 40   1 0 0 0 1 0 0 0 1   bench.ldr
0 STEP
1 0   0 -8 -80   1 0 0 0 1 0 0 0 1   cat.ldr
0 STEP
0 FILE path.ldr
1 2   0 0 0   1 0 0 0 1 0 0 0 1   3811.dat       <- the 32x32 base plate
0 FILE bench.ldr
1 70  0 0 0   1 0 0 0 1 0 0 0 1   3029.dat       <- 4x12 plate
0 STEP
...
0 NOFILE
```

The `<-` notes are only for you; they must not be written into the real file. Positions here are only illustrative.

- **`0 STEP`** ends a step. Each step becomes (part of) one page of the instruction booklet; see
  `instructions.md` for how many parts per step. Without STEP lines, a whole model is one step.
- **Sub-builds** (a figure, the bench, the tree) are built on their own pages and then placed as one unit. Use them for
  anything of more than about 6 parts and for every figure. A sub-build can contain its own STEP lines.
- **Figures** are the ones the user chose in Phase 2 (`model/figures.json`, `minifigs.md` "Into the model": copy the
  lines `preview` writes to `renders/figures/NAME.ldr`, the held item and its top included). Never
  place a figure the user has not chosen, not even as a placeholder; without a choice, go back to Phase 2 first.
  A figure's `props` (things of the person that stand in the scene instead of being held: the mug on the desk, the
  guitar on its stand) go where their `where` says, in the user's words; each stands on something (a tile under a
  part with no stud holes, see below).
- Parts that are not in the LDraw library can live in the project (`model/parts/NAME.dat`, e.g. the custom printed
  heads from `minifig_textures.py`).
- Keep the part count in mind: the design target is about 600 pieces and up to 6 figures.

## Always check that the parts exist

LDraw has parts LEGO no longer makes, and parts that never came in a colour you chose.

```
PY SKILL_DIR/tools/catalog.py PROJECT check
```

prints one line per part and colour that is `NOT PRODUCED` or `unknown` (and "(unverified)" when it could not be
confirmed), then a summary line; `--all` lists the `ok` ones too. Swap every `NOT PRODUCED` for a similar part or colour and tell the user in one sentence why. Run it after
every big change, and before ordering. It needs the catalog downloaded first (`catalog.py ROOT download`, with the
user's permission).

## Can it be built?

Two parts in the same place look fine on screen but cannot be built. After **every** model change, before you show
it, run

```
PY SKILL_DIR/tools/build_check.py PROJECT                 # the live model; --model model/versions/v3.mpd for another
```

It prints `The model can be built: ...`, or one plain line per problem and exits with 1:
- **inside each other** (`overlap`): two parts share space, e.g. "Brick 1 x 4 (Dark Green) in hedge.ldr, line 49 and
  Tile 2 x 2 with Groove (Tan) in path.ldr, line 39 are inside each other". Move one of them (usually the grid is
  off by 10 or 20 LDU) or pick a smaller part. The same kind of problem, worded for thin and hollow parts:
  "... **sticks into** ..." (a cup sunk into the floor, binoculars through a hand, a slope's wall half a stud off
  its brick), and "**The studs or tubes of** ... go into ..., which has no hole for them there" (a part standing on
  studs it has no holes for). For the last one see "Parts with no stud holes" below.
- **floating**: a part, a whole minifigure or a group of parts that touch each other (a sub-build, a roof with its
  chimney) of which no part stands on the lowest level of the model (the table or the base plate). The group is one
  problem that lists all its parts. Usually a missing plate under it or a y that is 8 LDU off.

Fix everything it finds, then check again. If you are sure a report is wrong (an unusual connection the check cannot
see), say so to the user in one sentence instead of hiding it. `--json` gives the same list for scripts:
`{"kind", "text", "parts": [{"submodel", "line", "part", "colour", "n"}]}`, `submodel` + `line` being the MPD line
(as in the studio's brick selection; every copy of a sub-build is checked, a problem of several copies is listed
once; when two copies of one line collide, the text names them by their number `#n`). `studio.py ... snapshot` runs it too and lists the problems with the version (`scene.versions[].problems`), and
`preflight.py` refuses to pass while there are any.

How it works and what it cannot see:
- Every part is turned into small cubes (0.5 LDU, coarser for big base plates) in its own position. Two parts are
  "inside each other" when they overlap by about 2–3 LDU (1 mm) or more, depending on direction; less is taken as
  touching, so the rounding of curved parts does not give false alarms. Studs are left out of this test (a stud in a
  tube, an anti-stud or a round plate is how bricks connect); they have their own, below.
- **Thin and hollow parts** (cups, glasses, bars, round bricks, the walls and tubes of a brick) have no "deep inside".
  For them the check looks at the surface instead: a part sticks into another when a patch of its surface (about
  3 x 3 LDU or more) lies more than about 1.25 LDU inside the other's body, either way round. Studs and tubes are
  found 2 LDU inside a solid body with no hole for them (a stud in a hole, a tube or a brick's open underside only
  touches walls); the larger margin is because LDraw draws some parts a little too thick where studs go (a dish
  sitting on 2 x 2 studs). So a
  part that only grazes another (less than about 1 LDU) passes, and so does a thin part pushed into another thin
  part, which has no inside deep enough either (a cup wall through a glass). Look at those by eye.
- Not checked for sticking in, because LDraw draws them inside each other where the real parts have room: studs
  under minifig legs (LDraw legs have no holes), windows, doors and their glass against each other, tyres on their
  wheels. A held accessory may lie in its hand's clip and rest against its own figure (a guitar on the legs); against
  that figure it counts only from about 2 LDU deep, so more than about 1.5 LDU off the clip's axis it sticks into the
  hand.
- A minifigure is its torso with the arms and hands on it, and the legs, head, hair, headwear and neckwear in their
  places on it; those may overlap each other. Anything else (a cup, a tool, a flag, whatever its name) may lie only
  in the clip of the hand that holds it. It does not belong to the figure: a held item touching a
  table does hold the figure up, an item merely standing next to it does not. A torso drawn in one file with its
  arms and hands ("Minifig Torso with Arms and Hands", 76382 and its prints) holds like separate arms and hands:
  the check finds the hands inside any part. Never split such a torso into parts to calm the check.
- **Parts with no stud holes.** Many animals, some dishes and other small figures have nothing
  underneath that a stud fits into. Never stand them on studs: put a tile under them (a 1 x 2 or 2 x 2 tile, or a
  tiled patch of the base) or a smooth part, so they rest flat on it, and look at a side view; on bare studs they
  would only wobble on top, 4 LDU higher than drawn. Parts that do have holes (an animal with anti-studs under its
  feet) connect like bricks and the check says nothing.
- "Touching" means closer than about 1 LDU. The check does **not** know whether studs really click into each other:
  a part resting on a smooth tile, hanging beside a wall or held only by friction counts as attached. Look at a side
  view as well.

## Quick previews

Instruction-style pictures (flat colours, black outlines) are very quick, and are what the booklet uses. For a first
look at the model, make a camera file and run a draft Blender render (`rendering.md`):

```
PY SKILL_DIR/tools/render.py PROJECT renders/cam_front.json --preset draft
```

The scene file is rebuilt automatically whenever `set.mpd` is newer. For single parts and whole figures, the
`minifig_parts.py sheet` and `preview` commands (see `minifigs.md`) give instant pictures. Show a picture after every
big change; ask "is this what you imagine?" and keep the answer in `STATUS.md`.

## Review before you show it

`build_check.py` passing is not proof that the model looks right. After every change, before the user sees it:
compare with the scene photo and look at close-ups of every place where things meet, with `review.py`
(`photo-compare` and `closeups`). The whole routine, from the photo checklist to telling the user what differs:
`review.md`.

## Minifig-scale sizes

Measured on the library parts and the tools' figure assembly (`minifig_parts.py`), not guessed. Heights are in LDU
above the top of the surface the figure stands or sits on (one brick = 24, one plate = 8; a stud adds 4 on top).

| What | Size |
|------|------|
| Standing figure: soles to the top of the head | 96 (4 bricks); about 100-105 with the head's stud or hair |
| Standing: shoulders and chin (torso top) | 72 (3 bricks) |
| Standing: eyes | about 86 |
| Standing: waist (top of the hips) | 40 |
| Standing: hand clip (where a held item is gripped) | 39 high, 17 in front of the body's centre, 25 to the side |
| Figure footprint | 2 studs wide, 1 stud deep (legs on a 1 x 2 area) |
| Seated figure on a 2 x 2 seat (4079): torso origin | seat top + 53, and 8 LDU behind the seat's centre (towards the backrest) |
| Seated: chin / eyes / top of the head | seat top + 53 / + 67 / + 77 |
| Seated: top of the thighs, hand clip | seat top + 20 (both) |
| Seated: knees reach | about 28 in front of the body's centre |
| Seat 4079 on a floor plate | seat top 8 above the floor; on a 2 x 2 round brick under it, 32 |
| Table for seated figures | top at seat top + 24 when its edge stays in front of the knees; + 32 when the top reaches over the lap (its 8 LDU thick top must clear the thighs) |
| Counter or table for standing figures | top at 40-48 (about 2 bricks): a 24 LDU cup on it ends at the chin (72) |
| Door 1 x 4 x 6 (frame 60596) | 144 tall (6 bricks): a standing figure with hair fits |

What the numbers mean in practice:
- **Faces.** Anything on a table (cups 24 tall, a cake, a lamp) must end below the chin, or stand beside the line
  from the box camera to the face. A table top at chest height hides faces behind the cups.
- **Held items while sitting.** A seated figure's hand is only 20 LDU above the seat, so an item that hangs from the
  hand reaches below the seat: a cup (3899) held by its handle ends about 14 LDU below the seat top, inside the seat,
  floor or table. Turn it in the hand first (`hold`, see "Seated figures" below); if every way still runs into
  something, tell the user and offer options (the cup on the table, a standing figure, another item). Changing what
  the user chose needs their yes.
- Write the heights you choose into `notes/photo_checklist.md` next to the photo's sizes ("table: hip high").

## Seated figures

Never pose a figure by hand in the model. Give it `"pose": "sitting"` in `model/figures.json` and run `preview`:
`renders/figures/NAME.ldr` then has the legs' sitting form. Plain legs use the library's own `73200b-f2` "Minifig
Hips and Legs (Sitting)" (the same real part as the standing `73200b`, the legs turned forward); printed legs have
none in the library, so the tool writes `model/parts/<legs>-sitting.dat`: the same real part with its two legs turned
forward at the hips, which names the real part in `0 !BASE` so the parts list orders the part the user buys. Legs
without separate legs (skirts, long robes) cannot sit: offer other legs or a standing figure. The figure keeps its
origin 72 LDU below the torso, so on a 2 x 2 seat (4079) place the sub-build 19 LDU below the seat's top and 8 LDU
behind its middle (towards the backrest); the seat's studs go into the holes at the back of the legs.

A held item is placed for a standing figure; sitting, the thighs reach forward right under the hand, and the chair
and the desk are close. Put the figure into the model first (sub-build `NAME.ldr`), then:

```
PY SKILL_DIR/tools/minifig_parts.py PROJECT hold NAME --model
NAME (sitting), 3899.dat tested against the body and the model's parts near the hand:
  turn -120 degrees, slide -2 LDU: 0.0% of the item inside something
  ...
```

It turns the item about the hand clip's axis (the real hand turns it the same way) all the way round and slides it
along the clip a little, keeps the way with the least of the item inside the figure's own body (thighs, lower legs,
torso, head; a part of the figure inside a hollow item counts too) and the model's parts near the hand (the chair,
the desk, the floor), the smallest turn among equals, and stores it as `"hold": {"spin", "slide"}` in
`figures.json`. Then copy the redrawn `renders/figures/NAME.ldr` into the sub-build and run `build_check.py`. Without
`--model` it tests the body and everything below the seat's top (or the soles, standing). `--figure SUB.ldr` names
the sub-build when it is not `NAME.ldr`; a sub-build placed several times is tested at every place. When even the
best way still runs into something, the tool warns: look at the close-up and offer options (rule 11). The turn is
kept by `pick` as long as the held item stays the same, and works for standing figures too (an item against a
wall).

## Placement help in the part files

Before trying positions by trial and error, read the part's header: `0 !HELP` lines often give the exact offset of
the parts that go with it, and `0 !KEYWORDS` lines name the real part numbers. Example: a door (60616b) says how far
to place it from its frame:

```
grep -h "^0 !HELP\|^0 !KEYWORDS" LDRAW/parts/60616b.dat LDRAW/parts/60596.dat
0 !HELP To place the glass on 60596.dat, have it +/-32LDU on the X-axis
0 !HELP and 5 LDU on the Z-axis relative to the door to place it correctly.
```

`LDRAW` is the library folder in `ROOT/tools/settings.json` (`"ldraw"`). Doors, windows with glass, hinges,
minifig hands (3820: where the clip is) and many assemblies have such lines. Then check the result with
`build_check.py` and a close-up.

## Colour codes: LDraw, not LEGO or BrickLink

The model uses **LDraw colour codes** (the `CODE` in the library's `LDConfig.ldr`). LEGO's own colour numbers and
BrickLink's colour ids are different numbers for the same colour: LEGO 324 "Medium Lavender" is LDraw **30**, LEGO 26
"Black" is LDraw **0**. A LEGO id in the model gives a wrong colour, or an unknown one. To convert, look the LEGO id
up in `LDConfig.ldr`: the comment line above each colour names it (`// LEGOID 324 - ...`, the number padded with
spaces), and the colour's line below gives the code:

```
grep -A1 -E "LEGOID +324 " LDRAW/LDConfig.ldr
0                              // LEGOID 324 - Medium Lavender
0 !COLOUR Medium_Lavender         CODE    30   VALUE #A06EB9   EDGE #333333
```

From a colour name, search the name instead (`grep -i "lavender" LDRAW/LDConfig.ldr`). BrickLink ids are only needed
for ordering; `catalog.py` and `parts.py` convert them for you.

## Common traps

- **Part variants.** The same shape often exists as `3626a`, `3626b`, `3626c` (older and newer moulds) and with
  suffixes `pb01` (printed), `p01` and so on. Prefer the newest letter that `catalog.py` says is produced.
- **Printed vs plain.** A part with `pb` or `pr` or `p` and digits in its name carries a print (a tile with a pattern,
  a torso with clothes). Plain parts are cheaper and always in stock; use printed ones only when the user wants the
  picture on it, and check availability in the wanted colour.
- **Studs must line up on the 20 LDU grid.** If a coordinate is not a multiple of 20 (x and z) or of 8 / 24 (y), the
  real bricks will not click. The exceptions are deliberate half-offsets (a jumper plate, 10 LDU); say so when you use
  one.
- **Plates 8 LDU, bricks 24 LDU.** Mixing them is the usual cause of "my floating bench": add the heights up.
- **Rotations.** A part that looks right in the picture can still be mirrored (negative determinant); use only
  proper rotations (quarter turns).
- **Sub-builds hide parts.** Parts inside a sub-build still count for the order, the piece count and the booklet
  inventory; do not also list them in the main model.
- **Gravity.** Every part must sit on something. `build_check.py` finds single parts in the air; look at a side
  view as well before saying the model works.
- **Real size.** The finished set has to fit in the box (Phase 6 `fit_check.py`); large flat plates (the park
  base plate) go in `fit.flat` in `project.json`.
