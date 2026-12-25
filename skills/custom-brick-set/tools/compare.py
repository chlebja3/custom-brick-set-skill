#!/usr/bin/env python3
"""Pick the cheapest sensible way to order, from shop quotes Claude wrote into quotes.json.

    python compare.py QUOTES.json [--max-shops 3] [--must SHOP ...]
    python compare.py listings LISTINGS.{json,csv} --quotes QUOTES.json [--currency CZK] [--date YYYY-MM-DD]

Pure computation (no network). The same format serves part, printing and figure shops. Items are opaque keys:
parts use "BrickLink part|BrickLink colour" (such as "4073|34", written by parts.py), print jobs "job:box".
prices[item] = [unit price, qty available] or [unit price, qty available, minimum lot]. Per shop optionally:
free_shipping_over (goods value), fee_under ({"goods": G, "fee": F}: fee F when the goods are below G) and pickup
(true or a note: the shop is also offered as a "(pickup)" option with no shipping). Both thresholds compare the goods
as written in prices (shop currency, before vat/customs and before the min_order top-up). Items are first
given to their cheapest shop, then moved between the chosen shops while the whole bill drops (filling a minimum
order or a free-shipping threshold instead of paying for nothing). `listings` merges extracted marketplace rows
(shop, item, price, qty, optional min_lot, url, date) into quotes.json.
"""
import argparse
import csv
import datetime
import itertools
import json
import sys
from pathlib import Path

import legoset  # noqa: F401  (switches the console to UTF-8)

TOP = 10
PICKUP = " (pickup)"


def rate_of(quotes: dict, currency: str) -> float:
    if currency == quotes["currency"]:
        return 1.0
    if currency not in quotes.get("rates", {}):
        raise ValueError(f"missing exchange rate for currency {currency} (add it to 'rates')")
    return quotes["rates"][currency]


def offer(prices: dict, item: str) -> tuple:
    """(unit price, stock, minimum lot) of an item; the minimum lot defaults to 1."""
    price, stock, *lot = prices[item]
    return price, stock, (lot[0] if lot else 1)


def expand(shops: list) -> list:
    """The shops plus a pickup variant (no shipping, labelled) for each shop with "pickup"."""
    out = []
    for s in shops:
        for key in ("shipping", "days"):
            if key in s and s[key] is None:
                raise ValueError(f"{key} of {s['name']} is unknown (null); fill it in, or an honest estimate")
        out.append({**s, "base": s["name"]})
        if s.get("pickup"):
            out.append({**s, "base": s["name"], "name": s["name"] + PICKUP, "shipping": 0,
                        "pickup_note": s["pickup"] if isinstance(s["pickup"], str) else "collect in person"})
    return out


def assign(quotes: dict, names: tuple, rates: dict, shops: dict) -> tuple:
    """Fill each item from the cheapest offer first (per piece actually needed, so a minimum lot counts), spilling
    over when stock runs out. assignment[item][shop] = pieces bought (a minimum lot can exceed the need)."""
    assignment = {}
    missing = {}
    for item, wanted in quotes["items"].items():
        left = wanted
        open_shops = [n for n in names if item in shops[n]["prices"]]
        while left > 0 and open_shops:
            best = None
            for n in open_shops:
                price, stock, lot = offer(shops[n]["prices"], item)
                take = min(left, stock)
                if take <= 0 or stock < lot:      # a pack bigger than the stock cannot be bought
                    continue
                bought = min(stock, max(take, lot))
                cost = price * bought * rates[n] / take
                if best is None or cost < best[0]:
                    best = (cost, n, bought)
            if best is None:
                break
            _, n, bought = best
            assignment.setdefault(item, {})[n] = bought
            left = max(0, left - bought)
            open_shops.remove(n)
        if left > 0:
            missing[item] = left
    return assignment, missing


def costs(s: dict, goods: float, r: float) -> dict:
    """One shop's bill in the base currency; goods are in the shop's currency."""
    shipping = s.get("shipping", 0)
    if s.get("free_shipping_over") is not None and goods >= s["free_shipping_over"]:
        shipping = 0
    fees = s.get("fees", 0)
    if s.get("fee_under") and goods < s["fee_under"]["goods"]:
        fees += s["fee_under"]["fee"]
    topup = max(0.0, s.get("min_order", 0) - goods)
    tax = (goods + shipping + fees + topup) * (s.get("vat_pct", 0) + s.get("customs_pct", 0)) / 100
    return {k: round(v * r, 2) for k, v in
            {"goods": goods, "shipping": shipping, "fees": fees, "topup": topup, "tax": tax}.items()}


