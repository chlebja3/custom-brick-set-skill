# Minifigures (Phase 2): from photos to figures

A minifigure is assembled from stock parts: hair (or headwear), head, torso (with arms and hands), legs, and perhaps
something held in the hand. The user chooses between **automatic from photos**, **manual**, and **custom-printed**
figures from a specialist shop. Say which you recommend and why, then let them pick. Photo files stay in the
project folder; when Claude reads a photo, it is sent to Anthropic as part of the conversation, and a figure shop
gets them only if the user sends them. Photos of other people only with their OK, or for a private surprise gift
that is never posted.

The figures are chosen **before the model is built** (Phase 2, then the model in Phase 3): the model does not exist
yet, so everything here works on the figures alone. They go into the model only in Phase 3, once the user has chosen
them (see "Into the model" below).

**Recommend stock printed parts first.** Ordinary printed heads, hair and torsos from the parts catalogue are cheap,
quick to get and look clean; custom printing costs more, takes longer and varies in quality. The way that worked in
practice: buy **2-3 cheap candidate heads per person** (stock faces cost little each) plus **one or two alternative
hairs**, and choose with the parts in hand. The spare heads and hair go into the box too, as extras. See "Buying
the figure parts" below.

The tool is `minifig_parts.py`. It finds parts by **title**, not by the LDraw library's categories (which are too
sparse for minifig parts). Kinds you can search:

| kind        | found by title starting with                                  | notes |
|-------------|----------------------------------------------------------------|-------|
| `hair`      | "Minifig Hair"                                                 | |
| `head`      | "Minifig Head"                                                 | faces are printed on the head |
| `torso`     | "Minifig Torso"                                                | printed clothes live here |
| `legs`      | "Minifig Hips" and "Minifig Leg" (the part is called "Minifig Hips and Legs") | search `legs` with no words to list all |
| `headwear`  | "Minifig Helmet", "Hat", "Headdress", "Cap", "Headwear"        | hats, caps, helmets |
| `accessory` | other titles starting with "Minifig " (glasses, tools, bags)   | held in the right hand by its bar |
| `animal`    | "Animal"                                                       | the cat in the park set |

Searching matches **all the words** you give, in the part number and the title, e.g.
`PY SKILL_DIR/tools/minifig_parts.py PROJECT search hair ponytail`. Try several words (`short`, `bob`, `swept`) and
the singular and plural; titles are English LDraw titles.

## Shortlist for the studio (the usual way)

When the studio runs, the user chooses in its Figures tab instead of from contact sheets:
1. From the photo, note hair (style, colour), face (glasses, beard, freckles, expression) and skin tone. Ask the user
   about each person's **hobbies, job and fun facts**: torso and legs come from those, not from the clothes in the
   photo, and so may a held item or a prop (see "Held item or prop?" below).
2. Search candidates as below and write `model/figures_shortlist.json`: per person the `photo` (**no photo**, an
   invented person or a pet the user only described: `description` instead, the user's own words verbatim, up to 600
   characters; the tab shows them as a card where the photo would be; never make such a card yourself), a few candidates (up to 8) per
   slot (`hair`, `head`, `torso`, `legs`, `extra` with ids H1…, F1…, T1…, L1…, X1…), each with `part`, `colour` and a
   one-line `reason` ("Binoculars: watches birds"), an extra made of two parts with a `top` (see "Held accessories"),
   your recommended `pick` (`"extra": "X0"` when nothing fits the scene: every person gets X0, "nothing in hand",
   first in the extra slot; list `{"id": "X0", "reason": "..."}` only to word it yourself), and `facts` (`photo`: what you saw,
   `told`: what the user said; short texts). Full format: `minifig_parts.py --help`; `examples/park` in the plugin
   repository has one. **Only buyable candidates** (see "Buyable before offered" below).
3. `PY SKILL_DIR/tools/minifig_parts.py PROJECT shortlist` checks the file (every problem listed at once) and
   publishes it. Ask in chat which combination they like; `studio.py PROJECT state` tells you what is on screen.
4. Asked for other options, change the shortlist and run `shortlist` again. When the user has chosen:
   `PY SKILL_DIR/tools/minifig_parts.py PROJECT pick` writes the combination each person has on screen (Claude's pick
   for anyone the user never touched) into `model/figures.json`; labels the user typed in chat go on the command line
   (`pick "Walker: H1 F2 T1 L1 X0"`). It prints one line per person (labels, "nothing in hand", where each came from)
   for `STATUS.md`, keeps each figure's `pose`, `hold` and `props`, and never touches figures that are not in the
   shortlist. Never type the parts over by hand. The figures go into the model in Phase 3 ("Into the model").
