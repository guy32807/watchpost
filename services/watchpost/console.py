"""Service 5: the API behind the analysts' web pages."""

import logging
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated, Literal

import httpx
from fastapi import FastAPI, HTTPException, Path, Query, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, StringConstraints

from . import ai, alerts, auth, bus, log, pipeline, practice, store
from .auth import Lead, Me, Person
from .config import settings
from .db import pool


@asynccontextmanager
async def lifespan(_: FastAPI):
    log.start("console")
    pool.open()
    yield
    pool.close()


app = FastAPI(title="Watchpost console", lifespan=lifespan)
AlertId = Annotated[int, Path(ge=1, le=2**63 - 1)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class Alert(BaseModel):
    id: int
    rule: str
    subject: str
    title: str
    severity: int
    status: Literal["new", "working", "closed"]
    verdict: Literal["real", "harmless", "mistake"] | None
    event_count: int
    first_seen: datetime
    last_seen: datetime
    created_at: datetime
    closed_at: datetime | None
    version: int
    trace_id: str
    owner_id: str | None
    owner_name: str | None


class AlertPage(BaseModel):
    items: list[Alert]
    next: str | None


class Reason(BaseModel):
    text: str
    event_id: str


class Draft(BaseModel):
    suggestion: Literal["real", "harmless", "unsure"]
    summary: str
    reasons: list[Reason]
    steps: list[str]
    written_by: str
    at: datetime


class Activity(BaseModel):
    id: int
    kind: str
    detail: str
    at: datetime
    person: str | None


class AlertDetail(Alert):
    events: list[dict]
    draft: Draft | None
    activity: list[Activity]


class Claim(BaseModel):
    version: int


class Close(BaseModel):
    version: int
    verdict: Literal["real", "harmless", "mistake"]
    note: Text


class Note(BaseModel):
    text: Text


app.post("/api/session")(auth.sign_in)
app.delete("/api/session", status_code=204)(auth.sign_out)


class Session(Person):
    practice: list[str]


@app.get("/api/me")
def me(person: Me) -> Session:
    show = settings.practice_key and person.role == "lead"
    return Session(**person.model_dump(), practice=list(practice.ATTACKS) if show else [])


@app.get("/api/alerts")
def list_alerts(
    person: Me,
    closed: bool = False,
    severity: Annotated[int, Query(ge=1, le=4)] = 1,
    mine: bool = False,
    q: Annotated[str, Query(max_length=100)] = "",
    before: Annotated[str, Query(pattern=r"^[1-4]-\d{1,18}$")] | None = None,
) -> AlertPage:
    place = tuple(map(int, before.split("-"))) if before else None
    with pool.connection() as conn:
        return AlertPage(**alerts.page(conn, person, closed, severity, mine, q.strip(), place))


def detail(alert_id: int) -> AlertDetail:
    with pool.connection() as conn:
        alert = alerts.find(conn, alert_id)
        draft, activity = alerts.draft(conn, alert_id), alerts.activity(conn, alert_id)
    if draft:
        draft["steps"] = [ai.STEPS[s] for s in draft["steps"] if s in ai.STEPS]
    return AlertDetail(**alert, events=store.get(alert["event_ids"]), draft=draft, activity=activity)


@app.get("/api/alerts/{alert_id}")
def get_alert(alert_id: AlertId, _: Me) -> AlertDetail:
    return detail(alert_id)


@app.post("/api/alerts/{alert_id}/claim")
def claim(alert_id: AlertId, body: Claim, person: Me) -> AlertDetail:
    with pool.connection() as conn:
        alerts.claim(conn, person, alert_id, body.version)
    return detail(alert_id)


@app.post("/api/alerts/{alert_id}/close")
def close(alert_id: AlertId, body: Close, person: Me) -> AlertDetail:
    with pool.connection() as conn:
        alerts.close(conn, person, alert_id, body.version, body.verdict, body.note)
    return detail(alert_id)


@app.post("/api/alerts/{alert_id}/notes", status_code=201)
def add_note(alert_id: AlertId, body: Note, person: Me) -> AlertDetail:
    with pool.connection() as conn:
        alerts.find(conn, alert_id)
        alerts.add_activity(conn, alert_id, person, "note", body.text)
    return detail(alert_id)


@app.get("/api/pipeline")
def get_pipeline(_: Me) -> pipeline.Pipeline:
    with pool.connection() as conn:
        return pipeline.read(conn)


@app.post("/api/practice/{attack}", status_code=202)
def start_practice(attack: str, person: Lead) -> dict[str, int]:
    if not settings.practice_key or attack not in practice.ATTACKS:
        raise HTTPException(404, "There is no such practice attack.")
    try:
        sent = practice.send(practice.ATTACKS[attack]())
    except httpx.HTTPError as e:
        raise HTTPException(502, "The ingest service didn't answer.") from e
    logging.info("%s started the practice attack %s", person.name, attack)
    return {"events": sent}


@app.get("/live")
def live() -> str:
    return "ok"


@app.get("/ready")
def ready() -> str:
    try:
        with pool.connection(timeout=2) as conn:
            conn.execute("SELECT 1")
    except bus.TEMPORARY as e:
        raise HTTPException(503, "Not ready") from e
    return "ok"


@app.get("/metrics")
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
