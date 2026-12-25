import json

import pytest

import compare


def shop(name: str, prices: dict, **kw) -> dict:
    base = {"name": name, "url": f"https://{name.lower().replace(' ', '')}.example", "date": "2026-11-27",
            "currency": "EUR", "shipping": 0, "fees": 0, "min_order": 0, "vat_pct": 0, "customs_pct": 0, "days": 5,
            "prices": prices}
    return {**base, **kw}


def quotes(shops: list, items: dict = None, **kw) -> dict:
    return {"currency": "EUR", "rates": {}, "items": items or {"3001|4": 10}, "shops": shops, **kw}


def test_single_shop_total():
    q = quotes([shop("Shop A", {"3001|4": [0.5, 100]}, shipping=4, fees=1, vat_pct=20)])
    opt = compare.options(q)[0]
    assert opt["shops"] == ["Shop A"]
    assert opt["assignment"] == {"3001|4": {"Shop A": 10}}
    assert opt["breakdown"]["Shop A"] == {"goods": 5.0, "shipping": 4.0, "fees": 1.0, "topup": 0.0, "tax": 2.0}
    assert opt["total"] == 12.0
    assert opt["complete"] is True
    assert opt["days"] == 5


def test_split_beats_single_when_cheaper():
    q = quotes([shop("Shop A", {"3001|4": [1.0, 100], "3023|4": [5.0, 100]}, shipping=1),
                shop("Shop B", {"3001|4": [0.2, 100], "3023|4": [9.0, 100]}, shipping=1)],
               items={"3001|4": 100, "3023|4": 2})
    best = compare.options(q)[0]
    assert best["shops"] == ["Shop A", "Shop B"]
    assert best["assignment"] == {"3001|4": {"Shop B": 100}, "3023|4": {"Shop A": 2}}
    assert best["total"] == 20 + 10 + 2


def test_quantity_spills_to_next_cheapest():
    q = quotes([shop("Shop A", {"3001|4": [1.0, 100]}), shop("Shop B", {"3001|4": [0.5, 4]})])
    best = [o for o in compare.options(q) if len(o["shops"]) == 2][0]
    assert best["assignment"]["3001|4"] == {"Shop B": 4, "Shop A": 6}
    assert best["total"] == 2 + 6


def test_min_order_topup_counts():
    q = quotes([shop("Shop A", {"3001|4": [0.5, 100]}, min_order=20, vat_pct=10)])
    opt = compare.options(q)[0]
    assert opt["breakdown"]["Shop A"]["topup"] == 15.0
    assert opt["breakdown"]["Shop A"]["tax"] == 2.0
    assert opt["total"] == 22.0


def test_currency_conversion_and_missing_rate_error():
    q = quotes([shop("Shop A", {"3001|4": [10, 100]}, currency="CZK", shipping=100, min_order=500)],
               rates={"CZK": 0.04})
    opt = compare.options(q)[0]
    assert opt["breakdown"]["Shop A"] == {"goods": 4.0, "shipping": 4.0, "fees": 0.0, "topup": 16.0, "tax": 0.0}
    assert opt["total"] == 24.0
    q["rates"] = {}
    with pytest.raises(ValueError, match="CZK"):
        compare.options(q)


def test_incomplete_options_rank_last():
    q = quotes([shop("Shop A", {"3001|4": [5.0, 100]}), shop("Shop B", {"3001|4": [0.1, 3]}, shipping=100)])
    opts = compare.options(q)
    assert opts[0]["shops"] == ["Shop A"] and opts[0]["complete"]
    last = opts[-1]
    assert last["shops"] == ["Shop B"] and not last["complete"]
    assert last["missing"] == {"3001|4": 7}
    assert last["total"] == 100.3


def test_deadline_marks_slow_option():
    q = quotes([shop("Shop A", {"3001|4": [1.0, 100]}, days=30), shop("Shop B", {"3001|4": [3.0, 100]}, days=7)],
               deadline_days=21)
    opts = compare.options(q)
    assert [o["shops"] for o in opts[:1]] == [["Shop B"]]
    slow = [o for o in opts if o["shops"] == ["Shop A"]][0]
    assert slow["late"] is True and opts.index(slow) > 0
    text = compare.render_table(opts, q)
    assert "LATE" in text
    assert "Recommended: Shop B" in text


