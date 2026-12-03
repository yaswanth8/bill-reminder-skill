# Daily reminders

One recurring job checks the whole list. Set it up once, after the list is saved, and reuse it. On plans without scheduled tasks, the calendar file (`scripts/bills.py --ics`) is the reminder instead.

## The job prompt

Whatever the scheduler, the scheduled prompt is the same, with the dashboard link filled in:

```
Run my bill check: use the bill-reminder skill on my Bills & Renewals dashboard
(<dashboard URL>). Roll autopay bills forward and save them, then tell me about
anything overdue, anything due in the next few days, and any document I need to
start renewing. This is an unattended run: do not pay, file or change anything
except saving the rolled-forward dates; only remind me.
```

The "unattended" line matters: nobody is there to say yes, so the run only reminds.

## Pick a scheduler

Use the first one this session has. Look for the tools with ToolSearch before deciding one is missing.

| Environment | Tool | Notes |
|---|---|---|
| Claude Code on the web / cloud sessions | `create_trigger` (claude-code-remote) | A cron routine. Each run is a fresh session, so the prompt must carry the dashboard URL. |
| Claude Code CLI or desktop with scheduled tasks | `CronCreate`, or the app's scheduled tasks | Runs while the app or machine is on. |
| Claude.ai / Cowork with scheduled tasks | the scheduled-task tool or the Schedule button | Same prompt. |
| None of these | The calendar file | Offer `bills.ics`; otherwise suggest saying "check my bills" each week. |

## Frequency

Daily in the morning: `17 8 * * *` (8:17 AM in the user's time zone; pick a minute other than :00 so runs don't all start at once). Weekly (`17 8 * * 1`) is fine for a Monday summary; then run the script with `--days 10` and treat anything due before next Monday as "due soon". Tell the user the schedule in their own time zone ("daily at 8:17 AM"). If the time zone is unknown and the scheduler needs one, use UTC and say so.

Before creating a job, list existing ones (`list_triggers`, `CronList`) and reuse any that already runs the bill check. When the list is empty, offer to delete the job.
