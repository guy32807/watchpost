"""Prepares the databases and Kafka, and is safe to run again. Run: python -m watchpost.setup"""

import hashlib
import logging
from pathlib import Path

import psycopg
from confluent_kafka import KafkaError, KafkaException
from confluent_kafka.admin import AdminClient, NewTopic
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

from . import log, store
from .auth import hash_password
from .config import settings

FOLDER = Path(__file__).resolve().parent.parent / "migrations"
# A key always goes to the same partition, which keeps its messages in order. More partitions allow more workers.
TOPICS = {"events": 6, "alerts": 3, "dead": 1}
PRACTICE_PEOPLE = [("ana@northlane.test", "Ana", "lead"), ("ben@northlane.test", "Ben", "analyst"),
                   ("cho@northlane.test", "Cho", "analyst")]  # fmt: skip


def migrate() -> list[str]:
    """Applies the SQL files this database hasn't had yet, in order."""
    applied = []
    with psycopg.connect(settings.owner_url, autocommit=True) as conn:
        conn.execute("SELECT pg_advisory_lock(5744)")  # a second copy waits here, then finds nothing left to do
        make_app_user(conn)
        conn.execute("CREATE TABLE IF NOT EXISTS migrations (name text PRIMARY KEY)")
        done = {name for (name,) in conn.execute("SELECT name FROM migrations")}
        for file in sorted(FOLDER.glob("*.sql")):
            if file.name not in done:
                with conn.transaction():  # the change and the note that it happened succeed or fail together
                    conn.execute(file.read_text())
                    conn.execute("INSERT INTO migrations (name) VALUES (%s)", [file.name])
                applied.append(file.name)
    return applied


def make_app_user(conn: psycopg.Connection) -> None:
    """The services sign in as a user with few rights. Its password comes from the settings, not from a file in Git."""
    app = conninfo_to_dict(settings.database_url)
    exists = conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [app["user"]]).fetchone()
    command = "ALTER ROLE {} LOGIN PASSWORD {}" if exists else "CREATE ROLE {} LOGIN PASSWORD {}"
    conn.execute(sql.SQL(command).format(sql.Identifier(app["user"]), sql.Literal(app["password"])))


def make_topics() -> None:
    admin = AdminClient({"bootstrap.servers": settings.kafka})
    topics = [NewTopic(settings.prefix + name, partitions, 1) for name, partitions in TOPICS.items()]
    for result in admin.create_topics(topics).values():
        try:
            result.result()
        except KafkaException as e:
            if e.args[0].code() != KafkaError.TOPIC_ALREADY_EXISTS:
                raise


def add_practice_accounts() -> None:
    with psycopg.connect(settings.owner_url) as conn:
        for email, name, role in PRACTICE_PEOPLE:
            conn.execute(
                "INSERT INTO people (email, name, role, password_hash) VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING",
                [email, name, role, hash_password("practice-only")],
            )
        conn.execute(
            """INSERT INTO sources (id, name, key_hash) VALUES ('practice', 'Practice events', %s)
               ON CONFLICT (id) DO UPDATE SET key_hash = excluded.key_hash""",
            [hashlib.sha256(settings.practice_key.encode()).digest()],
        )


def main() -> None:
    log.start("setup")
    logging.info("Migrations applied: %s", ", ".join(migrate()) or "nothing new")
    make_topics()
    store.make_indexes()
    if settings.practice_key:
        add_practice_accounts()
    logging.info("Ready")


if __name__ == "__main__":
    main()