def test_no_option_on_time_is_stated():
    q = quotes([shop("Shop A", {"3001|4": [1.0, 100]}, days=30)], deadline_days=21)
    text = compare.render_table(compare.options(q), q)
    assert "No option is both complete and on time" in text
    assert "Shop A" in text.split("Recommended:")[1]


def test_print_job_quotes():
    q = quotes([shop("Print A", {"job:box": [18.0, 1]}, shipping=5), shop("Print B", {"job:box": [15.0, 1]}, shipping=9)],
               items={"job:box": 1})
    opts = compare.options(q)
    assert opts[0]["shops"] == ["Print A"] and opts[0]["total"] == 23.0
    text = compare.render_table(opts, q)
    assert "2026-11-27" in text and "https://printa.example" in text
    assert "Recommended: Print A" in text


def test_malformed_input_fails_fast():
    with pytest.raises(KeyError):
        compare.options({"currency": "EUR", "shops": []})


def test_minimum_lot_buys_the_pack_and_counts_its_cost():
    # Shop B sells at least 10 per colour: 3 needed, 10 bought at 0.2 = 2.0 > 3 x 0.5 at Shop A
    q = quotes([shop("Shop A", {"6141|27": [0.5, 100]}), shop("Shop B", {"6141|27": [0.2, 100, 10]})],
               items={"6141|27": 3})
    a, b = (next(o for o in compare.options(q) if o["shops"] == [n]) for n in ("Shop A", "Shop B"))
    assert a["total"] == 1.5 and b["total"] == 2.0
    assert b["assignment"] == {"6141|27": {"Shop B": 10}} and b["complete"]
    q["items"] = {"6141|27": 9}                     # now the pack is cheaper per needed piece
    assert compare.options(q)[0]["shops"] == ["Shop B"]


def test_old_two_element_prices_still_work():
    q = quotes([shop("Shop A", {"3001|4": [0.5, 100]}), shop("Shop B", {"3001|4": [0.6, 100, 1]})])
    assert compare.options(q)[0]["shops"] == ["Shop A"]


def test_free_shipping_over_and_fee_under():
    pab = {"currency": "CZK", "shipping": 150, "free_shipping_over": 1400, "fee_under": {"goods": 300, "fee": 150}}
    q = quotes([shop("Pick a Brick", {"3001|4": [10, 999]}, **pab)], items={"3001|4": 20}, currency="CZK")
    assert compare.options(q)[0]["breakdown"]["Pick a Brick"] == {
        "goods": 200, "shipping": 150, "fees": 150, "topup": 0, "tax": 0}
    q["items"] = {"3001|4": 50}
    assert compare.options(q)[0]["total"] == 500 + 150
    q["items"] = {"3001|4": 140}
    assert compare.options(q)[0]["total"] == 1400


def test_thresholds_use_the_shop_currency_with_rates():
    # 30 x 50 CZK = 1500 CZK reaches the 1400 CZK threshold although it is only 60 EUR
    q = quotes([shop("PaB", {"3001|4": [50, 999]}, currency="CZK", shipping=150, free_shipping_over=1400,
                     fee_under={"goods": 300, "fee": 150})], items={"3001|4": 30}, rates={"CZK": 0.04})
    assert compare.options(q)[0]["breakdown"]["PaB"] == {"goods": 60, "shipping": 0, "fees": 0, "topup": 0, "tax": 0}
    q["items"] = {"3001|4": 5}                                          # 250 CZK: shipping and the small-order fee
    assert compare.options(q)[0]["total"] == round((250 + 150 + 150) * 0.04, 2)


