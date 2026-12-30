"""Service 1: takes events from other systems, checks them, and puts them in Kafka. It does nothing slow."""

import hashlib
import logging
from contextlib import asynccontextmanager
from typing import Annotated
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest
from pydantic import BaseModel, Field, ValidationError

from . import bus, log
from .db import pool
from .events import Event, check_time, parse

RECEIVED = Counter("watchpost_received_total", "Events received", ["result"])


@asynccontextmanager
async def lifespan(_: FastAPI):
    log.start("ingest")
    pool.open()
    yield
    pool.close()


app = FastAPI(title="Watchpost ingest", lifespan=lifespan)


def source(x_api_key: Annotated[str, Header(max_length=200)] = "") -> str:
    # These keys are long and random, so a fast hash is safe here. Passwords need a slow one.
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT id FROM sources WHERE key_hash = %s AND active", [hashlib.sha256(x_api_key.encode()).digest()]
        ).fetchone()
    if not row:
        raise HTTPException(401, "Unknown API key")
    return row["id"]


class Batch(BaseModel):
    events: list[dict] = Field(min_length=1, max_length=500)


class Rejected(BaseModel):
    index: int
    reason: str


class Receipt(BaseModel):
    accepted: int
    rejected: list[Rejected]
    trace_id: str


def check(raw: dict) -> Event:
    event = parse.validate_python(raw)
    check_time(event)
    return event


@app.post("/v1/events", status_code=202)
def receive(batch: Batch, source_id: Annotated[str, Depends(source)]) -> Receipt:
    """One bad event doesn't lose the good ones. Sending the same batch again is safe."""
    trace = uuid4().hex
    log.trace_id.set(trace)
    good, rejected = [], []
    for i, raw in enumerate(batch.events):
        try:
            good.append(check(raw))
        except ValidationError as e:
            first = e.errors(include_input=False, include_url=False)[0]
            rejected.append(Rejected(index=i, reason=f"{'.'.join(map(str, first['loc']))}: {first['msg']}"))
        except ValueError as e:
            rejected.append(Rejected(index=i, reason=str(e)))
    try:
        # The subject is the key, so events about one person or till stay in order.
        bus.send("events", [(e.subject, e.model_dump(mode="json")) for e in good])
    except bus.NotDelivered as e:
        raise HTTPException(503, "Could not store the events. Send them again.", {"Retry-After": "5"}) from e
    RECEIVED.labels("accepted").inc(len(good))
    RECEIVED.labels("rejected").inc(len(rejected))
    logging.info("%s sent %d events, %d rejected", source_id, len(batch.events), len(rejected))
    return Receipt(accepted=len(good), rejected=rejected, trace_id=trace)


@app.get("/live")
def live() -> str:
    return "ok"


@app.get("/ready")
def ready() -> str:
    """Can this copy do its job now? If not, it gets no traffic, but it isn't restarted."""
    try:
        bus.producer().list_topics(timeout=2)
        with pool.connection(timeout=2) as conn:
            conn.execute("SELECT 1")
    except bus.TEMPORARY as e:
        raise HTTPException(503, "Not ready") from e
    return "ok"


@app.get("/metrics")
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
