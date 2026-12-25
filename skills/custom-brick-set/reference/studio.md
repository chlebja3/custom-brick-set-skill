# The studio: the project live in the browser

A local web page that shows the user everything you make, the moment it exists, and remembers what they have on
screen. It is a **display and a choice recorder**: the user looks, turns, compares and clicks; every request still
comes through chat. Read this when you start the studio for the first time with a user, or when something about it
goes wrong.

## How it works
- `PY SKILL_DIR/tools/studio.py PROJECT start` starts a small server in the background and prints its address,
  `http://127.0.0.1:8765/` (or the next free port up to 8795). It listens on this computer only, so nobody else can
  open it, and the page loads nothing from the internet. Starting it again while it runs just prints the address.
  `... status` says whether it runs, `... stop` ends it. Its pid and port are in `PROJECT/studio/server.json`, its
  log in `PROJECT/studio/server.log`.
- **The studio is always there.** At the start of every conversation run `start` and give the user the address once.
  The project remembers its port (`server.json` keeps it after a stop): a later `start` uses the same address when it
  is free, so a tab the user left open keeps working. When another program holds that port, `start` picks a new one
  and prints that the address changed: give the user the new address and say the old tab will not update. Every tool
  that publishes to the studio (`render.py`, `box_net.py`, `instructions.py`, `minifig_parts.py`, `preflight.py`,
  `studio.py snapshot`/`choice`/...) starts it in the background when it is not running, once per run, and prints one
  line ("The studio was not running, so it was started: Studio: http://..."); when that fails it prints one note and
  carries on. Two tools starting it together get one server (`studio/start.lock`). `STUDIO_AUTOSTART=0` in the
  environment turns the automatic start off (the tests do this).
- The page is part of the plugin (already built; the user installs nothing). It reads files of the project in a few
  folders only (`studio/`, `renders/`, `photos/`, `art/`, `print/`, `model/versions/`), read-only.
- **The page writes one file**, `PROJECT/studio/state.json`: what the user has on screen. It never changes the
  model, the art or the print files. The one exception is the Box tab's **Texts** panel: it writes the box texts the
  user edits into `project.json` -> `texts` and runs the box rebuild you registered (below).
- **The tools fill the page.** Each writes its part of `PROJECT/studio/manifest.json` at the end of a run; the page
  checks it every two seconds and updates by itself. A tab with news gets a dot. A tab whose phase has not started
  says what will appear there ("Comes in phase 3: …"). You never write the manifest by hand. If publishing fails, the
  tool prints a warning and carries on; its real work is done.
- The tools work without the studio, but the user sees pictures only there: the chat cannot show them. Never point
  the user to a file path instead; start the studio.

