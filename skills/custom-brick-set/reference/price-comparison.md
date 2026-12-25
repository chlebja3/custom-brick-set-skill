# Price comparison: parts, figures and printing

One method for every kind of purchase: the loose bricks, custom-printed figures and the printed box and booklet.
You collect prices, write them into one file, let `compare.py` do the arithmetic, and present the result. The user
decides and buys.

## Rules first
- **Never log in** to any shop, **never order**, **never fill a cart for the user**, and never enter payment data.
- If a shop's price optimiser only works when logged in, the user logs in themselves in their own browser. You may
  then read the page with them watching (Claude in Chrome), or they paste screenshots or text to you. You never see
  or handle a password.
- Fetch public pages politely: few pages, 2-3 seconds apart, cache what you read, and stop at the first 403 or 429
  (tell the user). Prefer a shop's own tools over crawling its catalogue.
- Every price is dated. Get the date from the `date` command and write it down.
- **Terms warning before any marketplace listing.** BrickLink, Brick Owl and LEGO Pick a Brick: before anyone reads
  their listings (you in the browser, the tools' polite fetching, or a subagent), give the user the terms warning
  (per shop below) and mention the official route: they upload the list and run BrickLink **Easy Buy** or the Brick
  Owl wishlist **"Buy"** themselves. Read only after their explicit yes, recorded in `STATUS.md` "Permissions".
  After the yes, reading the listings yourself is the normal path. A subagent's brief says whether the yes was
  given; without it, it reads none of these three sites.

## Without Claude in Chrome
`STATUS.md` records in Phase 1 whether Claude in Chrome is connected. When it is not, plan these paths from the
start (don't discover it at price time, and never ask or push the user to install it):
- **Public pages** (BrickLink and Brick Owl catalog pages, only after the terms warning and the user's yes, see
  "Rules first"; print shops' price lists and calculators): the tools' polite fetching (`legoset/polite.py`), within
  its limits (stop at the first 403/429). Delegate a sweep of many
  pages to a subagent that returns only the table of prices (see "Keep the conversation small" in `SKILL.md`).
- **Pages that need the user's browser** (Pick a Brick after uploading the list, BrickLink Easy Buy, a shop's cart
  total): the user uploads the file themselves (say exactly which file and what to click) and pastes the result as
  text, or saves the page and puts it in the project folder (`orders/`), and you read that. Ask for one page at a
  time, only for the 2-3 lines that drive the cost.
- Say once, plainly, which prices you read yourself and which come from what the user pasted, and date them.

## Step 1: list the candidates
Ask the user which country they live in and whether they have shops they already trust. Then list a handful of
candidates per job:
- **Parts:** BrickLink stores, Brick Owl, LEGO Pick a Brick (all three after the terms warning, see "Rules first"), and
  one or two local resellers. See `ordering.md`.
- **Custom figures:** the specialist print shops for minifigures (see `minifigs.md`).
- **Printing:** local print shops and online printers (see `printing.md`, and `printing-czechia.md` for Czechia).
- **Czechia:** `parts-czechia.md` lists dated regional parts sources (local stores with pickup, figure-part shops).

## Step 2: collect prices
**Collecting prices is your job: offer to read them yourself.** For BrickLink, Brick Owl and Pick a Brick, first
give the terms warning and mention the official route (the user uploads the list and runs Easy Buy or the wishlist
"Buy"); read listings only after their yes. Read the prices yourself, in this order:
1. Public pages: catalog pages per part (BrickLink, Brick Owl), Pick a Brick's element prices, public price lists and
   online calculators, read with Claude in Chrome or the tools' polite fetching (the three marketplaces only after
   the yes above). Read **what the page shows**, as a
   visitor would; do not call a site's hidden data endpoints or script requests with the user's cookies.
2. Only where a price really sits behind a login (e.g. a shop's whole-cart optimiser, or a final check of the totals
   in the user's own cart), ask the user for that one step: they log in themselves, and you read the page with them
   watching, or they paste the total. Say why their login is needed and that it is optional.
3. A quote by email, which the user requests (draft in `printing.md`) and pastes back.

Write down for each shop: unit prices per item, how many it has in stock, any minimum lot per item, shipping (and
from which value it is free), fees (and below which value they apply), any minimum order, local pickup, VAT or
customs for the user's country, delivery days, and the date of the quote.

## How to read each marketplace
Parts first need `orders/` from `parts.py` (BrickLink ids and colours; see `ordering.md`). Check the 2-3 lines that
drive the cost first (`ordering.md`, Step 2), then the rest.

**A shop's own tool is an optional extra check, not the starting point.** When the user has an account, BrickLink **Easy Buy** (on the uploaded wanted
list) and the Brick Owl **wishlist "Buy"** search stores for the whole list at once, with shipping estimates, after you have collected
the public prices. The user logs in themselves in their own browser; you read the result with Claude in Chrome while they watch, or they
paste screenshots. These were not tried in the source project; if they work, they save most of the work below.

**BrickLink, part by part** (public, no login), with Claude in Chrome in the user's browser:
- **Ask first, every project.** Before you or a subagent read any BrickLink listing (in the browser or with the
  tools' fetching), tell them plainly:
  BrickLink's terms of service forbid automated reading of the site, and their account could be banned for it.
  Offer the official alternative: they upload `orders/bricklink_wanted.xml` as a wanted list and use **Easy Buy**
  themselves (above). Go on only after their explicit yes, and record it in `STATUS.md` "Permissions".
- Catalog page per part and colour, "For Sale" tab, filtered:
  `https://www.bricklink.com/v2/catalog/catalogitem.page?P=3068&C=68#T=S&O={"color":"68","ss":"CZ","cond":"N","minqty":"78","rpp":"500"}`.
  `P` is the BrickLink part id, `C` and `color` the BrickLink colour id (both from `parts_report.md`); `"ss":"CZ"`
  means "ships to" the user's country (or `"loc":"CZ"` for stores located there); `cond` N = new; `minqty` = the
  quantity needed, so stores with too few drop out; `rpp` 500 rows per page.
- At most the **500 cheapest** listings are shown. Read the rows (store, price, quantity) from the page and copy
  them out as listings rows (below).
- Store terms and shipping: `https://store.bricklink.com/<store>#/terms` (often inside an iframe; read the frame).
  Minimum order and "minimum lot" are there too. A store's region (for local pickup):
  `https://www.bricklink.com/browseStores.asp?countryID=CZ`.
- Pace it like a person: a few seconds between parts, one tab, no parallel loading. Stop at the first block,
  error page or captcha and tell the user; never try to get past it.
- Then compare the store combinations (`compare.py` does this from `quotes.json`, Step 4).

**LEGO Pick a Brick** (public; one parcel), with Claude in Chrome:
- **Ask first** here too, in one line: the shop's terms may not allow automated reading, and the alternative is that
  the user uploads `orders/pick_a_brick_upload.csv` to the bag ("Upload list") and reads the total themselves. Read
  the pages (in the browser, with the tools or through a subagent) only after their explicit yes.
- `https://www.lego.com/<locale>/pick-and-build/pick-a-brick?query=<design id>` (for example `cs-cz`), open the
  item, choose the colour in the colour select, read the price and the element id. Colour names are LEGO's own
  (`ordering.md`). If the design id finds nothing, search the part name: the part may be renumbered.
- Delivery fee, service fee and the free-delivery threshold are on the shop's delivery help page and in the bag:
  put them in `shipping`, `fee_under` and `free_shipping_over`.

**Brick Owl** (public, but strict about automated requests):
- **Ask first** here too, in one line: automated reading may break the site's terms and get the user blocked; the
  alternative is the wishlist "Buy" in their own browser (above). Fetch (you, the tools or a subagent) only after
  their explicit yes.
- Part pages show only about **20** listings and no postage. Store pages give the store's terms and shipping.
- Fetch at most a few pages, **2-3 seconds apart, with a disk cache**, and stop at the first 403. After about ten
  quick requests Brick Owl blocked the address for hours; after a block, offer the wishlist "Buy" in the user's
  browser instead.

**Turning listings into `quotes.json`.** Write the rows you read into `orders/listings.csv` (or a JSON list) with
the columns `shop,item,price,qty,min_lot,url,date` (`item` = the `quotes.json` key such as `3068|6`; `min_lot`, `url`
and `date` may be empty), then
```
PY SKILL_DIR/tools/compare.py listings PROJECT/orders/listings.csv --quotes PROJECT/orders/quotes.json --currency CZK
```
It adds or updates the shops' prices (several lots of one item in one store become one offer at the highest of their
prices) and sets each listed shop's date. An existing shop must be in the same currency as the listings (else it stops;
give `--currency`). Item keys must be ones `parts.py` wrote; if `items` is still empty it says to fill them in.
New shops get `shipping` and `days` set to `null`, and `compare.py` refuses to run until you fill them in
from the store terms, or with an honest estimate that you mark as one.

