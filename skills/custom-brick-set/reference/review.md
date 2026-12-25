# Reviewing before the user sees it: the model (photo checklist, side by side, close-ups) and every picture

The user should never be the one who finds that the model is mirrored, that a cup floats inside the floor or that
something appeared that was never in their photo. Before you show **any** model version, you review it yourself, the
way a careful builder would: with the photo next to the model, item by item, and with close-ups of every place where
things meet. Small whole-scene previews hide almost all of these mistakes, and `build_check.py` cannot see many of
them (a passing build check is not proof).

Everything below uses the invented "park" set (bench, tree, cat, two figures, a lamp post).

## 1. Photo checklist (once, before the first model version)

When the user gave photos of the scene, first write `PROJECT/notes/photo_checklist.md`. Look at the photo slowly and
list **everything you can see**, not only the things you plan to build. Copy this template:

```markdown
# Photo checklist: photos/scene.jpg (example: the park set)

Camera: from the front right, at about the eye level of a standing person, a little from above.
(Left and right below are as seen in the photo, from this camera.)

## Layout seen from above (front = where the camera stands)
    back    [ hedge   hedge   hedge   hedge   hedge ]
            [ bench                  flower bed     ]
            [ tree     path                         ]
            [            figure A  figure B   pond  ]
            [ flower bed      lamp    cat           ]
    front                       (camera: front right)

## What is in the photo
| # | What | Where (left/right, front/back, height) | Colour | Size (vs a person) | In LEGO | In the model? |
|---|------|------------------------------------------|--------|--------------------|---------|---------------|
| 1 | Bench, wooden | back left, behind the tree, on the ground | dark brown | knee high, 2 people wide | plates + bricks, reddish brown 70 | yes |
| 2 | Figure A (walker) | middle, left of figure B, standing, faces the camera | red jacket | - | figure_a | yes |
| 3 | Cat, sitting | front, right of the lamp post, on the grass | orange | knee high | 11602 orange 25 | yes |
| 4 | Lamp post | front middle, in front of figure A | black | as tall as a person | round bricks + trans plate | yes |
| 5 | Litter bin | far right, at the edge | green | hip high | - | not yet: ask |

## Different from the photo on purpose (the user asked)
- The flower bed has red, yellow and white flowers (user: "more colour than in the photo").

## Ideas not in the photo (offer to the user, never build silently)
- A bird on the bench?
```

Rules for the checklist:
- **Every person, animal and object** with its side as seen in the photo. Write down who stands or sits on which
  side, which hand holds what, what stands on a table and what is held. These are the things that go wrong.
- **The camera's viewpoint** in plain words (from the front left, eye level, from above). You will render the model
  from the same viewpoint.
- **Rough size** compared with a person (knee high, table high, as tall as a door). Then pick heights from the
  minifig-scale table in `modeling.md` ("Minifig-scale sizes"), not by guessing.
- **Intended differences** are the ones the user asked for, in their words. Nothing else may differ silently.
- **Anything not in the photo** that you would like to add (a book on the table, flower boxes, a lamp) goes under
  "Ideas": offer it to the user in chat as an idea; build it only after a yes. Do not add props to fill space.

## 2. Model, then build check

Build the version (`modeling.md`), run `catalog.py check` and `build_check.py`, fix what they find.

## 3. Side by side with the photo

```
PY SKILL_DIR/tools/review.py PROJECT photo-compare --photo photos/scene.jpg --yaw 25 --pitch 20
```

writes `renders/review/photo_scene_set.png`: the photo on the left, the model on the right, the same height, with
thirds lines on both so you can compare positions ("the bench is in the right third in both"). `--model
model/versions/v3a.mpd` reviews a variant. The view:
- `--yaw` turns the camera around the model: `0` looks at the model's front (where the figures' faces look), a
  positive yaw moves the camera to the **right** as seen from the front, a negative one to the left; `90` looks from
  the right side, `180` from the back.
- `--pitch` is the height: `0` at eye level, `20` a little from above, `60` almost from the top.
- `--camera renders/cam_hero.json` takes both from a Blender camera file.
The renderer has no perspective, so the match is never exact; it is about what is where.

