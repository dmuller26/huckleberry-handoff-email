"""Gmail SMTP email delivery."""

import smtplib
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from zoneinfo import ZoneInfo

import config


def send_daily_summary(sections: list[tuple[str, str]], recipients: list[str]) -> None:
    """Send the morning handoff summary email.

    Args:
        sections: List of (label, content) tuples. Each renders as a labeled block.
        recipients: List of recipient email addresses.
    """
    tz = ZoneInfo(config.TIMEZONE)
    today = datetime.now(tz).strftime("%A, %B %-d")
    subject = f"{config.CHILD_NAME} Morning Handoff — {today}"

    body_parts = []
    for label, content in sections:
        body_parts.append(f"{label.upper()}\n{content}")
    body = "\n\n---\n\n".join(body_parts) + "\n"

    msg = MIMEMultipart()
    msg["Subject"] = subject
    msg["From"] = config.GMAIL_SENDER
    msg["To"] = ", ".join(recipients)
    msg.attach(MIMEText(body, "plain"))

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as smtp:
        smtp.login(config.GMAIL_SENDER, config.GMAIL_APP_PASSWORD)
        smtp.sendmail(config.GMAIL_SENDER, recipients, msg.as_string())

    print(f"Morning handoff summary sent to: {', '.join(recipients)}")
