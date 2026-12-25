# Box art: layout and compositing scripts

Phase 6. The box is a rectangular carton that **opens at both short ends** with tuck flaps and a glued side seam.
You compose the six sides (front, back, left, right, top, bottom) from the user's renders and the user's own
words. Retail boxes of building sets follow a few **looks** (layout grammars), one per kind of set; this guide describes
them only by their building blocks ("Box looks" below). The aim is an **original gift that looks as professional as
a real shop box**, yet is clearly its own and never presented as an official product. Copy the building blocks
(positions, hierarchy, kinds of elements), never any real box's artwork, logo, theme logo, wordmark, trade name or
trade dress, and never name a look after a real product line, franchise or maker.

## Box styles (`project.json` -> `box.style`)
The same six art files serve every style; only the net changes.
- **`end_flaps`** (default): tuck lids hinged on the front, dust flaps on the narrow sides, glue flap on the side
  seam. Opens and closes without damage; clear round stickers can seal the ends.
- **`push_tab`**: the same net plus a perforated half circle (about 20 mm wide) centred on the free edge of each end
  lid, drawn dotted on the line page. The buyer pushes the tab in once; afterwards the lid tucks like an end-flap
  lid. Needs a shop that can perforate (`print.perforation`, see `printing.md`).
- **`lid_base`** (only when the user asks for it): two trays, a full-depth lid that slides over a base. The box lies on
  its back: `front` is the lid top, `left/right/top/bottom` the lid walls, `back` the outside of the base bottom; the
  hidden base walls are filled with `theme.band` (else white). `box.w/h/d` is the lid's outer size; the base is
  smaller by a board allowance per side, so `fit_check.py` measures the base's inner space. `box_net.py` writes two
  pieces (`lid`, `base`); with `--sheet` each tray must fit the sheet on its own. `box_preview.py` shows the box
  lying down. The studio shows this style only when it is the project's style.
**Flap colour** (`box.flap_colour`): the tuck flaps and dust flaps are plain colour. The default is the header band
colour (`theme.band`), which looks deliberate on every box; without a band, each flap takes the **dominant** colour of
the panel edge it meets (`"edge"`). Set `"#rrggbb"` for any other colour. Never use an average of the edge: on a
detailed picture it comes out a muddy olive that looks like a printing mistake. The glue flap always stays white.
The studio's Box tab (`box_net.py PROJECT --geometry`) folds the styles in 3D with the art, open and closed; show it
when the user is choosing. `box_net.py PROJECT --draft` shows the box before all art exists (blank sides that say
"comes later", no print files): run it once the size is set and after every side you draft.

## Words come from the user
- Every creative text on the box is the **user's own wording**. You never invent a name, tagline, joke or warning.
- If the user wants ideas, offer a few clearly labelled as suggestions, **in the box's language** (`project.json` ->
  `"language"`, asked once in Phase 1; it may differ from the chat), and use only the one they pick.
