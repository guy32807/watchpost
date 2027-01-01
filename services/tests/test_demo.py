"""The demo in the browser must behave like the real system. Both get the same events and requests here."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from watchpost import detector, practice, triage
from watchpost.demo import Demo

# These differ for good reasons: each side has its own clock and its own ids.
OWN = {"at", "created_at", "closed_at", "trace_id", "owner_id"}


def plain(value, first_id: int = 1):
    """Without what may differ. Alert ids start at 1, and activity ids are left out."""
    if isinstance(value, list):
        return [plain(v, first_id) for v in value]
    if not isinstance(value, dict):
        return value
    kept = {k: plain(v, first_id) for k, v in value.items() if k not in OWN}
    if "rule" in kept:
        kept["id"] -= first_id - 1
    elif "detail" in kept and "person" in kept:
        del kept["id"]
    return kept


class Both:
    def __init__(self, people: dict, owner):
        self.people, self.owner, self.demo = people, owner, Demo(history=False)
        self.demo.last_traffic = datetime.now(UTC) + timedelta(days=1)  # no everyday traffic in between
        self.first_id = None

    def attack(self, name: str) -> None:
        for raw in practice.ATTACKS[name]():
            detector.handle(raw)
            self.demo.take(raw)
            for (alert_id,) in self.owner.execute("SELECT id FROM alerts WHERE status <> 'closed'").fetchall():
                self.first_id = min(self.first_id or alert_id, alert_id)
                triage.handle({"alert_id": alert_id})

    def ask(self, who: str, method: str, path: str, body: dict | None = None, alert: int | None = None, **query):
        """Asks both, checks that they agree, and gives back the demo's answer."""
        real_path = path if alert is None else f"/alerts/{alert + self.first_id - 1}{path}"
        demo_path = path if alert is None else f"/alerts/{alert}{path}"
        real = self.people[who].request(method, f"/api{real_path}", json=body, params=query)
        self.demo.handle("POST", "/session", "{}", json.dumps({"email": f"{who}@northlane.test"}))
        words = {k: str(v).lower() if isinstance(v, bool) else str(v) for k, v in query.items()}
        demo = json.loads(self.demo.handle(method, demo_path, json.dumps(words), json.dumps(body or {})))
        assert demo["status"] == (200 if real.is_success else real.status_code), (path, demo, real.text)
        expected = real.json()
        if real.status_code == 422:
            expected = {"detail": expected["detail"][0]["msg"]}
        if real.is_success and "next" in expected and expected["next"]:
            severity, last = expected["next"].split("-")
            expected["next"] = f"{severity}-{int(last) - self.first_id + 1}"
        assert plain(demo["body"]) == plain(expected, self.first_id or 1)
        return demo["body"]


@pytest.fixture
def both(ana, ben, owner):
    return Both({"ana": ana, "ben": ben}, owner)


def test_every_attack_becomes_the_same_alert(both):
    for name in practice.ATTACKS:
        both.attack(name)
    found = both.ask("ana", "GET", "/alerts")["items"]
    assert len(found) == len(practice.ATTACKS)
    for alert in found:
        assert both.ask("ana", "GET", "", alert=alert["id"])["draft"]


def test_deciding_follows_the_same_rules(both):
    both.attack("guessed_password")
    both.attack("till_talks_to_stranger")
    version = both.ask("ben", "GET", "", alert=1)["version"]
    close = {"version": version, "verdict": "real", "note": "Password reset."}
    both.ask("ben", "POST", "/close", close, alert=1)  # not claimed yet
    both.ask("ben", "POST", "/claim", {"version": version - 1}, alert=1)  # an old page
    claimed = both.ask("ben", "POST", "/claim", {"version": version}, alert=1)
    assert claimed["owner_name"] == "Ben"
    both.ask("ana", "POST", "/claim", {"version": version}, alert=1)  # too late
    both.ask("ben", "POST", "/notes", {"text": "  Called. No answer. "}, alert=1)
    both.ask("ben", "POST", "/notes", {"text": "  "}, alert=1)
    both.ask("ben", "GET", "/alerts", mine=True)
    both.ask("ana", "GET", "/alerts", mine=True)
    now = close | {"version": claimed["version"]}
    both.ask("ben", "POST", "/close", now | {"note": " "}, alert=1)
    both.ask("ben", "POST", "/close", now | {"verdict": "maybe"}, alert=1)
    done = both.ask("ben", "POST", "/close", now, alert=1)
    assert done["status"] == "closed"
    both.ask("ben", "POST", "/close", now | {"version": done["version"]}, alert=1)
    both.ask("ana", "GET", "/alerts", closed=True)
    both.ask("ana", "GET", "", alert=99)


def test_filters_and_pages(both):
    for _ in range(27):
        both.attack("new_admin")
    both.attack("till_talks_to_stranger")
    both.attack("password_spray")
    first = both.ask("ana", "GET", "/alerts")
    assert len(first["items"]) == 25 and first["next"]
    both.ask("ana", "GET", "/alerts", severity=4, q="TILL-")
    both.ask("ana", "GET", "/alerts", q="%")
    rest = json.loads(both.demo.handle("GET", "/alerts", json.dumps({"before": first["next"]}), "{}"))["body"]
    ids = [a["id"] for a in first["items"] + rest["items"]]
    assert len(ids) == len(set(ids)) == 29 and rest["next"] is None


def test_only_a_lead_can_start_a_practice_attack():
    demo = Demo(history=False)
    assert json.loads(demo.handle("GET", "/alerts", "{}", "{}"))["status"] == 401
    demo.handle("POST", "/session", "{}", json.dumps({"email": "ben@northlane.test"}))
    assert json.loads(demo.handle("POST", "/practice/new_admin", "{}", "{}"))["status"] == 403
    assert json.loads(demo.handle("GET", "/me", "{}", "{}"))["body"]["practice"] == []


def test_a_visitor_finds_work_waiting_and_traffic_that_raises_no_alarm():
    demo = Demo()
    alerts = len(demo.alerts)
    assert {a["status"] for a in demo.alerts.values()} == {"new", "working", "closed"}
    for _ in range(20):
        demo.last_traffic -= timedelta(minutes=1)
        demo.everyday_traffic()
    assert len(demo.events.rows) > 2000 and len(demo.alerts) == alerts


def test_memory_stays_small(monkeypatch):
    monkeypatch.setattr("watchpost.demo.MAX_EVENTS", 300)
    demo = Demo()
    for _ in range(1000):
        demo.take(practice.everyday())
    assert len(demo.events.rows) == 300 and sum(map(len, demo.events.by.values())) <= 600
