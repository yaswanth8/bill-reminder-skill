"""Tests for the bill-reminder scripts. Run: python3 -m unittest discover -s tests -v"""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "bill-reminder" / "scripts"
SAMPLE = ROOT / "evals" / "files" / "bills.json"


def run(*args, ok=True):
    p = subprocess.run([sys.executable, "-I", str(SCRIPTS / "bills.py"), *map(str, args)], capture_output=True, text=True)
    if ok and p.returncode:
        raise AssertionError(p.stderr or p.stdout)
    return p.stdout


def write(items, settings=None):
    f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump({"items": items, "settings": settings or {"currency": "USD"}}, f)
    f.close()
    return f.name


def report(items, today="2026-12-03", days=30, settings=None):
    return json.loads(run(write(items, settings), "--today", today, "--days", days))


class Bills(unittest.TestCase):
    def test_overdue_is_not_rolled(self):
        r = report([{"name": "Rent", "amount": 1850, "cycle": "monthly", "due": "2026-12-01"}])
        self.assertEqual(r["overdue"][0]["daysLate"], 2)
        self.assertEqual(r["items"][0]["due"], "2026-12-01")
        self.assertEqual(r["cash"]["USD"]["total"], 3700)  # the late one and January's
        self.assertEqual(r["remind"][0]["why"], "overdue")

    def test_autopay_rolls_forward(self):
        r = report([{"name": "Phone", "amount": 45, "cycle": "monthly", "due": "2026-10-10", "autopay": True}])
        self.assertEqual(r["items"][0]["due"], "2026-12-10")
        self.assertEqual(r["autopaid"][0]["times"], 2)
        self.assertEqual(r["autopaid"][0]["on"], "2026-11-10")
        self.assertFalse(r["overdue"])

    def test_upcoming_repeats_and_cash(self):
        r = report([{"name": "Daycare", "amount": 300, "cycle": "weekly", "due": "2026-12-04"},
                    {"name": "Electric", "amount": "varies", "cycle": "monthly", "due": "2026-12-15"}])
        self.assertEqual(sum(1 for u in r["upcoming"] if u["name"] == "Daycare"), 5)
        self.assertEqual(r["cash"]["USD"], {"total": 1500.0, "unknown": 1})

    def test_month_end_anchor(self):
        r = report([{"name": "Card", "amount": 50, "cycle": "monthly", "due": "2027-01-31", "autopay": True}], today="2027-03-01")
        self.assertEqual(r["items"][0]["due"], "2027-03-31")

    def test_remind_window(self):
        r = report([{"name": "A", "amount": 1, "cycle": "monthly", "due": "2026-12-05"},
                    {"name": "B", "amount": 1, "cycle": "monthly", "due": "2026-12-10"},
                    {"name": "C", "amount": 1, "cycle": "monthly", "due": "2026-12-10", "remindDays": 7}])
        self.assertEqual([x["name"] for x in r["remind"]], ["A", "C"])

    def test_once_and_paid_one_off(self):
        r = report([{"name": "Property tax", "amount": 2400, "cycle": "once", "due": "2026-12-20"},
                    {"name": "Old", "amount": 5, "cycle": "once", "due": "2026-11-01", "status": "paid"}])
        self.assertEqual(len(r["upcoming"]), 1)
        self.assertFalse(r["overdue"])

    def test_paid_moves_due_date(self):
        path = write([{"id": "rent", "name": "Rent", "amount": 1850, "cycle": "monthly", "due": "2026-12-01"}])
        item = json.loads(run(path, "--paid", "rent", "--on", "2026-12-03"))
        self.assertEqual((item["due"], item["lastPaid"]), ("2027-01-01", "2026-12-03"))
        once = write([{"id": "fee", "name": "Fee", "amount": 10, "cycle": "once", "due": "2026-12-01"}])
        self.assertEqual(json.loads(run(once, "--paid", "fee"))["status"], "paid")
        self.assertIn("error", run(path, "--paid", "nope", ok=False))


