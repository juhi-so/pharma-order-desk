"""When will the van get there? Pure rules, no model.

Each city has route days (Pune: Mon, Wed, Fri). An order approved before the cut-off goes out the next route day
that is at least `lead_days` away; after the cut-off it loses a day. Sundays never.
"""
from datetime import date, datetime, timedelta

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def next_delivery(city, now, rules):
    cfg = rules["delivery"]
    days = cfg["routes"].get(city) or cfg["default_days"]
    after_cutoff = now.hour >= cfg["cutoff_hour"]
    earliest = now.date() + timedelta(days=cfg["lead_days"] + (1 if after_cutoff else 0))
    d = earliest
    for _ in range(14):
        if DAYS[d.weekday()] in days and d.weekday() != 6:
            break
        d += timedelta(days=1)
    where = f"{city} is served {', '.join(days)}" if city in cfg["routes"] else f"{city} has no fixed route; using {', '.join(days)}"
    why = (f"{where}. Approved {'after' if after_cutoff else 'before'} the {cfg['cutoff_hour']}:00 cut-off, "
           f"so the earliest day is {earliest:%a %d %b}")
    why += f"; next route day is {d:%a %d %b}." if d != earliest else "."
    return dict(date=d, weekday=DAYS[d.weekday()], label=f"{d:%a %d %b}", earliest=earliest, reason=why)
