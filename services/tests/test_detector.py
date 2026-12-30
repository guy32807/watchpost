from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest

from tests.conftest import detect
from watchpost import bus, detector, practice, relay, store
from watchpost.config import settings


def alerts(owner):
    return owner.execute("SELECT rule, severity, event_count, status, version FROM alerts ORDER BY id").fetchall()


def test_one_attack_is_one_alert_that_gets_worse(owner):
    detect(practice.guessed_password())
    assert alerts(owner) == [("guessed_password", 3, 13, "new", 2)]
    assert [k for (k,) in owner.execute("SELECT kind FROM activity ORDER BY id")] == ["opened", "raised"]
    assert owner.execute("SELECT count(*) FROM outbox").fetchone() == (2,)


def test_handling_everything_twice_changes_nothing(owner):
    attack = practice.guessed_password()
    detect(attack)
    before = alerts(owner)
    detect(attack)
    assert alerts(owner) == before
    assert store.events().count_documents({}) == 13


def test_a_repeated_message_does_not_reopen_a_closed_alert(owner):
    attack = practice.new_admin()
    detect(attack)
    owner.execute("UPDATE alerts SET status = 'closed', verdict = 'harmless'")
    detect(attack)
    assert len(alerts(owner)) == 1


def test_a_new_event_after_closing_opens_a_new_alert(owner):
    first = practice.new_admin()[0]
    detect([first])
    owner.execute("UPDATE alerts SET status = 'closed', verdict = 'harmless'")
    detect([first | {"id": practice.event("x")["id"]}])
    assert [a[3] for a in alerts(owner)] == ["closed", "new"]


def test_many_detectors_at_once_make_one_alert(owner):
    attack = practice.password_spray()
    with ThreadPoolExecutor(8) as threads:
        list(threads.map(detector.handle, attack))
    assert alerts(owner) == [("password_spray", 3, 20, "new", 1)]


def test_a_crash_while_saving_the_alert_loses_nothing(owner, monkeypatch):
    """The event is in MongoDB, but the alert isn't in PostgreSQL. Kafka sends the event again."""
    attack = practice.new_admin()
    with monkeypatch.context() as m:
        m.setattr(detector, "record", lambda *_: (_ for _ in ()).throw(psycopg.OperationalError("down")))
        with pytest.raises(psycopg.OperationalError):
            detect(attack)
    assert alerts(owner) == [] and store.events().count_documents({}) == 1
    detect(attack)
    assert len(alerts(owner)) == 1


def test_the_relay_empties_the_outbox_and_keeps_it_when_kafka_is_down(owner, monkeypatch):
    detect(practice.new_admin())
    with monkeypatch.context() as m:
        m.setattr(bus, "send", lambda *_, **__: (_ for _ in ()).throw(bus.NotDelivered("down")))
        with pytest.raises(bus.NotDelivered):
            relay.move()
    assert relay.waiting() == 1
    assert relay.move() == 1 and relay.waiting() == 0


def test_the_app_cannot_rewrite_history():
    with psycopg.connect(settings.database_url) as conn, pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute("DELETE FROM activity")
    with psycopg.connect(settings.database_url) as conn, pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute("CREATE TABLE mine (id int)")