## Step 3: write `orders/quotes.json`
Items are plain keys. **Parts use one convention: `"BrickLink part|BrickLink colour id"`** (for example `"4073|34"`
for a lime 1x1 round plate; made without the Rebrickable key: `"Rebrickable part|colour name"`, such as `"3001|Red"`). `parts.py` writes these keys and quantities into `items` and shows each key in
`parts_report.md` and in the `item` column of `pick_a_brick_checklist.csv`. Prices from BrickLink and Brick Owl
are read per BrickLink id and colour, so they map directly. A Pick a Brick price is per element: put it under the
`item` of that element's checklist line (for a renumbered element, the line of the part it replaces). Printing uses
`job:` keys (`"job:box"`, `"job:booklet"`); `parts.py` keeps them. Shape (park-set example, amounts in one base
currency):

```json
{
  "currency": "EUR",
  "rates": {"CZK": 0.041},
  "deadline_days": 21,
  "items": {"3001|5": 6, "3023|86": 12, "job:box": 1},
  "shops": [
    {"name": "Shop A", "currency": "EUR", "url": "https://example.com", "date": "2026-11-30",
     "prices": {"3001|5": [0.12, 200], "3023|86": [0.05, 500]},
     "shipping": 4.5, "fees": 0, "min_order": 5, "vat_pct": 21, "customs_pct": 0, "days": 5},
    {"name": "Print shop B", "currency": "CZK", "url": "https://example.com/print", "date": "2026-11-30",
     "prices": {"job:box": [1200, 1]}, "shipping": 0, "vat_pct": 21, "days": 3},
    {"name": "Official shop", "currency": "CZK", "url": "https://example.com/pab", "date": "2026-11-30",
     "prices": {"3001|5": [5, 999]}, "shipping": 150, "free_shipping_over": 1400,
     "fee_under": {"goods": 300, "fee": 150}, "days": 7},
    {"name": "Local store", "currency": "CZK", "url": "https://example.com/local", "date": "2026-11-30",
     "prices": {"3023|86": [1.5, 40, 10]}, "shipping": 89, "pickup": "in town, by arrangement", "days": 4}
  ]
}
```