## What each tab shows, and what fills it
| Tab | Shows | Filled by |
|---|---|---|
| Figures | per person: the whole photo, the facts you noted, a live 3D figure and the shortlist per slot with reasons; the user steps through parts and stars favourites | `minifig_parts.py PROJECT shortlist` (reads `model/figures_shortlist.json`) |
| Scene | the user's photos of the scene (if any) next to the model in 3D (turn, zoom, presets), versions with notes, two versions side by side with linked cameras, clicking bricks; below, the Blender renders, newest first | `studio.py PROJECT scene-photos photos/FILE...`; `studio.py PROJECT snapshot "note"` and `... variant ID FILE "note"`; `render.py` (renders saved inside the project) |
| Box | the box folded in 3D with the real art (logo included: the studio runs only on the user's machine), open and closed, End flaps and Push tab; while the art is being made, a draft with blank sides ("Draft: 3 of 6 sides painted"); the Texts panel to edit the box texts | `box_net.py PROJECT --draft` (no print files), `box_net.py PROJECT --geometry` |
| Tutorial | the booklet as a flipbook with a thumbnail strip and zoom; next to a step page, that step in 3D with its new parts outlined | `instructions.py` |
| Print | each file for the print shop: the box sheet with cut, crease and perforation lines, bleed and crop marks (toggles, 1:1 zoom), the booklet page by page and as imposed sheets, the facts per file, the preflight result | `box_net.py`, `instructions.py` (files), `preflight.py` (check) |
| Choices | your open questions to the user, each with 2-8 options side by side (pictures, a model in 3D, label, note); the user clicks one (or several), may comment; an answered one moves by itself into the folded "Decided" section a few seconds later (not while the user types in it); a number on the tab counts the open ones | `studio.py PROJECT choice FILE` |

Notes per tab:
- **Choices.** For any decision between things you can show, at any phase: idea and colours, figure details,
  scene variants, box sides, fonts, booklet layouts, print shop offers, prices of alternatives. Figure parts stay in
  Figures and model versions in Scene; use Choices for everything else, and for side-by-side comparisons that fit
  nowhere else (you may show renders of two scene variants here too). Write the decision as JSON and publish it
  (`-` reads it from stdin):
  ```
  PY SKILL_DIR/tools/studio.py PROJECT choice - <<'EOF'
  {"id": "bench-colour", "question": "Which colour for the bench?",
   "options": [{"id": "brown", "label": "Brown", "files": ["renders/bench_brown.png"], "note": "as in your photo"},
               {"id": "green", "label": "Dark green", "files": ["renders/bench_green.png", "model/bench_green.ldr"],
                "note": "+0.40 EUR, 2 parts from another shop"}]}
  EOF
  ```
  `id`: letters, digits, `-`, `_`. 2 to 8 options; `"many": true` lets the user pick several (where the cat may
  sit). Per option: `label` (required, short), `note` (one line: price difference, pros and cons), `id` (default
  1, 2, ...), `files`: pictures (`.png .jpg .jpeg .webp`) and at most one model (`.ldr`/`.mpd`, packed and shown in 3D
  when the user enlarges the option), all inside the project; a picture outside the served folders is copied to
  `studio/choices/`. A wrong file or key stops the command with the list of problems; nothing is published then.
  **A part as an option** (a cat, a hat, a prop): `PY SKILL_DIR/tools/minifig_parts.py PROJECT picture PART --colour
  C` writes `renders/figures/part-PART-C.png`, the whole part framed with a margin in the tile's 4:3 shape; use that
  file. Never crop a contact sheet or a render by hand for a tile: a guessed crop cut a cat down to its tail. The tile
  shows any picture whole (letterboxed), so a whole picture stays whole.
  Answered decisions leave the open list by themselves; you need not remove them. Use `--remove` only for a question
  that no longer applies.
- **Text options (creative texts).** Box names, taglines, back-of-box descriptions, figure names, dedications: never
  as a list in chat. Publish them as a decision of **text options**, written in the box's language (`project.json`
  -> `language`), and add `"own": true` so the user can write their own:
  ```
  PY SKILL_DIR/tools/studio.py PROJECT choice - <<'EOF'
  {"id": "tagline", "question": "Which line goes under the set name?", "own": true,
   "options": [{"id": "a", "text": "A bench, a tree\nand one very polite cat."},
               {"id": "b", "text": "Sunny days in the park.", "note": "short: fits on one line"}]}
  EOF
  ```
  (example texts of the invented park set). `text` is the wording itself, at most 300 characters, line breaks
  allowed; the tab shows it large in quotes with no picture area. A text option has no `files`; its `label` is
  optional (a short heading above the text). `"own": true` adds a **"My own wording"** field under the options. With
  one pick, the user's own wording replaces the picked option and picking an option sets the wording aside (it stays
  in the field, marked "not used", until the page is reloaded); with `"many": true` the wording is added to the picked
  options. The wording is saved **verbatim** in `state.json` -> `choices.<id>.own`, and `state` prints it as
  `own wording: "..."` (line breaks as `\n`). Use it exactly as written (hard rule 1), record it in `project.json` ->
  `texts` and `STATUS.md`. Offer two to four wordings at a time, not a long list; ask again in the same way (a new
  decision or the same id with new options) if none fits.
  Publishing the same id again replaces the decision and moves it to the top: the user's answer stays when only the
  question or notes changed, and is cleared (the tab says "The options changed: pick again") when the options' ids,
  labels or files changed. `studio.py PROJECT choice --remove ID` takes a decision off the tab.
- **Figures.** Candidate labels are a slot letter and a number: H hair, F face (head), T torso, L legs, X extra. The
  user can quote a combination in chat ("Walker: H2 F1 T3 L1 X1"); a copy button gives exactly that line. Claude's
  pick is marked. A printed custom part (made with `minifig_textures.py`) cannot be shown printed in 3D: give it a
  `standin` (a plain part) in the shortlist; the 3D view uses the stand-in and the tile shows the print. The extra is
  always held in the right hand; its optional `top` (the scoops on an ice cream cone) is shown on it. Shortlist format: `minifig_parts.py --help`.