class Documents(unittest.TestCase):
    def test_states_and_lead_defaults(self):
        r = report([
            {"name": "EAD", "docType": "work permit", "due": "2027-04-20"},
            {"name": "Passport", "kind": "document", "docType": "passport", "due": "2027-10-20"},
            {"name": "DL", "docType": "dl", "due": "2027-01-15"},
            {"name": "Old visa", "docType": "visa", "due": "2026-11-01"},
            {"name": "Green card", "docType": "green-card", "due": "2030-01-01"},
        ])
        st = {d["name"]: d for d in r["documents"]}
        self.assertEqual(st["EAD"]["state"], "act-now")
        self.assertEqual(st["EAD"]["startBy"], "2026-10-22")
        self.assertEqual(st["Passport"]["state"], "plan")    # start-by 2027-01-23, within 60 days
        self.assertEqual(st["DL"]["state"], "act-now")      # 60-day lead
        self.assertEqual(st["Old visa"]["state"], "expired")
        self.assertNotIn("Green card", st)
        self.assertEqual(r["documents"][0]["state"], "expired")

    def test_filed_pending_at_risk(self):
        r = report([{"name": "EAD", "docType": "ead", "due": "2026-12-20", "status": "filed", "filedOn": "2026-07-01"}])
        d = r["documents"][0]
        self.assertEqual((d["state"], d["atRisk"]), ("filed-pending", True))
        self.assertEqual(r["remind"][0]["why"], "filed-pending")

    def test_lead_override(self):
        r = report([{"name": "Lease", "docType": "lease", "due": "2027-02-01", "leadDays": 60}])
        self.assertEqual(r["documents"][0]["startBy"], "2026-12-03")
        self.assertEqual(r["documents"][0]["state"], "act-now")


class Output(unittest.TestCase):
    def test_skips_bad_rows(self):
        r = report([{"name": "No date", "amount": 1, "cycle": "monthly"}, {"name": "Odd", "due": "2026-12-09", "cycle": "sometimes"}, {"amount": 3}])
        self.assertEqual(len(r["skipped"]), 3)

    def test_markdown_sample(self):
        md = run(SAMPLE, "--today", "2026-12-03", "--md")
        self.assertIn("**Overdue**", md)
        self.assertIn("Rent: USD 1,850.00, due 2026-12-01 (2 days late)", md)
        self.assertIn("EAD card: expires 2027-04-20", md)
        self.assertIn("Cash needed (overdue included)", md)

    def test_ics(self):
        out = Path(tempfile.mkdtemp()) / "b.ics"
        run(SAMPLE, "--today", "2026-12-03", "--ics", out)
        text = out.read_bytes().decode()
        self.assertTrue(text.startswith("BEGIN:VCALENDAR\r\n") and text.endswith("END:VCALENDAR\r\n"))
        self.assertEqual(text.count("BEGIN:VEVENT"), text.count("END:VEVENT"))
        self.assertIn("RRULE:FREQ=MONTHLY;INTERVAL=6", text)
        self.assertIn("SUMMARY:EAD card expires", text)
        self.assertNotIn("Start renewing: EAD", text)  # start-by date is already past
        self.assertTrue(all(len(l.encode()) <= 75 for l in text.split("\r\n")))
        self.assertTrue(re.search(r"TRIGGER:-P\dD", text))


