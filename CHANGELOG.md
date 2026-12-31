# Changelog

## 1.4.0 (2026-12-31)
- **Set aside**: `--set-aside` gives the monthly amount that covers every bill that isn't monthly (insurance, taxes, yearly fees) by its date.
- **Even out paychecks**: `--smooth` names the due dates to ask to move so one paycheck doesn't carry everything. Rent, loans and taxes are never suggested.
- **Fixed**: an overdue monthly bill hid its next due date, so the 30-day total and `--balance` could say you were covered when you were one rent short (script and dashboard); `remindDays: 0` was ignored; two bills with the same name shared one record; "$45" was not read as an amount.
- Shorter instructions; 6 back-test cases in `tests/test_backtest.py`, 1 new eval.

## 1.3.0 (2026-12-24)
- **Will it last until payday?** `bills.py --balance 1200` runs the balance through every bill and payday and shows the lowest point, the day it falls short, and by how much.
- **Debt payoff order**: `--payoff --extra 200` compares paying the highest rate first, the smallest balance first, and minimums only, with months and interest for each.
- **Fixed**: calendar reminders for bills due on the 29th to 31st skipped shorter months. They now land on the last day.
- New tests, 1 new eval; README version line corrected.

## 1.2.0 (2026-12-15)
- **Document vault**: documents can carry `holder` (a family member), `keptAt` (where the original or scan is) and `dependsOn`; papers with no expiry (birth certificate, SSN card) can be saved without a date. `bills.py --vault` lists every document by person with its state and location, and asks where unplaced ones are kept.
- **Immigration timeline**: `kind: "milestone"` items (filed, approved, biometrics, interview, priority date). `bills.py --timeline [--holder NAME]` merges them with every immigration document's start-by, filed and expiry dates into one dated list with a "today" line and the next step. Upcoming milestones join reminders and the calendar file.
- **Clash warnings**: a passport expiring before a visa, I-94, H-1B, EAD or I-20 of the same person, and a dependent document (H-4 EAD) dated past the document it depends on.
- New document types `i-20` (90 days) and `advance-parole` (180 days); renewal kits in `references/documents.md`. The dashboard shows holder and location and an Immigration timeline section.
- 3 new tests, 2 new evals.

## 1.1.0 (2026-12-10)
- **Bills by paycheck**: save `settings.payday` (`{"cycle": "biweekly", "next": "2026-12-12"}`) and the overview splits the 30-day window at each payday with the cash each paycheck must cover.
- **Price-change alerts**: `--paid ID --amount X` keeps a 12-payment `history`; a payment more than 10% off the usual amount is flagged in the overview, in `--paid` output, and on the dashboard.
- **Yearly cost**: `bills.py --yearly --md` totals recurring bills per year by category.
- SKILL.md tightened; 3 new tests, 2 new evals.

## 1.0.0 (2026-12-03)
- `/bill-reminder` with a list, a photo of a bill or card, or a statement: overdue bills, everything due in the next 30 days with the cash it needs, and a start-by date for every document renewal.
- Documents with sensible renewal lead times: passport, visa stamp, I-94 / H-1B extension, EAD (no automatic extension for most renewals since Oct 2025), OPT / STEM OPT, green card, driver's license, registration, insurance, lease. Official links in `references/documents.md`.
- `scripts/bills.py`: overview, "paid" (moves a bill to its next due date), autopay roll-forward, and `--ics` calendar export with alerts for any phone calendar.
- Bills & Renewals dashboard artifact (needs-attention list, 60-day runway, mark paid, renewal filed, expiry bars), or a paste-back list on plans without artifacts.
- Daily reminders where Claude can schedule tasks; once-per-chat update check. Never pays, files or logs in for you.