- **Scene photos.** When the user gives you a photo of the scene they want (the place, not the people), put it in
  `photos/` and run `studio.py PROJECT scene-photos photos/park.jpg` (several files allowed, `.jpg`, `.png` or
  `.webp`) as soon as you have it, in Phase 1. The list replaces the previous one; with no files it is cleared. The
  Scene tab then shows the photo even before there is a model, and later beside it, with a button to hide it; with
  several photos the user switches between them. Stored in the manifest as `scene.reference_photos` (paths relative
  to the project, inside `photos/`; `studio.py PROJECT publish scene FILE` checks them the same way).
- **Scene.** The live model (`project.json` -> `model`) is what every tool reads; `model/versions/` holds frozen
  copies. `snapshot` copies the live model to the next `vN.mpd`. A variant is a file you write yourself as
  `model/versions/<ID>.mpd` (letters, digits, `-`, `_`), listed with `variant <ID> PROJECT/model/versions/<ID>.mpd
  "note"`; the live model stays untouched until the user picks one. When you publish a new version the page moves
  to it and clears the selection. A submodel placed twice (the park's flower bed) is one MPD line: clicking either
  copy selects the line, and both copies get the red outline.
  Snapshot and variant also run `build_check.py` on the version and keep its problems with it in the manifest,
  `scene.versions[].problems`: a list of `{kind: "overlap" | "floating", text, parts: [{submodel, line, part,
  colour, n}]}` (empty when it can be built; null, or no `problems` key at all as in versions listed before
  the check existed, when it was not checked). The version is saved either way; the command prints a warning.
  The Scene tab lists them under "Can it be built?" (a dot marks the version); clicking one selects its bricks.
  Fix the problems and snapshot again.
- **Box.** The page offers End flaps and Push tab. Lid and base appears only when it is the project's `box.style`.
  The 3D box comes from the same geometry as the print file, so they cannot disagree.
- **Box draft.** `box_net.py PROJECT --draft` writes only the studio's 3D box, from the moment `project.json` -> `box`
  has the size: a side without art is a light panel with its name and "comes later", art of the wrong size is scaled
  with a warning. The tab says "Draft: N of 6 sides painted" and lists the missing sides (`box.missing` in the
  manifest). Publish the blank draft as soon as the size and style are chosen, and again after each side you draft
  and each approved change, so the user watches the box fill up. Print files still need the normal run.
- **Box texts.** The Texts panel lists every key of `project.json` -> `texts` whose value is a text or null (label:
  the key in words, "set_name" -> "Set name", or `project.json` -> `texts_labels.<key>`); long or multi-line texts
  get a text area. The user edits and presses Apply. The server writes only the changed keys into `texts` (keys
  already there, at most 300 characters, no control characters; the rest of `project.json` and its formatting stay),
  records them in `studio/text_edits.json` and runs the box rebuild. One rebuild at a time: Apply waits ("Updating
  the box…") until it is done; the new box arrives a few seconds later, or the panel shows the error and the last
  lines of output. Register the rebuild once the art scripts exist:
  ```
  PY SKILL_DIR/tools/studio.py PROJECT box-rebuild "scripts/make_front.py" "scripts/make_back.py" "box_net.py . --draft"
  ```
  Each argument is one command: a `.py` file inside the project (relative path) or one of the plugin tools
  `box_net.py`, `box_preview.py`, `fit_check.py` by name, with its arguments. They run in that order with the project
  as the current folder, the project's Python, `SKILL_DIR` in the environment, never through a shell, under the
  memory cap render.py uses, at most 5 minutes in all; the first failure stops the rest. Stored as `project.json` ->
  `box.rebuild` (lists of words); nothing else ever runs. End with `box_net.py . --draft`, or the 3D box does not
  change. `... box-rebuild` alone shows the list, `--run` runs it now (test it once), `--clear` removes it. Without
  a registered rebuild Apply only saves the texts and the panel says you will redraw the box. The last run is in
  `studio/box_rebuild.json`.
- **Tutorial.** A step whose parts are all new (the first step of a sub-build, for example) gets no outline: the
  whole model would be outlined.
- **Print.** "Copy for email" copies the facts line of the shown file (document size, cut size, bleed, crop marks,
  pages) for the inquiry. The print check lists the preflight result; when a print file is newer than
  the last preflight it says "Changed since the last check": run `preflight.py` again.

## Reading what the user has on screen
`PY SKILL_DIR/tools/studio.py PROJECT state` prints one plain line per area, for example:
```
Choices — box-front waiting: "Which picture goes on the box front?" (Hero view / From the left)
Choices — bench-colour: picked Dark green, comment: "a bit lighter if possible"
Choices — tagline: own wording: "Our park,\nour cat."
Figures — Walker: H1 F1 T1 L1 X1 (starred: H2 F1 T1 L1 X1)
Scene — looking at v4, comparing with v1, 2 bricks selected: #18 Brick 1 x 4 Dark_Green in 'hedge.ldr' line 54; ...
Box — styles push_tab, lid closed
Box texts — set_name edited on the page: "Sunny Park" -> "Sunny Garden" (2026-05-04T10:12:03+02:00)
Box texts — the box was redrawn (2026-05-04T10:12:09+02:00); check that the changed sides still look right, then preflight before printing
Tutorial — page 8
Print — print/box.pdf
```
Run it whenever the user refers to the screen ("this one", "the selected bricks", "this page"). The file behind it,
`PROJECT/studio/state.json` (schema 1), holds:
- `figures.<person>.combo`: the slot -> id shown (`hair`, `head`, `torso`, `legs`, `extra`); `stars`: the starred
  combinations.
- `scene.version` (the version on screen), `scene.compare` (the one beside it, or null), `scene.selected`: one entry
  per brick line, `{version, submodel, line, part, colour}` plus `n`, `title`, `colour_name` when known. `line` is the
  1-based line in that version's file `model/versions/<version>.mpd`. `colour` is the brick's **resolved** colour
  code: a line with colour 16 (inherit) is saved with the colour it shows, so match the line by submodel and line
  number, not by colour. If the live model changed since that version, find the brick again by part, colour and
  position, and say so.
- `box.styles` (the style shown, and a second one or null), `box.open`.
- `tutorial.page` (the page turned to, from 1). `print.file` (the file shown).
- Box texts (not in `state.json`): one line per text the user changed in the Texts panel, old -> new, as long as
  `project.json` still holds that wording, then what became of the box: redrawn, being redrawn, failed (with the
  reason), or not redrawn (no rebuild registered: run the scripts and `box_net.py` yourself). The wording is the
  user's own: never "correct" it without asking. Look at the changed side (`fit_text` shrinks a long text; ask if it
  got too small) and run `preflight.py` and the normal `box_net.py` before printing.
- `choices.<decision id>`: `{picked: [option ids], comment, own, key, time}`; `own` is the user's own wording
  (only on a decision with `"own": true`), verbatim. `key` is the fingerprint of the options
  the user answered; an answer whose key differs from the published decision's is stale and `state` lists the
  decision as waiting again.

The page never asks for anything. The user's requests come only through chat; the state tells you what they mean.

## Troubleshooting
- **"No free port between 8765 and 8795"** or **"did not start"**: other programs hold the ports, or the server
  failed; the message ends with the last lines of `PROJECT/studio/server.log`. A port is often free again a minute
  after a stop. `status` tells whether an old server of this project still runs; `stop` then `start` replaces it.
- **The page says "The studio has stopped. Ask Claude to start it again."**: the server is gone (computer restarted,
  stopped). Run `start` and ask the user to reload the tab; the address stays the same unless `start` says it
  changed.
- **The page says "This project was made with a different plugin version"**: the page and the data come from
  different plugin versions, typically a server started before a plugin update. `stop`, `start`, reload the tab, and
  re-run the tool of any tab that still looks wrong (it rewrites that tab's data).
- **"Your choices could not be saved. Tell Claude."**: the page could not write `state.json` (server stopped, disk
  full). Fix that and start the server again; the page keeps the choices on screen, and its next save writes them all.
- **No 3D (WebGL is off or unsupported)**: each tab shows pictures instead (the figure's parts, the newest render, the
  booklet pages, the flat box sheet). Suggest turning on hardware acceleration in the browser settings, or another
  browser. Contact sheets and `preview` renders still work as before.
- **A version says it could not be prepared for 3D**: packing the model failed (the `snapshot` warning gives the reason).
  Fix the part and snapshot again.
- **A tab is empty or old**: re-run the tool that fills it (table above); its warning, if any, says why.
