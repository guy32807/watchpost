"""The whole system in one process and in memory, for the public demo. It runs in the visitor's browser, on Pyodide.

The events, rules, practice attacks, drafts and models are the real ones. Only what Kafka, PostgreSQL and MongoDB do is
replaced, and tests/test_demo.py checks that the answers match the real console's.
"""

import json
import random
import re
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from statistics import median
from uuid import uuid4

from pydantic import BaseModel, ValidationError

from . import drafts, models, practice, rules
from .events import Event, parse

MAX_IDS = 200  # as in detector.py
MAX_EVENTS = 20_000  # a tab that stays open all day shouldn't fill the memory
PEOPLE = {
    "ana@northlane.test": models.Person(id="ana", name="Ana", role="lead"),
    "ben@northlane.test": models.Person(id="ben", name="Ben", role="analyst"),
    "cho@northlane.test": models.Person(id="cho", name="Cho", role="analyst"),
}
ANA, BEN, CHO = PEOPLE.values()


class Refused(Exception):
    def __init__(self, status: int, detail: str):
        self.status, self.detail = status, detail


def now() -> datetime:
    return datetime.now(UTC)


class Events:
    """Stands in for MongoDB."""

    def __init__(self) -> None:
        self.rows: dict[str, dict] = {}
        self.by: defaultdict[tuple[str, str], list[dict]] = defaultdict(list)

    def save(self, event: Event) -> None:
        row = event.model_dump(mode="json") | {"at": event.at}
        if row["id"] in self.rows:
            return
        if len(self.rows) >= MAX_EVENTS:
            self.forget(next(iter(self.rows)))
        self.rows[row["id"]] = row
        for field in ("user", "ip"):
            if field in row:
                self.by[field, row[field]].append(row)

    def forget(self, event_id: str) -> None:
        row = self.rows.pop(event_id)
        for field in ("user", "ip"):
            if field in row:
                self.by[field, row[field]].remove(row)

    def recent(self, match: dict[str, str], until: datetime, window: timedelta) -> list[dict]:
        """`match` names a user or an address, and a kind."""
        key = next((f, v) for f, v in match.items() if f != "kind")
        same = [r for r in self.by[key] if r["kind"] == match["kind"] and until - window < r["at"] <= until]
        return sorted(same, key=lambda r: r["at"])[-500:]

    def get(self, ids: list[str]) -> list[dict]:
        return sorted((self.rows[i] for i in ids if i in self.rows), key=lambda r: r["at"])


