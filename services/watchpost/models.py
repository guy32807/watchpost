"""What the console's API takes and returns. The demo in the browser uses the same models."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints

PAGE = 25  # alerts in one answer
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class Person(BaseModel):
    id: str
    name: str
    role: str


class Session(Person):
    practice: list[str]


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
