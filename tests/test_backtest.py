"""Back-test: everyday cases the 1.3.0 release got wrong, plus the commands added in 1.4.0."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(os.environ.get("SKILL_ROOT") or Path(__file__).resolve().parent.parent)
SCRIPTS = ROOT / "bill-reminder" / "scripts"


def run(script, *args, stdin=None, **files):
    """Run a script in a fresh folder holding `files` (name__ext=content); return its text."""
    with tempfile.TemporaryDirectory() as d:
        for name, content in files.items():
            text = content if isinstance(content, str) else json.dumps(content)
            (Path(d) / name.replace("__", ".")).write_text(text)
        r = subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)], cwd=d, input=stdin,
                           capture_output=True, text=True)
        out = r.stdout + "".join(p.read_text() for p in Path(d).glob("*.ics"))
        return out if r.returncode in (0, 1) and out else out + r.stderr


def data(*args, **kw):
    return json.loads(run(*args, **kw))


RENT = {"id": "rent", "name": "Rent", "amount": 1000, "cycle": "monthly", "due": "2026-12-01", "currency": "USD"}


class Fixes(unittest.TestCase):
    def test_a_late_bill_does_not_hide_the_next_one(self):
        out = run("bills.py", "b.json", "--today", "2026-12-28", "--md", b__json={"items": [RENT]})
        self.assertIn("2027-01-01", out)
        self.assertIn("2,000.00", out)

    def test_balance_counts_the_late_bill_and_the_next_one(self):
        out = run("bills.py", "b.json", "--today", "2026-12-28", "--balance", 1500, "--md", b__json={"items": [RENT]})
        self.assertIn("Short on 2027-01-01", out)

    def test_same_name_bills_keep_separate_records(self):
        r = data("bills.py", "b.json", "--today", "2026-12-28", b__json=[
            {"name": "Visa", "amount": 10, "due": "2026-12-30"}, {"name": "Visa", "amount": "$20", "due": "2026-12-31"}])
        self.assertEqual([i["id"] for i in r["items"]], ["visa", "visa-2"])
        self.assertEqual(r["cash"]["USD"]["total"] if "USD" in r["cash"] else list(r["cash"].values())[0]["total"], 30)

    def test_remind_days_zero_means_only_on_the_day(self):
        r = data("bills.py", "b.json", "--today", "2026-12-28", b__json={
            "items": [{"id": "x", "name": "X", "amount": 10, "cycle": "once", "due": "2026-12-30"}], "settings": {"remindDays": 0}})
        self.assertEqual(r["remind"], [])


class Features(unittest.TestCase):
    ITEMS = [dict(RENT, due="2027-01-01"),
             {"id": "ins", "name": "Car insurance", "amount": 600, "cycle": "every 6 months", "due": "2027-04-01", "currency": "USD"},
             {"id": "card", "name": "Visa", "amount": 400, "cycle": "monthly", "due": "2027-01-03", "currency": "USD"}]

    def test_set_aside_names_the_big_bill(self):
        out = run("bills.py", "b.json", "--set-aside", "--today", "2026-12-28", "--md", b__json={"items": self.ITEMS})
        self.assertIn("Car insurance", out)
        self.assertNotIn("Rent", out)

    def test_smooth_needs_a_payday_and_then_suggests_a_move(self):
        s = {"payday": {"cycle": "biweekly", "next": "2027-01-01", "amount": 2000}}
        out = run("bills.py", "b.json", "--smooth", "--today", "2026-12-28", "--md", b__json={"items": self.ITEMS, "settings": s})
        self.assertIn("Visa", out)


if __name__ == "__main__":
    unittest.main()