def bill(assignment: dict, names: tuple, rates: dict, shops: dict) -> dict:
    """Per-shop costs of an assignment in the base currency."""
    breakdown = {}
    for n in names:
        s = shops[n]
        goods = sum(offer(s["prices"], item)[0] * parts[n] for item, parts in assignment.items() if n in parts)
        breakdown[n] = costs(s, goods, rates[n])
    return breakdown


def total_of(breakdown: dict) -> float:
    return sum(sum(b.values()) for b in breakdown.values())


def improve(quotes: dict, assignment: dict, names: tuple, rates: dict, shops: dict) -> dict:
    """Move whole items between the chosen shops, or swap two items' shops, while the total bill drops.
    Cheapest-first per item ignores the bill as a whole: a shop below its minimum order is paid for anyway (so more
    items there cost nothing extra), and a free-shipping threshold or small-order fee can make a dearer piece cheaper.
    Every shop keeps at least one item."""
    def fits(item: str, shop: str) -> int:
        """Pieces bought when the whole item goes to shop, or 0 when it cannot."""
        if item not in shops[shop]["prices"]:
            return 0
        price, stock, lot = offer(shops[shop]["prices"], item)
        bought = max(quotes["items"][item], lot)
        return bought if stock >= bought else 0

    def owner(a: dict, item: str) -> str:
        parts = a.get(item, {})
        return next(iter(parts)) if len(parts) == 1 else None

    def valid(a: dict) -> bool:
        return all(any(n in p for p in a.values()) for n in names)

    best = total_of(bill(assignment, names, rates, shops))
    improved = True
    while improved:
        improved = False
        trials = []
        items = [i for i in quotes["items"] if owner(assignment, i)]
        for i in items:
            for dst in names:
                if dst != owner(assignment, i) and fits(i, dst):
                    trials.append({i: {dst: fits(i, dst)}})
        for x, i in enumerate(items):
            for j in items[x + 1:]:
                si, sj = owner(assignment, i), owner(assignment, j)
                if si != sj and fits(i, sj) and fits(j, si):
                    trials.append({i: {sj: fits(i, sj)}, j: {si: fits(j, si)}})
        for change in trials:
            trial = {**assignment, **change}
            if not valid(trial):
                continue
            cost = total_of(bill(trial, names, rates, shops))
            if cost < best - 1e-9:
                assignment, best, improved = trial, cost, True
                break
    return assignment


def floor_of(quotes: dict, assignment: dict, names: tuple, rates: dict, shops: dict) -> float:
    """A total no rearrangement of these shops can go below: each item at its cheapest price among them, plus the
    shipping of shops with no free-shipping threshold."""
    goods = 0.0
    for item, parts in assignment.items():
        need = sum(parts.values())
        goods += min(offer(shops[n]["prices"], item)[0] * rates[n] for n in names if item in shops[n]["prices"]) * need
    return goods + sum(shops[n].get("shipping", 0) * rates[n] for n in names
                       if shops[n].get("free_shipping_over") is None)


def build(quotes: dict, names: tuple, rates: dict, shops: dict, bar: float = float("inf")) -> dict:
    """The option for this group of shops; the whole-bill improvement is skipped when even its floor is above bar."""
    assignment, missing = assign(quotes, names, rates, shops)
    used = [n for n in names if any(n in parts for parts in assignment.values())]
    if len(used) < len(names):
        return None
    if not missing and floor_of(quotes, assignment, names, rates, shops) < bar:
        assignment = improve(quotes, assignment, names, rates, shops)
    breakdown = bill(assignment, names, rates, shops)
    option = {"shops": list(names), "assignment": assignment,
              "total": round(total_of(breakdown), 2), "breakdown": breakdown,
              "days": max(shops[n].get("days", 0) for n in names), "complete": not missing}
    if missing:
        option["missing"] = missing
    deadline = quotes.get("deadline_days")
    option["late"] = deadline is not None and option["days"] > deadline
    return option


