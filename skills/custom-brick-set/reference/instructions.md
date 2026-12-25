# Instructions (Phase 7): the building booklet

The booklet is made by `instructions.py` from the model's `0 STEP` lines. Good pages come from a good step plan, so
most of the work is in the MPD file (see `modeling.md`), not in the tool.

## Page budget: keep it short
**Every page costs money and time** (printing per sheet side, more sheets to fold and staple), and a long booklet is
not a better gift. A real booklet went from 28 to 16 pages without losing anything. Aim for the smallest multiple of
4 that holds the build:
- **Figures are trivial to build:** make each figure a sub-build of one step (legs, torso, head, hair, accessory);
  the booklet builds it in a small callout on the step that places it (below), never on pages of its own unless it
  has alternative looks to show. No step-by-step pages for a head on a torso.
- **No pages that only show a bag with its parts drawn inside**, and no "open bag 1" pages.
- **The parts inventory is optional** (`--no-inventory`, or `"inventory_pages": false` in `project.json`): leave it
  out when pages are tight; the box and the parts list already say what is inside.
- Merge small steps (2-6 new parts per step, below) rather than adding pages. A step normally gets a page of its
  own (that is what makes the model big, as in a real booklet), so fewer, fuller steps are what saves pages.
- Keep the view the tool uses; a model 12 studs wide or wider gets a mild perspective, as a real booklet does.
Check the count after every draft build; four pages less is one sheet less.

## Writing good steps

- **2-6 new parts per step.** One part per step is tedious; ten is confusing. Early steps with big plates can have
  one or two; small details can have up to six.
- **One step = one logical unit**, the way a real booklet splits a build:
  - **Mirrored or repeated halves go in ONE step:** both halves of a roof or awning, a pair of identical windows,
    the two legs of a table. Never "left half" on one page and "right half" on the next.
  - **Decorations and loose accessories come after the structure they sit on:** cakes, cups, flowers, a lamp go on
    the counter, shelf or table once it is finished, not halfway through the wall below them.
  - **Do not split only to cut the part count** when the parts form one unit (an awning of 16 tiles is one step);
    split where the builder would naturally pause (a wall course, a finished window, the roof).
  - `instructions.py` prints "Check: steps A and B of X add the same parts side by side" for two consecutive steps
    with (nearly) the same parts at the same height in different places: merge them unless the result is really
    crowded (a long run of tiles may stay split at a natural break).
- **Sub-builds for figures and small objects.** Put each figure (and the bench, the tree, the cat, the scooter) in
  its own `0 FILE` submodel with its own STEPs. The main model then places the finished sub-build in one step.
  - A **figure** (a sub-build with a minifig torso and at most 20 parts) is built in a **callout** (below) on the
    step that places it, as a real booklet does: mini steps 1 legs and torso, 2 head, 3 hair or hat with what it
    holds; its parts are in that step's parts panel. When the mini steps make the callout too big for the page, it
    shows the finished figure only. Figures always **face the reader** in callouts and on figure pages (front, a
    little from the side, like the box portraits), however they turn or sit in the scene; a seated figure is drawn
    as built, its legs bent (no pose is invented). Turned heads are fine: the view follows the face.
  - **Alternative looks** (a spare head, other hair, another accessory that comes in the box): a submodel the model
    never places, named after the figure plus `_alt` (`her_alt.ldr`, `her_alt2.ldr` for `her.ldr`), holding the
    whole figure in that look. Only such a figure gets a **figure page** just before the step that places it: its
    parts panel and step number, the figure **taken apart** (legs, torso with arms, head, hair or hat spread
    upwards in assembly order, the accessory out to the side) next to the figure **put together**, and its
    alternatives to the right, each with a small panel of only the parts that differ (those parts are in the
    inventory). Several such figures share the page, side by side; the placing step lists each as one piece.
  - A **small sub-build** (at most 4 steps and 15 parts, no sub-builds of its own: a cake, a cup, a scooter, a
    lamp) is built in a **callout**: a pale yellow box at the top right of the step that places it, its mini steps
    side by side numbered 1 2 3, "2x" in the corner when the step places two identical ones, new parts outlined.
    Its parts are in the step's own parts panel (times two for "2x"); there are no panels inside the box.
  - A **bigger sub-build** gets pages of its own before the step that places it, the model in a pale frame, and that
    step lists it as one piece. Callouts that do not fit, or would leave the main model less than 70 % of its size,
    get pages of their own as well (the biggest first; a figure gets a figure page).
  The tool prints which sub-builds became callouts, figures and pages; change one with `project.json` ->
  `"sub_builds": {"table.ldr": "page"}` (or `"callout"`, `"figure"`: `"figure"` gives a figure without
  alternatives a figure page anyway).