class NewInV11(unittest.TestCase):
    def test_paid_amount_history_and_price_change(self):
        path = write([{"id": "electric", "name": "Electric", "amount": "varies", "cycle": "monthly", "due": "2026-12-15",
                       "history": [{"date": "2026-09-15", "amount": 80}, {"date": "2026-10-15", "amount": 84}, {"date": "2026-11-15", "amount": 82}]}])
        item = json.loads(run(path, "--paid", "electric", "--on", "2026-12-14", "--amount", "121.40"))
        self.assertEqual(item["history"][-1], {"date": "2026-12-14", "amount": 121.4})
        self.assertEqual((item["priceChange"]["usual"], item["priceChange"]["pct"]), (82, 48))
        r = report([dict(item, due="2027-01-15")])
        self.assertEqual(r["changes"][0]["id"], "electric")
        steady = json.loads(run(write([{"id": "rent", "name": "Rent", "amount": 1850, "cycle": "monthly", "due": "2026-12-01"}]),
                                "--paid", "rent", "--amount", "1850"))
        self.assertNotIn("priceChange", steady)

    def test_paychecks_split_the_window(self):
        items = [{"name": "Rent", "amount": 1850, "cycle": "monthly", "due": "2026-12-05"},
                 {"name": "Phone", "amount": 45, "cycle": "monthly", "due": "2026-12-14"},
                 {"name": "Card", "amount": 300, "cycle": "monthly", "due": "2026-12-28"}]
        r = report(items, settings={"currency": "USD", "payday": {"cycle": "biweekly", "next": "2026-11-27"}})
        p = r["paychecks"]
        self.assertEqual([x["from"] for x in p], ["2026-12-03", "2026-12-11", "2026-12-25"])
        self.assertEqual([x["cash"]["USD"]["total"] for x in p], [1850, 45, 300])
        md = run(write(items, {"currency": "USD", "payday": {"cycle": "biweekly", "next": "2026-12-11"}}), "--today", "2026-12-03", "--md")
        self.assertIn("Before next payday (to 2026-12-10): USD 1,850.00 (Rent)", md)

    def test_yearly_cost(self):
        items = [{"name": "Rent", "amount": 1000, "cycle": "monthly", "due": "2026-12-05", "category": "housing"},
                 {"name": "Insurance", "amount": 600, "cycle": "every 6 months", "due": "2026-12-20", "category": "insurance"},
                 {"name": "Electric", "amount": "varies", "cycle": "monthly", "due": "2026-12-15"}]
        r = report(items)
        self.assertEqual(r["yearly"]["USD"]["total"], 13200)
        self.assertIn("13,200.00 a year", run(write(items), "--yearly", "--md", "--today", "2026-12-03"))


