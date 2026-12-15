# Documents and renewals

Read this before answering any "when do I renew X" question. Give the user a start-by date, one sentence on why, and the official link. Rules change; when a decision is costly (a filing, a trip), tell them to check the official page or their attorney / DSO / HR, and never present this as legal advice. Don't quote processing times from memory: link the official processing-times page.

Last reviewed: 2026-12-15.

## Lead times used by the script

| Type (`docType`) | Start this early | Why |
|---|---|---|
| `passport` | 270 days (9 months) | The State Department suggests renewing about 9 months before expiry. Many countries refuse entry with less than 6 months left, and some airlines check. |
| `visa` (the stamp) | 90 days | Only needed to travel and re-enter. An expired stamp alone does not end status inside the US. Appointment waits vary a lot by consulate. |
| `i-94`, `h1b`, `status` | 180 days | Your I-94 date is what limits your stay. An H-1B extension or change of status can be filed up to 6 months before. |
| `ead` | 180 days | Renewals can be filed up to 180 days before expiry. Since Oct 30, 2025 most categories (c)(9) adjustment, (c)(26) H-4, (c)(8) asylum, (a)(3)/(a)(5), TPS no longer get the automatic extension, so if the new card isn't approved in time there is a work gap. File as early as allowed. |
| `opt` / `stem-opt` | 90 days | A STEM OPT extension can be filed up to 90 days before the OPT EAD ends, and must be filed before it ends. Needs a new I-20 from the DSO first. |
| `green-card` | 180 days | File Form I-90 within 6 months of the expiry date. The receipt notice extends the card as proof of status. (Conditional 2-year cards use I-751 or I-829 in the 90 days before expiry instead: set `leadDays: 90`.) |
| `drivers-license`, `state-id` | 60 days | States let you renew a few months ahead; a REAL ID or a license tied to an immigration document may need an in-person visit and the new document first. |
| `lease` | 90 days | Most leases need 30 to 60 days' notice to leave or renew; check the lease. |
| `i-20` | 90 days | The program end date. An extension, OPT application or transfer goes through the DSO before it. |
| `advance-parole` | 180 days | Travel document while a green card is pending; renewals take months. |
| `vehicle-registration`, `insurance`, `professional-license`, `other` | 30 days | Enough to compare and pay without a late fee. |

When the user's situation differs (a lease that needs 60 days' notice, a trip coming up), set `leadDays` on that item rather than changing the defaults.

## Official pages to link

- Passport renewal and processing times: https://travel.state.gov/content/travel/en/passports/have-passport/renew.html and https://travel.state.gov/content/travel/en/passports/how-apply/processing-times.html
- Visa appointment wait times: https://travel.state.gov/content/travel/en/us-visas/visa-information-resources/global-visa-wait-times.html
- I-94 lookup (the real end date of a stay): https://i94.cbp.dhs.gov/
- EAD (Form I-765): https://www.uscis.gov/i-765
- STEM OPT: https://www.uscis.gov/working-in-the-united-states/students-and-exchange-visitors/optional-practical-training-extension-for-stem-students-stem-opt
- Green card renewal (Form I-90): https://www.uscis.gov/i-90
- USCIS processing times: https://egov.uscis.gov/processing-times/
- USCIS case status: https://egov.uscis.gov/

## How to talk about it

- Lead with the date: "Start your EAD renewal by Oct 22 (180 days before it expires on Apr 20)."
- If the start-by date has passed: "You're inside the window, so file now."
- If it is already expired: say so plainly, and that what happens next depends on their status; point them to their attorney, DSO or HR. Don't speculate about their case.
- If the renewal is filed and pending with a month or less left, warn about a possible gap (work, driving, travel) and suggest checking the case status and talking to HR early.
- Never ask for or store a passport number, A-number, receipt number or SEVIS ID. "Last 4" is the most to keep, and only if they offer it.

## Document vault

The vault answers "what do we have, whose is it, where is it, and when does it run out". On a document item:
- `holder`: whose it is (leave out for the user). Family members each get their own passport, visa, I-94 and EAD items.
- `keptAt`: where the original or scan lives ("home safe", "Drive / Immigration / I-797.pdf"). Ask once for documents missing it; `--vault` lists them.
- No `due` for papers that never expire (birth or marriage certificate, SSN card, degree): vault only, no reminders.
- Never store the document number itself, a scan's contents, or a photo of it in the dashboard.

`bills.py items.json --vault --md` lists everything by person with state and location, and warns about clashes (below).

**Renewal kit** (say this when a renewal starts, as a short checklist; the official page has the full list):
- Passport (US): DS-82 if eligible by mail, current passport, photo, fee. Other countries: their consulate's page.
- EAD: I-765, copy of the current EAD, two photos, the basis document (I-797 for the H-1B spouse, I-485 receipt, ...), fee.
- H-1B extension: employer files; gather passport, latest I-94, pay stubs, current I-797.
- Green card I-90: current card, ID, fee; online filing is fastest.
- Driver's license tied to status: the new EAD, I-797 or I-94 first, then the DMV.

## Immigration timeline

A milestone is a dated step that isn't a document expiry: `{"kind": "milestone", "name": "I-140 approved", "due": "2026-03-02", "status": "done", "holder": "Priya", "notes": "priority date 2024-05-10"}`. Log filings, approvals, biometrics and interview appointments, priority dates, H-1B registration, OPT start, travel dates. Upcoming milestones join reminders and the calendar file.

`bills.py items.json --timeline [--holder NAME] --md` merges milestones with every immigration document's start-by, filed and expiry dates into one dated list with a "today" line, the next step, and clash warnings:
- **Passport first**: a passport that expires before a visa, I-94, H-1B, EAD or I-20 for the same person. The I-94 can be limited to the passport's validity, and nobody can travel on it: renew the passport before the other filing.
- **Dependents**: set `dependsOn` to the principal's document id (H-4 or H-4 EAD on an H-1B, L-2 on L-1). If the dependent's date is later, it still ends with the principal's: plan both renewals together.

Use the same lead times; a milestone has none. Don't predict USCIS outcomes or processing times; link https://egov.uscis.gov/processing-times/ and case status. Common dated steps to ask about: H-1B registration (usually March; https://www.uscis.gov/h-1b), cap-gap for F-1 students with a pending H-1B (extends status and work authorization to April 1 of the fiscal year), STEM OPT filing window (90 days before OPT ends), the visa bulletin each month for priority dates (https://travel.state.gov/content/travel/en/legal/visa-law0/visa-bulletin.html).
