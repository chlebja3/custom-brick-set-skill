# Parts in Czechia (optional regional notes)

Read this only when the user is in Czechia (or can collect in Prague). It is a snapshot of public information from
**2026-11**; shops change their prices, stock and rules, so treat it as a starting list and check the dates. Amounts
include VAT. These are general shop facts, not recommendations; compare real quotes with `compare.py` (see
`price-comparison.md`) and read `ordering.md` first.

## What a small order cost (as of 2026-11)
- For a set of about **140 parts**, the official Pick a Brick shop alone came to **about 650 Kč** including 150 Kč
  delivery. That beat a split over three Czech BrickLink stores (about 628 Kč, but three orders and three parcels)
  and a figure-parts shop plus Brick Owl stores (about 800 Kč).
- Each BrickLink or Brick Owl store is its own parcel at **about 75-130 Kč** to Czechia. An "everything from Brick
  Owl" basket needed 6 stores: about 290 Kč of parts and about 660 Kč of postage.
- Store minimum orders seen: 118, 500 and 734 Kč.

## LEGO Pick a Brick (CZ)
- Delivery **150 Kč**; a **150 Kč service fee only under 300 Kč** of goods; **free delivery from 1,400 Kč**
  (2026-11). In `quotes.json`: `"shipping": 150, "fee_under": {"goods": 300, "fee": 150}, "free_shipping_over": 1400`.
- About **7 working days**. Delivery to a home or office address only, no collection points. The carrier was
  probably DPD; the parcel can then be redirected in myDPD.
- Christmas cut-off in 2026 was **17 December**; check the current one on the shop before promising a date.
- "Upload list" ("Nahrát seznam") takes `pick_a_brick_upload.csv`. Colour names are LEGO's own (`ordering.md`).

## Minifigs.cz
- Single printed minifigure parts (heads about **16 Kč**) and common bricks. Its product codes contain the LEGO
  element id, which helps matching.
- Ships by Zásilkovna for about **69 Kč**, or pickup in Olomouc.
- Some parts only in packs: 1x1 round plates (6141 / BrickLink 4073) at a minimum of **10 per colour**. Put such a
  price in `quotes.json` as `[price, stock, 10]`.
- https://www.minifigs.cz

## Czech BrickLink and Brick Owl stores
- Several BrickLink stores in Czechia offered **Prague pickup by arrangement** (2026-11): find them with the store
  list for the country (`price-comparison.md`) and read each store's terms on `store.bricklink.com/<store>#/terms`.
  List such a store with `"pickup": "Prague, by arrangement"` so `compare.py` shows a pickup option next to the
  shipped one.
- Brick Owl also has stores in Czechia; a store's page shows where it is.
- Store postage is often not published: compute a break-even instead of guessing (`price-comparison.md`).
- If BrickLink is down, compare the others and say so.

## Ordinary toy shops
- Toy chains such as **Planeo** sell plain LEGO® baseplates (for example 11023) with pickup in a
  shop and no shipping. Worth checking for the one big plate of a scene.

## What did not help
- **Unbranded "baseplates"** on marketplaces are not LEGO parts, often ship from outside the EU
  and add customs. Say so if the user finds one cheap.

## Practical tips for Czechia
- Write to Czech stores in Czech or English; pickup is by arrangement, so the user writes first (you may draft the
  message; they send it).
- Count working days: parcels do not move at weekends, and December is slow.
- Nothing here is a booking; confirm prices, stock and pickup with the shop.
