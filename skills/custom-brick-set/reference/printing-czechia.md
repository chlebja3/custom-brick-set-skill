# Printing in Czechia (optional regional notes)

Read this only when the user is in Czechia (or can collect in Prague). It is a snapshot of public information from
**2026-11**; shops change their prices and rules, so treat it as a starting list and check the dates. All amounts
include 21 % VAT unless said otherwise. These are general shop facts, not recommendations; get quotes (see
`printing.md` for the draft email and `price-comparison.md` for comparing them). Corrections from real inquiries in
**2026-11/12** are marked "(checked 2026-12)".

**Lesson from those inquiries (2026-12):** of the box makers asked for one box, most declined (minimum runs, capacity)
or never quoted; in that project the round of e-mails took about a week. Start the copy-shop self-cut route **in parallel** with
the quote requests and set a decision date (see `printing.md`).

## What was found for a single box (as of 2026-11)
No shop publishes a price for one custom box in plain text. Most prices live in online configurators or by
quote. Typical figures:
- **One laminated, cut and creased folding box with 2-3 days' production:** a Prague packaging shop with a flatbed
  cutting table (plotter) quoted **about 1,200 Kč + 21 % VAT** (2026-11). It cut and creased from the supplied
  PDF, so no die was needed.
- **Estimate for a laminated carton from the web:** roughly 15-40 EUR per piece. This is an estimate, not a quote.
- **Self-cut route:** printing the net on two SRA3 sheets, laminating one side, then cutting and creasing by hand
  was estimated at about **450-650 Kč**. In practice (checked 2026-12) a copy shop printed the box on 350 g and 300 g
  **matt coated card without lamination**, plus the booklet, for **under 500 Kč** in total, and the box looked good.
- Setup dominates the cost: 3 boxes cost little more than 1, so a spare is cheap.

## Box makers
Several makers advertise small runs, but for a single custom box (checked 2026-12):
- **ON tisk** (Prague 4): advertises samples and prototypes from one piece, own die-cut lines, Invercote 300 g/m2
  board, lamination, spot varnish, folding and gluing; by quote only. https://www.on-tisk.cz
- **GoGoPrint.cz:** an online box configurator, but (checked 2026-12) only for sizes **25-200 x 25-100 x 25-100 mm**,
  a **minimum of 10 pieces**, and **no own die line** (its own box shapes only). A quote for 10 boxes of
  170 x 100 x 50 mm was **2,144 Kč incl. VAT**. Useful only if a standard shape and ten copies are fine.
  https://gogoprint.cz
- **Tisknisi.cz:** boxes from **50 pieces**. **Tria:** **50-100 pieces** minimum.
- A Prague **print agency** asked for 1:1 data with crop marks and a TrimBox (which `box_net.py` writes) and never
  sent a quote. Some print shops decline brand-like art; respect that and print the version without the logo.
- Many others need larger runs (as listed on their sites in 2026-11): Packhelp 30 pcs, PackMojo 100, e-abctiskarna
  100, DigiPACK 300.
- German web printers (for example WIRmachenDRUCK, CALINGO) make boxes from one piece, but transit time to Czechia
  is uncertain and artwork must be redone on their template.

## Copy shops for the self-cut route and booklets (Prague)
- **Copy General** (several branches): colour sheets up to 488 x 330 mm; list price (July 2024) about **30 Kč**
  per SRA3 or 488 x 330 sheet side, minimum order 199 Kč; fast sheet lamination gloss 25 um about 0.80 Kč/dm2 with
  a 300 dm2 minimum (about 240 Kč); says it makes brochures from 1 copy. A net that only just fits the 488 x 330
  sheet leaves about **5 mm** around the bleed (checked 2026-12), too little for crop marks and the press's
  unprintable edge; split the net with `--sheet` instead. https://www.copygeneral.cz
- **Carter Reproplus** (Prague 4): HP Indigo digital press (good for smooth gradients), maximum **printed area
  308 x 445 mm** (checked 2026-12), so only a
  two-part version of the net fits; coated board up to 350 g; by inquiry. https://www.carter.cz
- **SOVA COPY** (Prague 3) and **copycenter.cz**: colour A4 about 14-15 Kč per side, A3 duplex about 50 Kč;
  SOVA adds +50 % for large dark areas and +100 % for large black areas, which matters for dark booklet pages.
- No Prague shop publishes a price for plotter-cutting and creasing a single net; it is by quote only (the packaging
  shop above did it from the PDF). A steel die costs about 6.50 Kč per cm of line, which is too much for one box.

## Booklet
- A 16-page saddle-stitched booklet is routine work for a copy shop with a guillotine. Estimate **about 150-300 Kč
  per copy** (print plus stitching and trimming); this is an estimate.
- Ask for the **imposed file printed 2-up on SRA3** rather than on SRA4, because toner presses cannot print the
  outer 3-5 mm of a sheet and an SRA4 sheet would leave white slivers after trimming.
- Ask for a **three-side guillotine trim after stapling**. Allow a day, not a walk-in wait.
- Online fallback: print24.cz and Tisknisi.cz print custom-size booklets from 1 copy, but allow 5-8 working days.

## Practical tips for Czechia
- Write specs in Czech and English. Useful terms: **vlastní výseková forma** (own die line), **spadávka 3 mm**
  (bleed), **jednostranná lesklá laminace** (one-sided gloss lamination), **bigování / rýhování** (creasing / scoring),
  **slepení bočního spoje** (glued side seam), **brožura V1** (saddle-stitched booklet).
- Lamination is often excluded from express production, and a file correction can add up to 3 working days. Send
  the inquiry early.
- Ask the shop to **score after laminating** and to fold with the board's grain; heavy board with toner can crack
  along folds made across the grain.
- Avoid pocket lamination (125 um, wraps both sides, too thick to fold).
- Some print shops decline brand-like art. Respect that and print the version without the logo (see
  `legal.md`).
- Ready-made plain gift boxes of similar size (about 17 x 16 x 5 cm) cost about 50 Kč at some shops and make a
  handy size test.
- Nothing here is a booking; confirm prices, minimums and opening hours with the shop.