- **Colour of a sub-build:** parts in colour 16 inside a sub-build take the colour of the line that places it
  (`1 4 ... scooter.ldr` draws them red), on its own pages and callouts too. A sub-build placed in several colours is
  built once, in the colour of its first placement; give each colour its own submodel if it must be shown twice.
- **A minifig torso comes with its arms and hands.** LDraw keeps them as separate parts, but a real torso is sold
  assembled. The booklet draws the arms and hands in the torso's step (even if the MPD places them later; a step left
  empty disappears), shows torso, arms and hands as one piece in the parts panel and the parts list, and the piece
  count counts them as one (the order still lists them separately, `ordering.md`). This needs the standard arms
  ("Minifig Arm Left/Right ...") on the torso's shoulders and plain hands ("Minifig Hand") on their wrists; hooks,
  wings and other accessories stay parts of their own.
- **Build from the bottom up and from the middle out.** Ground and path first, then big things (tree, bench), then
  small things on top, then figures last.
- **Keep what you place visible.** If a step puts a part behind something, put that part earlier or turn the
  view; the tool always draws from the same angle (yaw -35, pitch 32).
- **Do not hide a part inside a step that places something over it.** A step that needs a part the reader cannot see is
  a bad step.
- **New parts are outlined in red** on the page, and the parts panel shows each new part with its count ("2x").
- The last pages are a **parts inventory** (a grid of about 28 x 34 mm cells, sorted by colour, then size: each
  part, its count and, when `orders/parts_report.md` from `parts.py` exists, its element id), so the builder can
  check every bag. It is optional: `--no-inventory` or `project.json` -> `"inventory_pages": false` leaves it out
  (`--inventory` turns it back on for one build).

## Page layout

The pages look like a real set's booklet:
- A soft **light blue gradient** background (`project.json` -> `theme.booklet_pages: ["#top", "#bottom"]` tints it;
  leave it unset unless the user asks).
- **Parts panel** at the top left: a rounded pale box with a thin dark-blue border, every part at the same scale
  (so a 1x1 plate looks small next to a 2x4 brick, a big plate is shrunk to fit), its count in bold under it ("2x").
- The **big bold step number** under the panel. Steps and figures are numbered on through the booklet; callout
  mini steps 1, 2, 3 inside their box.
- **Callouts** at the top right (above).
- The **model** as built so far, new parts outlined in red, **as big as the page allows** around the panels: all
  pages of one model share one scale and view and keep the model in place, so it grows on the page step by step.
- A **progress bar** along the foot in the theme colour (`theme.accent`, else `theme.band`, else green) and the
  page number in the outer corner. Numbers and counts are in URW Gothic (bundled).

**Pacing: one step per page**, as in a real booklet for a small set; that is what keeps the model big. Steps share a
page (up to 4 consecutive steps of one model, each adding at most 4 pieces, none with a callout or figures) only if
every picture still draws a stud at least 6.6 mm wide (0.33 mm per LDU): in practice the tiny early steps of a small
sub-build. Do not try to save pages by squeezing steps; merge them in the MPD instead.

The cover is `art/front.png` (centred and cropped to the page); when it is missing, the cover is a **magenta page**,
which `preflight.py` will refuse. After the steps comes the inventory; its last page is the back of the booklet.
There is no separate back cover and never a blank page.

For very large or square boxes the capped booklet is nearly square, so the cover centre-crops the front art (a
400x400 mm box loses about a quarter of it). Keep the main subject centred, or choose a landscape box.

## Booklet size

The booklet is sized from the box's inner size so a hand can lift it out: **floor(box width - 14) x floor(box height -
9) mm**, where the box width and height are the front-panel dimensions in `project.json -> box`. This keeps the
landscape proportion of the box front. It is never more than **237 x 321 mm**, the largest page that still prints
two to a sheet (see "Limit" below). A 230 x 170 mm box gives 216 x 161 mm. Override with
`booklet: {"w": .., "h": ..}` in `project.json` only for a good reason; `fit_check.py` complains if it is larger than
the inside of the box and tells you the right size.

Every page has a **3 mm bleed** on each side (the picture runs 3 mm past the trimmed page).

## Pages and the number of sheets

