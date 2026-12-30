"""Kafka: sending messages and knowing they arrived, and a worker that handles each message at least once."""

import json
import logging
import signal
import time
from collections.abc import Callable
from datetime import UTC, datetime
from functools import cache

import psycopg
from confluent_kafka import Consumer, KafkaException, Message, Producer
from pymongo.errors import ConnectionFailure, ExecutionTimeout

from .config import settings
from .health import Health
from .log import trace_id

log = logging.getLogger(__name__)

# The message is fine, but something we depend on isn't. Trying again can work.
TEMPORARY = (psycopg.OperationalError, ConnectionFailure, ExecutionTimeout, KafkaException)
WAITS = [0.5, 1, 2, 4, 8]


class NotDelivered(KafkaException):
    pass


@cache
def producer() -> Producer:
    # Every copy of the data must confirm, and Kafka drops duplicates that come from our own retries.
    return Producer(
        {"bootstrap.servers": settings.kafka, "acks": "all", "enable.idempotence": True, "linger.ms": 5,
         "message.timeout.ms": 10_000}
    )  # fmt: skip


def send(topic: str, messages: list[tuple[str, dict]], trace: str | None = None) -> None:
    """Returns once Kafka has all of them, or raises. After an error, some may still have arrived."""
    answers = []
    headers = {"trace_id": trace or trace_id.get(), "sent_at": datetime.now(UTC).isoformat()}
    p = producer()
    try:
        for key, value in messages:
            p.produce(settings.prefix + topic, json.dumps(value), key, headers=headers,
                      on_delivery=lambda error, _: answers.append(error))  # fmt: skip
            p.poll(0)
    except BufferError as e:
        raise NotDelivered("Too many messages are waiting to be sent") from e
    end = time.monotonic() + 12
    while len(answers) < len(messages) and time.monotonic() < end:
        p.poll(0.05)
    failed = len(messages) - answers.count(None)
    if failed:
        raise NotDelivered(f"{failed} of {len(messages)} messages were not confirmed")


class Worker:
    """Reads one topic. Copies with the same name share the partitions between them."""

    def __init__(self, name: str, topic: str, handle: Callable[[dict], None]):
        self.name, self.topic, self.handle = name, topic, handle
        self.running = True
        self.health = Health(name)
        self.consumer = Consumer(
            {
                "bootstrap.servers": settings.kafka,
                "group.id": settings.prefix + name,
                "auto.offset.reset": "earliest",
                # Our place is saved in the background, but only up to the messages we have finished.
                "enable.auto.offset.store": False,
            }
        )

    def stop(self, *_) -> None:
        self.running = False

    def run(self) -> None:
        signal.signal(signal.SIGTERM, self.stop)
        signal.signal(signal.SIGINT, self.stop)
        self.health.serve()
        self.loop()

    def loop(self) -> None:
        self.consumer.subscribe([settings.prefix + self.topic])
        log.info("Reading %s", self.topic)
        try:
            while self.running:
                message = self.consumer.poll(0.5)
                if message is not None and message.error():
                    log.warning("Kafka: %s", message.error())
                elif message is not None:
                    self.take(message)
                    self.consumer.store_offsets(message)
                self.health.beat(self.lag)
        finally:
            self.consumer.close()  # saves our place, and lets another copy take over at once

    def take(self, message: Message) -> None:
        headers = {k: v.decode() for k, v in message.headers() or []}
        trace_id.set(headers.get("trace_id", ""))
        for wait in [*WAITS, None]:
            try:
                self.handle(json.loads(message.value()))
                self.health.done(headers.get("sent_at"))
                return
            except TEMPORARY:
                if wait is None:
                    raise  # stop. The message isn't marked as done, so the next copy starts with it
                log.warning("Something we need is not answering. Trying again in %s s", wait, exc_info=True)
                time.sleep(wait)
            except Exception as e:  # this message will never work, and the ones behind it are waiting
                log.exception("Moved a message to the dead letters")
                note = {
                    "topic": self.topic,
                    "key": (message.key() or b"").decode(errors="replace"),
                    "value": message.value().decode(errors="replace"),
                    "error": f"{type(e).__name__}: {e}"[:500],
                }
                send("dead", [(self.name, note)])
                self.health.failed()
                return

    def lag(self) -> int:
        waiting = 0
        places = self.consumer.position(self.consumer.assignment())
        if any(place.offset < 0 for place in places):  # nothing read yet since we started, so use the saved place
            places = self.consumer.committed(places, timeout=5)
        for place in places:
            low, high = self.consumer.get_watermark_offsets(place, cached=True)
            if high >= 0:
                waiting += high - (place.offset if place.offset >= 0 else low)
        return max(waiting, 0)
