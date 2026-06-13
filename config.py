import os
import certifi
from dotenv import load_dotenv

load_dotenv()

# Fix macOS Python SSL cert verification
os.environ.setdefault("SSL_CERT_FILE", certifi.where())

# Huckleberry credentials
HUCKLEBERRY_EMAIL = os.environ["HUCKLEBERRY_EMAIL"]
HUCKLEBERRY_PASSWORD = os.environ["HUCKLEBERRY_PASSWORD"]
CHILD_UID = os.environ.get("HUCKLEBERRY_CHILD_UID") or None
CHILD_NAME = os.environ.get("CHILD_NAME", "Baby")  # used in summary subject + care guide
TIMEZONE = os.environ.get("TIMEZONE", "America/Denver")  # default Mountain Time

# Email (SMTP — outbound summary)
GMAIL_SENDER = os.environ["GMAIL_SENDER"]
GMAIL_APP_PASSWORD = os.environ["GMAIL_APP_PASSWORD"]
SUMMARY_RECIPIENT = os.environ["SUMMARY_RECIPIENT"]  # primary recipient of the morning summary

# IMAP — inbound notes reader (same Gmail account / app password as above)
IMAP_HOST = "imap.gmail.com"
IMAP_PORT = 993
NOTES_SUBJECT_PREFIX = os.environ.get("NOTES_SUBJECT_PREFIX", "huckle:")

# Grandparent routing — populate GRANDPARENT_EMAILS before shipping to grandparents
GRANDPARENT_EMAILS: list[str] = []
GRANDPARENT_DAYS: list[int] = [1, 3]  # Tuesday=1, Thursday=3 (datetime.weekday(), Monday=0)

# Rules
POOP_ALERT_DAYS = 3
POOP_LOOKBACK_DAYS = 14  # How far back to search for last poo
