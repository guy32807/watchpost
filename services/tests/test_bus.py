"""Through the real Kafka."""

import json
import threading
import time
from uuid import uuid4

import psycopg
import pytest
from confluent_kafka import Consumer
from prometheus_client import REGISTRY

from watchpost import bus, practice, replay
from watchpost.config import settings
from watchpost.log import trace_id


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(bus, "WAITS", [0.01, 0.01])


def work(handle, topic="events", name=None, until=lambda: True, seconds=40):
    """Runs a worker until something is true."""
    worker = bus.Worker(name or f"test-{uuid4().hex}", topic, handle)
    errors = []

    def run():
        try:
            worker.loop()
        except Exception as e:
            errors.append(e)

    thread = threading.Thread(target=run)
    thread.start()
    end = time.monotonic() + seconds
    while time.monotonic() < end and not until() and thread.is_alive():
        time.sleep(0.05)
    worker.stop()
    thread.join(10)
    return worker, errors


def test_a_message_arrives_with_its_trace_id():
    mark, got = uuid4().hex, []

    def handle(message):
        if message.get("mark") == mark:
            got.append((message["n"], trace_id.get()))

    bus.send("events", [("same-key", {"mark": mark, "n": n}) for n in range(20)], trace="trace-1")
    _, errors = work(handle, until=lambda: len(got) == 20)
    assert not errors
    assert got == [(n, "trace-1") for n in range(20)]  # one key, so in order


def test_a_bad_message_steps_aside_and_can_be_sent_again():
    mark, good = uuid4().hex, []

    def handle(message):
        if message.get("mark") == mark:
            if message["n"] == 1 and len(good) < 3:
                raise KeyError("a bug")
            good.append(message["n"])

    bus.send("events", [("k", {"mark": mark, "n": n}) for n in range(3)])
    name = f"test-{uuid4().hex}"
    _, errors = work(handle, name=name, until=lambda: len(good) == 2)
    assert not errors and good == [0, 2]
    assert REGISTRY.get_sample_value("watchpost_messages_total", {"service": name, "result": "failed"}) == 1

    good.append("fixed")
    waiting = replay.replay(only_list=True)
    assert waiting >= 1 and replay.replay() == waiting and replay.replay() == 0
    work(handle, name=name, until=lambda: 1 in good)
    assert good[-1] == 1


def test_when_the_database_is_down_nothing_is_lost():
    mark, tries, name = uuid4().hex, [], f"test-{uuid4().hex}"
    bus.send("events", [("k", {"mark": mark})])

    def down(message):
        if message.get("mark") == mark:
            tries.append(1)
            raise psycopg.OperationalError("down")

    _, errors = work(down, name=name, until=lambda: False, seconds=15)
    assert isinstance(errors[0], psycopg.OperationalError) and len(tries) == 3  # it stopped, to be restarted

    seen = []
    work(lambda m: seen.append(m.get("mark")), name=name, until=lambda: mark in seen)
    assert mark in seen


def test_lag_counts_what_is_waiting():
    worker, _ = work(lambda m: None, name=f"test-{uuid4().hex}", until=lambda: False, seconds=0.1)
    bus.send("events", [(str(n), practice.everyday()) for n in range(10)])
    worker = bus.Worker(f"test-{uuid4().hex}", "events", lambda m: None)
    worker.consumer.subscribe([settings.prefix + "events"])
    first = None
    end = time.monotonic() + 15
    while first is None and time.monotonic() < end:
        first = worker.consumer.poll(0.5)
    assert first is not None and worker.lag() >= 1
    worker.consumer.close()


def test_dead_letters_say_what_went_wrong():
    mark = uuid4().hex

    def handle(message):
        if message.get("mark") == mark:
            raise ValueError("no such thing")

    bus.send("events", [("k", {"mark": mark})])
    worker = bus.Worker(f"test-{uuid4().hex}", "events", handle)
    thread = threading.Thread(target=worker.loop)
    thread.start()
    reader = Consumer({"bootstrap.servers": settings.kafka, "group.id": f"test-{uuid4().hex}",
                       "auto.offset.reset": "earliest"})  # fmt: skip
    reader.subscribe([settings.prefix + "dead"])
    note, end = None, time.monotonic() + 20
    while note is None and time.monotonic() < end:
        message = reader.poll(0.5)
        if message and not message.error() and mark in message.value().decode():
            note = json.loads(message.value())
    worker.stop()
    thread.join(10)
    reader.close()
    assert note["error"] == "ValueError: no such thing" and note["topic"] == "events"
