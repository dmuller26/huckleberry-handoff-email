# huckleberry-companion

## What this project does

**huckleberry-companion** is a Python automation tool that runs every morning at 8:00 AM Mountain Time and sends a "handoff summary" email to a primary recipient (and optionally the grandparents on their care days). The summary pulls data from the Huckleberry baby tracking app and presents a snapshot of the baby's overnight and early-morning status:

- **Wake-Up** — when the baby woke up and how long they slept
- **Morning Bottle** — most recent bottle feed since midnight
- **Last Diaper** — most recent diaper change since midnight
- **Solids** — any solid food logged since midnight
- **Poop Alert** (conditional) — fires if no poop has been logged in 3+ days, with fiber food suggestions

Data is fetched from Firebase via the `huckleberry-api` library (a local checkout pointed to by the `HUCKLEBERRY_API_PATH` environment variable). The summary is delivered over Gmail SMTP using an App Password. A macOS launchd agent runs `scheduler.py` as a persistent background process.

### File overview

| File | Purpose |
|---|---|
| `huckleberry.py` | Firebase auth + async data fetching |
| `rules.py` | Formatting logic and poop-alert check |
| `daily_summary.py` | Orchestrator — assembles and sends the email |
| `email_sender.py` | Gmail SMTP delivery |
| `email_notes.py` | Gmail IMAP notes reader (see below) |
| `config.py` | All settings; reads from `.env` |
| `scheduler.py` | Runs `daily_summary.py` at 8:00 AM MT daily |
| `launchd.log` | Log output from the macOS launchd agent |

---

## The Notes feature

### How it works

Anyone can send a note that will appear in the next morning's summary by emailing the configured Gmail inbox with a subject line that contains `huckle:` (case-insensitive). For example:

> **Subject:** `huckle: heads up for today`
> **Body:** Baby was fussy all night — may be teething.

At 8:00 AM, before the summary is sent, `email_notes.py` connects to the configured Gmail inbox via **IMAP** and searches for emails received in the **last 24 hours** whose subject contains `huckle:`. Each matching email's sender name and body text are extracted, and a **Notes** section is prepended to the summary email (above the baby data sections) so it's the first thing recipients read.

After processing, each note email is marked as **read** so it won't be picked up again.

If no notes are found, or if the IMAP connection fails for any reason, the summary sends normally without the Notes section — the feature is fully non-breaking.

### Subject prefix

The prefix `huckle:` is the default and is configured in `config.py` as `NOTES_SUBJECT_PREFIX`. It can be overridden by setting `NOTES_SUBJECT_PREFIX` in the `.env` file. The colon is part of the prefix by convention (making it visually distinct in a subject line) but any string works.

### Why IMAP / why email

A few alternatives were considered:

- **SMS / text parsing** — would require a Twilio number or similar; adds cost and a new dependency.
- **Shared notes app (e.g. Apple Notes, Notion)** — requires everyone to have the app and an account. Grandparents may not.
- **Slack or a group chat bot** — overkill; not everyone is on Slack.
- **Email** — everyone already has it, no new accounts needed, works on any device. The subject-line convention (`huckle:`) is easy to remember and the IMAP + app-password approach reuses credentials already in the project.

### Implementation details

- Uses Python's built-in `imaplib` and `email` modules — no extra dependencies.
- Connects to `imap.gmail.com:993` (IMAP over SSL) using the same Gmail app password used for SMTP outbound.
- IMAP `SEARCH SINCE <date> SUBJECT "<prefix>"` narrows the fetch server-side using today's date. A Python timestamp check then enforces the precise cutoff: only emails received at or after **midnight of the current day** (Mountain Time) are included. This intentionally avoids a rolling 24-hour window, which could re-surface notes from yesterday morning if the script ever ran late or twice.
- Multipart emails are handled; only the `text/plain` part is extracted.
- Encoded headers (RFC 2047) are decoded correctly.
- All IMAP errors are caught and logged; the function returns `[]` on any failure.
- `fetch_email_notes()` is run concurrently with `get_morning_data()` via `asyncio.gather` + `asyncio.to_thread`, so it adds no wall-clock latency to the summary.

---

## Open questions / next steps

- **Grandparent email addresses** — `GRANDPARENT_EMAILS` in `config.py` is currently empty. Populate before the grandparents start using the summary. The days they receive it (`GRANDPARENT_DAYS`) are set to Tuesday and Thursday (weekday indices 1 and 3).
- **Notes from grandparents** — They can send notes too, as long as they email the configured inbox with the right subject prefix. Consider sharing the subject convention with them.
- **Note attribution in the summary** — Currently the sender's display name and email are both shown. If grandparents use the feature, consider simplifying to just the first name.
- **IMAP "only unread" option** — Currently we search all mail since yesterday and mark matches as read. An alternative is to add `UNSEEN` to the IMAP search criteria so already-read emails are skipped at the server level. This would be a minor efficiency improvement.
- **Error alerting** — IMAP failures are currently logged to stdout/launchd.log but not emailed. A future improvement could send a brief alert if the notes reader fails repeatedly.
- **launchd plist** — The launchd agent config isn't tracked in this repo. Consider adding it for reproducibility.
