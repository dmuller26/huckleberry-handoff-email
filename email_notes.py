"""Gmail IMAP email notes reader.

Searches the inbox for emails received since midnight today (local time) whose
subject contains the configured notes prefix (default: "huckle:"), extracts the
sender and plain-text body, marks them as read, and returns a list of
NoteEntry objects ready to be included in the morning handoff summary.

Usage:
    from email_notes import fetch_email_notes
    notes = fetch_email_notes()
"""

import email
import email.message
import imaplib
from dataclasses import dataclass
from datetime import datetime
from email.header import decode_header
from email.utils import parseaddr, parsedate_to_datetime
from zoneinfo import ZoneInfo

import config


@dataclass
class NoteEntry:
    """A single note extracted from an inbound email."""
    sender_name: str
    sender_email: str
    body: str


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _decode_header_value(value: str) -> str:
    """Decode an RFC-2047-encoded email header into a plain string."""
    parts = decode_header(value or "")
    result = []
    for part, charset in parts:
        if isinstance(part, bytes):
            result.append(part.decode(charset or "utf-8", errors="replace"))
        else:
            result.append(part)
    return "".join(result)


def _extract_plain_text(msg: email.message.Message) -> str:
    """Return the plain-text body of a (possibly multipart) email message."""
    if msg.is_multipart():
        for part in msg.walk():
            if (
                part.get_content_type() == "text/plain"
                and part.get("Content-Disposition") is None
            ):
                payload = part.get_payload(decode=True)
                charset = part.get_content_charset() or "utf-8"
                return payload.decode(charset, errors="replace").strip()
    else:
        if msg.get_content_type() == "text/plain":
            payload = msg.get_payload(decode=True)
            charset = msg.get_content_charset() or "utf-8"
            return payload.decode(charset, errors="replace").strip()
    return ""


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def fetch_email_notes() -> list[NoteEntry]:
    """Connect to Gmail IMAP and return notes received since midnight today.

    Looks for emails whose subject contains ``config.NOTES_SUBJECT_PREFIX``
    (case-insensitive) and that arrived on or after midnight of the current
    day in the configured timezone. Each matching message is marked as read
    after it is processed.

    Using midnight (rather than a rolling 24-hour window) ensures that notes
    from the previous day's summary run are never re-included, regardless of
    what time the script actually executes.

    Returns an empty list — without raising — if the IMAP connection fails
    or no matching emails are found, so the daily summary can still send.
    """
    try:
        tz = ZoneInfo(config.TIMEZONE)
        now = datetime.now(tz)
        # Midnight of today in local time — the hard cutoff for inclusion
        midnight_today = now.replace(hour=0, minute=0, second=0, microsecond=0)
        cutoff_ts = midnight_today.timestamp()

        mail = imaplib.IMAP4_SSL(config.IMAP_HOST, config.IMAP_PORT)
        mail.login(config.GMAIL_SENDER, config.GMAIL_APP_PASSWORD)
        mail.select("INBOX")

        # IMAP SINCE is date-granular (no time component) and matches messages
        # whose internal date is >= the given date. Using today's date means
        # the server pre-filters to today's messages; the Python timestamp
        # check below enforces the exact midnight boundary.
        since_date = now.strftime("%d-%b-%Y")
        prefix = config.NOTES_SUBJECT_PREFIX  # e.g. "huckle:"

        status, data = mail.search(None, f'(SINCE "{since_date}" SUBJECT "{prefix}")')

        if status != "OK" or not data or not data[0]:
            mail.logout()
            return []

        message_ids = data[0].split()
        notes: list[NoteEntry] = []

        for msg_id in message_ids:
            status, msg_data = mail.fetch(msg_id, "(RFC822)")
            if status != "OK" or not msg_data or not msg_data[0]:
                continue

            raw = msg_data[0][1]
            msg = email.message_from_bytes(raw)

            # --- Time filter: must have arrived since midnight today (local) ----
            date_str = msg.get("Date", "")
            try:
                msg_dt = parsedate_to_datetime(date_str)
                if msg_dt.timestamp() < cutoff_ts:
                    continue
            except Exception:
                # Can't parse date — include it rather than silently dropping it
                pass

            # --- Subject filter: double-check case-insensitively ----------------
            subject = _decode_header_value(msg.get("Subject", ""))
            if prefix.lower() not in subject.lower():
                continue

            # --- Sender ----------------------------------------------------------
            raw_from = _decode_header_value(msg.get("From", ""))
            sender_name, sender_email = parseaddr(raw_from)

            # --- Body ------------------------------------------------------------
            body = _extract_plain_text(msg)
            if not body:
                body = "(no message body)"

            notes.append(NoteEntry(
                sender_name=sender_name or sender_email,
                sender_email=sender_email,
                body=body,
            ))

            # Mark as read so we don't pick it up again tomorrow
            mail.store(msg_id, "+FLAGS", "\\Seen")
            print(f"[email_notes] Processed note from {sender_email}: {subject!r}")

        mail.logout()
        print(f"[email_notes] Found {len(notes)} note(s).")
        return notes

    except Exception as exc:
        print(f"[email_notes] Warning: could not fetch email notes: {exc}")
        return []


def format_notes_section(notes: list[NoteEntry]) -> str:
    """Render a list of NoteEntry objects into a plain-text block for the summary."""
    lines = []
    for note in notes:
        display = note.sender_name if note.sender_name else note.sender_email
        lines.append(f"From {display} <{note.sender_email}>:")
        # Indent body lines for readability
        for body_line in note.body.splitlines():
            lines.append(f"  {body_line}")
        lines.append("")  # blank line between notes
    return "\n".join(lines).rstrip()