class Demo:
    def __init__(self, history: bool = True):
        self.me: models.Person | None = None
        self.events = Events()
        self.alerts: dict[int, dict] = {}
        self.drafts: dict[int, dict] = {}
        self.activity: defaultdict[int, list[dict]] = defaultdict(list)
        self.activities = 0
        self.minutes: defaultdict[datetime, int] = defaultdict(int)
        self.clock = now()  # when something happens. History is told by setting it back
        self.last_traffic = now()
        if history:
            self.tell_history()

    # What the detector and triage do

    def take(self, raw: dict) -> None:
        event = parse.validate_python(raw)
        self.events.save(event)
        self.minutes[self.clock.replace(second=0, microsecond=0)] += 1
        for finding in rules.check(event, self.events.recent):
            self.record(finding, str(event.id), event.at)

    def record(self, f: rules.Finding, event_id: str, at: datetime) -> None:
        same = [a for a in self.alerts.values() if a["rule"] == f.rule and a["subject"] == f.subject]
        if any(event_id in a["event_ids"] for a in same):
            return
        ids = list(dict.fromkeys([*f.event_ids, event_id]))
        old = next((a for a in same if a["status"] != "closed"), None)
        if old is None:
            alert = {
                "id": len(self.alerts) + 1, "rule": f.rule, "subject": f.subject, "title": f.title,
                "severity": f.severity, "status": "new", "verdict": None, "owner_id": None, "owner_name": None,
                "event_ids": ids[-MAX_IDS:], "event_count": len(ids), "first_seen": at, "last_seen": at,
                "created_at": self.clock, "closed_at": None, "version": 1, "trace_id": uuid4().hex,
            }  # fmt: skip
            self.alerts[alert["id"]] = alert
            self.announce(alert, "opened")
            return
        new = [i for i in ids if i not in old["event_ids"]]
        old["event_ids"] = (old["event_ids"] + new)[-MAX_IDS:]
        old["event_count"] += len(new)
        old["first_seen"], old["last_seen"] = min(old["first_seen"], at), max(old["last_seen"], at)
        if f.severity > old["severity"]:
            old.update(severity=f.severity, title=f.title, version=old["version"] + 1)
            self.announce(old, "raised")

    def announce(self, alert: dict, kind: str) -> None:
        self.add_activity(alert["id"], kind, alert["title"])
        draft = drafts.fixed(alert, self.events.get(alert["event_ids"]))
        self.drafts[alert["id"]] = draft.model_dump() | {"at": self.clock}
        self.add_activity(alert["id"], "drafted", draft.written_by)

    def add_activity(self, alert_id: int, kind: str, detail: str = "", person: str | None = None) -> None:
        self.activities += 1
        row = {"id": self.activities, "kind": kind, "detail": detail, "at": self.clock, "person": person}
        self.activity[alert_id].append(row)

    # Sample data

    def tell_history(self) -> None:
        """A morning's work, so the first visitor doesn't find an empty list."""
        start = now()
        for minute in range(60):
            at = (start - timedelta(minutes=minute)).replace(second=0, microsecond=0)
            self.minutes[at] = random.randrange(90, 170)  # noqa: S311
        for hours, attack, who, minutes, verdict, note in HISTORY:
            self.clock = start - timedelta(hours=hours)
            for raw in practice.ATTACKS[attack]():
                shifted = datetime.fromisoformat(raw["at"]) - timedelta(hours=hours)
                self.take(raw | {"at": shifted.isoformat()})
            alert = self.alerts[len(self.alerts)]
            if who:
                self.clock += timedelta(minutes=2)
                self.claim(who, alert["id"], alert["version"])
            if verdict:
                self.clock += timedelta(minutes=minutes)
                self.close(who, alert["id"], models.Close(version=alert["version"], verdict=verdict, note=note))
        self.clock = start

    def everyday_traffic(self) -> None:
        """As much as practice.py would have sent since the last time. A tab in the background gets a minute's worth."""
        seconds = min((now() - self.last_traffic).total_seconds(), 60)
        if seconds < 1:
            return
        self.last_traffic = now()
        for _ in range(round(seconds * 2.4)):
            self.take(practice.everyday())

    # What the console does

    def find(self, alert_id: int) -> dict:
        if alert_id not in self.alerts:
            raise Refused(404, "There is no such alert.")
        return self.alerts[alert_id]

    def detail(self, alert_id: int) -> models.AlertDetail:
        alert = self.find(alert_id)
        draft = self.drafts[alert_id]
        draft = draft | {"steps": [drafts.STEPS[s] for s in draft["steps"]]}
        events = self.events.get(alert["event_ids"])
        return models.AlertDetail(**alert, events=events, draft=draft, activity=self.activity[alert_id])

    def page(
        self, me: models.Person, closed: bool, severity: int, mine: bool, q: str, before: str | None
    ) -> models.AlertPage:
        rows = [
            a
            for a in self.alerts.values()
            if (a["status"] == "closed") == closed
            and a["severity"] >= severity
            and (not mine or a["owner_id"] == me.id)
            and q.lower() in a["title"].lower()
        ]
        rows.sort(key=lambda a: (a["severity"], a["id"]), reverse=True)
        if before:
            place = tuple(map(int, before.split("-")))
            rows = [a for a in rows if (a["severity"], a["id"]) < place]
        last = rows[models.PAGE - 1] if len(rows) > models.PAGE else None
        return models.AlertPage(
            items=rows[: models.PAGE], next=f"{last['severity']}-{last['id']}" if last else None
        )  # fmt: skip

    def check_version(self, alert: dict, version: int) -> None:
        if alert["status"] == "closed" or alert["version"] != version:
            who = f" {alert['owner_name']} has it now." if alert["owner_name"] else ""
            raise Refused(409, f"This alert changed while you were looking at it.{who} Check it, then try again.")

    def claim(self, me: models.Person, alert_id: int, version: int) -> None:
        alert = self.find(alert_id)
        self.check_version(alert, version)
        alert.update(owner_id=me.id, owner_name=me.name, status="working", version=version + 1)
        self.add_activity(alert_id, "claimed", person=me.name)

    def close(self, me: models.Person, alert_id: int, body: models.Close) -> None:
        alert = self.find(alert_id)
        if alert["owner_id"] != me.id and me.role != "lead":
            raise Refused(403, "Claim this alert before you close it.")
        self.check_version(alert, body.version)
        alert.update(status="closed", verdict=body.verdict, closed_at=self.clock, version=body.version + 1)
        self.add_activity(alert_id, "closed", f"{body.verdict}: {body.note}", me.name)

    def pipeline(self) -> dict:
        """One program does all the work here, so nothing ever waits. The page says so."""
        this = now().replace(second=0, microsecond=0)
        minutes = [this - timedelta(minutes=n) for n in range(59, -1, -1)]
        closed = [a for a in self.alerts.values() if a["status"] == "closed"]
        took = [(a["closed_at"] - a["created_at"]).total_seconds() / 60 for a in closed]
        real = [a["verdict"] == "real" for a in closed]
        return {
            "services": [
                {"name": name, "running": 1, "lag": 0, "delay_ms": 0, "failed": 0}
                for name in ("detector", "relay", "triage")
            ],
            "minutes": [{"minute": m, "events": self.minutes.get(m, 0)} for m in minutes],
            "outcomes": {
                "open": len(self.alerts) - len(closed),
                "closed": len(closed),
                "median_minutes_to_close": median(took) if took else None,
                "real_share": sum(real) / len(real) if real else None,
                "draft_agreement": None,  # the fixed text never takes a side
            },
        }

    def answer(self, method: str, path: str, query: dict[str, str], body: dict):
        if (method, path) == ("POST", "/session"):
            self.me = PEOPLE.get(str(body.get("email", "")).strip().lower())
            if not self.me:
                raise Refused(401, "That email and password don't match.")
            return self.me
        if not self.me:
            raise Refused(401, "Please sign in.")
        me = self.me
        if (method, path) == ("DELETE", "/session"):
            self.me = None
            return None
        self.everyday_traffic()
        if (method, path) == ("GET", "/me"):
            return models.Session(**me.model_dump(), practice=list(practice.ATTACKS) if me.role == "lead" else [])
        if (method, path) == ("GET", "/alerts"):
            return self.page(
                me,
                query.get("closed") == "true",
                int(query.get("severity", 1)),
                query.get("mine") == "true",
                query.get("q", "").strip(),
                query.get("before"),
            )
        if (method, path) == ("GET", "/pipeline"):
            return self.pipeline()
        if method == "POST" and (found := re.fullmatch(r"/practice/(\w+)", path)):
            if me.role != "lead":
                raise Refused(403, "Only a team lead can do this.")
            if found[1] not in practice.ATTACKS:
                raise Refused(404, "There is no such practice attack.")
            attack = practice.ATTACKS[found[1]]()
            for raw in attack:
                self.take(raw)
            return {"events": len(attack)}
        if found := re.fullmatch(r"/alerts/(\d{1,18})(?:/(claim|close|notes))?", path):
            alert_id, action = int(found[1]), found[2]
            if (method, action) == ("POST", "claim"):
                self.claim(me, alert_id, models.Claim(**body).version)
            elif (method, action) == ("POST", "close"):
                self.close(me, alert_id, models.Close(**body))
            elif (method, action) == ("POST", "notes"):
                note = models.Note(**body)
                self.find(alert_id)
                self.add_activity(alert_id, "note", note.text, me.name)
            elif (method, action) != ("GET", None):
                raise Refused(405, "Method Not Allowed")
            return self.detail(alert_id)
        raise Refused(404, "Not Found")

    def handle(self, method: str, path: str, query: str, body: str) -> str:
        """Texts in and out, because they cross from JavaScript to Python and back."""
        self.clock = now()
        try:
            status, answer = 200, self.answer(method, path, json.loads(query), json.loads(body))
        except Refused as e:
            status, answer = e.status, {"detail": e.detail}
        except ValidationError as e:
            status, answer = 422, {"detail": e.errors()[0]["msg"]}
        if isinstance(answer, BaseModel):
            answer = answer.model_dump(mode="json")
        return json.dumps({"status": status, "body": answer}, default=lambda at: at.isoformat())


# Hours ago, attack, who has it, minutes until it was closed, verdict, note
HISTORY = [
    (70, "impossible_travel", CHO, 21, "harmless", "On a work trip. Travel booking checked, and confirmed by phone."),
    (52, "till_talks_to_stranger", ANA, 46, "real", "Till taken off the network. Store manager told."),
    (47, "password_spray", BEN, 12, "real", "Address blocked. No account let it in."),
    (
        29,
        "new_admin",
        ANA,
        8,
        "mistake",
        "A test account from the new sign-in system. Nobody gained any rights.",
    ),
    (26, "guessed_password", CHO, 17, "real", "Not them. Sessions ended and password reset."),
    (7, "impossible_travel", BEN, 0, None, ""),
    (3, "password_spray", CHO, 0, None, ""),
    (1.5, "new_admin", None, 0, None, ""),
    (0.6, "guessed_password", None, 0, None, ""),
    (0.2, "till_talks_to_stranger", None, 0, None, ""),
]
