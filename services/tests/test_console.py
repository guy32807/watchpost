from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from tests.conftest import detect
from watchpost import console, practice, triage


@pytest.fixture
def alert(ana):
    detect(practice.guessed_password())
    return ana.get("/api/alerts").json()["items"][0]


def test_nothing_is_visible_without_signing_in():
    visitor = TestClient(console.app)
    for path in ["/api/me", "/api/alerts", "/api/alerts/1", "/api/pipeline"]:
        assert visitor.get(path).status_code == 401


def test_sign_in_and_out(ben):
    assert ben.get("/api/me").json()["name"] == "Ben"
    assert ben.delete("/api/session").status_code == 204
    assert ben.get("/api/me").status_code == 401


def test_the_cookie_is_locked_down():
    form = {"email": " ANA@northlane.test ", "password": "practice-only"}
    cookie = TestClient(console.app).post("/api/session", json=form).headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie


def test_ten_wrong_passwords_are_enough():
    visitor = TestClient(console.app)
    form = {"email": "ana@northlane.test", "password": "wrong"}
    assert [visitor.post("/api/session", json=form).status_code for _ in range(11)] == [401] * 10 + [429]
    assert visitor.post("/api/session", json=form | {"password": "practice-only"}).status_code == 429


def test_details_have_the_evidence_the_draft_and_the_history(ana, alert):
    triage.handle({"alert_id": alert["id"]})
    detail = ana.get(f"/api/alerts/{alert['id']}").json()
    assert len(detail["events"]) == 13
    assert detail["draft"]["written_by"] == "fixed text" and "known number" in detail["draft"]["steps"][0]
    assert [a["kind"] for a in detail["activity"]] == ["opened", "raised", "drafted"]


def test_when_two_people_claim_at_once_one_gets_it(ana, ben, alert):
    path, body = f"/api/alerts/{alert['id']}/claim", {"version": alert["version"]}
    with ThreadPoolExecutor(2) as threads:
        answers = list(threads.map(lambda who: who.post(path, json=body), [ana, ben]))
    assert sorted(a.status_code for a in answers) == [200, 409]
    assert "has it now" in next(a for a in answers if a.status_code == 409).json()["detail"]


def test_closing_needs_the_owner_or_a_lead(ana, ben, alert):
    path = f"/api/alerts/{alert['id']}"
    body = {"version": alert["version"], "verdict": "real", "note": "Password reset."}
    assert ben.post(f"{path}/close", json=body).status_code == 403
    assert ana.post(f"{path}/close", json=body | {"note": "  "}).status_code == 422
    closed = ana.post(f"{path}/close", json=body).json()
    assert closed["status"] == "closed" and closed["activity"][-1]["person"] == "Ana"
    assert ana.post(f"{path}/close", json=body | {"version": closed["version"]}).status_code == 409


def test_an_alert_that_got_worse_cannot_be_closed_unseen(ben, owner):
    attack = practice.guessed_password()
    detect(attack[:-1])
    alert = ben.get("/api/alerts").json()["items"][0]
    claimed = ben.post(f"/api/alerts/{alert['id']}/claim", json={"version": alert["version"]}).json()
    detect(attack[-1:])  # the guess worked
    body = {"version": claimed["version"], "verdict": "harmless", "note": "Forgot the password."}
    assert ben.post(f"/api/alerts/{alert['id']}/close", json=body).status_code == 409


def test_pages_stay_in_step_while_alerts_arrive(ana):
    for _ in range(30):
        detect(practice.new_admin())
    first = ana.get("/api/alerts").json()
    detect(practice.new_admin())
    second = ana.get("/api/alerts", params={"before": first["next"]}).json()
    ids = [a["id"] for a in first["items"] + second["items"]]
    assert len(ids) == len(set(ids)) == 30 and second["next"] is None


def test_filters(ana, ben, alert):
    detect(practice.till_talks_to_stranger())
    ben.post(f"/api/alerts/{alert['id']}/claim", json={"version": alert["version"]})

    def count(who, **params):
        return len(who.get("/api/alerts", params=params).json()["items"])

    assert count(ana) == 2 and count(ana, severity=4) == 1
    assert count(ben, mine=True) == 1 and count(ana, mine=True) == 0
    assert count(ana, q="TILL-") == 1 and count(ana, q="%") == 0
    assert count(ana, closed=True) == 0
    assert ana.get("/api/alerts", params={"before": "x"}).status_code == 422
    assert ana.get("/api/alerts/999999").status_code == 404


def test_notes(ben, alert):
    answer = ben.post(f"/api/alerts/{alert['id']}/notes", json={"text": "Called. No answer."})
    assert answer.status_code == 201 and answer.json()["activity"][-1]["detail"] == "Called. No answer."


def test_the_health_numbers(ana, alert, owner):
    triage.handle({"alert_id": alert["id"]})
    owner.execute("UPDATE drafts SET suggestion = 'real'")
    for copy, lag, delay in [("a", 5, 40), ("b", 2, 90)]:
        beat = "INSERT INTO beats (service, instance, lag, delay_ms) VALUES ('detector', %s, %s, %s)"
        owner.execute(beat, [copy, lag, delay])
    owner.execute("INSERT INTO minutes VALUES ('detector', date_trunc('minute', now()), 7, 1)")
    ana.post(f"/api/alerts/{alert['id']}/close", json={"version": alert["version"], "verdict": "real", "note": "Yes."})
    numbers = ana.get("/api/pipeline").json()
    detector = numbers["services"][0]
    assert detector == {"name": "detector", "running": 2, "lag": 7, "delay_ms": 90, "failed": 1}
    assert numbers["services"][1]["running"] == 0
    assert len(numbers["minutes"]) == 60 and numbers["minutes"][-1]["events"] == 7
    assert numbers["outcomes"]["draft_agreement"] == 1 and numbers["outcomes"]["real_share"] == 1


def test_only_a_lead_can_start_a_practice_attack(ana, ben, monkeypatch):
    sent = []
    monkeypatch.setattr(practice, "send", lambda events: sent.append(events) or len(events))
    assert ben.post("/api/practice/new_admin").status_code == 403 and ben.get("/api/me").json()["practice"] == []
    assert ana.post("/api/practice/new_admin").json() == {"events": 1}
    assert ana.post("/api/practice/nonsense").status_code == 404
    assert len(sent) == 1
