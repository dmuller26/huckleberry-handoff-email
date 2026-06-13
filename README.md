# huckleberry-handoff-email

A small Python automation that turns the [Huckleberry](https://huckleberrycare.com/) baby-tracking app into a **morning handoff email** — so whoever is on duty (a partner, grandparents, a nanny) starts the day with a clear snapshot of how the night went, without anyone having to open the app.

It runs unattended at 8:00 AM local time via a macOS `launchd` agent and emails a digest built from my own Huckleberry data.

> **Companion project:** [`huckleberry-care-guide`](https://github.com/dmuller26/huckleberry-care-guide) — turns 60 days of the same tracking data into a one-page caregiver onboarding brief.

## Why I built this

I'm a daily Huckleberry user and a parent juggling care across a partner, grandparents, and a nanny. Tracking the baby is solved — but the **handoff** isn't. Whoever takes over needs the *state* (did he sleep, when's the next bottle due, how long since the last poo), and getting that means someone opening the app and interpreting raw logs. So the data exists; the *moment of use* is unserved.

This is my attempt at that missing layer: a scheduled, plain-language summary delivered to whoever is on duty — not the tracker, the *reader*. The conditional poop alert is an example of the app doing the interpretation a tired parent shouldn't have to ("it's been 3 days, here's what to try").

It's built on an unofficial community API client (see [Disclaimer](#disclaimer)) because there's no public API — but the point isn't the access, it's the workflow. I'd love to see Huckleberry build the real version.

## What it does

Each morning it assembles and sends:

- **Wake-Up** — when the baby woke and how long they slept overnight
- **Morning Bottle** — most recent bottle since midnight (type, amount, time)
- **Last Diaper** — most recent change since midnight
- **Solids** — any solid foods logged since midnight
- **Poop Alert** *(conditional)* — fires only if 3+ days have passed with no poo logged, and suggests fiber-rich foods

It also includes an **inbound notes** feature: anyone can email the tracking inbox with `huckle:` in the subject line, and that note is surfaced at the top of the next morning's summary (see [CONTEXT.md](CONTEXT.md) for the design rationale).

## How it's built

| File | Responsibility |
|---|---|
| `huckleberry.py` | Firebase auth + async data fetch (`asyncio.gather` for parallel queries) |
| `rules.py` | Pure formatting + the conditional poop-alert logic |
| `daily_summary.py` | Orchestrator — assembles sections, resolves recipients, sends |
| `email_sender.py` | Gmail SMTP delivery |
| `email_notes.py` | Gmail IMAP reader for the inbound-notes feature |
| `config.py` | All settings, loaded from environment |
| `scheduler.py` | Long-running scheduler (alternative to `launchd`) |

A few things worth noting:

- **Concurrency** — the Huckleberry fetch and the IMAP notes read run concurrently (`asyncio.gather` + `asyncio.to_thread`), so the notes feature adds no wall-clock latency.
- **Fail-soft notes** — any IMAP error returns an empty list and the summary still sends; the feature is strictly additive.
- **No hardcoded secrets or personal data** — everything sensitive comes from a `.env` file; child name, timezone, and recipients are all configurable.

## Example output

[`examples/sample_handoff_email.txt`](examples/sample_handoff_email.txt) is a concrete, synthetic-data sample of the morning email — including the inbound-note section and a conditional poop alert. It uses fabricated data for a hypothetical child; real runs read live Huckleberry history.

## Setup

### Prerequisites

- **Python 3.10+** (or 3.14+ if you install the Huckleberry client via `pip` — see step 2)
- A **Huckleberry account** with at least one child profile and some logged data
- A **Gmail account** for delivery (see [Email delivery](#email-delivery-gmail-app-password) below)

### Steps

1. **Clone and install dependencies**
   ```bash
   git clone https://github.com/dmuller26/huckleberry-handoff-email.git
   cd huckleberry-handoff-email
   pip install -r requirements.txt
   ```

2. **Install the Huckleberry client.** This project reads data through [`huckleberry-api`](https://github.com/Woyken/py-huckleberry-api), an unofficial community client (see [Disclaimer](#disclaimer)). Pick one:
   - **Simplest** — `pip install huckleberry-api` *(requires Python 3.14+)*. The code finds it automatically; leave `HUCKLEBERRY_API_PATH` unset.
   - **Any Python / pinned version** — clone the client, then set `HUCKLEBERRY_API_PATH` in your `.env` to the absolute path of its `src/` directory:
     ```bash
     git clone https://github.com/Woyken/py-huckleberry-api.git
     # then in .env:  HUCKLEBERRY_API_PATH=/abs/path/to/py-huckleberry-api/src
     ```

3. **Configure** — `cp .env.example .env`, then fill in every value (each is documented inline in the file). The Gmail values are explained in [Email delivery](#email-delivery-gmail-app-password). `HUCKLEBERRY_CHILD_UID` is optional — it's auto-detected if your account has a single child.

4. **Send a test** — `python daily_summary.py` builds and sends one summary immediately. Use this to confirm credentials before scheduling.

5. **Schedule the daily send** — either:
   - run `python scheduler.py` as a persistent process (fires at 08:00 local time), or
   - point a macOS `launchd` agent (or cron) at `python /abs/path/to/daily_summary.py` for an 08:00 daily run. `launchd` is more robust across reboots.

### Email delivery (Gmail App Password)

The summary is sent over Gmail, and the inbound-notes feature reads from that **same** Gmail account. Both use a Gmail **App Password** — not your normal account password. Gmail rejects your login password for SMTP/IMAP, so this is required.

1. **Enable 2-Step Verification** on the Google account ([myaccount.google.com/security](https://myaccount.google.com/security)). App Passwords are only available once 2SV is on.
2. **Generate an App Password** at [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords). Pick "Mail" (or "Other"), name it e.g. `huckleberry-handoff-email`, and copy the 16-character code.
3. **Put it in `.env`:**
   - `GMAIL_SENDER` — the Gmail address that sends the summary *and* whose inbox is read for notes
   - `GMAIL_APP_PASSWORD` — the 16-character App Password (paste it without spaces)
   - `SUMMARY_RECIPIENT` — where the morning summary is delivered (can be the same address)

**How it's wired in code:**

| Direction | File | Server | Auth |
|---|---|---|---|
| Outbound summary | `email_sender.py` | `smtp.gmail.com:465` (SSL) | `GMAIL_SENDER` + `GMAIL_APP_PASSWORD` |
| Inbound `huckle:` notes | `email_notes.py` | `imap.gmail.com:993` (SSL) | same `GMAIL_SENDER` + `GMAIL_APP_PASSWORD` |

**Security notes:**
- An App Password grants full send/read access to that mailbox — so use a dedicated Gmail account if you'd rather not expose your primary inbox to the notes reader (which marks matched `huckle:` emails as read).
- The password lives only in `.env`, which is git-ignored — it never enters the repo.
- You can revoke it anytime from the same App Passwords page without changing your account password.

## Notes

- Times render in the timezone set by `TIMEZONE` (default `America/Denver`).
- `.env`, `data/`, and `*.log` are git-ignored — no credentials or tracked-child data live in this repo.

## Disclaimer

This is a **personal, non-commercial automation** for accessing my own family's data in my own Huckleberry account. It relies on [`huckleberry-api`](https://github.com/Woyken/py-huckleberry-api), an unofficial, reverse-engineered client that is **not affiliated with, endorsed by, or connected to Huckleberry Labs Inc.** Use it at your own risk and in accordance with Huckleberry's Terms of Service.
