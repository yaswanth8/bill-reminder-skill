#!/usr/bin/env python3
"""Work out what is due, overdue or expiring in a list of bills and documents.

Usage:
    python3 bills.py items.json [--today YYYY-MM-DD] [--days 30] [--md]
    python3 bills.py items.json --paid ID [--on YYYY-MM-DD] [--amount 84.20]
                                    mark one bill paid, move it to its next due date; --amount is kept in
                                    history and flags a price change of more than 10% against the usual amount
    python3 bills.py items.json --ics reminders.ics             also write a calendar file with alerts
    python3 bills.py items.json --vault [--md]                  every document by person: expiry, state, where it is kept
    python3 bills.py items.json --timeline [--holder NAME] [--md]
                                    immigration documents and milestones in date order, with conflict warnings
    python3 bills.py items.json --balance 1200 [--keep 200] [--days 30] [--md]
                                    will the money last: running balance through each bill and payday
    python3 bills.py items.json --set-aside [--md]              what to save a month for the bills that don't come monthly
    python3 bills.py items.json --smooth [--md]                 due dates to move so each paycheck carries a similar load
    python3 bills.py items.json --payoff [--extra 200] [--md]
                                    debt payoff order for bills with "balance" and "apr": highest rate first
                                    against smallest balance first, with months and interest for each

items.json is a list of items or {"items": [...], "settings": {...}}. Two kinds of item:

  A bill (money due on a date, once or on a cycle):
    {"id": "rent", "kind": "bill", "name": "Rent", "amount": 1850, "currency": "USD",
     "cycle": "monthly",            # once | weekly | biweekly | monthly | quarterly | semiannual | yearly | "every N months"
     "due": "2026-12-01",           # the next date it is due
     "autopay": false,              # true: it pays itself, so a past date just rolls forward
     "category": "housing", "remindDays": 5, "lastPaid": "2026-11-01", "payUrl": "https://..."}
  A credit card or loan can add "balance": 3200, "apr": 24.9, "minPayment": 95 (default: amount) for --payoff.
  amount may be missing or "varies" (a utility bill): it is still tracked, just not summed.

  A document or renewal (something that expires and takes time to renew):
    {"id": "ead", "kind": "document", "name": "EAD card", "docType": "ead",
     "due": "2027-04-20",           # the expiry date
     "leadDays": 180,               # start this many days before; defaults by docType (see LEAD)
     "status": "active",            # active | filed (renewal sent, waiting) | done | archived
     "filedOn": null, "notes": "",
     "holder": "Priya",             # whose document (optional; default the user)
     "keptAt": "home safe, blue folder",   # where the original or scan is (never the number itself)
     "dependsOn": "h1b"}            # id of the document this one ends with (an H-4 EAD on the spouse's H-1B)
  A document with no expiry (birth certificate, SSN card) may leave out "due": it is listed by --vault only.

  A milestone (an immigration step with a date, past or coming):
    {"id": "i140", "kind": "milestone", "name": "I-140 approved", "due": "2026-03-02",
     "status": "done",              # done | upcoming
     "holder": "Priya", "notes": "priority date 2024-05-10"}

settings (optional): {"currency": "USD", "remindDays": 3,
                      "payday": {"cycle": "biweekly", "next": "2026-12-12", "amount": 2100}}
                      # groups bills by paycheck; amount (take-home) is used by --balance only

Prints JSON (or Markdown with --md):
  items      every item, with recurring autopay bills rolled past today and startBy added to documents;
             save these back so the dashboard stays current
  overdue    bills past their due date and not marked paid (never rolled forward on their own);
             "missed" counts the due dates that have passed. Later due dates still show in upcoming
  autopaid   autopay bills whose date passed since the last check (worth matching to the statement)
  upcoming   bill due dates within --days, soonest first (every occurrence, so weekly bills repeat)
  cash       per currency: overdue bills plus the bills in that window (items with no amount are counted in "unknown")
  documents  documents that need attention: expired, act-now (inside the lead time), plan (lead time
             starts within 60 days) or filed-pending; soonest first
  remind     the short list a reminder should mention today: overdue, due within remindDays, act-now documents
  paychecks  with settings.payday: the window split at each payday, with the bills each paycheck must cover
  changes    bills whose last paid amount moved more than 10% from their usual amount
  yearly     per currency: what the recurring bills with a known amount cost per year, by category

Pure standard library, no network. Bad rows are reported under "skipped", never fatal.
"""
import calendar
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone

# Days before expiry to start a renewal, by document type. These are planning defaults,
# not legal advice; references/documents.md explains each and links the official source.
LEAD = {
    "passport": 270,             # many countries want 6+ months validity left; routine renewal takes weeks
    "visa": 90,                  # the visa stamp: only matters for travel and re-entry
    "i-94": 180, "h1b": 180, "status": 180,   # an extension can be filed up to 6 months ahead
    "ead": 180,                  # renewals can be filed 180 days ahead; most no longer get an automatic extension
    "opt": 90, "stem-opt": 90,   # STEM OPT can be filed up to 90 days before the OPT EAD ends
    "green-card": 180,           # I-90 within 6 months of expiry
    "i-20": 90,                  # program end date: talk to the DSO about an extension or OPT before it
    "advance-parole": 180,       # travel document; renewals take months
    "drivers-license": 60, "state-id": 60,
    "vehicle-registration": 30, "insurance": 30, "lease": 90,
    "professional-license": 60, "other": 30,
}
PLAN_AHEAD = 60  # a document shows as "plan" this many days before its start-by date
LIVE_DOC = ("active", "filed")
CYCLE_MONTHS = {"monthly": 1, "quarterly": 3, "semiannual": 6, "yearly": 12}
CYCLE_DAYS = {"weekly": 7, "biweekly": 14}
ALIASES = {"month": "monthly", "mo": "monthly", "annual": "yearly", "annually": "yearly", "year": "yearly",
           "yr": "yearly", "week": "weekly", "fortnightly": "biweekly", "every 2 weeks": "biweekly",
           "every 3 months": "quarterly", "every 6 months": "semiannual", "half-yearly": "semiannual",
           "every month": "monthly", "every year": "yearly", "every quarter": "quarterly", "4x a year": "quarterly", "four times a year": "quarterly", "twice a year": "semiannual",
           "2x a year": "semiannual", "semi-annual": "semiannual", "every other week": "biweekly", "bi-weekly": "biweekly",
           "every other month": "every 2 months", "one-time": "once", "one time": "once", "": "once"}
