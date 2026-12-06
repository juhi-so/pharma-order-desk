"""Business overview: sales, who owes what, and what is running low.

The sales history is SAMPLE data, generated once and kept in the table sales_history (six months of orders for the
sample chemists, so the screens show a realistic business). It is labelled as sample data on screen and never feeds
the credit rules or the ledger. Orders confirmed in this app are added on top, live.
"""
import random
from collections import defaultdict
from datetime import date, timedelta

from . import data as D
from . import ledger

DAYS = 180


def _ensure(con):
    con.execute("CREATE TABLE IF NOT EXISTS sales_history (order_no TEXT, order_date TEXT, customer_id TEXT, "
                "sku TEXT, qty INTEGER, amount REAL)")
    con.execute("CREATE INDEX IF NOT EXISTS ix_sh_date ON sales_history(order_date)")


def seed_history(force=False, today=None):
    """Create the sample history if it is not there yet. Same result every time."""
    d = D.load()
    today = today or date.today()
    con = D._db()
    _ensure(con)
    have = con.execute("SELECT COUNT(*) FROM sales_history").fetchone()[0]
    if have and not force:
        con.close()
        return have
    con.execute("DELETE FROM sales_history")
    rnd = random.Random(2026)
    skus = list(d["catalogue"])
    typical = {s: rnd.choice([10, 15, 20, 30, 40, 60]) if d["catalogue"][s]["ptr"] < 60 else rnd.choice([5, 10, 12, 20])
               for s in skus}
    n = 0
    for cid, c in d["customers"].items():
        size = max(0.5, c["credit_limit"] / 100000)
        favourites = rnd.sample(skus, k=min(len(skus), 14))
        weights = [rnd.uniform(0.3, 1.0) for _ in favourites]
        orders_per_week = 1.2 + 1.4 * min(size, 1.8)
        for day in range(DAYS, 0, -1):
            dt = today - timedelta(days=day)
            if dt.weekday() == 6:
                continue
            season = 1.0 + 0.25 * (dt.month in (6, 7, 8, 9))  # monsoon: more fever and stomach medicines
            if rnd.random() > orders_per_week / 6 * season:
                continue
            n += 1
            no = f"H{n:05d}"
            for sku in set(rnd.choices(favourites, weights=weights, k=rnd.randint(2, 6))):
                q = max(1, int(typical[sku] * size * rnd.uniform(0.6, 1.5) * 0.3))
                con.execute("INSERT INTO sales_history VALUES (?,?,?,?,?,?)",
                            (no, str(dt), cid, sku, q, round(q * d["catalogue"][sku]["ptr"], 2)))
    con.commit()
    total = con.execute("SELECT COUNT(*) FROM sales_history").fetchone()[0]
    con.close()
    return total


def _rows(con, since):
    """History plus orders confirmed in this app (so a confirmed order shows up here at once)."""
    out = [tuple(r) for r in con.execute("SELECT order_no, order_date, customer_id, sku, qty, amount FROM sales_history "
                                         "WHERE order_date>=?", (str(since),))]
    for oid, cid, rj, conf in con.execute("SELECT order_id, customer_id, result_json, confirmed_at FROM orders "
                                          "WHERE status='confirmed'"):
        import json
        res = json.loads(rj)
        for ln in res["lines"]:
            a = ln.get("allocation") or {}
            sb = ln.get("substitute")
            if sb and sb.get("answer") == "yes":
                sku, qty = sb["sku"], sb["allocation"]["filled"]
            else:
                sku, qty = ln["match"].get("sku"), a.get("filled", 0)
            if sku and qty:
                out.append((oid, (conf or "")[:10], cid, sku, qty, round(qty * D.load()["catalogue"][sku]["ptr"], 2)))
    return out


def units_last_30(today=None):
    """Strips sold per medicine over the last 30 days (sample history plus orders confirmed here)."""
    today = today or date.today()
    seed_history(today=today)
    con = D._db()
    rows = _rows(con, today - timedelta(days=30))
    con.close()
    out = defaultdict(float)
    for r in rows:
        out[r[3]] += r[4]
    return out


