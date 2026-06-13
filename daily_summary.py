"""Orchestrates all daily checks and sends the morning handoff summary."""

import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo

import config
from email_notes import fetch_email_notes, format_notes_section
from email_sender import send_daily_summary
from huckleberry import get_morning_data
from rules import (
    format_wake_section,
    format_bottle_section,
    format_diaper_section,
    format_solids_section,
    check_poop_alert,
)


async def run() -> None:
    tz = ZoneInfo(config.TIMEZONE)

    # Fetch baby data and email notes concurrently
    data, notes = await asyncio.gather(
        get_morning_data(),
        asyncio.to_thread(fetch_email_notes),
    )

    sections: list[tuple[str, str]] = []

    # Notes go first — near the top of the email — so they're seen immediately
    if notes:
        sections.append(("Notes", format_notes_section(notes)))

    # Always-present baby data sections
    sections += [
        ("Wake-Up", format_wake_section(data.wake_time, tz)),
        ("Morning Bottle", format_bottle_section(data.morning_bottle, tz)),
        ("Last Diaper", format_diaper_section(data.last_diaper, tz)),
        ("Solids", format_solids_section(data.morning_solids, tz)),
    ]

    # Conditional poop alert
    poop_alert = check_poop_alert(data.last_poo)
    if poop_alert:
        sections.append(("Poop Alert", poop_alert))

    # Determine recipients — primary recipient always; grandparents on their care days
    today_weekday = datetime.now(tz).weekday()
    recipients = [config.SUMMARY_RECIPIENT]
    if today_weekday in config.GRANDPARENT_DAYS and config.GRANDPARENT_EMAILS:
        recipients += config.GRANDPARENT_EMAILS

    send_daily_summary(sections, recipients)


if __name__ == "__main__":
    asyncio.run(run())