DOC_ALIASES = {"h-1b": "h1b", "h1-b": "h1b", "i94": "i-94", "greencard": "green-card", "pr card": "green-card",
               "dl": "drivers-license", "driver's license": "drivers-license", "drivers license": "drivers-license",
               "driving licence": "drivers-license", "work permit": "ead", "stem opt": "stem-opt",
               "registration": "vehicle-registration", "car registration": "vehicle-registration",
               "i20": "i-20", "ap": "advance-parole", "travel document": "advance-parole", "h4": "status", "h-4": "status",
               "l1": "status", "l-1": "status", "o1": "status", "o-1": "status", "f1": "i-20", "f-1": "i-20"}
IMMIGRATION = {"passport", "visa", "i-94", "h1b", "status", "ead", "opt", "stem-opt", "green-card", "i-20", "advance-parole"}
STAY = {"i-94", "h1b", "status", "visa", "i-20", "ead", "opt", "stem-opt", "advance-parole"}  # tied to a valid passport


def cycle_of(raw):
    """('once', 0), ('days', 7) or ('months', 3); None if unknown."""
    c = ALIASES.get(str(raw or "").strip().lower(), str(raw or "").strip().lower())
    if c == "once":
        return ("once", 0)
    if c in CYCLE_DAYS:
        return ("days", CYCLE_DAYS[c])
    if c in CYCLE_MONTHS:
        return ("months", CYCLE_MONTHS[c])
    m = re.fullmatch(r"every (\d+) (day|week|month|year)s?", c)
    if m:
        n, unit = int(m.group(1)), m.group(2)
        return {"day": ("days", n), "week": ("days", 7 * n), "month": ("months", n), "year": ("months", 12 * n)}[unit]
    return None


def add_months(d, months, anchor_day):
    y, m = divmod(d.month - 1 + months, 12)
    y, m = d.year + y, m + 1
    return date(y, m, min(anchor_day, calendar.monthrange(y, m)[1]))


def step(d, cyc, anchor):
    kind, n = cyc
    return d + timedelta(days=n) if kind == "days" else add_months(d, n, anchor)


def parse_date(s):
    try:
        return date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def amount_of(v):
    try:
        return round(float(re.sub(r"[$₹£€¥,\s]|\b[A-Z]{3}\b", "", str(v))), 2)
    except (TypeError, ValueError):
        return None


def money(cur, v):
    return f"{cur} {v:,.2f}".strip()


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", str(s or "").lower()).strip("-")[:40] or "item"


def doc_type(raw):
    t = str(raw or "other").strip().lower()
    t = DOC_ALIASES.get(t, t)
    return t if t in LEAD else "other"


def normalise(raw, settings):
    """Return (item, cycle) or (None, reason)."""
    it = dict(raw)
    if not it.get("name"):
        return None, "needs a name"
    kind = str(it.get("kind") or ("document" if it.get("docType") or it.get("expires") else "bill")).lower()
    it["kind"] = ("document" if kind.startswith("doc") or kind in ("renewal", "expiry") else
                  "milestone" if kind in ("milestone", "event", "step") else "bill")
    it["id"] = it.get("id") or slug(it["name"])
    if not it.get("due") and it.get("expires"):
        it["due"] = it.pop("expires")
    if not it.get("due") and it.get("date"):
        it["due"] = it.pop("date")
    if it["kind"] == "document" and not it.get("due"):
        it["docType"] = doc_type(it.get("docType"))
        it["status"] = it.get("status") or "active"
        return it, None  # no expiry: kept for the vault only
    if not parse_date(it.get("due")):
        return None, "needs a due (or expiry) date as YYYY-MM-DD"
    if it["kind"] == "milestone":
        it["status"] = it.get("status") if it.get("status") in ("done", "upcoming", "archived") else "upcoming"
        return it, None
    it["status"] = it.get("status") or "active"
    if it["kind"] == "document":
        it["docType"] = doc_type(it.get("docType"))
        return it, None
    cyc = cycle_of(it.get("cycle"))
    if cyc is None:
        return None, "unknown cycle"
    it["currency"] = it.get("currency") or settings.get("currency") or ""
    a = amount_of(it.get("amount"))
    it["amount"] = a if a is not None else None
    if cyc[0] == "months":
        it["dueDay"] = int(it.get("dueDay") or parse_date(it["due"]).day)
    return it, cyc


def with_ids(data):
    """Give every row its own id, so two cards both called "Visa" stay two bills."""
    rows, seen = (data.get("items") if isinstance(data, dict) else data) or [], set()
    for raw in rows:
        if not isinstance(raw, dict) or not raw.get("name"):
            continue
        base = raw.get("id") or slug(raw["name"])
        new, k = base, 2
        while new in seen:
            new, k = f"{base}-{k}", k + 1
        seen.add(new)
        raw["id"] = new
    return data


