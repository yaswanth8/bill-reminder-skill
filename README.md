# Bill Reminder: a Claude skill

Version 1.4.0 · [Changelog](CHANGELOG.md) · [Download](https://github.com/yaswanth8/bill-reminder-skill/raw/main/dist/bill-reminder.zip)

Tell Claude your bills and the documents that expire, and it keeps track of every date: what's overdue, what's due this week, how much cash you need before the 1st, and when to start renewing your passport, visa, EAD, green card or driver's license.

```
/bill-reminder rent 1850 on the 1st, electric ~90 on the 15th, car insurance 612 every 6 months next dec 20 autopay
/bill-reminder my EAD expires april 20 2027 and my passport june 2029
what's due this week?
paid rent
when should I renew my passport if I'm traveling in May?
```

## What you get

```
Overdue: Rent $1,850, due Dec 1 (2 days late).

Due in the next 30 days ($2,507 including rent, plus electric which varies)
| Date   | Bill          | Amount  |                     |
|--------|---------------|---------|---------------------|
| Dec 10 | Phone         | $45.00  | in 7 days, autopay  |
| Dec 15 | Electric      | varies  | in 12 days          |
| Dec 20 | Car insurance | $612.00 | in 17 days, autopay |

Documents
- EAD expires Apr 20, 2027. Start the renewal now: you can file up to 180 days before,
  and most renewals no longer get an automatic extension.
- Lease ends Mar 15, 2027. Decide by Dec 15 (most leases need 30 to 60 days' notice).
```

- **Big bills, spread out.** What to save each month so car insurance or taxes never surprise you.
- **Even paychecks.** Which due dates to ask to move so one paycheck isn't carrying everything.
- **Will my balance last?** "I have $1,200 until payday" gets a yes or no, the lowest point, and which bill would fall short.
- **Which debt first?** Compares highest-rate-first with smallest-first, with the months and interest each one takes.
- **Bills and documents in one list.** Rent, utilities, credit cards, loans, insurance, taxes, plus passports, visas, I-94, EAD, OPT / STEM OPT, green cards, licenses, registrations and leases.
- **Overdue first.** A bill past its date stays overdue until you say it's paid; autopay bills move forward on their own.
- **Cash needed.** One figure for everything due in the next 30 days, with bills like electric marked "varies" instead of guessed.
- **Bills by paycheck.** Tell it when you get paid and it splits what's due by paycheck, so you know what each one has to cover.
- **Price-change alerts.** Say what you paid and it keeps a short history; a bill that jumps more than 10% over its usual amount gets flagged.
- **Yearly cost.** One line with what your recurring bills cost per year, by category.
- **When to start each renewal.** Each document type has a sensible lead time (passport 9 months, EAD and green card 6 months, OPT 90 days, license 60 days...) with the official page to check. You can change any of them.
- **Document vault for the family.** Each person's passport, visa, EAD, license and insurance, with where the original is kept. Birth certificates and other papers that never expire can go in too.
- **Immigration timeline.** Log filings, approvals, biometrics and priority dates; get one dated list with the next step, and warnings when a passport runs out before a visa or I-94, or an H-4 EAD would outlive the H-1B it depends on.
- **A private dashboard.** On plans with artifacts, everything lives on a **Bills & Renewals** dashboard: a needs-attention list, a 60-day runway, Mark paid, Renewal filed, and an expiry bar per document.
- **Calendar reminders on any plan.** Claude can make a `.ics` file: every bill becomes a repeating event with an alert, every document gets a "start renewing" and an "expires" event. Import it into Apple, Google or Outlook calendar.
- **Daily checks** where Claude can schedule tasks. Otherwise, just say "check my bills".
- **Safe by design.** It never pays, submits a form or logs into anything, and never asks for card, account, passport or case numbers.

Works on every Claude plan, Free included. Different currencies are totalled separately, never converted. Renewal lead times are planning help, not legal advice.

## Install

- **Claude.ai, any plan including Free**:
  1. Download [`dist/bill-reminder.zip`](dist/bill-reminder.zip).
  2. In Settings → Capabilities, turn on **Code execution and file creation** (called **Create and edit files** in newer layouts).
  3. Upload the zip in **Customize → Skills**.
- **Claude Code**: copy the `bill-reminder/` folder into `~/.claude/skills/`.

## Inside

```
bill-reminder/
├── SKILL.md                    the workflow: reading bills, the overview, keeping it, checking
├── assets/bills.html           the dashboard (an artifact with a small database)
├── scripts/bills.py            overdue, due soon, cash needed, renewal dates, "paid", calendar export
├── scripts/check_update.py     tells you when a newer version is on GitHub
├── VERSION                     the installed version
└── references/
    ├── documents.md            renewal lead times and official links; loaded for renewal questions
    └── scheduling.md           daily reminders; loaded only when scheduling
```

The scripts use only the Python standard library and read only the files you give them.

## Privacy

Your list stays in your own chat or your own private dashboard. Bills and cards are read for names, dates and amounts; card, account and document numbers are dropped. The once-per-chat update check reads this repo's `bill-reminder/VERSION` file (a few bytes) and sends nothing.

## Development

```
python3 -m unittest discover -s tests -v   # script tests
python3 tools/build.py                     # rebuild dist/ after any change
python3 tools/build.py --check             # CI: VERSION, SKILL.md and CHANGELOG agree, dist matches source
```

Release: bump `bill-reminder/VERSION`, the `Version:` line in `SKILL.md` and this README, add a CHANGELOG entry, run `tools/build.py`, commit, and tag `vX.Y.Z`. `evals/evals.json` holds the test prompts used to check the skill against plain Claude.

MIT licensed.
