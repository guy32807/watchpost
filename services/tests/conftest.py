"""Tests use the real Kafka, PostgreSQL and MongoDB from compose.yaml, with names of their own.

docker compose up -d --wait kafka postgres mongo
"""

import os

NAME = "test-" + os.environ.get("PYTEST_XDIST_WORKER", "one")  # tests run in several processes at once
BASE = f"localhost:5744/{NAME}"
os.environ.update(
    WATCHPOST_DATABASE_URL=f"postgresql://watchpost_app:practice-only@{BASE}",
    WATCHPOST_OWNER_URL=f"postgresql://postgres:practice-only@{BASE}",
    WATCHPOST_MONGO_DATABASE=NAME,
    WATCHPOST_PREFIX=f"{NAME}-",
    WATCHPOST_PRACTICE_KEY="test-source-key",
    WATCHPOST_AI_ENABLED="false",
)

import psycopg  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from watchpost import console, db, detector, ingest, setup, store  # noqa: E402
from watchpost.config import settings  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def stores():
    with psycopg.connect("postgresql://postgres:practice-only@localhost:5744/postgres", autocommit=True) as conn:
        conn.execute("SELECT pg_advisory_lock(1)")  # the processes share the app's user, so one at a time
        conn.execute(f'DROP DATABASE IF EXISTS "{NAME}" WITH (FORCE)')
        conn.execute(f'CREATE DATABASE "{NAME}"')
        setup.main()
    db.pool.open()
    yield
    db.pool.close()


@pytest.fixture(autouse=True)
def clean(stores):
    with psycopg.connect(settings.owner_url) as conn:
        conn.execute("TRUNCATE alerts, activity, outbox, drafts, sessions, sign_in_failures, beats, minutes CASCADE")
    store.events().delete_many({})


@pytest.fixture
def owner():
    with psycopg.connect(settings.owner_url, autocommit=True) as conn:
        yield conn


def signed_in(name: str) -> TestClient:
    client = TestClient(console.app)
    answer = client.post("/api/session", json={"email": f"{name}@northlane.test", "password": "practice-only"})
    assert answer.status_code == 200, answer.text
    return client


@pytest.fixture
def ana():
    return signed_in("ana")


@pytest.fixture
def ben():
    return signed_in("ben")


@pytest.fixture
def sender():
    return TestClient(ingest.app, headers={"X-Api-Key": "test-source-key"})


def detect(events: list[dict]) -> None:
    for event in events:
        detector.handle(event)