def usual(history, fallback=None):
    vals = sorted(h["amount"] for h in history if amount_of(h.get("amount")) is not None)
    return vals[len(vals) // 2] if vals else fallback


def price_change(it):
    """Last paid amount vs the usual (median of earlier payments, else the saved amount): >10% is a change."""
    h = [x for x in it.get("history") or [] if amount_of(x.get("amount")) is not None]
    if not h:
        return None
    last, base = h[-1]["amount"], usual(h[:-1], it.get("amount") if amount_of(it.get("amount")) is not None else None)
    if not base or abs(last - base) <= 0.10 * base:
        return None
    return {"id": it["id"], "name": it["name"], "amount": last, "usual": base, "currency": it.get("currency", ""),
            "pct": round((last - base) / base * 100), "on": h[-1].get("date")}


def mark_paid(it, cyc, on, amount=None):
    """A bill was paid on `on`: record it and move to the next due date (a one-off becomes paid)."""
    it["lastPaid"] = on.isoformat()
    if amount is not None:
        it["history"] = ((it.get("history") or []) + [{"date": on.isoformat(), "amount": amount}])[-12:]
    if cyc[0] == "once":
        it["status"] = "paid"
    else:
        it["due"] = step(parse_date(it["due"]), cyc, it.get("dueDay") or parse_date(it["due"]).day).isoformat()
    return it


def build(data, today, days):
    rows = data.get("items") if isinstance(data, dict) else data
    settings = (data.get("settings") if isinstance(data, dict) else None) or {}
    remind_default = int(settings["remindDays"]) if settings.get("remindDays") is not None else 3
    out = {"today": today.isoformat(), "items": [], "overdue": [], "autopaid": [], "upcoming": [], "cash": {},
           "documents": [], "remind": [], "skipped": [], "changes": [], "yearly": {}}
    horizon = today + timedelta(days=days)

    for raw in rows or []:
        it, cyc = normalise(raw, settings)
        if it is None:
            out["skipped"].append({"name": (raw or {}).get("name"), "why": cyc})
            continue
        out["items"].append(it)
        due = parse_date(it.get("due"))

        if it["kind"] == "milestone":
            if it["status"] == "upcoming" and 0 <= (due - today).days <= max(remind_default, 7):
                out["remind"].append({"id": it["id"], "name": it["name"], "why": "milestone", "date": due.isoformat()})
            continue
        if it["kind"] == "document" and not due:
            continue
        if it["kind"] == "document":
            if it["status"] not in LIVE_DOC:
                continue
            lead = int(it.get("leadDays") or LEAD[it["docType"]])
            start_by = due - timedelta(days=lead)
            it["startBy"] = start_by.isoformat()
            left = (due - today).days
            if it["status"] == "filed":
                state = "filed-pending"
            elif left < 0:
                state = "expired"
            elif today >= start_by:
                state = "act-now"
            elif (start_by - today).days <= PLAN_AHEAD:
                state = "plan"
            else:
                continue
            row = {"id": it["id"], "name": it["name"], "docType": it["docType"], "state": state,
                   "expires": due.isoformat(), "daysLeft": left, "startBy": start_by.isoformat(),
                   "startIn": (start_by - today).days}
            if state == "filed-pending":
                row["filedOn"] = it.get("filedOn")
                row["atRisk"] = left <= 30  # still waiting with a month or less left
            out["documents"].append(row)
            if state in ("expired", "act-now") or (state == "filed-pending" and row["atRisk"]):
                out["remind"].append({"id": it["id"], "name": it["name"], "why": state, "date": due.isoformat()})
            continue

        # Bills
        if it["status"] != "active":
            continue
        ch = price_change(it)
        if ch:
            out["changes"].append(ch)
        if cyc[0] != "once" and it["amount"] is not None:
            per_year = 365.0 / cyc[1] if cyc[0] == "days" else 12.0 / cyc[1]
            y = out["yearly"].setdefault(it["currency"], {"total": 0.0, "byCategory": {}})
            y["total"] += it["amount"] * per_year
            cat = it.get("category") or "other"
            y["byCategory"][cat] = round(y["byCategory"].get(cat, 0) + it["amount"] * per_year, 2)
        anchor = it.get("dueDay") or due.day
        if due < today and cyc[0] != "once" and it.get("autopay"):
            times = 0
            while due < today:
                times += 1
                it["lastPaid"] = due.isoformat()
                due = step(due, cyc, anchor)
            out["autopaid"].append({"id": it["id"], "name": it["name"], "on": it["lastPaid"], "times": times,
                                    "amount": it["amount"], "currency": it["currency"]})
            it["due"] = due.isoformat()
        late = due < today
        if late:
            nxt, missed = due, 0
            while nxt < today:
                missed += 1
                if cyc[0] == "once":
                    break
                nxt = step(nxt, cyc, anchor)
            out["overdue"].append({"id": it["id"], "name": it["name"], "due": due.isoformat(), "missed": missed,
                                   "daysLate": (today - due).days, "amount": it["amount"],
                                   "currency": it["currency"], "payUrl": it.get("payUrl")})
            out["remind"].append({"id": it["id"], "name": it["name"], "why": "overdue", "date": due.isoformat()})
            c = out["cash"].setdefault(it["currency"], {"total": 0.0, "unknown": 0})
            if it["amount"] is None:
                c["unknown"] += 1
            else:
                c["total"] += it["amount"]
            if cyc[0] == "once":
                continue
            due = nxt  # the next one is coming whether or not this one was paid

        remind_days = int(it.get("remindDays") if it.get("remindDays") is not None else remind_default)
        d = due
        first = not late  # already in the reminder as overdue
        while d <= horizon:
            out["upcoming"].append({"id": it["id"], "name": it["name"], "date": d.isoformat(), "in": (d - today).days,
                                    "amount": it["amount"], "currency": it["currency"],
                                    "autopay": bool(it.get("autopay")), "category": it.get("category")})
            c = out["cash"].setdefault(it["currency"], {"total": 0.0, "unknown": 0})
            if it["amount"] is None:
                c["unknown"] += 1
            else:
                c["total"] += it["amount"]
            if first and (d - today).days <= remind_days:
                out["remind"].append({"id": it["id"], "name": it["name"],
                                      "why": "autopay" if it.get("autopay") else "due", "date": d.isoformat()})
            first = False
            if cyc[0] == "once":
                break
            d = step(d, cyc, anchor)

    for c in out["cash"].values():
        c["total"] = round(c["total"], 2)
    for y in out["yearly"].values():
        y["total"] = round(y["total"], 2)
    out["upcoming"].sort(key=lambda u: (u["date"], u["name"]))
    pay = paychecks(settings.get("payday"), today, horizon, out["upcoming"], out["overdue"])
    if pay:
        out["paychecks"] = pay
    order = {"expired": 0, "act-now": 1, "filed-pending": 2, "plan": 3}
    out["documents"].sort(key=lambda x: (order[x["state"]], x["expires"]))
    out["overdue"].sort(key=lambda x: x["due"])
    out["remind"].sort(key=lambda x: ({"overdue": 0, "expired": 1, "act-now": 2}.get(x["why"], 3), x["date"]))
    return out


def paychecks(payday, today, horizon, upcoming, overdue):
    """Split the window at each payday; each period lists the bills due before the next paycheck lands."""
    if not isinstance(payday, dict):
        return None
    nxt, cyc = parse_date(payday.get("next")), cycle_of(payday.get("cycle") or "biweekly")
    if not nxt or not cyc or cyc[0] == "once":
        return None
    anchor = nxt.day
    while nxt <= today:
        nxt = step(nxt, cyc, anchor)
    bounds = [today]
    while nxt <= horizon:
        bounds.append(nxt)
        nxt = step(nxt, cyc, anchor)
    bounds.append(horizon + timedelta(days=1))
    periods = []
    for i in range(len(bounds) - 1):
        a, b = bounds[i], bounds[i + 1]
        rows = [u for u in upcoming if a <= parse_date(u["date"]) < b] + ([dict(o, date=o["due"]) for o in overdue] if i == 0 else [])
        totals = {}
        for u in rows:
            t = totals.setdefault(u["currency"], {"total": 0.0, "unknown": 0})
            if u["amount"] is None:
                t["unknown"] += 1
            else:
                t["total"] = round(t["total"] + u["amount"], 2)
        periods.append({"from": a.isoformat(), "to": (b - timedelta(days=1)).isoformat(), "payday": i > 0,
                        "bills": [u["name"] for u in rows], "cash": totals})
    return periods


def markdown(r, days):
    lines = []
    if r["overdue"]:
        lines.append("**Overdue**")
        for o in r["overdue"]:
            amt = money(o["currency"], o["amount"]) if o["amount"] is not None else "amount varies"
            lines.append(f"- {o['name']}: {amt}, due {o['due']} ({o['daysLate']} day{'s' if o['daysLate'] != 1 else ''} late)"
                         + (f"; {o['missed']} due dates have passed, so check which were paid" if o["missed"] > 1 else ""))
    if r["upcoming"]:
        lines += [f"\n**Due in the next {days} days**", "", "| Date | Bill | Amount | |", "|---|---|---|---|"]
        for u in r["upcoming"]:
            amt = money(u["currency"], u["amount"]) if u["amount"] is not None else "varies"
            when = "today" if u["in"] == 0 else ("tomorrow" if u["in"] == 1 else f"in {u['in']} days")
            lines.append(f"| {u['date']} | {u['name']} | {amt} | {when}{' · autopay' if u['autopay'] else ''} |")
        cash = "; ".join(money(c, v["total"]) + (f" + {v['unknown']} with no amount yet" if v["unknown"] else "")
                         for c, v in r["cash"].items())
        lines.append(f"\nCash needed{' (overdue included)' if r['overdue'] else ''}: {cash}.")
    if r["documents"]:
        lines.append("\n**Documents and renewals**")
        for d in r["documents"]:
            if d["state"] == "expired":
                lines.append(f"- {d['name']}: EXPIRED on {d['expires']}.")
            elif d["state"] == "act-now":
                lines.append(f"- {d['name']}: expires {d['expires']} ({d['daysLeft']} days). Start the renewal now (start-by date was {d['startBy']}).")
            elif d["state"] == "filed-pending":
                risk = " Less than a month left: plan for a gap." if d["atRisk"] else ""
                lines.append(f"- {d['name']}: renewal filed{' on ' + d['filedOn'] if d.get('filedOn') else ''}, waiting. Expires {d['expires']}.{risk}")
            else:
                lines.append(f"- {d['name']}: expires {d['expires']}. Start renewing by {d['startBy']} (in {d['startIn']} days).")
    if r.get("paychecks"):
        lines.append("\n**By paycheck**")
        for p in r["paychecks"]:
            cash = "; ".join(money(c, v["total"]) + (f" + {v['unknown']} that varies" if v["unknown"] else "")
                             for c, v in p["cash"].items()) or "nothing due"
            label = f"Payday {p['from']}" if p["payday"] else "Before next payday"
            lines.append(f"- {label} (to {p['to']}): {cash}" + (f" ({', '.join(p['bills'])})" if p["bills"] else ""))
    if r["changes"]:
        lines.append("\n**Price changes:** " + ", ".join(
            f"{c['name']} {money(c['currency'], c['amount'])} is {'up' if c['pct'] > 0 else 'down'} {abs(c['pct'])}% from the usual {money(c['currency'], c['usual'])}"
            for c in r["changes"]) + ".")
    if r["autopaid"]:
        lines.append("\n**Autopay since last check:** " + ", ".join(
            f"{a['name']} on {a['on']}" for a in r["autopaid"]))
    if r["skipped"]:
        lines.append("\nSkipped: " + ", ".join(f"{x['name']} ({x['why']})" for x in r["skipped"]))
    return "\n".join(lines).strip() or f"Nothing due in the next {days} days and no documents need attention."


# ---------- document vault and immigration timeline ----------

def doc_state(it, today):
    due = parse_date(it.get("due"))
    if it.get("status") in ("done", "archived"):
        return it["status"]
    if not due:
        return "no expiry"
    start = due - timedelta(days=int(it.get("leadDays") or LEAD[it["docType"]]))
    if it.get("status") == "filed":
        return "filed-pending"
    if due < today:
        return "expired"
    if today >= start:
        return "act-now"
    return "plan" if (start - today).days <= PLAN_AHEAD else "ok"


def conflicts(items, today):
    """Dates that clash: a passport ending before a stay document, a dependent outliving what it depends on."""
    docs = {i["id"]: i for i in items if i["kind"] == "document" and i.get("status") not in ("done", "archived")}
    out = []
    for d in docs.values():
        due = parse_date(d.get("due"))
        if not due or due < today:
            continue
        holder = d.get("holder") or ""
        if d["docType"] in STAY:
            for p in docs.values():
                pd = parse_date(p.get("due"))
                if p["docType"] == "passport" and (p.get("holder") or "") == holder and pd and pd < due:
                    out.append({"id": d["id"], "with": p["id"], "kind": "passport-first",
                                "text": f"{p['name']} expires {pd.isoformat()}, before {d['name']} ({due.isoformat()}). "
                                        "An I-94 can be cut short to the passport date, and travel needs a valid passport: renew the passport first."})
        dep = docs.get(d.get("dependsOn"))
        dd = parse_date(dep.get("due")) if dep else None
        if dd and dd < due:
            out.append({"id": d["id"], "with": dep["id"], "kind": "depends",
                        "text": f"{d['name']} depends on {dep['name']}, which ends {dd.isoformat()}: plan both renewals together."})
    return out


def vault(data, today):
    rows = data.get("items") if isinstance(data, dict) else data
    settings = (data.get("settings") if isinstance(data, dict) else None) or {}
    people = {}
    for raw in rows or []:
        it, _ = normalise(raw, settings)
        if not it or it["kind"] != "document" or it.get("status") == "archived":
            continue
        due = parse_date(it.get("due"))
        people.setdefault(it.get("holder") or "Me", []).append({
            "id": it["id"], "name": it["name"], "docType": it["docType"], "expires": due.isoformat() if due else None,
            "state": doc_state(it, today), "keptAt": it.get("keptAt") or "",
            "startBy": (due - timedelta(days=int(it.get("leadDays") or LEAD[it["docType"]]))).isoformat() if due else None})
    for v in people.values():
        v.sort(key=lambda r: (r["expires"] is None, r["expires"] or ""))
    items = [normalise(r, settings)[0] for r in rows or []]
    return {"today": today.isoformat(), "people": people,
            "noLocation": [r["name"] for v in people.values() for r in v if not r["keptAt"]],
            "conflicts": conflicts([i for i in items if i], today)}


def vault_md(v):
    if not v["people"]:
        return "No documents saved yet."
    label = {"act-now": "start renewal now", "expired": "EXPIRED", "filed-pending": "renewal filed", "plan": "plan soon",
             "ok": "fine", "no expiry": "no expiry", "done": "renewed"}
    out = []
    for who, docs in v["people"].items():
        out += [f"**{who}**", "", "| Document | Expires | State | Kept at |", "|---|---|---|---|"]
        out += [f"| {d['name']} | {d['expires'] or '-'} | {label.get(d['state'], d['state'])} | {d['keptAt'] or '?'} |" for d in docs]
        out.append("")
    if v["conflicts"]:
        out += ["**Watch out**"] + [f"- {c['text']}" for c in v["conflicts"]] + [""]
    if v["noLocation"]:
        out.append(f"Where are these kept? {', '.join(v['noLocation'])}.")
    return "\n".join(out).strip()


def timeline(data, today, holder=None):
    rows = data.get("items") if isinstance(data, dict) else data
    settings = (data.get("settings") if isinstance(data, dict) else None) or {}
    items = [i for i in (normalise(r, settings)[0] for r in rows or []) if i]
    if holder:
        items = [i for i in items if (i.get("holder") or "").lower() == holder.lower()]
    ev = []
    for i in items:
        due = parse_date(i.get("due"))
        who = i.get("holder") or ""
        if i["kind"] == "milestone" and i["status"] != "archived":
            ev.append({"date": due.isoformat(), "what": i["name"], "holder": who, "type": "milestone",
                       "done": i["status"] == "done" or due < today, "notes": i.get("notes", "")})
        elif i["kind"] == "document" and i["docType"] in IMMIGRATION and due and i.get("status") not in ("done", "archived"):
            start = due - timedelta(days=int(i.get("leadDays") or LEAD[i["docType"]]))
            if i.get("status") == "filed":
                if i.get("filedOn"):
                    ev.append({"date": i["filedOn"], "what": f"{i['name']} renewal filed", "holder": who, "type": "filed", "done": True})
            else:
                ev.append({"date": start.isoformat(), "what": f"Start renewing {i['name']}", "holder": who, "type": "start-by",
                           "done": False, "late": start < today})
            ev.append({"date": due.isoformat(), "what": f"{i['name']} expires", "holder": who, "type": "expires", "done": due < today})
    ev.sort(key=lambda e: (e["date"], e["what"]))
    nxt = next((e for e in ev if not e["done"] and e["date"] >= today.isoformat()), None)
    return {"today": today.isoformat(), "events": ev, "next": nxt, "conflicts": conflicts(items, today)}


def timeline_md(t):
    if not t["events"]:
        return "No immigration documents or milestones saved yet."
    out, marked = ["| Date | Step | Who |", "|---|---|---|"], False
    for e in t["events"]:
        if not marked and e["date"] >= t["today"]:
            out.append(f"| **{t['today']}** | **today** | |")
            marked = True
        what = e["what"] + (" (overdue)" if e.get("late") else "") + (" ✓" if e["type"] in ("milestone", "filed") and e["done"] else "")
        out.append(f"| {e['date']} | {what} | {e['holder']} |")
    if t["next"]:
        out += ["", f"Next: {t['next']['what']} on {t['next']['date']}."]
    if t["conflicts"]:
        out += [""] + [f"Watch out: {c['text']}" for c in t["conflicts"]]
    return "\n".join(out)


# ---------- cash flow and debt payoff ----------

def cash_flow(r, settings, balance, keep, days):
    """Walk the window day by day: overdue bills first, then paydays before bills on the same day."""
    today = parse_date(r["today"])
    horizon = today + timedelta(days=days)
    pay = settings.get("payday") if isinstance(settings.get("payday"), dict) else {}
    income = amount_of(pay.get("amount"))
    cur = settings.get("currency") or next((u["currency"] for u in r["overdue"] + r["upcoming"]), "")
    ev = [(r["today"], 1, o["name"] + " (overdue)", -o["amount"] if o["amount"] is not None else None, o["currency"]) for o in r["overdue"]]
    ev += [(u["date"], 1, u["name"], -u["amount"] if u["amount"] is not None else None, u["currency"]) for u in r["upcoming"]]
    nxt, cyc = parse_date(pay.get("next")), cycle_of(pay.get("cycle") or "biweekly")
    if income and nxt and cyc and cyc[0] != "once":
        anchor = nxt.day
        while nxt <= today:
            nxt = step(nxt, cyc, anchor)
        while nxt <= horizon:
            ev.append((nxt.isoformat(), 0, "Payday", income, cur))
            nxt = step(nxt, cyc, anchor)
    ev.sort(key=lambda e: (e[0], e[1], e[2]))
    bal, rows, unknown, other = balance, [], [], []
    low, short = {"date": r["today"], "balance": balance}, None
    for d, _, name, v, c in ev:
        if v is None:
            unknown.append(name)
            continue
        if c and cur and c != cur:
            other.append(name)
            continue
        bal = round(bal + v, 2)
        rows.append({"date": d, "what": name, "amount": v, "balance": bal})
        if bal < low["balance"]:
            low = {"date": d, "balance": bal}
        if bal < keep and short is None:
            short = {"date": d, "bill": name, "by": round(keep - bal, 2)}
    return {"today": r["today"], "to": horizon.isoformat(), "currency": cur, "start": balance, "keep": keep, "rows": rows,
            "end": bal, "lowest": low, "short": short, "spare": round(max(low["balance"] - keep, 0), 2),
            "unknown": unknown, "otherCurrency": other}


def cash_flow_md(f):
    cur = f["currency"]
    if f["short"]:
        s = f["short"]
        goal = f"below the {money(cur, f['keep'])} you want to keep" if f["keep"] else "below zero"
        head = f"**Short on {s['date']}**: {s['bill']} takes the account {money(cur, s['by'])} {goal}. Lowest point: {money(cur, f['lowest']['balance'])} on {f['lowest']['date']}."
    else:
        head = f"**Covered to {f['to']}.** Lowest point: {money(cur, f['lowest']['balance'])} on {f['lowest']['date']}. Spare after bills: {money(cur, f['spare'])}."
    out = [head]
    if f["rows"]:
        out += ["", "| Date | What | Amount | Balance |", "|---|---|---:|---:|"]
        out += [f"| {x['date']} | {x['what']} | {'+' if x['amount'] > 0 else '-'}{money(cur, abs(x['amount']))} | {money(cur, x['balance'])} |" for x in f["rows"]]
    if f["unknown"]:
        out += ["", "Not counted (amount varies): " + ", ".join(sorted(set(f["unknown"]))) + "."]
    if f["otherCurrency"]:
        out += ["", "Not counted (another currency): " + ", ".join(sorted(set(f["otherCurrency"]))) + "."]
    return "\n".join(out)


def simulate(debts, extra, order):
    """Pay every minimum, then put the rest of a fixed monthly budget on the first open debt in `order`."""
    bal = {d["id"]: d["balance"] for d in debts}
    budget = sum(d["min"] for d in debts) + extra
    interest, months, done = 0.0, 0, []
    while any(b > 0.005 for b in bal.values()):
        months += 1
        if months > 600:
            return None
        for d in debts:
            i = bal[d["id"]] * d["apr"] / 1200
            bal[d["id"]] += i
            interest += i
        left = budget
        for d in debts:
            p = min(d["min"], bal[d["id"]], left)
            bal[d["id"]] -= p
            left -= p
        for d in sorted(debts, key=order):
            p = min(left, bal[d["id"]])
            bal[d["id"]] -= p
            left -= p
        for d in debts:
            if bal[d["id"]] <= 0.005 and d["name"] not in [x["name"] for x in done]:
                done.append({"name": d["name"], "month": months})
    return {"months": months, "interest": round(interest, 2), "order": done}


def payoff(items, extra):
    debts, missing = [], []
    for i in items:
        b = amount_of(i.get("balance"))
        if i["kind"] != "bill" or i.get("status") != "active" or not b or b <= 0:
            continue
        apr, low = amount_of(i.get("apr")), amount_of(i.get("minPayment"))
        low = low if low is not None else i.get("amount")
        if apr is None or not low:
            missing.append({"name": i["name"], "needs": "apr" if apr is None else "minPayment"})
            continue
        debts.append({"id": i["id"], "name": i["name"], "balance": b, "apr": apr, "min": low, "currency": i.get("currency", "")})
    if len({d["currency"] for d in debts}) > 1:
        return {"error": "debts are in different currencies; plan one currency at a time", "missing": missing}
    # Without extra money or rolling freed payments: each debt alone on its minimum.
    alone = [simulate([d], 0, lambda x: 0) for d in debts]
    return {"debts": debts, "extra": extra, "missing": missing, "currency": debts[0]["currency"] if debts else "",
            "total": round(sum(d["balance"] for d in debts), 2), "monthly": round(sum(d["min"] for d in debts) + extra, 2),
            "minimumOnly": {"months": max(a["months"] for a in alone), "interest": round(sum(a["interest"] for a in alone), 2)} if debts and all(alone) else None,
            "highestRate": simulate(debts, extra, lambda d: (-d["apr"], d["balance"])) if debts else None,
            "smallestFirst": simulate(debts, extra, lambda d: (d["balance"], -d["apr"])) if debts else None}


def payoff_md(p):
    if p.get("error"):
        return p["error"]
    ask = "Need: " + ", ".join(f"{m['needs']} for {m['name']}" for m in p["missing"]) + "." if p["missing"] else ""
    if not p["debts"]:
        return ask or "No debts saved. Give each card or loan a balance, APR and minimum payment."
    cur = p["currency"]
    out = [f"{money(cur, p['total'])} across {len(p['debts'])} debts, paying {money(cur, p['monthly'])} a month.", "",
           "| Plan | Debt-free in | Interest |", "|---|---:|---:|"]
    for label, k in (("Minimums only", "minimumOnly"), ("Highest rate first", "highestRate"), ("Smallest balance first", "smallestFirst")):
        out.append(f"| {label} | {p[k]['months']} months | {money(cur, p[k]['interest'])} |" if p[k] else f"| {label} | never at this payment | - |")
    h, s = p["highestRate"], p["smallestFirst"]
    if h:
        out += ["", "Pay-off order (highest rate first): " + ", ".join(f"{x['name']} (month {x['month']})" for x in h["order"]) + "."]
        if s and s["interest"] - h["interest"] >= 1:
            out.append(f"Highest rate first saves {money(cur, s['interest'] - h['interest'])} over smallest first; smallest first clears {s['order'][0]['name']} in month {s['order'][0]['month']}.")
    else:
        out += ["", "The payment does not cover the interest, so the balance grows. It needs a higher monthly amount or a lower rate."]
    if ask:
        out += ["", ask]
    out += ["", "Assumes fixed rates and payments and no new charges."]
    return "\n".join(out)


# ---------- set-aside and smoothing ----------

def set_aside(items, today):
    """Bills that come less often than monthly, as a steady monthly amount."""
    out = {}
    for i in items:
        cyc = cycle_of(i.get("cycle")) if i["kind"] == "bill" else None
        if not cyc or i.get("status") != "active" or i.get("amount") is None:
            continue
        months = cyc[1] if cyc[0] == "months" else cyc[1] / 30.4375 if cyc[0] == "days" else 0
        if months <= 1.05:
            continue
        due = parse_date(i["due"])
        left = max((due.year - today.year) * 12 + due.month - today.month, 1)
        o = out.setdefault(i["currency"], {"perMonth": 0.0, "bills": []})
        o["perMonth"] = round(o["perMonth"] + i["amount"] / months, 2)
        o["bills"].append({"name": i["name"], "amount": i["amount"], "due": i["due"], "perMonth": round(i["amount"] / months, 2),
                           "fromZero": round(i["amount"] / left, 2)})
    for o in out.values():
        o["bills"].sort(key=lambda b: b["due"])
    return out


def set_aside_md(s):
    if not s:
        return "Every bill with a known amount is monthly or more often, so there is nothing to set aside."
    out = []
    for c, o in s.items():
        out += [f"Set aside {money(c, o['perMonth'])} a month for bills that don't come every month.", "",
                "| Bill | Amount | Next due | A month | If nothing saved yet |", "|---|---:|---|---:|---:|"]
        out += [f"| {b['name']} | {money(c, b['amount'])} | {b['due']} | {money(c, b['perMonth'])} | {money(c, b['fromZero'])} |" for b in o["bills"]]
    return "\n".join(out)


def smooth(r, settings, today):
    """Two paychecks a month or more: which monthly bills to move so no paycheck carries too much."""
    pay = settings.get("payday") if isinstance(settings.get("payday"), dict) else {}
    nxt, cyc = parse_date(pay.get("next")), cycle_of(pay.get("cycle") or "biweekly")
    if not nxt or not cyc or cyc[0] == "once" or (cyc[0] == "months") or cyc[1] > 16:
        return {"error": "needs a payday that comes at least twice a month (settings.payday with cycle and next)"}
    while nxt <= today:
        nxt = step(nxt, cyc, nxt.day)
    span = 2 if cyc[1] > 7 else 4
    starts = [nxt + timedelta(days=cyc[1] * k) for k in range(span)]
    end = starts[0] + timedelta(days=cyc[1] * span)
    cur = settings.get("currency") or next((i["currency"] for i in r["items"] if i["kind"] == "bill"), "")
    loads, movable = [0.0] * span, []
    for i in r["items"]:
        if i["kind"] != "bill" or i.get("status") != "active" or i.get("amount") is None or i["currency"] != cur:
            continue
        c, d = cycle_of(i.get("cycle")), parse_date(i["due"])
        while d < starts[0] and c[0] != "once":
            d = step(d, c, i.get("dueDay") or d.day)
        while starts[0] <= d < end:
            k = (d - starts[0]).days // cyc[1]
            loads[k] = round(loads[k] + i["amount"], 2)
            # Rent, mortgage, tax and loans rarely move; cards, utilities, phone and insurance usually can.
            if c == ("months", 1) and (i.get("category") or "") not in ("housing", "tax", "loan") \
                    and not re.search(r"\b(rent|mortgage|loan|tax(es)?|hoa)\b", i["name"], re.I):
                movable.append({"id": i["id"], "name": i["name"], "amount": i["amount"], "k": k, "from": d.isoformat()})
            if c[0] == "once":
                break
            d = step(d, c, i.get("dueDay") or d.day)
    before, moves = loads[:], []
    for _ in range(3):
        hi, lo = loads.index(max(loads)), loads.index(min(loads))
        gap = loads[hi] - loads[lo]
        best = max((m for m in movable if m["k"] == hi and 0 < m["amount"] < gap), key=lambda m: min(m["amount"], gap - m["amount"]), default=None)
        if not best or min(best["amount"], gap - best["amount"]) < 25:
            break
        loads[hi], loads[lo] = round(loads[hi] - best["amount"], 2), round(loads[lo] + best["amount"], 2)
        movable.remove(best)
        moves.append({"id": best["id"], "name": best["name"], "amount": best["amount"], "from": best["from"],
                      "to": (starts[lo] + timedelta(days=min(3, cyc[1] - 1))).isoformat()})
    return {"currency": cur, "paydays": [s.isoformat() for s in starts], "before": before, "after": loads, "moves": moves}


def smooth_md(s):
    if s.get("error"):
        return s["error"][0].upper() + s["error"][1:] + "."
    cur, show = s["currency"], lambda v: " / ".join(money(s["currency"], x) for x in v)
    head = f"Bills per paycheck ({', '.join(s['paydays'])}): {show(s['before'])}."
    if not s["moves"]:
        return head + " No move would even that out by much."
    return "\n".join([head, "", "Ask these companies to change the due date:"]
                     + [f"- {m['name']} ({money(cur, m['amount'])}): from day {int(m['from'][8:])} to about day {int(m['to'][8:])}" for m in s["moves"]]
                     + ["", f"Then each paycheck carries {show(s['after'])}. A change can take one or two cycles, so keep paying the old date until it is confirmed."])


# ---------- calendar export ----------

def _ics_text(s):
    return str(s).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def ics(r, settings):
    """An .ics file: each bill as a (recurring) all-day event with an alert, each document as start-by + expiry."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    remind_default = int(settings["remindDays"]) if settings.get("remindDays") is not None else 3
    ev = []

    def event(uid, day, summary, alarm_days, rrule=None, desc=""):
        e = ["BEGIN:VEVENT", f"UID:{uid}@bill-reminder", f"DTSTAMP:{stamp}",
             f"DTSTART;VALUE=DATE:{day.strftime('%Y%m%d')}",
             f"DTEND;VALUE=DATE:{(day + timedelta(days=1)).strftime('%Y%m%d')}",
             f"SUMMARY:{_ics_text(summary)}"]
        if rrule:
            e.append(f"RRULE:{rrule}")
        if desc:
            e.append(f"DESCRIPTION:{_ics_text(desc)}")
        e += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{_ics_text(summary)}",
              f"TRIGGER:-P{max(alarm_days, 0)}D" if alarm_days else "TRIGGER:PT9H", "END:VALARM", "END:VEVENT"]
        ev.extend(e)

    for it in r["items"]:
        due = parse_date(it.get("due"))
        if it["kind"] == "bill" and it["status"] == "active" and due:
            cyc = cycle_of(it.get("cycle"))
            rule = None
            if cyc and cyc[0] == "months":
                rule = f"FREQ=MONTHLY;INTERVAL={cyc[1]}"
                anchor = int(it.get("dueDay") or due.day)
                if anchor > 28:  # a plain monthly rule skips months without a 29th, 30th or 31st
                    rule += f";BYMONTHDAY={','.join(str(d) for d in range(28, anchor + 1))};BYSETPOS=-1"
            elif cyc and cyc[0] == "days":
                rule = f"FREQ=DAILY;INTERVAL={cyc[1]}" if cyc[1] % 7 else f"FREQ=WEEKLY;INTERVAL={cyc[1] // 7}"
            amt = money(it["currency"], it["amount"]) if it.get("amount") is not None else ""
            title = f"{it['name']} due" + (f" ({amt})" if amt else "") + (" · autopay" if it.get("autopay") else "")
            rd = int(it.get("remindDays") if it.get("remindDays") is not None else remind_default)
            event(f"bill-{it['id']}", due, title, rd, rule, it.get("payUrl") or "")
        elif it["kind"] == "milestone" and it["status"] == "upcoming" and due and due >= parse_date(r["today"]):
            event(f"step-{it['id']}", due, it["name"], 7, None, it.get("notes") or "")
        elif it["kind"] == "document" and it["status"] == "active" and due:
            start = parse_date(it.get("startBy"))
            if start and start > parse_date(r["today"]):
                event(f"doc-{it['id']}-start", start, f"Start renewing: {it['name']} (expires {due.isoformat()})", 7)
            event(f"doc-{it['id']}-expires", due, f"{it['name']} expires", 30)
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//bill-reminder-skill//EN", "CALSCALE:GREGORIAN",
             "X-WR-CALNAME:Bills and renewals", *ev, "END:VCALENDAR"]
    return "".join(_fold(l) + "\r\n" for l in lines)


def _fold(line):
    """RFC 5545: lines over 75 octets continue on the next line after a space."""
    out, cur = [], ""
    for ch in line:
        if len((cur + ch).encode("utf-8")) > (75 if not out else 74):
            out.append(cur)
            cur = ""
        cur += ch
    out.append(cur)
    return "\r\n ".join(out)


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0 if argv else 1
    today, days, md, path, paid, on, ics_path, amount, yearly = date.today(), 30, False, None, None, None, None, None, False
    view, holder, balance, keep, extra = None, None, None, 0.0, 0.0
    it = iter(argv)
    for a in it:
        if a == "--today":
            today = parse_date(next(it, "")) or today
        elif a == "--days":
            days = int(next(it, "30"))
        elif a == "--md":
            md = True
        elif a == "--paid":
            paid = next(it, None)
        elif a == "--on":
            on = parse_date(next(it, ""))
        elif a == "--amount":
            amount = amount_of(next(it, ""))
        elif a == "--yearly":
            yearly = True
        elif a == "--balance":
            view, balance = "balance", amount_of(next(it, ""))
        elif a == "--keep":
            keep = amount_of(next(it, "")) or 0.0
        elif a == "--extra":
            extra = amount_of(next(it, "")) or 0.0
        elif a in ("--vault", "--timeline", "--payoff", "--set-aside", "--smooth"):
            view = a[2:]
        elif a == "--holder":
            holder = next(it, None)
        elif a == "--ics":
            ics_path = next(it, None)
        else:
            path = a
    with open(path, encoding="utf-8") as f:
        data = with_ids(json.load(f))
    if view == "vault":
        v = vault(data, today)
        print(vault_md(v) if md else json.dumps(v, ensure_ascii=False, indent=1))
        return 0
    if view == "timeline":
        t = timeline(data, today, holder)
        print(timeline_md(t) if md else json.dumps(t, ensure_ascii=False, indent=1))
        return 0
    if view in ("set-aside", "smooth"):
        r = build(data, today, days)
        res = set_aside(r["items"], today) if view == "set-aside" else smooth(r, (data.get("settings") if isinstance(data, dict) else None) or {}, today)
        print((set_aside_md if view == "set-aside" else smooth_md)(res) if md else json.dumps(res, ensure_ascii=False, indent=1))
        return 0
    if view in ("balance", "payoff"):
        settings = (data.get("settings") if isinstance(data, dict) else None) or {}
        if view == "balance" and balance is None:
            print("--balance needs the account balance, like --balance 1200", file=sys.stderr)
            return 1
        r = build(data, today, days)
        res = cash_flow(r, settings, balance, keep, days) if view == "balance" else payoff(r["items"], extra)
        print((cash_flow_md if view == "balance" else payoff_md)(res) if md else json.dumps(res, ensure_ascii=False, indent=1))
        return 0
    if paid:
        rows = data.get("items") if isinstance(data, dict) else data
        settings = (data.get("settings") if isinstance(data, dict) else None) or {}
        for i, raw in enumerate(rows):
            item, cyc = normalise(raw, settings)
            if item and item["id"] == paid and item["kind"] == "bill":
                rows[i] = mark_paid(item, cyc, on or today, amount)
                ch = price_change(rows[i])
                print(json.dumps(dict(rows[i], priceChange=ch) if ch else rows[i], ensure_ascii=False, indent=1))
                return 0
        print(json.dumps({"error": f"no bill with id {paid}"}))
        return 1
    r = build(data, today, days)
    if ics_path:
        settings = (data.get("settings") if isinstance(data, dict) else None) or {}
        with open(ics_path, "w", encoding="utf-8", newline="") as f:
            f.write(ics(r, settings))
    if yearly and md:
        print("\n".join(f"Recurring bills cost {money(c, y['total'])} a year: " + ", ".join(
            f"{k} {money(c, v)}" for k, v in sorted(y["byCategory"].items(), key=lambda kv: -kv[1])) + "."
            for c, y in r["yearly"].items()) or "No recurring bills with a known amount.")
        return 0
    print(markdown(r, days) if md else json.dumps(r, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
