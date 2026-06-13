"""Check logic and section formatters for the daily handoff summary."""

import sys
import os
_HB_API = os.environ.get("HUCKLEBERRY_API_PATH")
if _HB_API:
    sys.path.insert(0, _HB_API)

from datetime import datetime
from zoneinfo import ZoneInfo

from huckleberry_api.firebase_types import (
    FirebaseDiaperData,
    FirebaseSleepIntervalData,
    FirebaseBottleFeedIntervalData,
    FirebaseSolidsFeedIntervalData,
)

import config

_FIBER_FOODS = [
    "Pureed prunes or a small amount of prune juice",
    "Pureed pears or peaches",
    "Pureed peas",
    "Pureed sweet potato",
    "Oatmeal cereal",
    "Pureed avocado",
]

_DIAPER_MODE_LABELS = {
    "pee": "Pee only",
    "poo": "Poo only",
    "both": "Pee + poo",
    "dry": "Dry",
}


# ---------------------------------------------------------------------------
# Section formatters — always return a string; fallback if data is missing
# ---------------------------------------------------------------------------

def format_wake_section(sleep: FirebaseSleepIntervalData | None, tz: ZoneInfo) -> str:
    """Format the wake-up section."""
    if sleep is None:
        return "No sleep interval logged yet this morning."

    wake_ts = sleep.start + sleep.duration
    wake_dt = datetime.fromtimestamp(wake_ts, tz=tz)
    wake_str = wake_dt.strftime("%-I:%M %p MT")

    total_seconds = int(sleep.duration)
    hours, remainder = divmod(total_seconds, 3600)
    minutes = remainder // 60

    if hours and minutes:
        duration_str = f"{hours}h {minutes}m"
    elif hours:
        duration_str = f"{hours}h"
    else:
        duration_str = f"{minutes}m"

    return f"{config.CHILD_NAME} woke up at {wake_str} (after {duration_str} of sleep)"


def format_bottle_section(bottle: FirebaseBottleFeedIntervalData | None, tz: ZoneInfo) -> str:
    """Format the morning bottle section."""
    if bottle is None:
        return "No bottle logged yet this morning."

    bottle_dt = datetime.fromtimestamp(bottle.start, tz=tz)
    time_str = bottle_dt.strftime("%-I:%M %p MT")
    bottle_type = bottle.bottleType or "Bottle"

    # Format amount: strip trailing .0 for whole numbers
    amount = bottle.amount
    amount_str = str(int(amount)) if float(amount) == int(amount) else str(amount)
    units = bottle.units or "oz"

    return f"{bottle_type} · {amount_str} {units} · logged at {time_str}"


def format_diaper_section(diaper: FirebaseDiaperData | None, tz: ZoneInfo) -> str:
    """Format the last diaper section."""
    if diaper is None:
        return "No diaper logged yet this morning."

    diaper_dt = datetime.fromtimestamp(diaper.start, tz=tz)
    time_str = diaper_dt.strftime("%-I:%M %p MT")
    mode_label = _DIAPER_MODE_LABELS.get(diaper.mode, diaper.mode.capitalize())

    return f"{mode_label} · logged at {time_str}"


def format_solids_section(solids: list[FirebaseSolidsFeedIntervalData], tz: ZoneInfo) -> str:
    """Format the morning solids section."""
    if not solids:
        return "No solids logged yet this morning."

    lines = []
    for entry in sorted(solids, key=lambda s: s.start):
        entry_dt = datetime.fromtimestamp(entry.start, tz=tz)
        time_str = entry_dt.strftime("%-I:%M %p MT")

        if entry.foods:
            food_names = ", ".join(f.created_name for f in entry.foods.values())
        else:
            food_names = "unspecified"

        lines.append(f"{food_names} · logged at {time_str}")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Conditional alert
# ---------------------------------------------------------------------------

def check_poop_alert(last_poo: FirebaseDiaperData | None) -> str | None:
    """Return an alert string if it has been >= POOP_ALERT_DAYS since last poo, else None."""
    tz = ZoneInfo(config.TIMEZONE)
    now = datetime.now(tz)

    if last_poo is None:
        days_elapsed = float(config.POOP_LOOKBACK_DAYS)
        last_poo_label = f"none found in the last {config.POOP_LOOKBACK_DAYS} days"
    else:
        last_poo_dt = datetime.fromtimestamp(last_poo.start, tz=tz)
        days_elapsed = (now - last_poo_dt).total_seconds() / 86400
        last_poo_label = last_poo_dt.strftime("%A, %B %-d at %-I:%M %p MT")

    if days_elapsed < config.POOP_ALERT_DAYS:
        return None

    days_int = int(days_elapsed)
    foods = "\n".join(f"  • {f}" for f in _FIBER_FOODS)

    return (
        f"No poop logged in {days_int} day{'s' if days_int != 1 else ''}.\n"
        f"Last poo: {last_poo_label}\n\n"
        f"Consider offering some fiber-rich foods today:\n{foods}"
    )