- **Conventions take the retail default; don't ask.** Age mark ("6+" style, from the model's difficulty), piece-count
  format ("71 pcs" or the box language's usual word), the year, box size and style, band position, the small legal
  line (`legal.md`, "Legal line on the box", translated into the box language): apply the typical retail choice,
  say in one line what you chose, and let the user change it.
- **Never a list of texts to fill in.** Ask the creative texts (set name, tagline, character names, description) one
  or two at a time, ideally shown in place on a draft of the side with a magenta placeholder.
- Store final texts **verbatim** in `project.json` -> `"texts"` (and in the Decisions of `STATUS.md`). The scripts
  read them with `boxkit.text_of(project, "set_name")`. If a text is not decided yet it returns `None`: draw
  `boxkit.placeholder(...)`, a **magenta** box; `preflight.py` rejects any art that still has magenta.
- The user can also edit the texts in the studio's Box tab (Texts panel): the new wording goes into `texts`, the box
  is redrawn by the rebuild you registered (`studio.py PROJECT box-rebuild ...`, see `studio.md`), and `studio.py
  PROJECT state` lists the edit. It is their wording: keep it verbatim, only check that it still fits.
- Fonts are the bundled Liberation Sans (Bold and Regular) through `boxkit.font()` and `boxkit.fit_text()`; the
  theme word of the chunky play looks uses the bundled **Lilita One** through `boxkit.wordmark()` (below).

## Pictures: Blender renders for the box, raster only for drafts
Box art is made from **Blender renders** (Phase 5, `rendering.md`): real plastic, bevelled edges, soft shadows. A
box built from the flat raster previews looks like a computer drawing, not like a set from a shop. Use the raster
renderer only for layout drafts before the renders exist, and say so when you show such a draft.
Render for the box (the cameras of one box share `sun_from`, `exposure`, `rim`, `ground` and `world`):
- a **hero** shot of the whole model for the front (landscape, a long lens, a little above the figures' eye height),
  **with its ground and world in the same render** (camera fields `ground` and `world`, `rendering.md`);
- a **second angle** for the back (from behind or from the other side, so it shows something new), same ground and
  world;
- **2-3 play close-ups** (`fstop` 2.8-4 for a gently soft background): one subject each, e.g. the figures at the
  bench, the pet at the pond (see "Close-ups" below);
- **each figure alone**, standing, transparent (`"background": "transparent"`, no ground), for call-outs and
  cut-out heads (`hide` everything else, fov about 13, 800 x 800);
- for the **ends and the top**, the characters on their own or another moment from a **pose model** (one group per
  picture, each with its own camera; `rendering.md`), never the front's scene again;
- add `"track"` to the back camera: the `PX` lines say where each feature is, so the arrows point at it.
**Light every box picture the same way, like a product shot** (this, not post-processing, gives the clean, bright,
professional colour of a real box): leave `areas`, `look` and `view` out, so the picture gets the Standard view, a
warm sun (`sun` 3.0), the soft bluish-white sky (`sky` 0.5) and one small, strong fill light beside the camera (the
renderer's default when `areas` is missing); set `exposure` so the picture is **bright and clean but never blown
out**: start at -0.4 for a model with many white or light bricks (0 for a dark one) and check a draft with
`review.py look`: blown-out under 1% of the model, white bricks at about 235-245 with their shading still visible
(cups, table tops, faces). Too dull: exposure up 0.1, never extra big soft fills or a darker exposure to "calm" it
(grey, murky colours); too shiny (flat white blobs, glaring yellow): exposure down 0.1. Add a `rim` only for the dark
display looks. Final sizes follow the print size: the hero covers most of the front, so render it about
as many pixels wide as the front at `print_dpi`. Looks with a plain studio background (dark or white) use a
`ground` in that colour instead of a world; only figures and inserts are transparent.

## Rules for every box (any look)
A real test showed that a transparent render pasted onto a separately painted backdrop looks pasted on, however good
both are. These rules hold for every look:
- **No edge between the model and its world.** The ground (path, grass, pavement, floor, table top) runs under the
  model out to the edges of the side, and the model's own shadows fall on it. Nothing fades, glows or blurs at the
  model's edge; no white rim, no cut-out halo.
- **One perspective.** Ground and model come from **the same render** (camera `ground` and `world`,
  `rendering.md`), never a ground painted separately and lined up by eye.
- **Sharp near, soft far.** The ground near the model is sharp; only the distance (buildings, trees, sky) is out of
  focus (`fstop` 4-5.6 on the hero). Never blur the whole background evenly, and never blur the ground under the
  model.
- **A full, vivid world** behind: a real sky (a clear blue gradient, a few clouds), scenery that fits the set (a
  street, a park, a forest, a room), saturated like a product photo, not washed-out pastels. Exception: the looks
  that call for a plain studio background (dark or white), where the plain colour is the world.
- **The theme word sits on open, deep-blue sky.** Where the logo and theme word go on the picture (top left on most
  looks), keep the scenery low and soft below them: houses, trees and buildings stay under the lettering, never
  behind it, and the sky above is a deep blue (the default `world` sky, `#1c70d6` at the top to `#a8d6f6` at the
  horizon) rather than a pale one. If the camera shows tall buildings there, lower the backdrop (shorter houses in
  `art/world.png`, or a lower `world.lift`) or raise the sky (aim a little higher), before giving the word a block.
- **Texts stay readable** and inside the safe area: on a busy picture give them a colour block, a dark outline or a
  soft shadow behind them. The words come from the user (above).
- Paint the ground and world pictures in a small script (`art/ground.png`, `art/world.png`; Pillow is enough: slabs
  with joints, house fronts with windows, trees as soft shapes, a sky with clouds), or use photos the user owns.
  Keep them in the style of a printed backdrop: clear shapes, bright colours, no text, no real brand or shop name.
- **A band runs round the box.** A band or strip along the top edge continues round all four sides (front, right,
  back, left) and meets itself at every corner at the same height, colour and accent line. When the front's and
  the back's bands differ in depth, each end carries it from one depth to the other in a smooth curve, level at
  both corners: `boxkit.top_band(img, colour, boxkit.end_band_depths(side, front_mm, back_mm))`.
- **Every side tells something new.** The back shows the model from a different side than the front; the ends and
  the top never repeat the front's scene: show the characters on their own (one standing on one end, the others on
  the other end, everyone together on the top) or another moment, rendered from a pose model (`rendering.md`).
- **Close-ups** (play features, insets): each shows one clear subject or moment with nothing in front of it,
  rendered at the panel's own proportion so nothing important is cut off; a vehicle or product three-quarter at its
  own height like a product photo; the background gently soft. Never several things half hidden behind each other.
- **Frame the picture into the free space** between the text blocks with `fit_camera.py` (`rendering.md`) instead
  of shrinking or cropping the render afterwards.
- Raster drafts (before Blender) follow the same rules as far as they can: paint the ground under the raster
  picture in the same perspective (at least the same horizon line and colour), and say it is a draft.

## Make it look professional (every look)
A test with four looks of one set showed what makes a front look as finished as a box on a toy-shop shelf, and what
gives a home-made one away. Hold every look to these:
- **A brand corner, never an empty corner.** Where the look puts the logo there is always something. By default the
  side's script draws a **plain mark** (a coloured square, no lettering) with the **theme word** next to it; a logo
  file the user gives you goes into the logo slot in place of the square ("The logo slot" below). An empty corner
  or a lone set name reads as home-made.
- **A strong theme word**: the user's own. If they want ideas, offer two or three invented words as a Choice (text
  options with their own wording, hard rule 1; check that no toy line of that name exists, never a real line's or
  franchise's name), set big and heavy (extra-bold rounded sans, or spaced serif
  capitals for the adult looks), white or ink. The chunky play looks whose
  theme word is plain heavy capitals (sweep, three, figure, big, dream; bricks with a dark `fill`) set it by
  default with `boxkit.wordmark(img, "MAIN STREET", (x_mm, baseline_mm), cap_height_mm)`: the bundled Lilita One, **clean
  white heavy capitals with a short soft drop shadow** (dark navy at 45 %; `shadow=` takes another dark shade of
  the theme colour), cap height about 0.45x the brand square's side and cap-centred on it (about 16.5 mm next to a
  36 mm square on a 260 mm front, 11 mm on the top, 7.5 mm on a 60 mm end). That reads modern and stylish; no thick
  outlines or cartoon effects by default (`outline=` adds a keyline only where a busy picture sits behind the
  word). Only the font: never trace or imitate a real wordmark's letter shapes (no added hearts, dots or swashes).
  Looks that describe their own lettering below (scene, racer, action, pixel, movie) keep it, and display looks
  (collector, landmark, garden, art) keep their serif or thin faces. Fonts with an open licence only
  (the bundled ones, Ubuntu or URW base35 when installed, the user's own). A look may use its typical colours (a
  colour alone belongs to no one), but the theme word, the drawn mark and every picture are your own, never a real
  line's wordmark, logo or name: the box is clearly its own and never presented as an official product.
- **Retail type.** The age mark is the biggest text after the theme word (about 12-14 mm on a 260 mm front); the
  set name bold, 4.5-6 mm, broken by meaning ("A sunny day / in the park"), never a lone short word on a line;
  thin rules between age, name and piece count in a text column. No thin or light weights on a picture.