def overview(today=None):
    d = D.load()
    today = today or date.today()
    seed_history(today=today)
    con = D._db()
    rows = _rows(con, today - timedelta(days=DAYS))
    con.close()
    cat, cust = d["catalogue"], d["customers"]

    def agg(filt, key):
        t = defaultdict(float)
        for r in rows:
            if filt(r):
                t[key(r)] += r[5]
        return t

    d30, d60 = str(today - timedelta(days=30)), str(today - timedelta(days=60))
    last30 = sum(r[5] for r in rows if r[1] >= d30)
    prev30 = sum(r[5] for r in rows if d60 <= r[1] < d30)
    orders30 = len({r[0] for r in rows if r[1] >= d30})
    stores30 = len({r[2] for r in rows if r[1] >= d30})

    months = []
    for k in range(5, -1, -1):
        y, m = today.year, today.month - k
        while m <= 0:
            m += 12
            y -= 1
        key = f"{y}-{m:02d}"
        months.append(dict(month=date(y, m, 1).strftime("%b %Y") + (" (so far)" if k == 0 else ""), sales=round(sum(r[5] for r in rows if r[1].startswith(key)))))

    by_med = agg(lambda r: r[1] >= d30, lambda r: r[3])
    top_meds = [dict(sku=s, name=cat[s]["brand"], sales=round(v), units=sum(r[4] for r in rows if r[3] == s and r[1] >= d30))
                for s, v in sorted(by_med.items(), key=lambda x: -x[1])[:8]]
    by_store = agg(lambda r: r[1] >= d30, lambda r: r[2])
    top_stores = [dict(customer_id=c, name=cust[c]["name"], city=cust[c]["city"], sales=round(v))
                  for c, v in sorted(by_store.items(), key=lambda x: -x[1])[:8]]
    by_city = agg(lambda r: r[1] >= d30, lambda r: cust[r[2]]["city"])
    cities = [dict(city=c, sales=round(v)) for c, v in sorted(by_city.items(), key=lambda x: -x[1])]

    # stock: how many days it will last at the last 30 days' pace, and what expires soon
    units30 = defaultdict(float)
    for r in rows:
        if r[1] >= d30:
            units30[r[3]] += r[4]
    stock = []
    for sku, s in d["stock"].items():
        per_day = units30.get(sku, 0) / 30
        cover = round(s["qty"] / per_day) if per_day else None
        days_left = (s["expiry"] - today).days
        need = max(0, round(per_day * 30 - s["qty"])) if cover is not None and cover < 14 else 0
        stock.append(dict(sku=sku, name=cat[sku]["brand"], qty=s["qty"], batch=s["batch"], expiry=str(s["expiry"]),
                          expiry_days=days_left, cover_days=cover, suggested_reorder=need))
    low = sorted([x for x in stock if x["cover_days"] is not None and x["cover_days"] < 14], key=lambda x: x["cover_days"])[:8]
    expiring = sorted([x for x in stock if x["expiry_days"] < 180], key=lambda x: x["expiry_days"])[:8]

    dues = ledger.dues(cust)
    buckets = dict(current=0.0, d1_30=0.0, d31=0.0)
    for r in dues:
        k = "d31" if r["overdue_days"] > 30 else "d1_30" if r["overdue_days"] > 0 else "current"
        buckets[k] += max(0, r["outstanding"])
    owed = sum(max(0, r["outstanding"]) for r in dues)

    con = D._db()
    live = con.execute("SELECT COUNT(*), COALESCE(SUM(value),0) FROM orders WHERE status='confirmed'").fetchone()
    waiting = con.execute("SELECT COUNT(*) FROM orders WHERE status IN ('needs_check','on_hold')").fetchone()[0]
    con.close()

    return dict(
        sample_note="Sales history before today is sample data created for this demo. Orders you confirm in the app are added to it live.",
        kpis=dict(sales_30=round(last30), sales_prev_30=round(prev30),
                  change_pct=round((last30 - prev30) / prev30 * 100, 1) if prev30 else None,
                  orders_30=orders30, stores_30=stores30, owed=round(owed), overdue=round(buckets["d1_30"] + buckets["d31"]),
                  confirmed_here=live[0], confirmed_here_value=round(live[1]), waiting=waiting),
        monthly=months, top_medicines=top_meds, top_stores=top_stores, cities=cities, low_stock=low, expiring=expiring,
        ageing=[dict(label="Not overdue", amount=round(buckets["current"])), dict(label="1 to 30 days overdue", amount=round(buckets["d1_30"])),
                dict(label="Over 30 days overdue", amount=round(buckets["d31"]))],
        history_rows=len(rows),
    )
