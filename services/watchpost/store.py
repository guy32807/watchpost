"""The events themselves, in MongoDB. Each kind has its own fields, and all are deleted after 30 days."""

from datetime import datetime, timedelta
from functools import cache

from pymongo import MongoClient
from pymongo.collection import Collection

from .config import settings
from .events import Event

KEEP_DAYS = 30


@cache
def events() -> Collection:
    client = MongoClient(settings.mongo_url, tz_aware=True, serverSelectionTimeoutMS=5000, timeoutMS=5000)
    return client[settings.mongo_database]["events"]


def make_indexes() -> None:
    # What we match exactly comes first, then the time range.
    events().create_index([("user", 1), ("kind", 1), ("at", -1)])
    events().create_index([("ip", 1), ("kind", 1), ("at", -1)])
    events().create_index("at", expireAfterSeconds=KEEP_DAYS * 24 * 3600)


def save(event: Event) -> None:
    """Saving the same event twice leaves one."""
    row = event.model_dump(mode="json") | {"at": event.at}
    events().replace_one({"_id": row.pop("id")}, row, upsert=True)


def _read(rows) -> list[dict]:
    return [{"id": row.pop("_id"), **row} for row in rows]


def recent(match: dict[str, str], until: datetime, window: timedelta) -> list[dict]:
    """Oldest first. `until` is when an event happened, not the time now, so handling it later gives the same answer."""
    found = events().find({**match, "at": {"$gt": until - window, "$lte": until}}).sort("at", -1).limit(500)
    return _read(found)[::-1]


def get(ids: list[str]) -> list[dict]:
    return _read(events().find({"_id": {"$in": ids}}).sort("at", 1))
