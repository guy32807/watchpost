"""What counts as suspicious. Rules only look and answer: they don't save anything, so they're easy to test.

Each rule gets the new event and a function that finds earlier ones. It returns a Finding, or None.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import asin, cos, radians, sin, sqrt

from .events import Connection, Event, RoleChange, SignIn

LOW, MEDIUM, HIGH, CRITICAL = 1, 2, 3, 4
TEN_MINUTES = timedelta(minutes=10)
FAILURES = 8
SPRAYED = 6
FASTEST_KMH = 900  # an airliner
NEARBY_KM = 300  # an address on the internet is often placed in the wrong town
# Tills only need these. Anything else is unusual, even if it turns out to be harmless.
TILLS_MAY_REACH = {"payments.northlane.test", "stock.northlane.test", "time.northlane.test"}

Recent = Callable[[dict[str, str], datetime, timedelta], list[dict]]


@dataclass(frozen=True)
class Finding:
    rule: str
    subject: str
    title: str
    severity: int
    event_ids: list[str]


def guessed_password(event: Event, recent: Recent) -> Finding | None:
    """Many failures on one account. Much worse if the last try works."""
    if not isinstance(event, SignIn):
        return None
    tries = recent({"user": event.user, "kind": "sign_in"}, event.at, TEN_MINUTES)
    failed = [t["id"] for t in tries if not t["ok"]]
    if len(failed) < FAILURES:
        return None
    if event.ok:
        title = f"{event.user} signed in after {len(failed)} failed tries"
        return Finding("guessed_password", event.user, title, HIGH, [*failed, str(event.id)])
    return Finding("guessed_password", event.user, f"Many failed sign-ins for {event.user}", MEDIUM, failed)


def password_spray(event: Event, recent: Recent) -> Finding | None:
    """One address tries a common password on many accounts, so no single account looks bad."""
    if not isinstance(event, SignIn) or event.ok:
        return None
    ip = str(event.ip)
    failed = [t for t in recent({"ip": ip, "kind": "sign_in"}, event.at, TEN_MINUTES) if not t["ok"]]
    if len({t["user"] for t in failed}) < SPRAYED:
        return None
    return Finding("password_spray", ip, f"{ip} is trying many accounts", HIGH, [t["id"] for t in failed])


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Along the surface of the earth (the haversine formula)."""
    lat1, lon1, lat2, lon2 = map(radians, (lat1, lon1, lat2, lon2))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371 * asin(sqrt(min(h, 1)))


def impossible_travel(event: Event, recent: Recent) -> Finding | None:
    """Two sign-ins that nobody could make in person."""
    if not isinstance(event, SignIn) or not event.ok:
        return None
    earlier = recent({"user": event.user, "kind": "sign_in"}, event.at, timedelta(hours=12))
    earlier = [t for t in earlier if t["ok"] and t["id"] != str(event.id)]
    if not earlier:
        return None
    last = earlier[-1]
    km = distance_km(last["lat"], last["lon"], event.lat, event.lon)
    hours = (event.at - last["at"]).total_seconds() / 3600
    if km < NEARBY_KM or km <= FASTEST_KMH * hours:
        return None
    title = f"{event.user} signed in from {last['city']} and then {event.city}, {km:,.0f} km away"
    return Finding("impossible_travel", event.user, title, HIGH, [last["id"], str(event.id)])


def new_admin(event: Event, _: Recent) -> Finding | None:
    if not isinstance(event, RoleChange) or event.role != "admin":
        return None
    if event.actor == event.user:
        return Finding("new_admin", event.user, f"{event.user} made themselves an admin", CRITICAL, [str(event.id)])
    return Finding("new_admin", event.user, f"{event.actor} made {event.user} an admin", MEDIUM, [str(event.id)])


def till_talks_to_stranger(event: Event, _: Recent) -> Finding | None:
    """A till that sends data somewhere new may be stealing card numbers."""
    if not isinstance(event, Connection) or event.destination in TILLS_MAY_REACH:
        return None
    severity = CRITICAL if event.sent_bytes >= 1_000_000 else HIGH
    title = f"{event.till} sent data to {event.destination}"
    return Finding("till_talks_to_stranger", event.till, title, severity, [str(event.id)])


RULES = [guessed_password, password_spray, impossible_travel, new_admin, till_talks_to_stranger]


def check(event: Event, recent: Recent) -> list[Finding]:
    return [finding for rule in RULES if (finding := rule(event, recent))]
