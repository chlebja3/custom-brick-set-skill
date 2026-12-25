# Printing the box and the booklet

Phase 8. You explain, compare and draft; **the user sends emails, picks the shop, pays and collects.**
Czechia has dated shop notes in `printing-czechia.md`.

**Start the do-it-yourself route in parallel with the quote requests**, not after them. Quotes for one custom box
often take a week and many shops decline (minimum runs, capacity, a box that looks branded). Set a **decision date**
for quotes with the user (about a week before the deadline); in the meantime prepare the copy-shop files (below), do
the plain-paper fold test and buy the tools. A copy shop plus self-cutting is a realistic route on its own. Some print
shops decline brand-like art; respect that and print the version without the logo.

## What to order (in plain words)
**The box** (`print/box.pdf`; page 1 is the artwork with bleed, page 2 the cut and crease lines; a lid-and-base box
has two pieces, so four pages). **Every page has crop marks and a TrimBox and BleedBox**: the trim box is the cut
outline's bounding box, the bleed box 3 mm larger. Print shops ask for exactly this; say so in the email.
- **Board:** coated folding-carton board of at least **300 g/m2** (about 0.4 mm). Thinner folds badly and looks
  cheap; much thicker is hard to crease.
- **Lamination (optional):** one side only (the outside), **gloss** (like retail boxes) or **matt**. Not pocket
  lamination: that film wraps both sides and is too thick to fold. Matt coated card of 300-350 g without lamination
  also makes a good box (see the self-cut route).
- **Cutting and creasing:** a **die-cut with crease lines** (the shop cuts the outline and scores the folds), or
  **self-cut** (see the fallback below).
- **Perforation (push-tab box only):** a perforated half circle in each end lid, dotted on the line page. Ask the
  shop **before the files are final** whether their plotter or die can perforate; record the answer in
  `project.json` -> `print.perforation` (`true`/`false`). `preflight.py` fails until the answer is recorded (on `null` it says to ask the
  shop, on `false` that it cannot); then switch to `box.style` `end_flaps` and rebuild.
- **Gluing:** fold the net and **glue the side seam** (the glue flap). Shops can do this or leave it flat for the
  user; ask. The ends stay open with tuck flaps, so the user can put the set inside.
- **Quantity:** one. Ask the price for 1 and for 3; a spare is often cheap because setup dominates the cost.

**The booklet** (`print/instructions.pdf` and `print/instructions_imposed.pdf`):
- **Saddle-stitched** (stapled in the fold), trimmed on three sides after stapling, inside paper 130-150 g/m2
  coated, a heavier cover is optional. The page count is a multiple of 4 (`preflight.py` checks it).
- Send the **imposed** file when the shop does not impose for you; otherwise send the plain page-by-page file and
  ask them to impose it. Ask which.
- Ask for one proof copy when colours matter. Shops convert to CMYK, so bright blues and saturated greens can
  look duller than on screen.

**The files are RGB.** The tools write RGB pictures; the shop converts them. Never write "CMYK" in an email about
these files, and do not convert them yourself unless the shop sends its own colour profile and asks for it.


## The numbers you give the shop
Read them from the tools, never type "about". The studio's **Print tab** shows them per file and copies them as
one line ("Copy for email"); open it with the user before drafting any email to a shop.
- **Folded box size** W x H x D in mm: from `project.json` -> `box`.
- **Flat (cut outline) size and PDF page size:** `box_net.py` prints one line per piece, for example
  `box.pdf, net: page 498 x 410 mm at 300 dpi, cut [473.5 386. ]`: the page includes the bleed (3 mm on each side)
  and the crop marks; `cut` is width x height of the unfolded net in mm. A lid-and-base box prints a `lid` and a
  `base` line.
- With `--sheet`: whether the whole net fits the shop's sheet (SRA3 = 320 x 450 mm and others) or was split in
  two pieces (`box_<sheet>_parts.pdf`). Ask the shop which sheet they print on before choosing.