def options(quotes: dict, max_shops: int = 3, must: tuple = ()) -> list:
    if not quotes["items"]:
        raise ValueError("quotes.json has no items: run parts.py (it writes the part items) or add job: items")
    if not quotes["currency"]:
        raise ValueError("quotes.json has no base currency: set 'currency' (for example CZK or EUR)")
    quotes["shops"]
    variants = expand(quotes["shops"])
    shops = {s["name"]: s for s in variants}
    rates = {s["name"]: rate_of(quotes, s["currency"]) for s in variants}
    names = [s["name"] for s in variants]
    unknown = [m for m in must if m not in {s["base"] for s in variants}]
    if unknown:
        raise ValueError(f"--must names no shop in quotes.json: {', '.join(unknown)}")
    found = []
    for size in range(1, max_shops + 1):
        for subset in itertools.combinations(names, size):
            if len({shops[n]["base"] for n in subset}) < size:     # a shop and its own pickup variant
                continue
            if any(m not in {shops[n]["base"] for n in subset} for m in must):
                continue
            done = sorted(o["total"] for o in found if o["complete"])
            option = build(quotes, subset, rates, shops, done[TOP - 1] if len(done) >= TOP else float("inf"))
            if option:
                found.append(option)
    found.sort(key=lambda o: (o["late"], not o["complete"], o["total"], len(o["shops"]), o["days"]))
    return found


def describe(opt: dict) -> str:
    text = " + ".join(opt["shops"])
    if opt["late"]:
        text += " (LATE)"
    if not opt["complete"]:
        text += " (INCOMPLETE)"
    return text


def render_split(opt: dict, cur: str) -> list:
    lines = ["", "## Recommended split", ""]
    for n in opt["shops"]:
        b = opt["breakdown"][n]
        items = [f"{item} x{parts[n]}" for item, parts in opt["assignment"].items() if n in parts]
        extra = "".join(f", {k} {b[k]:.2f}" for k in ("fees", "topup", "tax") if b[k])
        lines.append(f"- **{n}**: goods {b['goods']:.2f}, shipping {b['shipping']:.2f}{extra} = "
                     f"{sum(b.values()):.2f} {cur}. {', '.join(items)}")
    return lines


def render_table(opts: list, quotes: dict, max_shops: int = 3) -> str:
    cur = quotes["currency"]
    lines = ["# Price comparison", "", f"All amounts in {cur}. Deadline: "
             + (f"{quotes['deadline_days']} days." if quotes.get("deadline_days") is not None else "none."), "",
             "## Quotes", "", "| Shop | Quote date | URL | Terms |", "|---|---|---|---|"]
    for s in quotes["shops"]:
        terms = []
        if s.get("free_shipping_over") is not None:
            terms.append(f"free shipping from {s['free_shipping_over']} {s['currency']}")
        if s.get("fee_under"):
            terms.append(f"fee {s['fee_under']['fee']} {s['currency']} under {s['fee_under']['goods']}")
        if s.get("pickup"):
            terms.append("pickup: " + (s["pickup"] if isinstance(s["pickup"], str) else "collect in person")
                         + f" (option \"{s['name']}{PICKUP}\", no shipping)")
        lots = [f"{item} x{offer(s['prices'], item)[2]}" for item in s["prices"] if offer(s["prices"], item)[2] > 1]
        if lots:
            terms.append("minimum lots: " + ", ".join(lots))
        lines.append(f"| {s['name']} | {s['date']} | {s['url']} | {'; '.join(terms) or '-'} |")
    lines += ["", f"## Options (top {TOP})", "", "| # | Shops | Total | Days | Status |", "|---|---|---|---|---|"]
    for i, o in enumerate(opts[:TOP], 1):
        status = ", ".join((["complete"] if o["complete"] else ["INCOMPLETE, short: " + ", ".join(
            f"{k} x{v}" for k, v in o["missing"].items())]) + (["LATE"] if o["late"] else []))
        lines.append(f"| {i} | {' + '.join(o['shops'])} | {o['total']:.2f} | {o['days']} | {status} |")
    good = [o for o in opts if o["complete"] and not o["late"]]
    lines.append("")
    if good:
        lines.append(f"Recommended: {describe(good[0])}, {good[0]['total']:.2f} {cur}, {good[0]['days']} days.")
    elif opts:
        lines.append("No option is both complete and on time. "
                     f"Recommended: {describe(opts[0])}, {opts[0]['total']:.2f} {cur}, {opts[0]['days']} days (best available).")
    else:
        lines.append("No option could be built from these quotes.")
    best = (good or opts)[:1]
    if best:
        lines += render_split(best[0], cur)
        if len(best[0]["shops"]) >= max_shops:
            lines += ["", f"The best option uses all {max_shops} shops allowed: run again with --max-shops "
                      f"{max_shops + 1} to see whether one more shop is cheaper still."]
    if any(PICKUP in n for o in opts[:TOP] for n in o["shops"]):
        lines.append(f"Options marked{PICKUP} assume the user collects the parcel in person.")
    return "\n".join(lines) + "\n"