A saddle-stitched booklet is made of sheets folded in the middle, so the page count must be a **multiple of 4**. The
tool never adds blank pages: it gives the content more room until the count holds, in this order:

1. steps that share a page on pages of their own;
2. the inventory over one more page, with bigger cells;
3. pages of the finished model from other angles (up to three), just before the inventory
   (`print/pages/pNN_finished.png`).

Figures never get pages of their own to fill the count. When finished-model pages are added, the tool prints which
big step to split instead:
split that step in the MPD where the builder would naturally pause (see "Writing good steps") and build again, so the
spare page is used for building. `fit_check.py PROJECT --pages N` uses the real count
(default 24); run it again after the booklet is built, because the booklet's thickness counts in the box
(about 0.3 mm per sheet).

## Imposition and the printing sheet

`instructions_imposed.pdf` has two pages side by side on each sheet side in the right order for folding and stapling,
with crop marks and a dashed fold mark. The sheet size is the **smallest of these that holds two pages side by side
plus an 8 mm margin** (width: 2 pages + 8 mm; height: 1 page + 8 mm):

| sheet     | mm            |
|-----------|---------------|
| SRA4      | 320 x 225     |
| SRA3      | 450 x 320     |
| A3+       | 483 x 329     |
| 12 x 18 in | 457.2 x 304.8 |
| 13 x 19 in | 482.6 x 330.2 |

Example: a 230 x 170 mm box gives a 216 x 161 mm booklet, two pages plus margin need 440 x 169 mm, so the tool picks
**12 x 18 in** (457.2 x 304.8). The tool picks the sheet; `preflight.py` checks the imposed file against the same
choice. Tell the print shop the trimmed page size and the sheet size of the imposed PDF.

**Limit.** The widest sheet is 483 mm, so a page can be at most 237 mm wide. For a box front wider than about
251 mm the tool therefore keeps the booklet at 237 mm wide; it just leaves more room around it in the box. A
hand-set `booklet` in `project.json` that is wider still gives the error "A spread of ... does not fit on any sheet;
make the booklet smaller." Remove the override or make it smaller.

## Running it

```
PY SKILL_DIR/tools/instructions.py PROJECT --dpi 150      # quick draft, a minute or so
PY SKILL_DIR/tools/instructions.py PROJECT                # final, at print_dpi from project.json
```

Output: `print/instructions.pdf` (page by page, in reading order, with bleed), `print/instructions_imposed.pdf`, and
`print/pages/p01.png ...` (one file per page, in booklet order). The tool also prints the **nesting order** of the folded sheets
for binding by hand (see `printing.md`, "Binding the booklet yourself").

`--a4` also writes the office-printer fallback to `print/a4/`: the spreads two-up on landscape A4, scaled down to fit
(`booklet_A4_duplex.pdf`, and `booklet_A4_duplex_back_rotated.pdf` for printers that flip the other way), and a
two-page duplex flip test to print first (`booklet_A4_flip_test.pdf`). See `printing.md`, "Office printer fallback".

**Resolution.** `print_dpi` in `project.json` is **600** by default (very sharp, large files, slow). `300` is enough for
most shops and is what `preflight.py` enforces as a minimum; set `"print_dpi": 300` to build faster and smaller. Use
`--dpi 150` only for drafts. 600 dpi pages are 75 MB each of raw pixels: run the final under a memory cap
(`systemd-run --user --scope -p MemoryMax=...` on Linux) and check free disk space first; do not run it next to
a final render.

## Checking pages

1. Open `print/pages/*.png` (look at 3-4 pages at a time) and show the user: the cover, one early step, one with a
   callout, the step with the figure callouts (each figure facing the reader), the inventory page, the back. A model drawn small on a page usually means too many
   callouts in one step or a very wide parts panel: split the step or give a sub-build `"page"`.
2. For each page ask: can a stranger see which part goes where? Is any part hidden? Are the new parts the red ones?
3. Wrong order, hidden parts, or crowded pages: fix the MPD (move a `0 STEP`, split a step, add a sub-build),
   rebuild at 150 dpi, look again.
4. Is the cover the real art with real wording? The magenta placeholder must be gone.
5. When all looks right: `PY SKILL_DIR/tools/preflight.py PROJECT`. It checks the page sizes, that no picture is
   below 300 dpi, no magenta placeholder is left and the booklet has a multiple of 4 pages. Fix every item and
   re-run until it says "Ready to send". It also reminds you to compare the piece count on the box and in the booklet.
6. Keep the previous `instructions.pdf` (rename it `instructions_v1.pdf`) before overwriting after approval.
