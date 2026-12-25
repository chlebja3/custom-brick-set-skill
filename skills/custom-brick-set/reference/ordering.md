# Ordering the parts

Phase 4. You prepare the lists and the comparison; **the user creates accounts, logs in, pays and orders.**
Never handle passwords, fill a cart or press "buy" for them. Read `price-comparison.md` for the comparison method
and how to read each marketplace; `parts-czechia.md` has dated notes on shops for Czechia.

## Step 0: the Rebrickable API key (optional; asked once)
Everything except the BrickLink / Brick Owl wanted list works **without** an account: `parts.py` takes the LEGO
element ids from Rebrickable's public CSV catalog downloaded in Phase 0 and writes the Pick a Brick lists, the
checklist, the parts report and the `quotes.json` items. The wanted list is different: BrickLink numbers some parts
differently from LDraw (LDraw 6141 is BrickLink 4073; 3068b, 3069b, 3070b, 3062b are 3068, 3069, 3070, 3062 there)
and uses its own colour numbers (LDraw 2 Green is BrickLink 6, LDraw 27 Lime is BrickLink 34), and a wanted list
without colours matches **any** colour, so prices from it are meaningless. Only the Rebrickable API gives these ids
(`external_ids`), and it needs a free API key.

If `ROOT/tools/rebrickable_key.txt` does not exist, ask **once**, at the start of Phase 4, and only about this key:
- "For a ready BrickLink / Brick Owl shopping list I need the official BrickLink number of every part and colour.
  Rebrickable gives them for free with an API key from a free account. Without it I still make the LEGO Pick a
  Brick list, and we can look parts up on BrickLink by hand. Would you like to create the account?"
- **Declining is fine**: record it in `STATUS.md` Decisions and don't ask again. It says nothing about shop
  accounts (BrickLink, Pick a Brick, a figure shop): those are a separate question at ordering time, asked per shop
  when the user picks where to buy.
- On a yes, the **user** creates the account at rebrickable.com themselves and types their own password; you never
  see it. In their account: Settings -> API -> "Generate new key". They paste the key to you; you save it as the
  only line of `ROOT/tools/rebrickable_key.txt`. It is a private key: never put it in a project file or share it.
With a key the tool looks up each part once and caches the answers, including the colour table, in
`ROOT/tools/cache/rebrickable/`. It spaces its API calls 1.1 seconds apart: that is the documented limit of
Rebrickable's keyed API (about one call per second). Reading shop web pages stays at 2-3 seconds per page.

## Step 1: make the lists
```
PY SKILL_DIR/tools/parts.py PROJECT            # spares for tiny parts (default)
PY SKILL_DIR/tools/parts.py PROJECT --no-spares   # exactly the model
```
Outputs in `PROJECT/orders/`:
- `bricklink_wanted.xml` - a BrickLink wanted list with BrickLink part and colour ids (Brick Owl imports it too).
  **Only with the key**; without it the tool says so, and for BrickLink or Brick Owl you look up the few lines that
  matter by element id or part number and colour (Step 2), or the user decides to get the key after all.
- `pick_a_brick_upload.csv` - `elementId,quantity`, the file Pick a Brick's "Upload list" takes.
- `pick_a_brick_checklist.csv` - the same with part, LDraw colour, LEGO colour name and other known element ids,
  for confirming each line on the shop. Parts without an element id are only here.
- `parts_report.md` - totals, problems, the minifig torsos and a table of **all parts** (LDraw and BrickLink id,
  colour in LDraw / BrickLink / LEGO numbering, element, quantity, `quotes.json` item key) for checking bags and
  parcels.
- `quotes.json` - its `items` are filled (or refreshed) with one key per part and colour,
  `"BrickLink part|BrickLink colour"` (for example `"4073|34"`; without the key `"Rebrickable part|colour name"`,
  for example `"3001|Red"`) and the quantity; `job:` items, shops and prices already there are kept. Set `currency`
  when you start collecting prices (`price-comparison.md`).