- **Age per look**: big bricks "1½+" to "2+"; play looks (band, sweep, scene, three, bricks, racer, action, movie,
  dream, pixel, figure, technical for children) "4+" to "12+" as the set suits; display looks (collector, landmark,
  garden, art, technical for adults) "18+". Never an adult look with a child's age. An age under 3 only for a set
  made of big bricks alone; any set with small parts (minifigures, normal bricks, accessories) gets a "4+" or higher
  and the small-parts warning in the small print: "Not for children under 3 years – small parts" (in the box's
  language; a conventional line, not a creative text).
- **A camera per look, not one picture for all.** Render the hero for the look: play looks close and dynamic (a
  three-quarter from above or below, fov 30-36, the model large and running off the bottom or one side, faces and
  the story moment big); a town set a little above the street with the street around; display looks a
  calm three-quarter with space around the model. Reusing one hero in several looks makes them all look generic.
- **A story moment** on play looks: one simple comic graphic drawn over the picture where the story happens
  (`boxkit.starburst` where something is hit or caught, `boxkit.thought_bubble` with what a character wants, a
  curved `boxkit.arrow` or motion arc). One or two per front, never on display looks.
- **The look continues round the box**: the band, strip or brand corner runs onto the ends and the top, the end
  repeats the brand corner, theme word, a small picture and the age; the top carries the theme colour.
- **Light, do not filter.** The box colour comes from the render's lighting (above): bright but never blown out, warm
  sun, small fill, clean whites. `boxkit.paste_render` adds only a very light finishing grade (`grade=0.3`: a touch of
  contrast, vibrance and clean whites, `boxkit.retail_grade`) before type, logo and flat colour areas go on; `grade=0`
  for a picture that is already graded, a drawing or a logo. Never use the grade to rescue a dark or flat render
  (render it again with the right light), never grade a whole finished side, and never push it: crunchy edges, halos
  round hair, glossy HDR plastic or neon colours look cheap. Compare against the ungraded picture once, at 100% too.
- **Check at shelf size.** Last, put the front (or `box_preview.py`'s 3D view) next to the look's description at
  about 600 px wide and ask: brand corner, theme word, age, name, pieces readable? One clear story? Does it look as
  finished as a shop box while being clearly your own? Fix and look again until yes.

## Box looks (`project.json` -> `box.look`)
Current retail boxes of building sets come in about fifteen looks, one per kind of set; kinds that share a
packaging grammar share a look here. Each look below is described only by its **building blocks** and typical
colours; the names are our own and neutral. Never name a look after a real product line, franchise or maker to the
user, never copy a real box's artwork, theme logo, wordmark or trade name, and never suggest a brand logo
(`legal.md`). A colour on its own is free to use; the theme word is always the user's own (or one of your
invented suggestions), never a real line's name. The rules for every box (above) hold for every look.

Most play looks share one grammar, the **brand corner**: a logo square at the top left with the theme word next to
it; under it a narrow **text column** (age mark big, thin rule, set name in two short lines, thin rule, piece count
big, often at the bottom left instead); the scene at full bleed; the theme colour as a frame (top strip and/or
left strip) that also covers the top face and the ends. The looks differ in the frame's shape and colour, the world
and how the characters appear. The ends (narrow sides) of every play look carry the frame colour, the brand corner
turned upright (logo above, theme word reading up the side) and one or two characters or details.

