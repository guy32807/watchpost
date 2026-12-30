"""Reading and changing alerts. Each change is one transaction, together with its line in the activity list."""

from fastapi import HTTPException
from psycopg import Connection

from .auth import Person

PAGE = 25
COLUMNS = """a.id, a.rule, a.subject, a.title, a.severity, a.status, a.verdict, a.event_count,
  a.first_seen, a.last_seen, a.created_at, a.closed_at, a.version, a.trace_id, a.owner_id::text, p.name AS owner_name"""


def page(
    conn: Connection, me: Person, closed: bool, severity: int, mine: bool, q: str, before: tuple[int, int] | None
) -> dict:
    where = ["a.status = 'closed'" if closed else "a.status <> 'closed'", "a.severity >= %(severity)s"]
    if mine:
        where.append("a.owner_id = %(me)s")
    if q:
        where.append("strpos(lower(a.title), lower(%(q)s)) > 0")
    if before:
        # Carry on after the last row we showed. With OFFSET, a new alert would push one onto two pages.
        where.append("(a.severity, a.id) < (%(before_severity)s, %(before_id)s)")
    before_severity, before_id = before or (0, 0)
    rows = conn.execute(
        # Every piece of `where` is fixed text from above. What the user typed only travels as a parameter.
        f"""SELECT {COLUMNS} FROM alerts a LEFT JOIN people p ON p.id = a.owner_id
            WHERE {" AND ".join(where)} ORDER BY a.severity DESC, a.id DESC LIMIT {PAGE + 1}""",  # noqa: S608
        {"severity": severity, "me": me.id, "q": q, "before_severity": before_severity, "before_id": before_id},
    ).fetchall()
    more = len(rows) > PAGE
    rows = rows[:PAGE]
    return {"items": rows, "next": f"{rows[-1]['severity']}-{rows[-1]['id']}" if more else None}


def find(conn: Connection, alert_id: int) -> dict:
    row = conn.execute(
        f"""SELECT {COLUMNS}, a.event_ids FROM alerts a LEFT JOIN people p ON p.id = a.owner_id
            WHERE a.id = %s""",  # noqa: S608
        [alert_id],
    ).fetchone()
    if not row:
        raise HTTPException(404, "There is no such alert.")
    return row


def draft(conn: Connection, alert_id: int) -> dict | None:
    return conn.execute(
        "SELECT suggestion, summary, reasons, steps, written_by, at FROM drafts WHERE alert_id = %s", [alert_id]
    ).fetchone()


def activity(conn: Connection, alert_id: int) -> list[dict]:
    return conn.execute(
        """SELECT v.id, v.kind, v.detail, v.at, p.name AS person FROM activity v
           LEFT JOIN people p ON p.id = v.person_id WHERE v.alert_id = %s ORDER BY v.id""",
        [alert_id],
    ).fetchall()


def add_activity(conn: Connection, alert_id: int, me: Person, kind: str, detail: str = "") -> None:
    conn.execute(
        "INSERT INTO activity (alert_id, person_id, kind, detail) VALUES (%s, %s, %s, %s)",
        [alert_id, me.id, kind, detail],
    )


def claim(conn: Connection, me: Person, alert_id: int, version: int) -> None:
    done = conn.execute(
        """UPDATE alerts SET owner_id = %s, status = 'working', version = version + 1
           WHERE id = %s AND version = %s AND status <> 'closed'""",
        [me.id, alert_id, version],
    ).rowcount
    if not done:
        changed(conn, alert_id)
    add_activity(conn, alert_id, me, "claimed")


def close(conn: Connection, me: Person, alert_id: int, version: int, verdict: str, note: str) -> None:
    alert = find(conn, alert_id)
    if alert["owner_id"] != me.id and me.role != "lead":
        raise HTTPException(403, "Claim this alert before you close it.")
    done = conn.execute(
        """UPDATE alerts SET status = 'closed', verdict = %s, closed_at = now(), version = version + 1
           WHERE id = %s AND version = %s AND status <> 'closed'""",
        [verdict, alert_id, version],
    ).rowcount
    if not done:
        changed(conn, alert_id)
    add_activity(conn, alert_id, me, "closed", f"{verdict}: {note}")


def changed(conn: Connection, alert_id: int) -> None:
    """The page showed an older version. The user must look again before deciding."""
    now = find(conn, alert_id)
    who = f" {now['owner_name']} has it now." if now["owner_name"] else ""
    raise HTTPException(409, f"This alert changed while you were looking at it.{who} Check it, then try again.")
