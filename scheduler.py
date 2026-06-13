"""Runs the daily summary at 8:00 AM Mountain Time.

Requires the system clock to be in Mountain Time (America/Denver),
or the Mac's timezone to be set accordingly.

To run as a persistent background process:
    python scheduler.py

To run just once (e.g. for testing):
    python daily_summary.py
"""

import asyncio
import time

import schedule

from daily_summary import run


def job() -> None:
    asyncio.run(run())


schedule.every().day.at("08:00").do(job)
print("Scheduler running — daily summary fires at 8:00 AM Mountain Time")
print("Run `python daily_summary.py` to trigger a one-off test send.")

while True:
    schedule.run_pending()
    time.sleep(30)