- `prices[item] = [unit price, quantity available]`, or `[unit price, quantity available, minimum lot]` when the
  shop sells the item only in packs (for example at least 10 per colour): the tool then buys the whole lot and
  counts its cost. An offer whose minimum lot is bigger than its stock is ignored. A shop that lacks an item
  simply omits it.
- `free_shipping_over`: shipping is 0 when the shop's goods reach this value.
- `fee_under`: `{"goods": G, "fee": F}` adds the fee F only when the goods are below G (a small-order fee).
- Both thresholds compare **the goods as written in `prices`**: the sum of unit price x pieces bought, in the shop's
  own currency, before `vat_pct`/`customs_pct` and before any `min_order` top-up. So write the threshold the way the
  shop states it for those prices (gross prices, gross threshold). A `min_order` top-up does not avoid a
  `fee_under` fee: a shop with both charges the fee and the top-up when the goods are below both.
- `pickup`: `true` or a short note. The shop is then also compared as a separate option "NAME (pickup)" with no
  shipping, labelled in the table; recommend it only if the user can really collect.
- Unknown shipping or days may be written as `null` while collecting; the tool refuses to compare until they are
  filled in.
- `rates` converts each non-base currency into the base currency (required when a shop uses another currency).
- `vat_pct` and `customs_pct` are added on top of goods, shipping and fees; `min_order` tops the goods up to the
  minimum. `days` is the delivery time; with `deadline_days` set, slower options are marked LATE.