**Choosing.** In Phase 6, before the first side, pick 2-3 looks that suit the set and offer them as a Choice
(`studio.py PROJECT choice`, `studio.md`): each option is a **quick draft of the front with the user's own scene** in
that look (a raster picture or a Blender draft, the user's texts or magenta placeholders), with one line saying what
makes the look. Store the pick in `project.json` -> `box.look` (default `band`, so older projects keep their look)
and build every side from that look's blocks. For example: decision id `box-look`, options with ids `sweep`,
`scene`, `collector`, labels the neutral names ("Town corner"), files `art/drafts/look_sweep.png` and so on.
- A street, a shop, rescue or work vehicles, everyday people: `sweep`, `scene`.
- A home, a café, animals, a holiday, a couple's or friends' story: `scene`, `sweep`, `dream`.
- A house or animal that could be rebuilt into others: `three`. A tub of loose bricks or several small builds: `bricks`.
- A car: `racer` (a small car or two), `technical` (a big or working model), `collector` (a display car for an adult).
- A display piece for an adult: `collector` (anything), `landmark` (a real building or a city), `garden` (flowers,
  plants), `art` (a flat picture or mosaic to hang up), `figure` (one character as a chunky figure).
- An adventure: `action` (fighters, dragons, temples), `movie` (a big adventure story: space, magic, heroes, a
  jungle expedition, a bright game-like world), `dream` (fantasy, dreams, floating islands), `pixel` (a world built
  of cubes, in pixel-art style).
- A toddler (big bricks): `big`.

Each look lists: **world** (background and ground), **frame** (where the theme colour goes, its shape and typical
colours), **type** (theme word and set name), **cast** (how characters appear), **age** (where the age and piece
count sit), **logo** (the brand corner), **back**, **ends** and **camera**. Top and bottom of every look: the frame
colour; the top repeats the theme word, the set name and the age and shows the characters standing in a row (pose
model) or small pictures of the model; the bottom carries the user-worded small print (maker's name, year) and the
piece list. Keep text inside the safe area.

### `band` - Header band (the original look)
The plugin's first look, kept for older projects: a generic header band, not modelled on one current shelf style.
For a box that looks as finished as one from a shop, offer the looks below instead.
- World: the hero on a full-bleed world (camera `ground` and `world`; in a raster draft `boxkit.backdrop`).
- Frame: a **coloured header band** across the whole top (`boxkit.band`) with a thin accent line under it.
- Type: the theme word in small capitals and the set name big, both in the band.
- Cast: **round call-outs** (`boxkit.callout`) with name tags in an empty corner of the sky.
- Age: a white box at the top right of the band (`boxkit.info_box`: "6+" over "71 pcs"). Logo: top left of the band.
- Back: a thinner band; a large picture from another angle; 2-3 numbered play features (`boxkit.feature_panel`)
  with arrows (`boxkit.arrow`) to the spot; a short description, a small figure line-up, the small print.
- Ends: the band running on, a big picture of the characters on the same ground, the age-and-pieces box.
- Camera: about the figures' eye height, fov 20-30. The park example (`SKILL_DIR/../../examples/park/scripts/`)
  is this look.

### `sweep` - Town corner
For everyday town sets (police, fire, airport, trains, a town square). Default colours: **mid blue** (about
`#0d5aa8`) for the corner, white type, and for the curved edge a **lime line** (about `#a6d22e`).
- World: a busy, sunny town at full bleed: road or pavement under the model to every edge (kerbs, markings), city
  blocks or a harbour behind, out of focus, under a blue sky with light clouds (sunset for big sets).
- Frame: one colour **corner**: a strip along the top (about 6 % of the height) joined to a **column down the left**
  (about a quarter of the width) that reaches about half way down, then steps back to the left edge. The inner edge
  is a **staircase of brick-sized steps** (`boxkit.step_corner(img, blue, top_mm, side_mm, depth_mm, step_mm=5-7)`;
  a faint brick texture one shade lighter inside is optional). The other shape the user may prefer: one smooth
  S-curve from the top strip down into the column with a thin bright line along it (`boxkit.top_band(img, blue,
  (left_mm, right_mm), line=lime, reach=0.6-0.7)`). One shape per box.
- Type: the theme word big, heavy, white, right of the logo square in the strip (it may overlap the picture with a
  dark keyline). In the column, white: `boxkit.info_column` (age big, rule, set number or name, rule); the piece
  count big at the bottom left, on the picture, with a soft shadow.
- Cast: the figures in the scene, doing things. Optional: 2-4 **round portraits** with name tags at the top right
  (`boxkit.callout(..., name="Mia")`), or big hand-lettered names next to heads at the bottom corners.
- Badges: a small feature badge at a top or bottom corner ("lights", "with road plates"); for a sub-theme a light
  grey diagonal **tag down the right edge** with a one-word sub-theme in spaced capitals.
- Story: one or two comic graphics over the picture (`boxkit.starburst`, a motion arc with `boxkit.arrow`).
- Logo: the top left of the corner.
- Back: the same town from another angle at full bleed under a thin corner; 2-4 **inset panels** (square corners,
  white frames) with curved arrows showing what opens or moves; a hand icon where something turns.
- Ends: blue full height, the brand corner upright, one figure or vehicle on its own.
- Camera: a three-quarter from a little above (eye about 1-1.5 model heights up), fov 28-35, the model large and
  running off the bottom and right edges; `fstop` 4-5.6 so the town blurs.

### `scene` - Storybook world
For sets about everyday life with friends and family (homes, cafés, animals, holidays). Default colours: deep
**teal** (`#13616b`) and **purple** (`#5b2a86`) for the strips, magenta on the ends.
- World: a bright, saturated, storybook-real world at full bleed: a path or lawn under the model to the edges,
  flowering trees, pastel houses or water behind, a deep blue sky with soft clouds, warm sun. Small drawn extras on
  the sky (a smiling sun, sparkles, a kite) as if stuck on. The houses stay low (their roofs well below the logo
  and theme word, about the lower third of the sky band): the lettering sits on open, deep-blue sky, never on house
  fronts; on the ends and the back the same wherever a word or logo sits over the street.
- Frame: almost none on the front: a narrow dark-teal strip along the top edge with a soft wavy lower edge
  (`boxkit.top_band` with a small `sag_mm`), darkening to purple at the right; a purple **ribbon along the bottom
  right** under the character heads. The top face and ends carry the purple-teal colours.
- Type: a playful, rounded, colourful theme word (letters in two or three colours with a white keyline) next to the
  logo square, on the sky; the age, set number and name in a small white column under it, no box (soft shadow).
- Cast: **cut-out heads with names** (`boxkit.cutout_head`) in a row along the bottom right, overlapping the ribbon,
  each name in small capitals on the ribbon. A big set may add one **round inset** at the top right (a room inside).
- Age: in the white column at the top left; the piece count at the bottom left.
- Logo: top left, on the picture.
- Back: the same world from another angle; a row of 3-5 rounded close-ups of rooms and details with small arrows;
  a little drawn sun or sparkle.
- Ends: purple to magenta with teal, the theme word up the side, small pictures of the characters.
- Camera: the scene from the front and a little above, fov 25-35, the product-shot light (above).

### `three` - Three builds
For one set that builds three models. Default colour: warm **golden yellow** (`#f5b700`).
- World: a light, everyday place out of focus (a garden, a lawn by a house, a savanna for animals), ground to the
  edges.
- Frame: a yellow strip along the top and a yellow strip down the left (`boxkit.edge_strip`), the left strip
  printed with a small "3 in 1" turned upright. At the top right a tall yellow **hanging banner** (a strip from the
  top edge, about a sixth of the width, ending in a point or notch) holds a big **"3 in 1" badge** and below it the
  **two other builds**, each small in its own yellow-framed panel.
- Type: the theme word big, heavy, white with a dark keyline, next to the logo square; the column under it.
- Cast: none, or figures as part of the build.
- Age: big in the column; the piece count under it.
- Logo: top left, on the picture next to the strip.
- Back: the side split **diagonally into 2 large panels**, one per other build, each in its own scene; the badge
  again; a hand icon where something swivels.
- Ends: yellow, the three builds small, one above the other.
- Camera: three-quarter front, slightly above, fov 25-30, soft daylight.

### `technical` - Technical
For engineering models (working gears, pistons, steering). Two versions by age.
- **For adults (18+)**: no scenery: a **dark studio** (near black, a soft glow behind the model in its accent
  colour), the model on a dark glossy floor that mirrors it a little (`ground` dark, `rough` 0.2). A **bottom band**
  (about 12 % of the height) in a strong accent colour from the model (teal, red, orange), printed with a fine
  mechanical pattern (gears, beams) one shade darker. The set name in white, regular weight, sentence case, top
  left, two lines; the theme word small in the band at the left; "18+ | number | pieces" in one line at the right
  of the band; the logo square bottom left above the band; a scale mark ("1:8") as a small framed number at the top
  right. For a very special model: an all-dark box showing only the model's lit outline (a teaser).
- **For children (8+ to 10+)**: the brand corner and column at the top left on a dark charcoal box; the model big,
  driving or working, against a **motion-blurred** dark world (speed streaks, dust); a feature badge (remote
  control, working lights) at the bottom right.
- Cast: none.
- Back: the same dark studio, the model from the other side, a row of 3-4 framed close-ups of the mechanism and a
  **line drawing with dimensions** (width, height in cm); for children, arrows showing what moves.
- Ends: dark, the set name up the side, the band continuing.
- Camera: low (just above the floor), three-quarter front, fov 18-25; hard key light and a strong `rim`.

### `racer` - Racer
For one or two small racing cars. Default colours: **black** frame, white chequers.
- World: a **road at golden hour**: asphalt with markings under the cars to every edge, a city skyline, palm trees
  or a race track behind, out of focus, a warm evening sky.
- Frame: a **black strip** along the top and a broad black strip down the left, with a chequered-flag pattern
  fading into it.
- Type: the theme word in heavy italic capitals on a chequered stripe, next to the logo square; the column (age,
  number, car names, pieces) down the left strip.
- Cast: the drivers inside the cars, or one standing by; none in frames.
- Age: big in the left column; the piece count at the bottom of it.
- Logo: top left. A car maker's own logo only if the user supplies it or explicitly asks for it (`legal.md`), so
  normally none.
- Back: the cars again from the front; 3-4 **diagonal-cut panels** on the right and along the bottom (the cars from
  behind, details); a hand icon for parts that swap.
- Ends: black, the theme word up the side, a car from the side.
- Camera: **low** (wheel height), three-quarter front, fov 22-30, warm low sun from the side and a strong rim.

### `collector` - Collector
For display models for adults (buildings, vehicles, big ships and scenes). Default: black,
the band in a colour taken from the model.
- World: **black**, a soft coloured glow behind the model (one colour that suits the set: gold, plum, blue); the
  model on a black mirror floor so a faint reflection shows under it. A model on a baseplate: a transparent render
  (`floor` shadow catcher) over black with the glow and a faint pool of light reads better than a mirror floor.
- Frame: a **bottom band** (about 10 % of the height) in a colour from the model (gold, burnt orange, deep red,
  navy, sage; dark grey for space and sci-fi models) with a faint **relief pattern of bricks and plates** one shade
  lighter.
- Type: the **set's own title** at the top right, in a display face that suits the subject (spaced serif capitals,
  a script, a condensed sans), sometimes with a tiny line drawing or emblem above it; the theme word small in the
  band at the left.
- Cast: none on the front (figures only inside the scene).
- Age: "18+ | number | pieces" in thin type at the right of the band, separated by thin vertical bars.
- Logo: the logo square bottom left, just above the band.
- Back: black; the model from another angle, a grid of 4-8 small detail pictures in thin frames, a figure line-up
  if there are figures.
- Ends: black with a narrow tall shot of the model; the band continues.
- Camera: three-quarter front at the model's mid height, fov 20-29; one key light, `rim` strong, `sky` low (0.2).
  Leave space round the model; it is a display piece.

### `landmark` - Landmark
For a building or a city skyline as a display piece. Same grammar as `collector`.
- World: black, a warm glow behind the building, a black mirror floor.
- Frame: a **bottom band** in a muted colour of the place (sand, sage, sky blue) with a faint brick relief.
- Type: the building's or city's name in **spaced capitals** at the top right, under a small line drawing of the
  building, with the place (city, country) in tiny capitals under it; the theme word in the band at the left.
- Cast: none. Age: "18+ | number | pieces" at the right of the band. Logo: bottom left above the band.
- Back: a big other angle; a photo of the real place (only one the user owns), the model on a shelf at home, a
  **line drawing with dimensions**.
- Ends: black, a tall narrow view.
- Camera: high three-quarter view (looking down 25-35 degrees, like a model on a plinth), fov 18-24, warm key light.

### `garden` - Garden
For flowers, bouquets and plants in pots. Often a tall box.
- World: **black** with a soft coloured glow behind the plant in its own colour (warm orange behind orange flowers,
  wine red behind red); the plant or vase as a display object on a dark floor with a faint reflection.
- Frame: a **bottom band** in a soft muted colour (sage green, slate blue, deep red) with a faint brick relief.
- Type: the set name in a light, thin face (a light sans or a script), sentence case, at the top left or centre,
  with a tiny spaced-capitals collection word under it and a row of 3-4 small **round line icons** (flower
  outlines) above it.
- Cast: none.
- Age: "18+ | number | pieces" in the band, with a small icon if it makes several bouquets.
- Logo: bottom left above the band.
- Back: the plant on a table at home (a render), stems laid out, a few close-ups of the flowers.
- Ends: black, one tall stem.
- Camera: front-on, slightly above, fov 18-24 (long lens), soft key light from above and a gentle rim.

### `art` - Wall art
For a mosaic or relief picture to hang. A wide black box.
- World: **black**, the finished picture **face-on and flat** (no perspective), in its frame, large, with a soft
  shadow, taking the right three quarters.
- Frame: none; at most a soft coloured glow behind the picture.
- Type: the picture's title **huge, condensed, heavy, white capitals reading up the left side** (a small "THE" or
  first word above it, the artist or subject tiny at the foot).