class VaultAndTimeline(unittest.TestCase):
    ITEMS = [
        {"id": "pp", "name": "Passport (Priya)", "docType": "passport", "due": "2027-05-01", "holder": "Priya", "keptAt": "home safe"},
        {"id": "h1b", "name": "H-1B approval", "docType": "h1b", "due": "2028-09-30", "holder": "Priya"},
        {"id": "h4ead", "name": "H-4 EAD", "docType": "ead", "due": "2029-01-15", "holder": "Ravi", "dependsOn": "h1b"},
        {"id": "bc", "name": "Birth certificate", "kind": "document", "docType": "other", "holder": "Ravi", "keptAt": "safe"},
        {"id": "i140", "kind": "milestone", "name": "I-140 approved", "due": "2026-03-02", "status": "done", "holder": "Priya"},
        {"id": "bio", "kind": "milestone", "name": "Biometrics appointment", "due": "2026-12-08", "holder": "Priya"},
    ]

    def test_vault_groups_and_conflicts(self):
        v = json.loads(run(write(self.ITEMS), "--vault", "--today", "2026-12-03"))
        self.assertEqual(sorted(v["people"]), ["Priya", "Ravi"])
        bc = next(d for d in v["people"]["Ravi"] if d["id"] == "bc")
        self.assertEqual((bc["state"], bc["expires"]), ("no expiry", None))
        kinds = {(c["id"], c["kind"]) for c in v["conflicts"]}
        self.assertIn(("h1b", "passport-first"), kinds)
        self.assertIn(("h4ead", "depends"), kinds)
        self.assertIn("H-1B approval", v["noLocation"])
        self.assertIn("Kept at", run(write(self.ITEMS), "--vault", "--md", "--today", "2026-12-03"))

    def test_timeline_order_and_next(self):
        t = json.loads(run(write(self.ITEMS), "--timeline", "--holder", "priya", "--today", "2026-12-03"))
        dates = [e["date"] for e in t["events"]]
        self.assertEqual(dates, sorted(dates))
        self.assertEqual(t["events"][0]["what"], "I-140 approved")
        self.assertEqual(t["next"]["what"], "Biometrics appointment")
        self.assertTrue(all(e["holder"] == "Priya" for e in t["events"]))
        md = run(write(self.ITEMS), "--timeline", "--md", "--today", "2026-12-03")
        self.assertIn("**today**", md)

    def test_milestone_reminds_and_bills_unaffected(self):
        r = report(self.ITEMS + [{"name": "Rent", "amount": 10, "cycle": "monthly", "due": "2026-12-20"}])
        self.assertIn(("bio", "milestone"), {(x["id"], x["why"]) for x in r["remind"]})
        self.assertEqual([u["name"] for u in r["upcoming"]], ["Rent"])
        self.assertFalse(r["skipped"])

    def test_balance_finds_the_short_day(self):
        items = [{"name": "Rent", "amount": 1000, "cycle": "monthly", "due": "2026-12-10"},
                 {"name": "Car", "amount": 300, "cycle": "monthly", "due": "2026-12-15"},
                 {"name": "Electric", "amount": "varies", "cycle": "monthly", "due": "2026-12-12"}]
        st = {"currency": "USD", "payday": {"cycle": "biweekly", "next": "2026-12-12", "amount": 900}}
        f = json.loads(run(write(items, st), "--balance", "900", "--today", "2026-12-03", "--days", "14"))
        self.assertEqual((f["short"]["date"], f["short"]["by"]), ("2026-12-10", 100.0))
        self.assertEqual((f["end"], f["unknown"]), (500.0, ["Electric"]))
        ok = json.loads(run(write(items, st), "--balance", "1200", "--today", "2026-12-03", "--days", "14"))
        self.assertIsNone(ok["short"])
        self.assertEqual(ok["spare"], 200.0)
        self.assertIn("Short on 2026-12-10", run(write(items, st), "--balance", "1200", "--keep", "250", "--md", "--today", "2026-12-03"))

    def test_payoff_orders(self):
        items = [{"name": "Card A", "amount": 60, "cycle": "monthly", "due": "2026-12-10", "balance": 2000, "apr": 28},
                 {"name": "Card B", "amount": 30, "cycle": "monthly", "due": "2026-12-12", "balance": 500, "apr": 15},
                 {"name": "Card C", "amount": 30, "cycle": "monthly", "due": "2026-12-12", "balance": 500}]
        p = json.loads(run(write(items), "--payoff", "--extra", "150", "--today", "2026-12-03"))
        self.assertLess(p["highestRate"]["interest"], p["smallestFirst"]["interest"])
        self.assertLess(p["highestRate"]["months"], p["minimumOnly"]["months"])
        self.assertEqual(p["smallestFirst"]["order"][0]["name"], "Card B")
        self.assertEqual(p["missing"], [{"name": "Card C", "needs": "apr"}])
        stuck = [{"name": "X", "amount": 10, "cycle": "monthly", "due": "2026-12-10", "balance": 5000, "apr": 30}]
        self.assertIn("balance grows", run(write(stuck), "--payoff", "--md", "--today", "2026-12-03"))

    def test_calendar_keeps_end_of_month_bills(self):
        with tempfile.TemporaryDirectory() as t:
            out = Path(t) / "b.ics"
            run(write([{"name": "Rent", "amount": 5, "cycle": "monthly", "due": "2026-12-31"}]), "--ics", out, "--today", "2026-12-03")
            self.assertIn("BYMONTHDAY=28,29,30,31;BYSETPOS=-1", out.read_text().replace("\n ", "").replace("\r", ""))


if __name__ == "__main__":
    unittest.main()
