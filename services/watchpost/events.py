"""The contract: what a system may send. Ingest checks it, and every service reads events through it."""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, IPvAnyAddress, TypeAdapter, field_validator

Name = Annotated[str, Field(min_length=1, max_length=120, pattern=r"^[^\x00-\x1f\x7f]+$")]


class Base(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: UUID  # chosen by the sender, who uses the same one when sending again
    at: AwareDatetime

    @field_validator("at")
    @classmethod
    def in_utc(cls, at: datetime) -> datetime:
        return at.astimezone(UTC)


class SignIn(Base):
    kind: Literal["sign_in"]
    user: Name
    ok: bool
    ip: IPvAnyAddress
    city: Name
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    agent: str = Field(default="", max_length=300)

    @property
    def subject(self) -> str:
        return self.user


class RoleChange(Base):
    kind: Literal["role_change"]
    actor: Name
    user: Name
    role: Name

    @property
    def subject(self) -> str:
        return self.user


class Connection(Base):
    kind: Literal["connection"]
    till: Name
    destination: Name
    sent_bytes: int = Field(ge=0)

    @property
    def subject(self) -> str:
        return self.till


Event = SignIn | RoleChange | Connection
# `kind` says which of the three it is, so a mistake is reported against the right one.
parse: TypeAdapter[Event] = TypeAdapter(Annotated[Event, Field(discriminator="kind")])


def check_time(event: Event) -> None:
    """Only on arrival. An event that waited a week in Kafka is still a good event."""
    now = datetime.now(UTC)
    if not now - timedelta(days=7) <= event.at <= now + timedelta(minutes=5):
        raise ValueError("at: must be in the last 7 days")