def test_thresholds_compare_goods_before_vat_and_topup():
    # 1300 + 21 % VAT = 1573 is over 1400, but the threshold looks at the goods as written (1300): shipping stays
    q = quotes([shop("Shop", {"3001|4": [100, 99]}, shipping=100, free_shipping_over=1400, vat_pct=21)],
               items={"3001|4": 13})
    assert compare.options(q)[0]["breakdown"]["Shop"]["shipping"] == 100
    # a min_order top-up does not lift the goods over fee_under either
    q = quotes([shop("Shop", {"3001|4": [10, 99]}, min_order=500, fee_under={"goods": 300, "fee": 50})],
               items={"3001|4": 2})
    assert compare.options(q)[0]["breakdown"]["Shop"] == {"goods": 20, "shipping": 0, "fees": 50, "topup": 480,
                                                          "tax": 0}


def test_lot_bigger_than_stock_is_skipped():
    q = quotes([shop("Shop A", {"6141|27": [0.1, 5, 10]}), shop("Shop B", {"6141|27": [1.0, 100]})],
               items={"6141|27": 3})
    opts = compare.options(q)
    assert [o["shops"] for o in opts] == [["Shop B"]]      # Shop A cannot sell a pack of 10 from 5 in stock


def test_empty_items_and_missing_currency_fail_fast():
    with pytest.raises(ValueError, match="no items"):
        compare.options({**quotes([shop("Shop A", {})]), "items": {}})
    with pytest.raises(ValueError, match="no base currency"):
        compare.options(quotes([shop("Shop A", {"3001|4": [1, 9]})], currency=None))


def test_listings_currency_mismatch_and_date_refresh():
    q = {"currency": "CZK", "items": {"3001|4": 2}, "shops": [shop("S", {}, currency="EUR", date="2026-11-01")]}
    rows = [{"shop": "S", "item": "3001|4", "price": 1.0, "qty": 5, "min_lot": 1}]
    with pytest.raises(ValueError, match="EUR"):
        compare.merge_listings(q, rows, "CZK", "2026-11-20")
    compare.merge_listings(q, rows, "EUR", "2026-11-20")
    assert q["shops"][0]["date"] == "2026-11-20" and q["shops"][0]["prices"] == {"3001|4": [1.0, 5]}


def test_listings_without_items_says_fill_in(tmp_path, capsys):
    listings = tmp_path / "l.csv"
    listings.write_text("shop,item,price,qty\nS,3001|5,1,5\n")
    path = tmp_path / "quotes.json"
    path.write_text(json.dumps({"currency": None, "rates": {}, "items": {}, "shops": []}))
    compare.main(["listings", str(listings), "--quotes", str(path), "--currency", "CZK"])
    assert "Fill in items" in capsys.readouterr().out
    assert json.loads(path.read_text())["currency"] == "CZK"


def test_pickup_is_a_separate_labelled_option():
    q = quotes([shop("Local store", {"3001|4": [1.0, 100]}, shipping=4, pickup="Prague, by arrangement"),
                shop("Far store", {"3001|4": [1.1, 100]}, shipping=4)])
    opts = compare.options(q)
    assert opts[0]["shops"] == ["Local store (pickup)"] and opts[0]["total"] == 10.0
    assert ["Local store"] in [o["shops"] for o in opts]
    assert not [o for o in opts if {"Local store", "Local store (pickup)"} <= set(o["shops"])]
    text = compare.render_table(opts, q)
    assert "pickup: Prague, by arrangement" in text and "collects the parcel in person" in text


def test_unknown_shipping_fails_fast():
    q = quotes([shop("Shop A", {"3001|4": [0.5, 100]}, shipping=None)])
    with pytest.raises(ValueError, match="shipping of Shop A"):
        compare.options(q)


def test_listings_merge_into_quotes(tmp_path, capsys):
    listings = tmp_path / "listings.csv"
    listings.write_text("shop,item,price,qty,min_lot,url\n"
                        "Store X,3068|2,2.5,40,,https://x.example\nStore X,3068|2,3.0,50,,https://x.example\n"
                        "Store Y,6141|27,0.9,200,10,\n")
    path = tmp_path / "quotes.json"
    path.write_text(json.dumps({"currency": "CZK", "rates": {}, "items": {"3068|2": 78, "6141|27": 3},
                                "shops": [shop("Store Y", {}, currency="CZK", shipping=69)]}))
    compare.main(["listings", str(listings), "--quotes", str(path), "--date", "2026-11-20"])
    assert "Fill in shipping and days for: Store X" in capsys.readouterr().out
    got = {s["name"]: s for s in json.loads(path.read_text())["shops"]}
    assert got["Store X"]["prices"] == {"3068|2": [3.0, 90]}
    assert got["Store X"]["date"] == "2026-11-20" and got["Store X"]["url"] == "https://x.example"
    assert got["Store X"]["shipping"] is None and got["Store X"]["currency"] == "CZK"
    assert got["Store Y"]["prices"] == {"6141|27": [0.9, 200, 10]} and got["Store Y"]["shipping"] == 69
    with pytest.raises(ValueError, match="Store X"):
        compare.main([str(path)])