- Quote the price the user would really pay, including VAT if they are a private person.

## Step 4: run it
```
PY SKILL_DIR/tools/compare.py PROJECT/orders/quotes.json --max-shops 3 [--must "SHOP"]
```
It prints the table and the recommended split per shop, and writes `orders/quotes_comparison.md` next to the input.
`--max-shops` is the most shops it combines in one order (default 3); splitting an order often saves money but costs
several shipping fees, and the tool counts those. It first gives each item to its cheapest shop, then moves items
between the chosen shops while the whole bill drops, so a shop's minimum order or free-shipping threshold is filled
with parts instead of paid for nothing. `--must` keeps only options with that shop (e.g. the only seller of a part
the user chose). Don't write your own optimiser; if the tool misses a case, say so and use its numbers.

## Step 4b: look for a cheaper order yourself, before you present
The user should never have to ask "is there something cheaper?". Before presenting, go through this list and act on
what applies:
- **The best option uses every shop allowed** (the tool says so): run again with `--max-shops` one higher.
- **A shop is in the order for one or two cheap items** (its shipping costs more than the parts): look for those
  items in the other chosen shops, or offer a near-identical part or colour the other shops have (show it in the
  studio as a variant; the user decides, as in `ordering.md`, Step 2).
- **A part only sells from a new shop** (abroad, or one not in the order yet): collect that shop's prices for the
  **whole list**, not just that part. A shop that has the rare part often has others cheaper too, and may replace one
  of the other shops. Then compare with `--must` that shop.
- **Minimum orders and free shipping:** a shop paid up to its minimum anyway can take more parts at no extra cost;
  the tool does this, but check that its split makes sense to you.
- **Stores you haven't read yet:** if one or two lines drive the cost, read a few more stores for exactly those
  lines (other marketplaces, stores abroad with cheap shipping to the user's country).

**Never estimate what a choice adds** ("about +300 Kč from abroad") when you can compute it. When the user chooses
between options that change the order (one part or another, a seat or a stool, a local or a foreign seller),
collect the missing prices and run `compare.py` once per option (a copy of `quotes.json` per option). Then show
each option's real total next to it, before the user has to ask.

## Step 5: present
- Show the **top 3 options** with total, number of shops, delivery days and status (complete / incomplete / late).
- Give **your recommendation** in plain words, including whether splitting between shops is worth the hassle and
  what the deadline allows. Mention anything the numbers hide (a shop with bad reviews, a stock shortage that may
  change by tomorrow, customs paperwork).
- State the **date** of the comparison. Prices and stock move; if more than a few days pass before the user
  orders, offer to refresh.
- Save the result in `orders/` and a line in `STATUS.md`. Then the user orders; you wait.

## Honest limits
- Estimates are estimates: say "about" for anything not quoted, and mark which numbers are quotes and which are
  your estimates.
- A comparison that ignores shipping or VAT is wrong; if you cannot find a figure, say so and ask.
- A store that publishes no postage: give the **break-even** instead of a guess ("store X wins only if its postage
  is under about 105 CZK"), and the user can ask the store.

## Calibration (one real small order, Czechia, 2026-11)
For a set of about 140 parts, the official Pick a Brick shop alone came to about 650 CZK including 150 CZK delivery.
A split over three Czech BrickLink stores came to about 628 CZK, but meant three orders and three parcels, so the
single shop was recommended. A figure-parts shop plus Brick Owl stores came to about 800 CZK, mostly postage. For
small sets, one shop that has everything usually wins once postage is counted.
