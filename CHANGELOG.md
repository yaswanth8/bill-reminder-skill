# Changelog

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
