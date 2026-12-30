"""Service 2: saves each event, checks it against the rules, and opens alerts. Run: python -m watchpost.detector"""

import logging

from psycopg import Connection
from psycopg.types.json import Jsonb

from . import bus, log, rules, store
from .db import pool
from .events import parse
from .rules import Finding

MAX_IDS = 200


def handle(message: dict) -> None:
    event = parse.validate_python(message)
    # Save first, then look. If two detectors work at the same moment, the later one sees both events.
    store.save(event)
    findings = rules.check(event, store.recent)
    if findings:
        with pool.connection() as conn:  # one transaction for all of them
            for finding in findings:
                record(conn, finding, str(event.id), event.at)


def record(conn: Connection, f: Finding, event_id: str, at) -> int | None:
    """Opens an alert, or adds to the open one. Does nothing if this event was already counted."""
    # Two detectors can reach this line together for one address. The second waits until the first commits.
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", [f"{f.rule}:{f.subject}"])
    # Kafka can deliver a message twice. By then a person may even have closed the alert.
    seen = conn.execute(
        "SELECT 1 FROM alerts WHERE rule = %s AND subject = %s AND %s = ANY(event_ids)", [f.rule, f.subject, event_id]
    ).fetchone()
    if seen:
        return None
    old = conn.execute(
        "SELECT id, severity, event_ids FROM alerts WHERE rule = %s AND subject = %s AND status <> 'closed' FOR UPDATE",
        [f.rule, f.subject],
    ).fetchone()
    if old is None:
        ids = list(dict.fromkeys([*f.event_ids, event_id]))
        alert_id = conn.execute(
            """INSERT INTO alerts (rule, subject, title, severity, event_ids, event_count, first_seen, last_seen,
                 trace_id)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
            [f.rule, f.subject, f.title, f.severity, ids[-MAX_IDS:], len(ids), at, at, log.trace_id.get()],
        ).fetchone()["id"]
        announce(conn, alert_id, "opened", f.title)
        return alert_id

    new = [i for i in dict.fromkeys([*f.event_ids, event_id]) if i not in old["event_ids"]]
    worse = f.severity > old["severity"]
    conn.execute(
        """UPDATE alerts SET event_ids = %s, event_count = event_count + %s, last_seen = greatest(last_seen, %s),
             first_seen = least(first_seen, %s), severity = greatest(severity, %s),
             title = CASE WHEN %s THEN %s ELSE title END, version = version + %s
           WHERE id = %s""",
        [(old["event_ids"] + new)[-MAX_IDS:], len(new), at, at, f.severity, worse, f.title, int(worse), old["id"]],
    )
    if worse:
        announce(conn, old["id"], "raised", f.title)
    return old["id"]


def announce(conn: Connection, alert_id: int, kind: str, title: str) -> None:
    """Goes in the same transaction as the alert, so there's never one without the other. The relay sends it on."""
    conn.execute("INSERT INTO activity (alert_id, kind, detail) VALUES (%s, %s, %s)", [alert_id, kind, title])
    conn.execute(
        "INSERT INTO outbox (topic, key, value, trace_id) VALUES ('alerts', %s, %s, %s)",
        [str(alert_id), Jsonb({"alert_id": alert_id, "kind": kind}), log.trace_id.get()],
    )
    logging.info("Alert %s %s", alert_id, kind)


if __name__ == "__main__":
    log.start("detector")
    pool.open()
    bus.Worker("detector", "events", handle).run()