- Cast: none.
- Age: "18+ | number | pieces" small at the bottom right under the picture; a small icon if it comes with
  something extra.
- Logo: bottom left.
- Back: the picture on a wall in a room (a render), details of the texture, the other pictures it can make.
- Ends: black, the title up the side.
- Camera: straight on, the picture square to the camera (orthographic or fov 15-20).

### `figure` - Buildable figure
For one or a few characters built as big chunky figures. A small, nearly cubic box.
- World: a backdrop from the character's world, plain and blurred (a starfield, a sky, a landscape), the figure
  standing big in the middle.
- Frame: a **black bottom band** (about 12 %) with a fine stud texture; at its right a **red numbered tile** (the
  set's number in the user's own series, white heavy numerals) and the character's name in white capitals before
  it.
- Type: the theme word in heavy white capitals next to the logo square at the top left; the small column under it.
- Cast: the figure itself. Age: in the column. Logo: top left.
- Back: the figure from behind and the side, the parts laid out, other figures of the series small.
- Ends: the character's world, the name upright, the numbered tile.
- Camera: front-on, slightly below the face, fov 20-26, soft studio light.

### `big` - Big bricks
For toddlers' big bricks.
- World: a **white box** with a large **illustrated panel** (rounded corners or an arched top): soft drawn hills,
  trees, houses, a sun and clouds in pastel colours; the model stands on a light painted ground in it.
