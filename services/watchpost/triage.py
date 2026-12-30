"""Service 4: writes a first draft for each new alert. Run: python -m watchpost.triage"""

import logging

from psycopg.types.json import Jsonb

from . import ai, bus, log, store
from .db import pool


def handle(message: dict) -> None:
    alert_id = message["alert_id"]
    with pool.connection() as conn:
        alert = conn.execute("SELECT * FROM alerts WHERE id = %s", [alert_id]).fetchone()
        old = conn.execute("SELECT severity FROM drafts WHERE alert_id = %s", [alert_id]).fetchone()
    if alert is None:
        raise ValueError(f"There is no alert {alert_id}")
    # A repeated message must not pay for a second draft. A more severe alert does need a new one.
    if alert["status"] == "closed" or (old and old["severity"] >= alert["severity"]):
        return
    # No transaction is open here: the model can take many seconds, and a connection shouldn't wait for it.
    draft = ai.draft(alert, store.get(alert["event_ids"]))
    with pool.connection() as conn:
        saved = conn.execute(
            """INSERT INTO drafts AS d (alert_id, severity, suggestion, summary, reasons, steps, written_by)
               VALUES (%s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (alert_id) DO UPDATE
               SET severity = excluded.severity, suggestion = excluded.suggestion, summary = excluded.summary,
                   reasons = excluded.reasons, steps = excluded.steps, written_by = excluded.written_by, at = now()
               WHERE d.severity < excluded.severity""",
            [alert_id, alert["severity"], draft.suggestion, draft.summary, Jsonb(draft.reasons), Jsonb(draft.steps),
             draft.written_by],
        ).rowcount  # fmt: skip
        if saved:
            conn.execute(
                "INSERT INTO activity (alert_id, kind, detail) VALUES (%s, 'drafted', %s)", [alert_id, draft.written_by]
            )
    logging.info("Draft for alert %s by %s", alert_id, draft.written_by)


if __name__ == "__main__":
    log.start("triage")
    pool.open()
    bus.Worker("triage", "alerts", handle).run()
