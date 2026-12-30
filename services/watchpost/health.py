"""How a worker is doing: /live and /metrics for machines, and a row in PostgreSQL for the Health page."""

import logging
import socket
import threading
import time
from collections import deque
from collections.abc import Callable
from datetime import UTC, datetime
from wsgiref.simple_server import WSGIRequestHandler, make_server

import psycopg
from confluent_kafka import KafkaException
from prometheus_client import Counter, Gauge, Histogram, make_wsgi_app

from .config import settings
from .db import pool

log = logging.getLogger(__name__)

HANDLED = Counter("watchpost_messages_total", "Messages handled", ["service", "result"])
DELAY = Histogram(
    "watchpost_delay_seconds", "From sent to handled", ["service"], buckets=[0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 30, 60]
)
LAG = Gauge("watchpost_lag_messages", "Messages waiting for this worker", ["service"])


class Health:
    def __init__(self, service: str):
        self.service, self.instance = service, socket.gethostname()
        self.last_loop = self.last_beat = time.monotonic()
        self.processed = self.failures = 0
        self.delays: deque[float] = deque(maxlen=200)

    def done(self, sent_at: str | None) -> None:
        self.processed += 1
        HANDLED.labels(self.service, "ok").inc()
        if sent_at:
            delay = max((datetime.now(UTC) - datetime.fromisoformat(sent_at)).total_seconds(), 0)
            self.delays.append(delay)
            DELAY.labels(self.service).observe(delay)

    def failed(self) -> None:
        self.failures += 1
        HANDLED.labels(self.service, "failed").inc()

    def beat(self, lag: Callable[[], int]) -> None:
        """Called on every turn of the worker's loop. Every five seconds it saves how things are going."""
        self.last_loop = time.monotonic()
        if self.last_loop - self.last_beat < 5:
            return
        self.last_beat = self.last_loop
        try:
            self.save(lag())
        except (psycopg.Error, KafkaException):
            log.warning("Could not save the heartbeat", exc_info=True)  # the counts are kept for the next one

    def save(self, lag: int) -> None:
        LAG.labels(self.service).set(lag)
        slow = sorted(self.delays)[int(len(self.delays) * 0.95)] if self.delays else 0
        with pool.connection() as conn:
            conn.execute(
                """INSERT INTO beats (service, instance, lag, delay_ms) VALUES (%s, %s, %s, %s)
                   ON CONFLICT (service, instance)
                   DO UPDATE SET at = now(), lag = excluded.lag, delay_ms = excluded.delay_ms""",
                [self.service, self.instance, lag, round(slow * 1000)],
            )
            conn.execute(
                """INSERT INTO minutes AS m VALUES (%s, date_trunc('minute', now()), %s, %s)
                   ON CONFLICT (service, minute) DO UPDATE
                   SET processed = m.processed + excluded.processed, failed = m.failed + excluded.failed""",
                [self.service, self.processed, self.failures],
            )
            conn.execute("DELETE FROM beats WHERE at < now() - interval '1 day'")
            conn.execute("DELETE FROM minutes WHERE minute < now() - interval '7 days'")
        self.processed = self.failures = 0

    def serve(self) -> None:
        """Answers in a second thread, so it can tell when the first one is stuck."""
        metrics = make_wsgi_app()

        def app(environ, start_response):
            if environ["PATH_INFO"] == "/metrics":
                return metrics(environ, start_response)
            alive = time.monotonic() - self.last_loop < 120
            start_response("200 OK" if alive else "503 Service Unavailable", [("Content-Type", "text/plain")])
            return [b"ok" if alive else b"stuck"]

        class Quiet(WSGIRequestHandler):
            def log_message(self, *_):
                pass

        server = make_server("", settings.health_port, app, handler_class=Quiet)
        threading.Thread(target=server.serve_forever, daemon=True).start()