- Frame: white; accents in primary colours. A big **circle in strong blue** in the bottom-left corner, cut by the
  edges, holding the age.
- Type: the theme word in round bold letters with a small mascot animal sitting on it, next to the logo square at
  the top left; the set name small under it.
- Cast: the figures as part of the model; the mascot can peek round the corner onto the end.
- Age: **very large** ("2+") in the blue circle, the piece count under it.
- Badges: a round **learning badge** at the top right (four small icons around a word of the user's).
- Back: a photo of children playing with the set (only the user's own photo) or the model again; a row of 4-5
  round learning icons with one-word labels.
- Ends: white with the mascot and one figure.
- Camera: front-on, slightly above, fov 25-30, flat bright light (`sky` 1, little contrast).

### `bricks` - Brick box
For a box or a plastic tub of loose bricks with ideas. Default colour: **sunny yellow**
(`#ffd500`).
- World: no scenery: the box is **plain yellow**; across the bottom a **heap of loose bricks sorted by colour in a
  rainbow** (red, orange, yellow, green, blue, purple, white, black), with **small builds** (an animal, a car, a
  flower, a house) standing on it or rising out of it.
- Frame: a row of **colour swatches** (little brick-coloured squares) along the bottom edge.
- Type: the theme word in heavy black or dark capitals next to the logo square; the column under it in dark ink.
- Badges: a round **"ideas inside"** badge at the top right; the piece count big in a corner badge.
- Cast: none, or one figure in a small build.
- Age: "4+" or "5+" in the column. Logo: top left.
- Back: more builds you can make from the same bricks, each in a rounded white frame.
- Ends: yellow, the swatch row, one build.
- Camera: front-on, a little above, fov 25-30, bright even light; render the heap and builds together.

### `action` - Action
For fighters and fantasy battles (mechs, dragons, temples). Default colours: **deep red** frame with
gold and orange energy.
- World: a dramatic, colourful place (a temple city, a canyon, a stormy sky) painted rich and deep, with **energy
  streaks**, sparks or swirls round the model; ground to the edges where it stands.
- Frame: a red strip along the top and a red strip down the left; a **fiery energy swoosh** (gold and orange
  flame-like strokes) bursting from the top right corner round the theme word into the picture.
- Type: the theme word big, heavy capitals with a metallic or outlined look, next to the logo square; a sub-title
  (the wave or story name) small in spaced capitals under it; the column under that.
- Cast: a **line-up of all figures**, small and full-length, along the bottom edge with names under them, and the
  figures in action poses in the scene.
- Age: in the column. Logo: top left.
- Back: the same world from another angle; 2-4 inset panels at the top with arrows showing the play features in
  order; hand icons where something spins.
- Ends: red with flame streaks and one character big.
- Camera: low and close for drama, fov 28-35, coloured rim light (`rim` 300-500).

### `movie` - Adventure world
For big adventure stories (space, magic, heroes, jungle expeditions, a bright game-like world). One grammar, a frame
chosen by genre. Every frame is a generic graphic device in the set's own colours (`theme.band`, `theme.accent`),
never the look of a particular film, book or game.
- World: the story's world at full bleed (a desert planet, a starfield, a castle at night, a jungle, a sunny
  game-like land), the model at a dynamic angle (flying, charging, tilted); ground only when it stands.
- Frame, one of:
  - **Space adventure**: a deep starfield; the top-left corner dark, cut off from the picture by a **bold diagonal
    band with a thin double stripe** in the set's own two colours, running from the top edge to the left edge
    (`boxkit.corner_wedge` twice, with `line`).
  - **Magic at night**: a deep night sky with a **glowing curved light trail** round the model in the accent
    colour; the title in a serif face; a narrow dark strip down the left.
  - **Comic action**: a light strip along the top and down the left printed with faint **comic panels and halftone
    dots**; a **speech or impact burst** (`boxkit.starburst`) where the action happens; the theme word heavy and
    white on a block of the theme colour.
  - **Jungle expedition** (dinosaurs, wild places): a **leafy strip** along the top and down the left, with a small
    **footprint motif** repeated along it.
  - **Bright game world**: a **chunky rounded frame** in a sunny colour round the picture and round
    **collectible-coin style badges** for the piece count or a feature; a light, sunny world behind. Generic shapes
    only: no characters, items or level pieces from a real game.
- Type: the title big next to the logo square (the user's title, in a bundled face that suits the genre); the
  column under it.
- Cast: a **line-up of small full figures** with names along the bottom right, standing on the picture (no strip);
  in a magic or adventure box, one or two **big character close-ups** at the right edge (renders of the user's
  figures, never actors or licensed artwork).
- Age: "9+" to "12+" in the column. Logo: top left.
- Back: the scene from another angle, the figures in front; 4-6 inset panels at the top in rounded frames with
  arrows (opening hatches, hidden rooms).
- Ends: dark or the frame colour, the title up the side, one character.
- Camera: dramatic three-quarter, low or high, fov 24-32, a strong key and coloured rim.

### `dream` - Dream world
For dreamy fantasy sets (floating islands, dream creatures, flying machines). Default colours: **deep navy**
(`#1b2a6b`) with white clouds.
- World: a fantastic place on a **floating island** or in the clouds, often at night or dusk, vivid colours, odd
  creatures, soft swirls of light.
- Frame: a navy strip along the top and down the left printed with **swirling wavy lines** (a few shades of blue),
  and the picture sits in a window with a **puffy cloud edge** along the top and the bottom
  (`boxkit.cloud_edge(img, navy, y_mm, puff_mm=7-10, side="top", outline=light_blue)` and again `side="bottom"`).
- Type: the theme word big, white, heavy, with a dreamy touch (a swirl in one letter); the
  column under it in white on navy.
- Badges: a round badge at the top right in the accent colour, with a few words of the user's.
- Cast: the figures in the scene; on the top face a row of small heads with names.
- Age: in the column. Logo: top left, on navy.
- Back: the same world, inset panels with arrows, the creatures' other forms.
- Ends: navy with swirls, one character big, the theme word up the side.
- Camera: three-quarter from slightly above, fov 28-34, bright warm light, colourful rim.

### `pixel` - Block world
For worlds built of cubes, in pixel-art style. Colours: the set's own theme colour (any strong colour) with a darker
shade of it.
- World: a world of cubes (a cave, a village, a forest), evenly lit, the ground of blocks to the edges; your own
  colours and textures, never a real game's blocks, items or characters.
- Frame: a strip in the theme colour along the top and down the left with a **pixel edge**, a stepped edge of square
  cells breaking into the picture (`boxkit.pixel_edge(img, colour, depth_mm, cell_mm=4-6, rough=2, side="top",
  shade=darker_shade)`, and `side="left"`); the column sits on a block of the theme colour at the bottom left.
- Type: the theme word in **blocky pixel-art capitals** of your own (built from squares), white or the accent
  colour with a dark outline, next to the logo square; the age, number, name and pieces in white at the bottom left.
- Cast: the figures in the scene; one big character peeking in at the left edge.
- Age: big at the bottom left. Logo: top left.
- Back: the world from another angle, inset panels with arrows, the blocks that come apart.
- Ends: the theme colour with the pixel edge, a character, the theme word up the side.
- Camera: three-quarter from slightly above, fov 26-32, even game-like light.

### How to mix
- A look is a set of blocks, not a template: keep its world and camera, then swap single blocks when the set calls
  for it (a town set with cut-out heads, a collector box with a scene world behind the model, a racer in daylight).
  Change at most two blocks, and keep one look's type and colour logic across all six sides.
- One colour system: the theme colour (`theme.band`) and one accent (`theme.accent`) for every strip, band, frame
  and badge; the world brings the other colours. `project.json` stores them as **hex codes** (`"#0d5aa8"`), never as
  a description ("blue, like the town boxes" goes into `STATUS.md`): `boxkit.canvas`, `box_net.py`,
  `box_preview.py`, `preflight.py` and `studio.py box-rebuild` stop at once on anything else, naming the key.
- Characters appear one way per box: call-outs, cut-out heads or a line-up, not two of these on the same side.
- A set for young children (4+) in any play look: a simpler scene and the age in a big round badge at the bottom
  left.
- An adult version of a play subject (a big castle, a starship, a game-like scene for 18+) takes `collector`, not the
  play look with "18+".
- Whatever the look, the age and piece count, the user's words and the small print follow "Words come from the user".
- Check readability: a name that fits comfortably on the front should be readable from about a metre away.
- **In the style of a set the user loves** (private gift): if the user asks to adapt a look toward the style of a
  particular set or franchise, follow their direction for that private box. Never add real logos, wordmarks or
  franchise names on your own (only a file the user supplies or explicitly asks for, `legal.md`), and remind them
  once that such a box must not be sold or posted.

## Writing a per-project compositing script
There is no box-art generator command. For every project you write short Python scripts in `PROJECT/scripts/`
(for example `scripts/make_front.py`; every helper you write for the project goes there too, never only in the
scratchpad, which can be wiped) using `boxkit.py`, which is a library in `SKILL_DIR/tools/`, not a CLI.
Run them with the project's Python (`PY`) and the environment variable `SKILL_DIR` set to the plugin folder
(`SKILL_DIR=... PY scripts/make_front.py`; on Windows `set SKILL_DIR=...` first). The studio's box rebuild sets it
itself. Write the path you know at creation only as the fallback, so the scripts keep working after a plugin update
moves the plugin folder. Typical script:

```python
import os
import sys
from pathlib import Path
from PIL import Image, ImageDraw
SKILL_DIR = Path(os.environ.get("SKILL_DIR", "SKILL_DIR"))   # the second "SKILL_DIR": the real path at creation
sys.path.insert(0, str(SKILL_DIR / "tools"))
import boxkit
from legoset.project import load

project_dir = Path(__file__).resolve().parent.parent       # PROJECT/scripts/ -> PROJECT
project = load(project_dir)
img = boxkit.canvas(project, "front", "#ffffff")
boxkit.gradient(img, "#9ad0f0", "#e8f6ff")
boxkit.band(img, 3, 40, project["theme"]["band"])
draw = ImageDraw.Draw(img)
name = boxkit.text_of(project, "set_name")
if name is None:
    boxkit.placeholder(img, (60, 12, 200, 34), "SET NAME")
else:
    boxkit.fit_text(draw, (60, 12, 200, 34), name, 700, "white")
boxkit.logo_slot(img, (12, 10, 52, 34), None, preview=True)
boxkit.paste_render(img, boxkit.trim(Image.open(project_dir / "renders/hero-final.png")), (10, 45, 255, 190), "bottom")
boxkit.save_side(img, project_dir, "front")
```

Public functions you will use (all `box_mm` tuples are `(x0, y0, x1, y1)` in millimetres on a canvas that starts at
the outer edge of the bleed):
- `side_size(project, side)` trim size of a side in mm; `canvas(project, side, colour)` a blank image of that side
  **with 3 mm bleed** at the project's `print_dpi`; `mm(v)` converts mm to pixels.
- `safe_area(project, side)` the rectangle where text and logos stay (5 mm inside the trim line). Keep all words
  and badges inside it.
- `font(size_mm, weight)`, `fit_text(draw, box_mm, text, weight, fill, align)` fits wrapped text into a box at the
  largest size that fits.
- `band`, `gradient`, `rounded_panel`, `badge` (round portrait with a ring), `paste_render` (keeps the shape;
  anchor `top`, `centre` or `bottom`; `cover=True` fills and crops; returns `(x_mm, y_mm, mm_per_pixel)` so a `PX`
  position of the render maps onto the canvas), `trim(render)` (crops a transparent render to the model;
  `with_offset=True` also returns the crop's `(left, top)` corner in the render).
- Retail pieces: `backdrop(img, sky_top, sky_bottom, ground, horizon_mm)` the sky-and-hills background;
  `callout(img, render, centre_mm, d_mm, fill, ring)` a round figure call-out; `feature_panel(img, render, box_mm,
  number, accent, ink)` a numbered play-feature picture; `number_badge`; `arrow(img, start_mm, end_mm, colour)` a
  curved arrow with a white outline; `info_box(img, box_mm, "6+", "71 pcs", fill, ink)` the age-and-pieces box;
  `vertical_text` for a set name along a narrow side.
- Blocks of the other looks: `edge_strip(img, colour, top_mm, side_mm, side="left", line=None)` the theme colour
  as a strip along the top edge and down one side (either width may be 0; `line` adds a thin accent line inside);
  `corner_wedge(img, colour, corner="top-left", w_mm, h_mm, line=None)` a triangle of theme colour in one corner;
  `cutout_head(img, portrait, centre_mm, height_mm, name=None, ink, name_outline, outline="white", share=0.5)` a
  character's head and shoulders cut from a transparent standing-figure render, with a white outline, a soft shadow
  and the name in capitals below (returns the box it covers).
- `top_band(img, colour, depth_mm, line=None, line_mm=1.6, sag_mm=0)` a band along the top edge whose lower edge
  is `depth_mm` below the canvas top, or `(left, right)` depths with a smooth curve between them, level at both
  corners; `sag_mm` bows the middle down. `end_band_depths(side, front_mm, back_mm)` gives an end's `(left, right)`
  so its band meets the front's and the back's (use their depths at the corners).
- `step_corner(img, colour, top_mm, side_mm, depth_mm, step_mm=5, run_mm=None, line=None)` the town corner: a top
  strip and a left column joined by a staircase of brick-sized steps; `cloud_edge(img, colour, y_mm, puff_mm=8,
  side="top", cloud="white", outline=None)` a frame edge of puffy clouds; `pixel_edge(img, colour, depth_mm,
  cell_mm=4, rough=2, side="top", shade=None)` a strip with a blocky edge dripping into the picture.
- The look of the project: `legoset.project.box_look(project)` (`box.look`, default `band`).
- `placeholder(img, box_mm, label)` the magenta "missing" marker; `MAGENTA` is the colour `preflight.py` hunts for.
- `save_side(img, project_dir, side)` writes `art/<side>.png` and refuses an image of the wrong size.

Pointing an arrow at a spot of a render (the back's play features):
1. Add `"track": [part-name prefixes]` to that camera. The render prints `PX key x y` lines: pixel positions in the
   full render, before any trim.
2. Trim with the offset: `pic, (left, top) = boxkit.trim(render, 0, with_offset=True)`.
3. Paste it: `x, y, per_px = boxkit.paste_render(img, pic, box_mm, "bottom")`.
4. The spot on the canvas, in mm, is `(x + (px - left) * per_px, y + (py - top) * per_px)`. Draw
   `boxkit.arrow(img, start_mm, spot, accent)` from the edge of the feature panel to it.
If the render was cropped or scaled before (a smaller copy), crop and scale the `PX` positions the same way first.

Before the Blender renders exist (or when the user has no Blender), the built-in raster renderer gives a flat
preview to try the layout with. It is a draft only: tell the user the box will use the Blender renders.

```python
from legoset import project as projects
from legoset.ldraw import library
from legoset.mpd import Model
from legoset.raster import render

lib = library(project_dir)
placements = Model.load(project_dir / "model/set.mpd").placements(lib)
parts = [(ref, col, m) for ref, col, m, _ in placements]
picture = render(parts, lib, yaw=-35, pitch=32, px_ldu=3.0)[0]      # a PIL image with alpha
boxkit.paste_render(img, picture, (10, 45, 255, 190), "bottom")
```

A complete set of such scripts lives in `SKILL_DIR/../../examples/park/scripts/` (the plugin's `examples/park/`):
they use the Blender renders in `examples/park/renders/` (made with the camera files there) and fall back to the
raster preview when a render is missing. Prefer two or three small scripts (one per side) over one big one so a
change touches only one side.

## The logo slot and the two versions of every side
`boxkit.logo_slot(img, box_mm, user_logo, preview)`:
- with the **user's own logo file** it pastes that image, centred and scaled;
- with `user_logo=None` and `preview=True` it draws a thin dashed grey outline (the empty slot);
- with `user_logo=None` and `preview=False` it draws nothing.

**When `project.json` -> `"logo"` is set, every script writes two files per side**:
- `art/<side>.png`: the logo pasted in. This is the version for **printing**.
- `art/<side>_preview.png`: the logo slot left as the dashed placeholder. This is for **previews and inquiries**.
(Save the second one by saving the image to that path yourself, since `save_side` writes the plain name. Both
images must be the same size.)
`box_preview.py` reads the `_preview` files when the project has a logo, and only reads the real art with
`--with-logo` (for the user's own eyes; never for sharing). The studio's Box tab (`box_net.py --geometry` or
`--draft`) always shows the real art with the logo: it runs only on the user's machine. Without a logo there is just `art/<side>.png`, and the
slot is simply left empty.

## Approve every side
- Show each side as soon as it is done (a small PNG is enough) and get a yes before the next.
- Keep the previous version when redoing a side (`front_v1.png`); overwrite the real file only after a yes.
- After all six: `PY SKILL_DIR/tools/fit_check.py PROJECT`, then `box_net.py` and `box_preview.py` (commands in
  SKILL.md, Phase 6). **Check every panel's orientation on the net**; the box opens at the short ends.
- Final print art must have the real wording (and logo, if any). Never build `box.pdf` from placeholder art.

## A logo in the slot
The slot holds a logo file only when the user gives you one or explicitly asks for one; never suggest a brand logo.
Everything else is in `legal.md` ("The logo rule").