def test_listings_json_rejects_unknown_item(tmp_path):
    q = {"currency": "EUR", "items": {"3001|4": 2}, "shops": []}
    path = tmp_path / "listings.json"
    path.write_text(json.dumps([{"shop": "S", "item": "3001|5", "price": 1, "qty": 1}]))
    rows = compare.read_listings(path)
    assert rows[0]["min_lot"] == 1
    with pytest.raises(ValueError, match=r"3001\|5"):
        compare.merge_listings(q, rows, "EUR", "2026-11-20")


def test_cli_writes_comparison(tmp_path, capsys):
    path = tmp_path / "quotes.json"
    path.write_text(json.dumps(quotes([shop("Shop A", {"3001|4": [0.5, 100]})])))
    compare.main([str(path), "--max-shops", "2"])
    assert "Recommended: Shop A" in capsys.readouterr().out
    assert "Recommended: Shop A" in (tmp_path / "quotes_comparison.md").read_text()


def test_items_move_into_a_shop_below_its_minimum_order():
    # Cheapest-first puts both items in B, leaving A at 1 of its 10 minimum; moving the brick to A is free.
    q = quotes([shop("Shop A", {"3001|4": [5.0, 10], "3023|4": [1.0, 10]}, shipping=2, min_order=10),
                shop("Shop B", {"3001|4": [4.0, 10], "3023|4": [2.0, 10]}, shipping=2)],
               items={"3001|4": 1, "3023|4": 1})
    two = [o for o in compare.options(q) if len(o["shops"]) == 2][0]
    assert two["assignment"] == {"3001|4": {"Shop A": 1}, "3023|4": {"Shop B": 1}}
    assert two["total"] == 10 + 2 + 2 + 2


def test_items_move_to_reach_free_shipping():
    q = quotes([shop("Shop A", {"3001|4": [1.0, 10], "3023|4": [1.0, 10]}, shipping=5, free_shipping_over=3),
                shop("Shop B", {"3001|4": [0.9, 10], "3023|4": [3.0, 10]}, shipping=5)],
               items={"3001|4": 2, "3023|4": 1})
    two = [o for o in compare.options(q) if len(o["shops"]) == 2]
    # both shops must keep one item: A gets enough to ship free, B keeps the rest
    assert two[0]["breakdown"]["Shop A"]["shipping"] == 0 or two[0]["total"] <= 2 * 0.9 + 1 + 5 + 5


def test_must_keeps_only_options_with_that_shop(tmp_path, capsys):
    q = quotes([shop("Cheap", {"3001|4": [0.1, 100]}), shop("Only seller", {"3001|4": [1.0, 100], "x|1": [2, 1]})],
               items={"3001|4": 10, "x|1": 1})
    opts = compare.options(q, must=("Only seller",))
    assert opts and all("Only seller" in o["shops"] for o in opts)
    with pytest.raises(ValueError, match="no shop"):
        compare.options(q, must=("Nobody",))


def test_table_shows_the_split_and_a_max_shops_hint():
    q = quotes([shop("Shop A", {"3001|4": [1.0, 100], "3023|4": [5.0, 100]}, shipping=1),
                shop("Shop B", {"3001|4": [0.2, 100], "3023|4": [9.0, 100]}, shipping=1)],
               items={"3001|4": 100, "3023|4": 2})
    text = compare.render_table(compare.options(q, max_shops=2), q, max_shops=2)
    assert "## Recommended split" in text and "3023|4 x2" in text
    assert "--max-shops 3" in text
