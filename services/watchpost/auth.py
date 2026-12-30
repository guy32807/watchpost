"""Sign-in for analysts. The browser holds a random token, and the database holds only its hash."""

import hashlib
import hmac
import os
import secrets
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from .config import settings
from .db import pool

COOKIE = "watchpost_session"
HOURS = 10
TRIES = 10


def hash_password(password: str, salt: bytes | None = None) -> str:
    """Slow and hungry for memory on purpose, so a stolen list takes too long to guess."""
    salt = salt or os.urandom(16)
    return f"{salt.hex()}${hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=5).hex()}"


NOBODY = hash_password(secrets.token_hex())


def _hash(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


class SignInForm(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)


class Person(BaseModel):
    id: str
    name: str
    role: str


def sign_in(form: SignInForm, response: Response) -> Person:
    email = form.email.strip().lower()
    with pool.connection() as conn:
        failures = conn.execute(
            "SELECT count(*) AS n FROM sign_in_failures WHERE email = %s AND at > now() - interval '10 minutes'",
            [email],
        ).fetchone()["n"]
        if failures >= TRIES:
            raise HTTPException(429, "Too many tries. Wait ten minutes.", {"Retry-After": "600"})
        row = conn.execute(
            "SELECT id::text, name, role, password_hash FROM people WHERE email = %s", [email]
        ).fetchone()
    # Do the same slow work for an unknown address, so the time taken doesn't show who has an account.
    stored = row["password_hash"] if row else NOBODY
    right = hmac.compare_digest(hash_password(form.password, bytes.fromhex(stored.split("$")[0])), stored)
    with pool.connection() as conn:
        if row and right:
            token = secrets.token_urlsafe(32)
            conn.execute(
                "INSERT INTO sessions VALUES (%s, %s, now() + make_interval(hours => %s))",
                [_hash(token), row["id"], HOURS],
            )
            conn.execute("DELETE FROM sessions WHERE expires_at < now()")
            conn.execute("DELETE FROM sign_in_failures WHERE at < now() - interval '1 day'")
        else:
            conn.execute("INSERT INTO sign_in_failures (email) VALUES (%s)", [email])
    if not (row and right):
        raise HTTPException(401, "That email and password don't match.")
    # Scripts can't read this cookie, and the browser doesn't send it with requests that start on other sites.
    response.set_cookie(
        COOKIE, token, max_age=HOURS * 3600, httponly=True, samesite="strict", secure=settings.secure_cookies
    )
    return Person(**row)


def sign_out(response: Response, watchpost_session: Annotated[str, Cookie()] = "") -> None:
    with pool.connection() as conn:
        conn.execute("DELETE FROM sessions WHERE token_hash = %s", [_hash(watchpost_session)])
    response.delete_cookie(COOKIE)


def current(watchpost_session: Annotated[str, Cookie()] = "") -> Person:
    with pool.connection() as conn:
        row = conn.execute(
            """SELECT p.id::text, p.name, p.role FROM sessions s JOIN people p ON p.id = s.person_id
               WHERE s.token_hash = %s AND s.expires_at > now()""",
            [_hash(watchpost_session)],
        ).fetchone()
    if not row:
        raise HTTPException(401, "Please sign in.")
    return Person(**row)


Me = Annotated[Person, Depends(current)]


def lead(me: Me) -> Person:
    if me.role != "lead":
        raise HTTPException(403, "Only a team lead can do this.")
    return me


Lead = Annotated[Person, Depends(lead)]
