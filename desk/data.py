"""Load the synthetic catalogue, stock, customers, payments and rules."""
import csv
import json
import os
import sqlite3
from datetime import date
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
TODAY = date(2026, 12, 5)  # fixed so the demo is reproducible


def _csv(name):
    with open(DATA / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load():
    catalogue = {r["sku"]: r for r in _csv("catalogue.csv")}
    for r in catalogue.values():
        r["mrp"], r["ptr"] = float(r["mrp"]), float(r["ptr"])
        r["alias_list"] = [a.strip().lower() for a in r["aliases"].split(",") if a.strip()]
    stock = {}
    for r in _csv("stock.csv"):
        stock[r["sku"]] = {"batch": r["batch"], "qty": int(r["qty_strips"]),
                           "expiry": date.fromisoformat(r["expiry"])}
    customers = {}
    for r in _csv("customers.csv"):
        r["credit_limit"] = float(r["credit_limit"])
        r["outstanding"] = float(r["outstanding"])
        r["max_days_overdue"] = int(r["max_days_overdue"])
        r["licence_expiry"] = date.fromisoformat(r["licence_expiry"])
        customers[r["customer_id"]] = r
    payments = _csv("payments.csv")
    rules = json.loads((DATA / "rules.json").read_text(encoding="utf-8"))
    orders = json.loads((DATA / "orders" / "orders.json").read_text(encoding="utf-8"))
    return dict(catalogue=catalogue, stock=stock, customers=customers,
                payments=payments, rules=rules, orders=orders)


@lru_cache(maxsize=1)
def _past_orders():
    p = DATA / "past_orders.csv"
    if not p.exists():
        return []
    return [dict(customer_id=r["customer_id"], date=r["order_date"], sku=r["sku"], qty=int(r["qty"]),
                 source="past order") for r in _csv("past_orders.csv")]


# ------------------------------------------------------------ database
# One SQLite file keeps everything the desk does: every order and conversation, the matched lines,
# and the owner's approvals. Set DESK_DB_PATH to point tests at a throwaway file.
DB_PATH = DATA / "desk.db"


def _db_path():
    return Path(os.environ.get("DESK_DB_PATH") or DB_PATH)


def _db():
    con = sqlite3.connect(_db_path())
    con.row_factory = None
    con.executescript("""
    CREATE TABLE IF NOT EXISTS approvals (
        order_id TEXT PRIMARY KEY, customer_id TEXT, decision TEXT, value REAL,
        status TEXT, result_json TEXT, decided_by TEXT, decided_at TEXT);
    CREATE TABLE IF NOT EXISTS conversations (
        id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT, customer_id TEXT, channel TEXT, language TEXT,
        started_at TEXT, updated_at TEXT, decision TEXT, order_value REAL, open_question INTEGER,
        reasons_json TEXT, result_json TEXT);
    CREATE TABLE IF NOT EXISTS turns (
        conv_id INTEGER, seq INTEGER, who TEXT, text TEXT, channel TEXT, source TEXT, guard_passed INTEGER);
    CREATE TABLE IF NOT EXISTS lines (
        conv_id INTEGER, idx INTEGER, query TEXT, qty INTEGER, sku TEXT, brand TEXT, confidence REAL,
        match_status TEXT, via TEXT, fulfilment TEXT, filled INTEGER);
    CREATE TABLE IF NOT EXISTS invoices (
        order_id TEXT PRIMARY KEY, customer_id TEXT, amount REAL, issued_on TEXT, due_on TEXT, delivery_on TEXT);
    CREATE TABLE IF NOT EXISTS payments (
        id INTEGER PRIMARY KEY AUTOINCREMENT, customer_id TEXT, amount REAL, mode TEXT, ref TEXT, note TEXT,
        paid_on TEXT, recorded_at TEXT, recorded_by TEXT);
    CREATE TABLE IF NOT EXISTS fulfilments (
        order_id TEXT PRIMARY KEY, customer_id TEXT, delivery_on TEXT, delivery_reason TEXT, invoice_amount REAL,
        due_on TEXT, message TEXT, guard_json TEXT, approved_at TEXT);
    CREATE TABLE IF NOT EXISTS orders (
        order_id TEXT PRIMARY KEY, seq INTEGER, customer_id TEXT, channel TEXT, source_label TEXT, input_text TEXT,
        input_source TEXT, state_json TEXT, result_json TEXT, status TEXT, decision TEXT, value REAL,
        edits INTEGER DEFAULT 0, conv_id INTEGER, created_at TEXT, updated_at TEXT, confirmed_at TEXT,
        confirmed_by TEXT, note TEXT);
    CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
    CREATE TABLE IF NOT EXISTS trust (customer_id TEXT PRIMARY KEY, streak INTEGER);
    CREATE INDEX IF NOT EXISTS ix_orders_customer ON orders(customer_id);
    CREATE INDEX IF NOT EXISTS ix_conv_customer ON conversations(customer_id);
    CREATE INDEX IF NOT EXISTS ix_lines_conv ON lines(conv_id);
    """)
    try:  # databases made before this column existed
        con.execute("ALTER TABLE approvals ADD COLUMN queued_at TEXT")
    except sqlite3.OperationalError:
        pass
    return con


def _now():
    from datetime import datetime
    return datetime.now().isoformat(timespec="seconds")


def save_conversation(conv_id, result, turns, open_question=False):
    """Write (or update) one conversation: its latest result, matched lines and every message so far.

    turns: [(who, text, meta)]. Returns the conversation id."""
    con = _db()
    cur = con.cursor()
    row = (result["order_id"], result["customer_id"], result["channel"], result["language"],
           result["decision"], result["order_value"], int(open_question),
           json.dumps(result["reasons"], ensure_ascii=False), json.dumps(result, ensure_ascii=False, default=str))
    if conv_id is None:
        cur.execute("INSERT INTO conversations (order_id, customer_id, channel, language, decision, order_value,"
                    " open_question, reasons_json, result_json, started_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    row + (_now(), _now()))
        conv_id = cur.lastrowid
    else:
        cur.execute("UPDATE conversations SET order_id=?, customer_id=?, channel=?, language=?, decision=?,"
                    " order_value=?, open_question=?, reasons_json=?, result_json=?, updated_at=? WHERE id=?",
                    row + (_now(), conv_id))
    cur.execute("DELETE FROM lines WHERE conv_id=?", (conv_id,))
    for i, l in enumerate(result["lines"]):
        m, a = l["match"], l["allocation"] or {}
        cur.execute("INSERT INTO lines VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (conv_id, i, l["query"], l["qty"], m["sku"], m["brand"], m["confidence"], m["status"],
                     m.get("via"), a.get("status"), a.get("filled")))
    cur.execute("DELETE FROM turns WHERE conv_id=?", (conv_id,))
    for i, (who, text, meta) in enumerate(turns):
        g = (meta or {}).get("guard")
        cur.execute("INSERT INTO turns VALUES (?,?,?,?,?,?,?)",
                    (conv_id, i, who, text, (meta or {}).get("channel"), (meta or {}).get("source"),
                     None if not g else int(bool(g["passed"]))))
    con.commit()
    con.close()
    return conv_id


def list_history(customer_id=None, decision=None, limit=200):
    """Newest first. Each row also carries the owner's approval status for that order id, if any."""
    con = _db()
    q = ("SELECT c.id, c.updated_at, c.order_id, c.customer_id, c.channel, c.language, c.decision, c.order_value,"
         " c.open_question, a.status, (SELECT COUNT(*) FROM turns t WHERE t.conv_id=c.id) "
         "FROM conversations c LEFT JOIN approvals a ON a.order_id=c.order_id WHERE 1=1")
    args = []
    if customer_id:
        q += " AND c.customer_id=?"
        args.append(customer_id)
    if decision:
        q += f" AND c.decision IN ({','.join('?' * len(decision))})"
        args += list(decision)
    q += " ORDER BY c.id DESC LIMIT ?"
    rows = con.execute(q, args + [limit]).fetchall()
    con.close()
    keys = ["id", "when", "order_id", "customer_id", "channel", "language", "decision", "value", "open",
            "approval", "messages"]
    return [dict(zip(keys, r)) for r in rows]


def get_conversation(conv_id):
    con = _db()
    row = con.execute("SELECT result_json FROM conversations WHERE id=?", (conv_id,)).fetchone()
    turns = con.execute("SELECT who, text, channel, source, guard_passed FROM turns WHERE conv_id=? ORDER BY seq",
                        (conv_id,)).fetchall()
    con.close()
    if not row:
        return None
    return dict(result=json.loads(row[0]),
                turns=[dict(who=t[0], text=t[1], channel=t[2], source=t[3], guard_passed=t[4]) for t in turns])


def history_counts():
    con = _db()
    n = con.execute("SELECT COUNT(*) FROM conversations").fetchone()[0]
    by = dict(con.execute("SELECT decision, COUNT(*) FROM conversations GROUP BY decision").fetchall())
    con.close()
    return n, by


def clear_history():
    con = _db()
    for t in ("conversations", "turns", "lines"):
        con.execute(f"DELETE FROM {t}")
    con.commit()
    con.close()


def purchase_history(customer_id):
    """What this chemist has bought before: the past-order records plus every order the owner approved here."""
    out = [r for r in _past_orders() if r["customer_id"] == customer_id]
    con = _db()
    rows = con.execute("SELECT result_json, decided_at FROM approvals WHERE customer_id=? AND status='approved'",
                       (customer_id,)).fetchall()
    con.close()
    for rj, when in rows:
        for l in json.loads(rj)["lines"]:
            filled = (l.get("allocation") or {}).get("filled")
            if l["match"]["status"] == "matched" and filled:
                out.append(dict(customer_id=customer_id, date=(when or "")[:10], sku=l["match"]["sku"],
                                qty=filled, source="approved here"))
    return out


def usual_quantity(customer_id, sku):
    """(highest quantity this chemist has bought of this SKU in one order, number of past orders), or (0, 0)."""
    qtys = [r["qty"] for r in purchase_history(customer_id) if r["sku"] == sku]
    return (max(qtys) if qtys else 0), len(qtys)


def _signature(result):
    return sorted((l["substitute"]["sku"] if (l.get("substitute") or {}).get("answer") == "yes" else l["match"]["sku"],
                   l["qty"]) for l in result["lines"] if l["match"]["status"] == "matched" and l.get("qty"))


def find_duplicate(customer_id, signature, exclude_order_id, hours=24):
    """An order of the same chemist with exactly the same lines in the order book (or the approval queue)
    in the last `hours`, that is still live: waiting for a check, or confirmed."""
    from datetime import datetime, timedelta
    con = _db()
    rows = con.execute("SELECT order_id, result_json, created_at, status FROM orders WHERE customer_id=? "
                       "AND status IN ('needs_check','on_hold','confirmed') AND order_id<>?",
                       (customer_id, exclude_order_id)).fetchall()
    rows += con.execute("SELECT order_id, result_json, queued_at, status FROM approvals WHERE customer_id=? "
                        "AND status IN ('pending','approved') AND order_id<>? AND order_id NOT IN (SELECT order_id FROM orders)",
                        (customer_id, exclude_order_id)).fetchall()
    con.close()
    for oid, rj, when, status in rows:
        try:
            ago = datetime.now() - datetime.fromisoformat(when)
        except (TypeError, ValueError):
            continue
        if ago > timedelta(hours=hours):
            continue
        if _signature(json.loads(rj)) == signature:
            return dict(order_id=oid, status={"needs_check": "waiting for your check", "pending": "waiting for your check",
                                              "approved": "confirmed", "confirmed": "confirmed",
                                              "on_hold": "on hold"}.get(status, status),
                        hours=round(ago.total_seconds() / 3600, 1))
    return None


def times_ordered(customer_id, sku):
    """(number of separate orders containing this SKU, date of the latest one)."""
    dates = sorted({r["date"] for r in purchase_history(customer_id) if r["sku"] == sku})
    return len(dates), (dates[-1] if dates else None)


def last_order(customer_id):
    """The chemist's most recent order: {date, items: [(sku, qty)]}, or None."""
    rows = purchase_history(customer_id)
    if not rows:
        return None
    day = max(r["date"] for r in rows)
    items = {}
    for r in rows:
        if r["date"] == day:
            items[r["sku"]] = items.get(r["sku"], 0) + r["qty"]
    return dict(date=day, items=sorted(items.items()))


def usual_items(customer_id, top=6):
    """[(sku, times ordered, typical qty, last ordered)], most frequent first."""
    from collections import defaultdict
    agg = defaultdict(lambda: dict(dates=set(), qtys=[]))
    for r in purchase_history(customer_id):
        agg[r["sku"]]["dates"].add(r["date"])
        agg[r["sku"]]["qtys"].append(r["qty"])
    rows = [(sku, len(v["dates"]), sorted(v["qtys"])[len(v["qtys"]) // 2], max(v["dates"]))
            for sku, v in agg.items()]
    return sorted(rows, key=lambda r: (-r[1], r[0]))[:top]


# ------------------------------------------------------------ approval queue
def queue_for_approval(result):
    con = _db()
    con.execute("INSERT OR REPLACE INTO approvals (order_id, customer_id, decision, value, status, result_json, queued_at) "
                "VALUES (?,?,?,?,?,?,?)",
                (result["order_id"], result["customer_id"], result["decision"],
                 result["order_value"], "pending", json.dumps(result, ensure_ascii=False), _now()))
    con.commit()
    con.close()


def list_approvals(status=None):
    con = _db()
    q = "SELECT order_id, customer_id, decision, value, status, result_json, decided_at FROM approvals"
    rows = con.execute(q + (" WHERE status=?" if status else "") + " ORDER BY order_id",
                       (status,) if status else ()).fetchall()
    con.close()
    return rows


def decide_approval(order_id, status, who="owner"):
    from datetime import datetime
    con = _db()
    con.execute("UPDATE approvals SET status=?, decided_by=?, decided_at=? WHERE order_id=?",
                (status, who, datetime.now().isoformat(timespec="seconds"), order_id))
    con.commit()
    con.close()


# ------------------------------------------------------- learned short forms
def _learned_path():
    return Path(os.environ.get("DESK_LEARNED_PATH") or DATA / "learned_aliases.json")


def load_learned(customer_id=None):
    """{customer_id: {normalised short form: {sku, learned_at, by}}}, or one customer's map of form -> sku."""
    p = _learned_path()
    store = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    if customer_id is None:
        return store
    return {k: v["sku"] for k, v in store.get(customer_id, {}).items()}


def learn_alias(customer_id, query, sku, by="owner"):
    """Remember that this chemist's short form means this SKU. Only called after a person confirms."""
    from datetime import datetime
    from .match import norm
    key = norm(query)
    store = load_learned()
    store.setdefault(customer_id, {})[key] = dict(
        sku=sku, by=by, learned_at=datetime.now().isoformat(timespec="seconds"))
    _learned_path().write_text(json.dumps(store, indent=2, ensure_ascii=False), encoding="utf-8")
    return key


def forget_alias(customer_id, query):
    from .match import norm
    store = load_learned()
    store.get(customer_id, {}).pop(norm(query), None)
    _learned_path().write_text(json.dumps(store, indent=2, ensure_ascii=False), encoding="utf-8")
