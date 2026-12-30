"""The numbers on the Health page: is the system keeping up, and is it useful?"""

from datetime import datetime

from psycopg import Connection
from pydantic import BaseModel

SERVICES = ["detector", "relay", "triage"]


class Service(BaseModel):
    name: str
    running: int  # copies that wrote a heartbeat in the last 15 seconds
    lag: int
    delay_ms: int
    failed: int  # in the last hour


class Minute(BaseModel):
    minute: datetime
    events: int


class Outcomes(BaseModel):
    """The last 30 days."""

    open: int
    closed: int
    median_minutes_to_close: float | None
    real_share: float | None  # of the closed alerts
    draft_agreement: float | None  # how often the draft was right, when it didn't say "unsure"


class Pipeline(BaseModel):
    services: list[Service]
    minutes: list[Minute]
    outcomes: Outcomes


def read(conn: Connection) -> Pipeline:
    services = conn.execute(
        """SELECT s.name, count(b.at) AS running, coalesce(sum(b.lag), 0)::bigint AS lag,
             coalesce(max(b.delay_ms), 0) AS delay_ms,
             (SELECT coalesce(sum(failed), 0) FROM minutes m
              WHERE m.service = s.name AND m.minute > now() - interval '1 hour')::int AS failed
           FROM unnest(%s::text[]) WITH ORDINALITY AS s(name, place)
           LEFT JOIN beats b ON b.service = s.name AND b.at > now() - interval '15 seconds'
           GROUP BY s.name, s.place ORDER BY s.place""",
        [SERVICES],
    ).fetchall()
    # Start from the clock, not from the data, so a minute without events shows as zero instead of disappearing.
    minutes = conn.execute(
        """SELECT t AS minute, coalesce(m.processed, 0) AS events
           FROM generate_series(date_trunc('minute', now()) - interval '59 minutes',
                                date_trunc('minute', now()), interval '1 minute') AS t
           LEFT JOIN minutes m ON m.minute = t AND m.service = 'detector' ORDER BY t"""
    ).fetchall()
    outcomes = conn.execute(
        """SELECT count(*) FILTER (WHERE a.status <> 'closed') AS open,
             count(*) FILTER (WHERE a.status = 'closed') AS closed,
             percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM a.closed_at - a.created_at) / 60)
               FILTER (WHERE a.status = 'closed') AS median_minutes_to_close,
             avg((a.verdict = 'real')::int) FILTER (WHERE a.status = 'closed')::float AS real_share,
             avg(((a.verdict = 'real') = (d.suggestion = 'real'))::int)
               FILTER (WHERE a.status = 'closed' AND d.suggestion <> 'unsure')::float AS draft_agreement
           FROM alerts a LEFT JOIN drafts d ON d.alert_id = a.id
           WHERE a.created_at > now() - interval '30 days'"""
    ).fetchone()
    return Pipeline(services=services, minutes=minutes, outcomes=outcomes)
