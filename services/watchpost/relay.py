"""Service 3: moves messages from the outbox table to Kafka. Run: python -m watchpost.relay"""

import logging
import signal
import threading

from . import bus, log
from .db import pool
from .health import Health

stopping = threading.Event()


def move(limit: int = 100) -> int:
    """If we stop after sending and before the commit, the messages go out twice. Their readers must allow for that."""
    with pool.connection() as conn:
        rows = conn.execute(
            """DELETE FROM outbox WHERE id IN
                 (SELECT id FROM outbox ORDER BY id LIMIT %s FOR UPDATE SKIP LOCKED)
               RETURNING id, topic, key, value, trace_id""",
            [limit],
        ).fetchall()
        for row in sorted(rows, key=lambda r: r["id"]):
            bus.send(row["topic"], [(row["key"], row["value"])], trace=row["trace_id"])
    return len(rows)


def waiting() -> int:
    with pool.connection() as conn:
        return conn.execute("SELECT count(*) AS n FROM outbox").fetchone()["n"]


def main() -> None:
    log.start("relay")
    pool.open()
    signal.signal(signal.SIGTERM, lambda *_: stopping.set())
    signal.signal(signal.SIGINT, lambda *_: stopping.set())
    health = Health("relay")
    health.serve()
    while not stopping.is_set():
        try:
            moved = move()
        except bus.TEMPORARY:
            logging.warning("Could not move messages. They are safe in the outbox", exc_info=True)
            moved = 0
            stopping.wait(2)
        for _ in range(moved):
            health.done(None)
        health.beat(waiting)
        if not moved:
            stopping.wait(0.3)


if __name__ == "__main__":
    main()
