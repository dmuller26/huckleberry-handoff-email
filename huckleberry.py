"""Firebase auth and data-fetch helpers."""

import asyncio
import ssl
import sys
import os
_HB_API = os.environ.get("HUCKLEBERRY_API_PATH")
if _HB_API:
    sys.path.insert(0, _HB_API)

import aiohttp
import certifi
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from huckleberry_api.api import HuckleberryAPI
from huckleberry_api.firebase_types import (
    FirebaseDiaperData,
    FirebaseSleepIntervalData,
    FirebaseBottleFeedIntervalData,
    FirebaseSolidsFeedIntervalData,
)

import config


@dataclass
class MorningData:
    """All data needed to build the morning handoff summary."""
    wake_time: FirebaseSleepIntervalData | None
    morning_bottle: FirebaseBottleFeedIntervalData | None
    last_diaper: FirebaseDiaperData | None
    morning_solids: list[FirebaseSolidsFeedIntervalData] = field(default_factory=list)
    last_poo: FirebaseDiaperData | None = None


async def _get_api(session: aiohttp.ClientSession) -> tuple[HuckleberryAPI, str]:
    """Authenticate and return (api, child_uid)."""
    api = HuckleberryAPI(
        email=config.HUCKLEBERRY_EMAIL,
        password=config.HUCKLEBERRY_PASSWORD,
        timezone=config.TIMEZONE,
        websession=session,
    )
    await api.authenticate()

    child_uid = config.CHILD_UID
    if not child_uid:
        user = await api.get_user()
        if not user or not user.hbChilds:
            raise RuntimeError("No children found on Huckleberry account.")
        child_uid = next(iter(user.hbChilds))

    return api, child_uid


def _extract_wake_time(
    sleep_intervals: list,
    midnight_today: datetime,
    tz: ZoneInfo,
) -> FirebaseSleepIntervalData | None:
    """Return the sleep interval whose end time is most recent and falls after midnight today."""
    candidates = []
    midnight_ts = midnight_today.timestamp()
    for interval in sleep_intervals:
        end_ts = interval.start + interval.duration
        if end_ts >= midnight_ts:
            candidates.append(interval)
    if not candidates:
        return None
    return max(candidates, key=lambda s: s.start + s.duration)


async def get_morning_data() -> MorningData:
    """Fetch all data needed for the morning handoff summary in a single auth session."""
    tz = ZoneInfo(config.TIMEZONE)
    now = datetime.now(tz)
    midnight_today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    lookback_14 = now - timedelta(days=config.POOP_LOOKBACK_DAYS)
    # Query sleep from 24h before midnight to capture full overnight sleep
    sleep_start = midnight_today - timedelta(hours=24)

    ssl_ctx = ssl.create_default_context(cafile=certifi.where())
    connector = aiohttp.TCPConnector(ssl=ssl_ctx)
    async with aiohttp.ClientSession(connector=connector) as session:
        api, child_uid = await _get_api(session)

        sleep_intervals, feed_intervals, diaper_today, diaper_14day = await asyncio.gather(
            api.list_sleep_intervals(child_uid, sleep_start, now),
            api.list_feed_intervals(child_uid, midnight_today, now),
            api.list_diaper_intervals(child_uid, midnight_today, now),
            api.list_diaper_intervals(child_uid, lookback_14, now),
        )

    # Wake time: most recent sleep end after midnight
    wake_time = _extract_wake_time(sleep_intervals, midnight_today, tz)

    # Most recent bottle since midnight
    bottles = [f for f in feed_intervals if f.mode == "bottle"]
    morning_bottle = max(bottles, key=lambda f: f.start) if bottles else None

    # Most recent diaper since midnight
    last_diaper = max(diaper_today, key=lambda d: d.start) if diaper_today else None

    # All solids since midnight
    morning_solids = [f for f in feed_intervals if f.mode == "solids"]

    # Most recent poo within 14-day lookback (for poop alert)
    poo_events = [d for d in diaper_14day if d.mode in ("poo", "both")]
    last_poo = max(poo_events, key=lambda d: d.start) if poo_events else None

    return MorningData(
        wake_time=wake_time,
        morning_bottle=morning_bottle,
        last_diaper=last_diaper,
        morning_solids=morning_solids,
        last_poo=last_poo,
    )