`parts.py` stops before writing anything when there is neither a key nor the CSV catalog (download it, Phase 0), and
with a key when:
- Rebrickable answered 403/429 part-way: later parts would carry LDraw numbers (6141 instead of 4073). Wait an hour
  and run it again; answers so far are cached;
- a part has no BrickLink colour (it lists them; change the colour);
- Rebrickable does not know a part (it lists them; their BrickLink id would be an unchecked LDraw number). Swap the
  part for a known one, or look each one up on bricklink.com **with the user**; only after the user has checked them
  by hand run `parts.py PROJECT --unverified-ok`. They stay listed under "Unverified ids" in `parts_report.md`.
`project.json` -> `pieces` gets the piece count of the model (it goes on the box). With spares the order is larger
than the model; say both numbers so the user is not surprised ("the model has 412 pieces; you order 431 with
spares").
A minifig torso and the arms and hands on it count as one piece in `pieces` (a torso in a set comes assembled), but
the order files list the torso, arms and hands as separate parts, as the shops sell them (on BrickLink 973 is the
bare torso; 3818, 3819 and 3820 are the arms and hands). `parts_report.md` lists, per torso, which arm and hand
colours go with it, for when the user would rather buy a torso that comes with them.

## Step 2: design for price and availability (with the user's consent)
Before collecting all prices, find the **2-3 lines that drive the cost or the number of shops**: usually one rare
part or colour (a big plate in a colour made for only a year or two, or only in one set) and one high-quantity part
(dozens of 2x2 tiles). Check those few first, then offer near-identical alternatives and let the user choose:
- another colour for the base or the hidden parts;
- a different size of the same look (2x4 tiles instead of twice as many 2x2; one large plate or several smaller);
- a part the official shop stocks instead of a rare variant (a different cap, a newer mould).
Show the change as a variant in the studio before swapping. One such swap often decides whether one shop can supply
everything. Also suggest a few cheap spares of small parts: one lost tile can mean paying shipping again.

## BrickLink (the main marketplace)
BrickLink is a marketplace of many small shops. It has the widest choice of parts and colours.
1. **You** collect the prices from the public catalog pages, part by part, after the terms warning and the user's
   yes (`price-comparison.md`, "Rules first" and "BrickLink, part by part"; the same for Brick Owl and Pick a
   Brick, whether you read them in the browser, with the tools' fetching or through a subagent). No account is
   needed for that, and the user does nothing yet.
2. Only to buy, the **user** makes a free account (explain why; they type their own password) and uploads
   `bricklink_wanted.xml` (Want -> Upload), named after the project.
3. Optional extra check: BrickLink's **Easy Buy** on that list. The user runs it themselves while logged in; you may
   read the result with Claude in Chrome while they watch. You never click "order".
4. The cheapest single store is rarely the cheapest basket; see "splitting" below. Pieces that no store has in the
   colour go back to you: you propose an alternative part or colour and update the MPD.

## Brick Owl
Brick Owl is a smaller marketplace that imports the **same XML** (as a wishlist; its "Buy" button finds stores for
the whole list when the user is logged in). Useful as a second price check and for sellers in another country.
Same rules: the user has the account; you only compare.

## LEGO Pick a Brick
The official shop. It has fewer parts and colours and its stock changes, but it ships from the LEGO Group, needs one
parcel only and is simple to understand. It **does** take a list:
1. **Confirm each element first**, with the user, in their own browser (Claude in Chrome, or they paste what they
   see): search Pick a Brick for the design id (`pick-a-brick?query=3068`), open the part, choose the colour and
   read the price and the **element id**. Compare with `pick_a_brick_checklist.csv`. Design ids are sometimes
   renumbered, so a part may be sold only under its new number (example: the white round tile 2x2 98138 is sold as
   35381, element 6284572). Fix the element id in `pick_a_brick_upload.csv` where it differs; remove lines the shop
   does not sell (they go to BrickLink or Brick Owl).
2. Colour names differ from BrickLink: Pick a Brick uses LEGO's own names (the `lego_colour` column). For example
   "Dark Green" is BrickLink Green, "Bright Yellowish Green" is BrickLink Lime, "Bright Red" is Red, "Medium Stone
   Grey" is Light Bluish Gray, "Reddish Brown" is Reddish Brown, "Earth Blue" is Dark Blue.
3. The user uploads `pick_a_brick_upload.csv` under "Upload list" (in Czech "Nahrát seznam") and the bag fills.
4. **Before they pay, recheck the bag line by line** against the table in `parts_report.md`: element, colour and
   quantity. In a real order two quantities had swapped places in the list; only this check caught it.

## Marketplace facts (2026-11; check them again)
- BrickLink part pages show at most the **500 cheapest** listings; Brick Owl part pages show about **20** listings
  and no postage.
- Each BrickLink or Brick Owl store is a **separate parcel**: in Czechia about 75-130 CZK each (2026-11). A basket
  "all from Brick Owl" for a small set needed 6 shops: about 290 CZK of parts and about 660 CZK of postage.
- Stores have **minimum orders** (seen: 118, 500 and 734 CZK), and some sell some parts only in packs (a minimum of
  10 per colour for 1x1 round plates). Put those into `quotes.json` (`min_order`, the third price field).
- Store postage is often **not published**. Do not guess: compute the break-even ("this store beats Pick a Brick
  only if its postage is under about 105 CZK") and let the user ask the store.
- Official-shop delivery fees can depend on the basket (a service fee only under a value, free delivery from a
  value): `fee_under` and `free_shipping_over` in `quotes.json`.
- Marketplaces have outages. If a site is down, compare with the others and say so.

## Spares
Small parts get lost: studs, tiles, 1x1 plates, minifigure accessories. The default spares in `parts.py` cover
that. Do not add spares for big or expensive parts unless the user asks. Printed parts and rare colours: ask if
they want a spare when it is cheap, otherwise say that one lost piece would cost a new order.

## Splitting between shops
The comparison (`compare.py`) includes shipping, fees, minimum order and VAT, so it shows when two or three shops
beat one. Rule of thumb for the recommendation: a split is worth it when it saves more than a few euros **and** the
number of parcels stays at three or fewer. Each extra parcel is another delivery that can be late or lost.
Say how many packages will come. Local pickup (free, by arrangement) is a separate, labelled option: recommend it
only if the user can really collect.

## Shipping, VAT and customs
- **Within the EU:** prices at private-seller shops usually include VAT; business shops show VAT at checkout. No
  customs. Shipping is per shop.
- **From outside the EU** (the UK, the US, Hong Kong and others): import VAT and often a handling fee are charged
  by the carrier or at checkout, and the price table can be misleading. Ask the user to look at the checkout
  total, and put the VAT and fees into `quotes.json` (`vat_pct`, `customs_pct`, `fees`).
- Orders from several countries mean several customs processes. If the deadline is tight, prefer sellers in the
  user's own country or the EU.
- Registered or tracked shipping costs more but is worth it for a gift; mention it.

## Delivery times
Plan **2-3 weeks of buffer** between ordering and building: sellers take 1-5 days to pack, shipping takes 2-10
days, and one of several parcels is often late. Custom-printed figures take longer, often 2-4 weeks. Ask for the
deadline in Phase 1 and compare delivery days against it (`deadline_days` in `quotes.json`). Before holidays, check
the shops' last order dates.

## When the parts arrive
- Count them against `parts_report.md` together with the user: bags per colour help.
- Record the final piece count in `project.json` and `STATUS.md`; if it differs from what the box says, update the
  box piece-count text (the user's wording; ask which).
- Missing or wrong parts: tell the user which, and offer to draft a message to the seller (they send it).