- **Booklet:** trimmed size, page count, paper, binding.
- A **deadline date** (the day the finished items must be in the user's hands; subtract a week for slack).

## One file per job
`box_net.py` also writes the box as **separately named files that say the medium and the number of copies**, so that
nothing gets mixed up at the counter:
- `print/A_box_CARD_<g>g_<n>pcs.pdf`: the art pages, to print on card (`project.json` -> `print.board_g`, default
  350; `print.box_copies`, default 2: one to keep and one spare or practice box);
- `print/B_template_PAPER_80g_1pc.pdf`: the cut-and-crease template on plain paper (for self-cutting);
- with `--sheet` and a split net, the same pair as `A_box-parts-<sheet>_...` and `B_template-parts-<sheet>_...`.
Change the weight or count in `project.json` and rebuild rather than renaming files by hand. The booklet has its own
files (`instructions.pdf`, `instructions_imposed.pdf`); tell the user which one the shop takes.

**File size.** Print PDFs at 600 dpi are often 30-60 MB, over the usual 25 MB e-mail limit. Use a file-transfer
service (for example WeTransfer, or a cloud-drive link) or the shop's upload form, and bring the files on a USB stick
too. A 300 dpi build (`print_dpi`) is about a quarter of the size and enough for most shops.

## The inquiry email: a draft the user sends
You write a **draft**; the user reads it, edits it and sends it from their own mail. Never send anything. The first
inquiry carries a **low-resolution illustrative preview only** (`print/preview_3d.jpg`, the `_preview` variant with
no logo), **not the print files**. Say that the print files follow once they pick a shop.

Template (fill every `<...>`; keep the numbers exact):

```
Subject: Quote request: 1 custom folding box + 1 booklet, needed by <date>

Hello,

I would like a quote for a single custom gift box (one piece) and a small booklet.
This is a private, one-copy gift, not for resale.

BOX
- Folded size: <W> x <H> x <D> mm, tuck-end box that opens at the short ends
- <Push tab only:> a perforated thumb tab in each end lid: can you perforate?
- Flat size of the cut outline: <A> x <B> mm
- PDF page size including 3 mm bleed: <C> x <D2> mm
- Board: coated folding carton, at least 300 g/m2, <colour> printing on the outside (4/0)
- One-sided <gloss/matt> lamination, cut and creased to my outline, side seam glued (or: supplied flat)
- The files are RGB PDFs at 1:1 with 3 mm bleed, crop marks and a TrimBox

BOOKLET
- <N> pages, trimmed size <X> x <Y> mm, saddle-stitched, <paper>

Quantity: 1 (and the price for 3, if you can).
I need everything by <date>.
Please tell me the price including VAT, the production time, and the delivery or pick-up option.
The attached picture is a low-resolution illustration only. I will send the print files
after I have chosen a shop. Can you also tell me which file format and colour profile you prefer?

Thank you,
<user's name>
```

The user chooses whether to ask for a proof and for a pre-press check of the file.

## Comparing quotes
Paste the replies to you. Put each into `orders/quotes.json` as a `job:box` or `job:booklet` item with `days`,
`shipping`, VAT and the quote date, then run `compare.py` (method in `price-comparison.md`). Besides the total,
weigh: production time against the deadline, who handles the glued seam, whether lamination is included, whether
they accept a one-piece order cleanly, and file-check delays (a correction can add days). Present the top 3 with a
recommendation and the date.

After the user picks a shop: re-run `PY SKILL_DIR/tools/preflight.py PROJECT`; it must say "ready to send". Re-run it
after every rebuild of a print file (the Print tab says "Changed since the last check" until you do). Then tell the
user exactly which files in `print/` to send (and which to leave out).

## The copy shop counter checklist
For a copy-shop job (the self-cut route, or a booklet), give the user this list:
1. **One file per job**, named by medium and copies (`A_box_CARD_350g_2pcs.pdf`, `B_template_PAPER_80g_1pc.pdf`,
   the booklet file). Bring them on a USB stick and also e-mail them to yourself, so the shop can download them if
   the stick fails.
2. Say: **"100 %, no scaling, do not trim"** (the shop's default "fit to page" shrinks the box). Name the paper for
   each file: card weight and matt or gloss for the box, plain 80 g for the template.
3. **Before leaving, measure** one known distance with a ruler: the distance between two crop marks (the cut size
   that `box_net.py` printed) or one panel width. A few millimetres off means the scale is wrong: ask for a reprint.
4. **Check every item at pickup** against the list: right number of copies, the template sheet is there (it is easy
   to forget, because it is plain paper), colours, nothing trimmed.
5. Ask for the booklet's three-side trim only after stapling (see below), or take the sheets and bind them yourself.

## Self-cut fallback (cheap, needs patience)
Possible when no shop takes a one-piece order at a sensible price, and worth preparing in parallel anyway. Expect a
plain, clean box, not retail quality.

**Fold test first (a rule, every time).** Print the box template on plain paper at home or the copy shop, cut it
out roughly, fold it and put the booklet and a bag of parts inside. It shows a wrong orientation, a flap that does
not close and a booklet that does not fit, before anyone pays for card.

**Materials and tools.**
- **Card:** matt coated card from a copy shop, **350 g** for the real box and **300 g** for a practice box, worked
  well without lamination (a 2026 project paid under 500 CZK for both boxes and the booklet). Copy-shop card feels
  thinner than packaging board of the same weight; for a heavy set add an inner card bottom. Lamination is optional:
  one side only, and never pocket lamination.
- **Blade:** a scalpel or a 9 mm snap-off knife with a fresh blade; an 18 mm knife is too coarse for small flaps.
- **Ruler:** a steel ruler. 30 cm was enough for a box of about 170 mm; for longer edges move the ruler carefully
  or use a longer one.
- **Mat:** a cutting mat, or a piece of corrugated cardboard.
- **Scoring tool:** a bone folder, an empty ballpoint pen or the back of a butter knife (blunt, never sharp).
- **Tape:** thin double-sided **acrylic** tape, 12-15 mm wide (see step 6).

**Steps.**
1. **Print** the art (`A_box_CARD_...pdf`) on card and the template (`B_template_PAPER_80g_1pc.pdf`) on plain paper.
2. Lay the template on the **printed side** of the card, matching the crop marks, and fix it with low-tack tape. Prick
   the corners and the ends of every fold line through both with a pin.
3. **Score before cutting**, from the **printed side**, through the paper template, on a hard table: two passes with
   the blunt tool along the steel ruler, the ruler on the box side of the line. Try the pressure on an offcut first:
   it should make a clear groove without tearing the surface. Without scoring, the print cracks along the folds.
4. **Cut**, from the printed side, in several light passes. Keep the ruler on the box side of the line, so a slip goes
   into the waste. Stop every cut exactly at the pin holes; do not run past corners.
5. **Pre-fold every crease** (fold it fully once and open it again) before taping anything.
6. **Tape the glue flap**: double-sided acrylic tape trimmed to the flap width. No foam tape (too thick, the box
   leans); water-based glue grips coated print poorly unless the surface is sanded, and a glue stick is too weak.
   Fold the box flat to position the flap exactly, then press it hard along its length.
7. **Close the ends**: dust flaps in first, then the lid, and the tuck flap goes **between the wall and the dust
   flaps**.

**Lids that keep opening by themselves.** Card springs back. What worked:
- re-crease the lid fold and the tuck fold flat, at 180 degrees, then bend the tuck to about 100-110 degrees;
- tuck it between the wall and the dust flaps (not in front of them);
- press the closed box under books overnight;
- if the dust flaps push the lid up, shorten them by 2-3 mm;
- finish with a small clear round sticker on each lid (retail boxes use them too).

**Cutting without a template.** `PY SKILL_DIR/tools/box_net.py PROJECT --dimensioned` writes PNGs into
`print/dimensioned/`: the net with every crease position and outer size in mm, the depth of every flap, and a zoomed
detail of each kind of flap with every corner point measured from the crease. On the printed card, the colour runs
3 mm past every cut line (the bleed), so **the cut is 3 mm inside the colour edge**, and most creases sit where two
colours meet (for example at the colour edge of the dust flaps). Show the PNGs on a screen next to the card.

## Office printer fallback (A4)
When neither a print shop nor a copy shop is possible, an ordinary colour printer can still do it:
`PY SKILL_DIR/tools/box_net.py PROJECT --a4` and `PY SKILL_DIR/tools/instructions.py PROJECT --a4` write to
`print/a4/`:
- `<piece>_template_A4_1to1.pdf`: the full-size template tiled over A4 sheets with 15 mm overlaps, numbered
  alignment crosses and a 100 mm check line on every sheet; `<piece>_template_A4_tiles.png` shows which sheet is which.
  Tape the sheets so the crosses lie exactly on top of each other, then use it as the template above. (A reduced,
  dimensioned template is useless for tracing; the tiles are 1:1.)
- `box_panels_A4.pdf`: the six sides at 1:1 with bleed and crop marks, as many per sheet as fit; each side is labelled
  with its size, to measure between the crop marks. Glue or tape them onto a plain card net cut from the template.
  A side larger than A4 is named in the output; print that one from `box.pdf` at a copy shop.
- `booklet_A4_duplex.pdf`: the booklet spreads two-up on landscape A4, scaled down to fit (the tool prints the scale).
  Print `booklet_A4_flip_test.pdf` first, duplex, with the setting you will use: turned over like a booklet page, BACK
  must be upright and the frames must line up. If BACK is upside down, print `booklet_A4_duplex_back_rotated.pdf`
  with the same setting.
**Always check the 100 mm line with a ruler** on the first sheet: printers love "fit to page".

## Booklet at a copy shop
Most copy shops staple and trim on request. Give them the imposed file, ask for a three-side trim after stapling
(otherwise inner pages stick out), and say how many copies. Allow a day. Print one spare booklet; it costs little.

## Binding the booklet yourself
When the shop prints the imposed sheets but does not bind (or with the A4 fallback):
1. **Cut** every sheet on its crop marks.
2. **Crease** each sheet along the centre (the dashed fold marks), from the **outside** of the fold, then fold it.
3. **Nest** the sheets, outermost first. For N pages (a multiple of 4) sheet k (k = 1 ... N/4) shows
   **N - 2k + 2 | 2k - 1** on its outside and **2k | N - 2k + 1** on its inside. For 16 pages the outsides read
   16|1, 14|3, 12|5, 10|7 (insides 2|15, 4|13, 6|11, 8|9); for 8 pages 8|1, 6|3; for 12 pages 12|1, 10|3, 8|5.
   `instructions.py` prints this order for the real booklet after every build.
4. **Staple** through the fold: open a stapler flat, staple from the outside through the fold into a piece of
   cardboard, then bend the staple legs closed by hand. Two staples, each about a quarter of the height from the
   ends. Or sew three holes with strong thread.
5. **Press** the booklet under books, then trim the fore-edge (the open side) by at most 1 mm with a steel ruler and
   a fresh blade, so the inner sheets that stick out are flush.