For a custom-printed part give the candidate a `standin` (the plain part): the 3D view cannot show prints.
**Torso prints in the library can differ from the real part** (another print version, a different detail). Before
rendering a printed torso for the box, compare the library part with the shop's photo of the part you will buy.

## Photo to figure, step by step

1. **Look at each photo** (they are in `PROJECT/photos/`). Note, in plain words: hair shape (short, long, ponytail,
   curly, bald, hat) and colour; skin tone; glasses; beard or moustache; usual clothes and their colours; anything they
   always carry. Write these notes into `STATUS.md` under the person's role in the set ("figure 1", not a real name, if
   the file may be shared; the user decides the names that appear on the box).
2. **Search** the parts that fit the notes: `search hair ...`, `search head ...`, `search torso ...`, `search legs ...`,
   and `search accessory glasses` if needed. Pick 4-8 candidates per kind.
3. **Contact sheet** of the candidates, with the part numbers under them, in a colour you choose (`--colour`, LDraw
   colour code: 70 reddish brown, 0 black, 14 yellow, 71 light grey):
   `PY SKILL_DIR/tools/minifig_parts.py PROJECT sheet hair 62810 3898 --colour 70` writes
   `renders/figures/sheet-hair.png`. Show it and ask which is closest.
4. **Figure file.** Write `model/figures.json`, one entry per figure:
   ```json
   {"walker": {"hair": ["62810", 70], "head": ["3626c", 14], "torso": ["973", 4], "legs": ["970", 0]}}
   ```
   `hair`, `head`, `torso` and `legs` are `[part number, colour]` (head, torso and legs are required); optional:
   `headwear`, `accessory` (none: an empty hand), `accessory_top` (a part stacked on the accessory, e.g. the scoops on
   a cone), `arms` and `hands` (a colour each; plain torsos get arms and hands added automatically), `pose`
   (`"sitting"` for a seated figure, see "Seated figures" in `modeling.md`), `hold` (written by `hold`) and `props` (see below).
   Use the exact part numbers and colour codes from the search. (The names above are only an example.)
5. **Preview.** `PY SKILL_DIR/tools/minifig_parts.py PROJECT preview figures.json` writes one picture per figure to
   `renders/figures/NAME.png`, and beside it `NAME.ldr`: the figure's parts as LDraw lines, origin under the feet. Show them (next to the photo if the user wants). The user **approves or swaps** parts;
   repeat from step 2 for the one part they dislike. Do not decide for them what "looks like me".
6. **Into the model** (Phase 3, only after the user has chosen): put each approved figure in the model as a sub-build
   named `NAME.ldr` (`modeling.md`): copy the lines of `renders/figures/NAME.ldr` (from `preview`) into the sub-build,
   so the held accessory and its `accessory_top` sit exactly as in the preview and both get ordered. Place each prop
   where the user said. Then run `catalog.py check` again: printed torsos and faces are the parts most likely to be
   gone.

**Held item or prop?** A held item is optional. Suggest one only where it fits what the person does **in this
scene** and how they stand or sit there: a mug for someone at a desk, a brush for someone tidying, binoculars on a
walk. A hobby that does not fit the scene (a microphone or a racket in an office) is better as a **prop**: the thing
placed in the scene near the person (a guitar on a stand by their desk, a racket against the wall, the cap they
always forget lying on a shelf, a mug on the desk). Make the extra's pick X0 then, and put the idea to the user. Once
they agree, record it in `figures.json` under the person: `"props": [{"part": "3899", "colour": 15, "what": "tea
mug", "where": "on her desk, left of the keyboard"}]`, `where` in the user's words; Phase 3 places it there (check it
is buyable first, rule 12, and that it stands on something, `modeling.md`). The tools check the props
(`preview`, `pick`) but do not place them.