**Mirror check.** Left and right must match **as seen from the photo's camera**. A person on the left of the photo is
on the left of the render made from the photo's viewpoint. If the whole scene is swapped, the model is mirrored: move
things, never flip the picture. Check the people's sides, which hand holds what and which way they face.

**Composition check.** With the side-by-side picture open, check what a viewer notices first:
- **Left/right placement** of the main elements matches the photo (two similar items not swapped).
- **No empty or unbalanced foreground**: the front is not a bare strip, one side is not empty while the other is full.
- **Figures face the action**: people and animals look at what happens (each other, the thing they react to), not
  straight ahead by default.
- **The photo's story moment is visible**: if the photo shows something happening (the cat jumping onto the bench),
  the model shows that moment, readable from the box camera.
- **Props at minifig scale**: cups, food, bags and plants sized against a figure (`modeling.md`, "Minifig-scale
  sizes"), not bigger because the part was easy.
- **Nothing floats**: every animal and prop rests on something (ground, a stud, a hand, a seat).
- **Symmetry where the photo has it**: a table, a bench or an arch that is symmetric in the photo is symmetric in
  the model.

Then go through `notes/photo_checklist.md` **row by row** with the side-by-side picture open and fill in the last
column. Every difference is either fixed now, or an intended difference the user asked for, or a limit of the parts
(say which part is missing).

## 4. Close-ups of every place where things meet

```
PY SKILL_DIR/tools/review.py PROJECT closeups
```

writes two pictures into `renders/review/` and prints a short list:
- `closeups_set.png`: one row per place where things meet, each from three angles (front left, low from the side,
  from the top), the parts in question outlined in red: every figure's hands that hold or touch something, every
  figure's feet or seat, every animal, every small loose item (cups, food, flowers, 1 x 1 parts on top of things).
- `faces_set.png`: the box view (camera from `renders/cam_hero.json`, else `cam_front.json`, else a default; or
  `--yaw/--pitch`, `--camera`) with every head outlined and numbered. The printout says how much of each head the
  box camera sees and whether a face turns away from it.

**Open the pictures and look at every row.** Typical finds the build check misses:
- A held cup or tool going into the floor, a seat or a table (a seated figure's hand is low: see `modeling.md`).
- An animal's legs or a figure's feet sunk into studs, or hovering above a smooth tile.
- A small item floating, or pushed into the part below.
- A cup, lamp or table edge in front of a face from the box view; a face turned away from the box camera.
Fix, run `build_check.py` and `closeups` again, and look again. Do this after **every** change, also small ones.

## 5. Write the differences into STATUS.md, then show the user

Before you show the version, write into `STATUS.md` (section "Photo review") for this version:
- what you fixed during the review (one line each),
- the differences from the photo that stay, each with its reason: asked by the user, or no such part (name what you
  tried), and any ideas waiting for a yes.

Then `studio.py PROJECT snapshot "note"` and tell the user, plainly: "This is v2. It follows your photo; these 2 things
differ on purpose: the flowers are more colourful (you asked for that), and the bin is missing because there is no
small green bin part; I could build one from a 2 x 2 round brick if you like." Show the side-by-side picture when it
helps.

## When a tool gets something wrong

Sometimes a preview looks wrong because a tool places a part badly (a held item at an odd angle). Never "fix" the
picture by inventing, editing or wrapping a part in `model/parts/`, and never move a part to a position it could not
have with real bricks. Say what the tool got wrong, show it, and offer real alternatives: another part, another
position, or the item on the table instead of in the hand. The user decides. Report the tool problem to the user in
one plain sentence so it can be fixed.

## 6. Looks professional: every picture before the user sees it (Phases 5 and 6)

The user should never be the one who notices that a render is too shiny, that a test sits on a strange grey
background, that a box draft has a seam where the backdrop meets the model, or that a figure is tiny and half hidden.
Before you show **any** picture (a draft or final render, a lighting test, a box side, a box draft, a contact sheet
meant for the user), you look at it yourself, as a picky art director would, and fix what is off first.

### Measure: `review.py look`

```
PY SKILL_DIR/tools/review.py look renders/hero.png [--final]
PY SKILL_DIR/tools/review.py look art/front.png --box-side front --project PROJECT
```

prints one line per check and a `WARNING` line for what is clearly off (exit code 1), and writes
`<picture>_look.png` next to it: the picture and the same with its problem areas marked (magenta = blown out, blue =
crushed black, green = the subject's frame, red = an edge the subject touches, and for a box side the trim line in red
and the safe area in cyan). It measures:
- **Blown-out highlights** (pure white, no detail; more than about 1% of the subject is too shiny or too bright) and
  **crushed shadows**.
- **Exposure and contrast** (too dark, too bright, flat and washed out).
- **Colour cast** in grey and white areas (warm, cool, green, magenta). A scene full of tan or sand-coloured parts can
  trip it: then look whether the greys really look tinted.
- **Grain** in flat areas; it warns only with `--final` (drafts are grainy on purpose).
- **Sharpness** of the subject (out of focus, or a small picture scaled up).
- **How much of the frame the subject fills** and **whether it touches an edge** (cut off), from the alpha channel or
  a plain background; a **plain grey background** (a studio void); a **light fringe** around a cut-out subject.
- **Magenta placeholders** left in; for a box side also its proportions with bleed and its resolution. Text in the
  safe area and text contrast are not measured: check them on the contact image (no letters outside the cyan line).
A clean result proves little; a warning is never ignored: fix it, or say why it is intended (a close-up may touch the
edge on purpose).

### Look with your own eyes

Open the picture and its `_look.png` and go through this list. Compare with how a real retail box or catalogue
picture would look:
- **Lighting natural**: soft key light, gentle shadows; plastic looks like plastic, not wet or chrome-like; no blown
  white patches on studs, faces or white parts.
- **Colours true to the chosen parts**: the red is the red the user picked, white is white (not cream or blue), dark
  parts still show their shape.
- **Background**: the real box background or a transparent render pasted onto it; never a grey studio void unless
  that is the intended design. Lighting tests are shown on the background they will be used on.
- **No seams or halos** where a render meets a background: no light or dark outline, no hard edge where a pasted
  backdrop meets the base, ground and backdrop meet without a visible line.
- **Ground and shadows consistent**: the model stands on something, its shadow falls the same way as the light, all
  pictures on one box share one light direction.
- **Subject large and clearly readable**: the main scene fills the panel; every figure is big enough to recognise and
  not half hidden behind a part or cut off by the frame.
- **Nothing important cropped or hidden**: heads, hands with their items, the cat, the story moment.
- **Figures face the action** (or the camera on a portrait), not the wall.
- **Close-ups: one subject, nothing in front.** Each play-feature close-up or inset shows one clear subject or
  moment; no part, wall or other figure stands between it and the camera, nothing important is cut by the frame
  (rendered at the panel's proportion), a vehicle is seen three-quarter at its own height, the background softly
  blurred. Several things half hidden behind each other look random: re-shoot, `hide` what is in the way.
- **Every side tells something new**: the back shows the model from another side than the front; the ends and the
  top show the characters on their own or another moment, not the front's scene again.
- **Bands meet at the corners**: a band along the top runs round front, ends and back and meets at every corner at
  the same height (`box_preview.py` shows the corners); an end carries a change of depth in a smooth curve.
- **Consistent camera look across the box**: the same lens feel, height and light on front, back and sides.
- **Text readable from about 1 m**: big enough, high contrast against what is behind it, never over a busy part of
  the picture without a panel.
- **Layout aligned and balanced**: edges line up, margins even, nothing crowding the trim, the logo slot where it
  belongs.
- **Looks professional, clearly its own** (box sides): a brand corner (never an empty corner), a strong theme word,
  the age that suits the look, a picture rendered for this look, a story graphic on play looks; checked at shelf size
  next to the look's description (`box-art.md`, "Make it look professional").
- **No leftovers**: placeholders, "comes later" panels on a side you call finished, debug lines, file names.

Fix what you find (light, exposure, camera, crop, layout) and measure again. Show the picture only when both the
measurements and your eyes say it is good, and tell the user in one line what you checked ("I checked the light,
colours, sharpness and that nothing is cut off").
