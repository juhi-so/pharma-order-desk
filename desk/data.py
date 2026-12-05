"""Load the synthetic catalogue, stock, customers, payments and rules."""
import csv
import json
import os
import sqlite3
from datetime import date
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


# ------------------------------------------------------------ approval queue
DB_PATH = DATA / "desk.db"


def _db():
    con = sqlite3.connect(DB_PATH)
    con.execute("""CREATE TABLE IF NOT EXISTS approvals (
        order_id TEXT PRIMARY KEY, customer_id TEXT, decision TEXT, value REAL,
        status TEXT, result_json TEXT, decided_by TEXT, decided_at TEXT)""")
    return con


def queue_for_approval(result):
    con = _db()
    con.execute("INSERT OR REPLACE INTO approvals VALUES (?,?,?,?,?,?,NULL,NULL)",
                (result["order_id"], result["customer_id"], result["decision"],
                 result["order_value"], "pending", json.dumps(result, ensure_ascii=False)))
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