**Held accessories.** The extra/accessory sits in the right hand's C-clip with its bar along the clip axis, as on a
real minifig. `minifig_parts.py` finds the bar: a bar-sized (8 LDU) cylinder along the part's y axis through its origin
means the usual LDraw convention (tools, brushes, shovels: grip at the origin, moved along the bar when the origin is
at its end, as on a turkey leg); otherwise a side or top handle along y is gripped at its middle (cups, cans). With no
bar along y, a round bar-sized tube in another direction is held instead (binoculars: one eyepiece tube in the clip,
the other beside the hand; a lantern by its top handle). The rest of the part is turned out of the clip's opening
(a cup's body, a lantern hanging below the hand), and further, within the opening, if it would run into the legs (a
suitcase). A part with no bar at all is held at its origin (a book by its spine).
**Some accessories cannot be held:** no bar for the clip to close on (balls, cupcakes, buns, plates, coins, a mug or
bag drawn without a bar), the hand inside them (croissants, laptops, an open book) or too big beside the body
(cauldron, surfboard, cake). `search accessory` marks them `[hard to hold: ...]`, and `shortlist` and `preview` warn
about them: prefer another extra, or check that one in the Figures tab yourself. `build_check.py` reports an
accessory that sticks into the hand (more than about 1.5 LDU off the clip's axis), the legs or anything else, but a
thin part grazing another thin part passes, so look at the held accessory in the Figures tab anyway.

**Held items made of two parts.** Some held items are two parts in real sets: shortlist them complete, never half.
An ice cream is the cone 11610 ("Cone 1 x 1 Inverted with Shaft", tan 19) with scoops 6254 ("Minifig Food Ice Cream
Scoops") or a swirl 15470 ("Plate 1 x 1 Round with Swirled Top") on its stud; an empty cone looks wrong. Give the
extra `"top": {"part": "6254", "colour": "15"}`; the tools stack the top on the item's origin (its lowest point
there), which fits the cone's top stud. For other pairs check the preview that the top really sits on the item.

**The user's choices stay as they chose them.** Hair, face, torso, legs, the held item and which hand holds it are
the user's decisions. Do not move an item to the other hand, swap it, put it on a table or drop it because the scene
would be easier that way; when the scene forces a change (a seated figure's cup would go into the table, see
"Minifig-scale sizes" in `modeling.md`), publish a Choice with pictures of two or three options ("keep the cup and
move the figure", "the cup on the table") and wait for the pick. Never empty a hand the user filled, or leave a
question unanswered, and carry on. When one change forces another, ask before both. A held item that looks odd in a preview is never fixed with a made-up
part file: say what looks wrong and offer real alternatives.

## Buyable before offered

A part in the library is not a part the user can buy: printed torsos and faces, hair in a rare colour, a small part
in one colour, flowers and other props often were never produced in that colour, are out of production, sell only
used or only in shops abroad. Finding that out after the user chose costs them rounds of choosing again. So **before
you offer any part or colour** (shortlist candidates, colour options, a swap, a prop):
1. `catalog.py PROJECT check` (or the catalog for that part and colour): is it produced in that colour at all?
2. A quick, polite look at the listings (`ordering.md`, `price-comparison.md`): is it sold new, and do shops ship to
   the user's country? A few pages, 2-3 seconds apart. Listings on BrickLink, Brick Owl or Pick a Brick only after the
   terms warning and the user's yes recorded in `STATUS.md` "Permissions" (see `price-comparison.md`); without it,
   check with `catalog.py` and other shops only and say "availability not checked" for those marketplaces.
3. Offer only those. If a part is worth offering anyway, label it plainly in its reason or note: "sold only abroad,
   about +3 EUR shipping", "used only", "few sellers". Never offer a part you know cannot be bought.
Check again before the user orders: stock changes.

## Buying the figure parts

- **Shortlist, then buy candidates.** For each person put 2-3 heads (different expressions or details) and 1-2 hairs
  on the wanted list, in addition to the picked torso and legs. They are cheap compared with the box, and choosing
  from real parts is easier than from renders. Spares go into the box.
- **Where.** A local single-parts shop (a shop selling loose parts by element, in person or online) is usually the
  quickest for a handful of figure parts; in the Czech Republic see `parts-czechia.md`. Otherwise the marketplaces in
  `ordering.md`. Check each printed part is in stock in the exact colour and print before the user orders.
- **Verify colours when the parts arrive.** A colour guessed from an element number or a catalogue entry can be wrong
  (a hair listed in a light brown can be dark brown in the shop's photo and in hand). Compare the real parts with the
  renders, fix `figures.json` and the shortlist colours, and render again before the box art is final.

## Manual path

The user knows what they want or likes browsing. Use the same `search` and `sheet` commands to show options; they
tell you the part numbers or point at pictures. You build the `figures.json` entry and preview it.

## Custom-printed figures

A few shops print real faces, hair and clothes on minifigure parts (or on whole figures), from the user's photos.
This is an option with either path; it costs more than stock parts and takes longer, and quality varies.
- **How to brief a shop.** The **user** sends the photos and the email (you never send anything). Draft it with them:
  which figure each photo is for, whether the head, the torso or the whole figure is printed, hair and clothing
  colours in words ("short brown hair, glasses, red jacket"), the quantity (one of each), the delivery deadline, and
  the country to ship to. Ask for an **approval proof** (a picture before printing) and the price including shipping
  and VAT. Use `price-comparison.md` to compare shops.
- **Ask for product photos.** When the figures arrive, or the shop sends a proof, ask for front and back photos of
  each printed part, on a plain background, in even light, taken straight on. These photos become textures.
- Never reuse a person's photo for anything but their own figure and the user's own set.

## Turning photos into textures (so renders show the real faces)

Two commands in `minifig_textures.py` (each takes a photo or a drawing; see "Clean drawn faces and torsos" below);
both write into `PROJECT/model/parts/`, which the model can use like library parts. The crop is a pixel box
`x0,y0,x1,y1` (left, top, right, bottom) in the photo; use a picture viewer or ask the user to tell you where the face
is, then **show the crop** and get a yes before using it.

- **Head with a printed face:**
  `PY SKILL_DIR/tools/minifig_textures.py PROJECT head NAME PHOTO --crop x0,y0,x1,y1`.
  The crop is stretched onto a face area 26 units wide and 28 tall (almost square), whose **top edge sits 7 units above
  the head's top, so it includes the stud area**: crop from just above the top of the stud, down to the bottom of the
  chin, straight on, with the head filling the width. The tool keeps only the print (dark lines, red lips, glasses,
  white teeth and lenses); yellow plastic, shading, glare and background become flat LEGO yellow, and the back of the
  head stays plain yellow. Photos with the figure tilted or lit unevenly come out dirty: ask for a better photo.
- **Printed torso or other part:**
  `PY SKILL_DIR/tools/minifig_textures.py PROJECT print NAME BASE PHOTO --crop x0,y0,x1,y1 [--face front|back]`
  wraps an existing part `BASE` (for example the torso number) in the photo, projected onto its front (default) or
  back. Crop to the part itself, edge to edge. The back print is not mirrored.
- Names are lowercased. Use the new part in `figures.json` or the model like any part number (`NAME.dat`).
- `--crop` may be left out: the whole image is used.
- The textures are for **renders only** (the picture on the box). The real parts are whatever the shop prints.

## Clean drawn faces and torsos (when photo textures look dirty)

Photo textures often look dirty on the box: baked-in shadows, glare, a slightly tilted print, an uncanny face. The
fallback that works is to **redraw** the print as clean flat shapes (outlines, eyes, mouth, the torso's design),
traced over your own photo of the part, or drawn with the shop's photo as a reference only, and use the drawing as
the texture:
- **Who draws.** The user in any drawing program, or you: write a small SVG or draw the shapes with Pillow's
  `ImageDraw` into a PNG, with the shop photo beside it as the reference. Keep it simple: flat colours, no shading.
- **Format.** A PNG (about 512 px across or more). An SVG must be exported to PNG first, e.g.
  `inkscape face.svg -o face.png -w 512` or `rsvg-convert -w 512 face.svg -o face.png` if one of them is installed
  (ask before installing anything).
- **Face:** draw on the head's yellow, or leave the background transparent (it becomes head yellow), framed like the
  photo crop above (the top includes the stud area). Then
  `PY SKILL_DIR/tools/minifig_textures.py PROJECT head NAME face.png --drawn`: `--drawn` uses the drawing as it is
  instead of filtering it like a photo (the filter would drop pale colours such as blush).
- **Torso:** draw edge to edge on the torso's colour, or transparent with `--fill RRGGBB` (the torso's colour), e.g.
  `PY SKILL_DIR/tools/minifig_textures.py PROJECT print NAME 973.dat torso.png --fill C91A09`. A drawing with
  transparent pixels and no `--fill` is refused: pasting it without its alpha would turn those parts black.
- **One drawing everywhere.** Use the same face drawing for the figure in every render and on every box side
  (front, back, badges, booklet), so the person looks the same throughout.