def read_listings(path: Path) -> list:
    """Rows of {shop, item, price, qty, min_lot?, url?, date?} from a JSON list or a CSV with that header."""
    if path.suffix.lower() == ".json":
        rows = json.loads(path.read_text(encoding="utf-8"))
    else:
        with path.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
    return [{**row, "price": float(row["price"]), "qty": int(row["qty"]),
             "min_lot": int(row.get("min_lot") or 1)} for row in rows]


def merge_listings(quotes: dict, rows: list, currency: str, date: str) -> dict:
    """Put listings into quotes["shops"][..]["prices"]. Several lots of one item in one shop become one offer with
    the summed quantity at the highest of their prices (never understates the cost). New shops get shipping and days
    null: compare refuses to run until they are filled in. An existing shop must have the listings' currency; its
    date becomes the listings' date."""
    known = quotes.get("items") or {}
    unknown = sorted({r["item"] for r in rows} - set(known)) if known else []
    if unknown:
        raise ValueError(f"items not in quotes.json 'items' (check the key, e.g. part|colour): {', '.join(unknown)}")
    shops = {s["name"]: s for s in quotes.setdefault("shops", [])}
    grouped = {}
    for r in rows:
        grouped.setdefault((r["shop"], r["item"]), []).append(r)
    for (name, item), lots in grouped.items():
        first = lots[0]
        if name not in shops:
            shops[name] = {"name": name, "currency": currency, "url": first.get("url") or "",
                           "prices": {}, "shipping": None, "days": None}
            quotes["shops"].append(shops[name])
        if shops[name]["currency"] != currency:
            raise ValueError(f"{name} is quoted in {shops[name]['currency']} in quotes.json, the listings are in "
                             f"{currency} (use --currency)")
        shops[name]["date"] = first.get("date") or date
        price = max(lot["price"] for lot in lots)
        stock = sum(lot["qty"] for lot in lots)
        lot = max(lot["min_lot"] for lot in lots)
        shops[name]["prices"][item] = [price, stock, lot] if lot > 1 else [price, stock]
    return quotes


def listings_main(argv: list) -> None:
    ap = argparse.ArgumentParser(prog="compare.py listings",
                                 description="Merge extracted marketplace listings into quotes.json.")
    ap.add_argument("listings", type=Path, help="JSON list or CSV: shop,item,price,qty[,min_lot,url,date]")
    ap.add_argument("--quotes", type=Path, required=True, help="quotes.json to create or update")
    ap.add_argument("--currency", help="currency of the listings (default: the base currency of quotes.json)")
    ap.add_argument("--date", default=datetime.date.today().isoformat(), help="quote date for rows without one")
    args = ap.parse_args(argv)
    if args.quotes.is_file():
        quotes = json.loads(args.quotes.read_text(encoding="utf-8"))
        if not quotes.get("currency"):
            if not args.currency:
                raise SystemExit(f"{args.quotes} has no base currency yet: give --currency")
            quotes["currency"] = args.currency
    else:
        if not args.currency:
            raise SystemExit("a new quotes.json needs --currency")
        quotes = {"currency": args.currency, "rates": {}, "items": {}, "shops": []}
    merge_listings(quotes, read_listings(args.listings), args.currency or quotes["currency"], args.date)
    args.quotes.write_text(json.dumps(quotes, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    todo = [s["name"] for s in quotes["shops"] if s.get("shipping") is None or s.get("days") is None]
    print(f"{args.quotes}: {len(quotes['shops'])} shops")
    if todo:
        print("Fill in shipping and days for: " + ", ".join(todo))
    if not quotes.get("items"):
        print("Fill in items: run parts.py (it writes the part items into orders/quotes.json) or add job: items")


def main(argv: list = None) -> None:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "listings":
        listings_main(argv[1:])
        return
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("quotes", type=Path, help="quotes.json (or the word 'listings', see above)")
    ap.add_argument("--max-shops", type=int, default=3, help="most shops to combine (default 3)")
    ap.add_argument("--must", action="append", default=[],
                    help="a shop every option must include (e.g. the only seller of a chosen part); repeatable")
    args = ap.parse_args(argv)
    quotes = json.loads(args.quotes.read_text(encoding="utf-8"))
    text = render_table(options(quotes, args.max_shops, tuple(args.must)), quotes, args.max_shops)
    print(text)
    args.quotes.with_name(args.quotes.stem + "_comparison.md").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
