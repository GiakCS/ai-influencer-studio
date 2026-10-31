"""Passwords, session cookie and the current-user dependency."""
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import HTTPException, Request, Response

from . import db as database
from .config import settings

COOKIE_NAME = "ais_session"
JWT_ALG = "HS256"
# Compared against when the email does not exist, so both paths take the same time
_DUMMY_HASH = bcrypt.hashpw(b"dummy-password", bcrypt.gensalt())


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str | None) -> bool:
    if not hashed:
        bcrypt.checkpw(password.encode()[:72], _DUMMY_HASH)
        return False
    try:
        return bcrypt.checkpw(password.encode()[:72], hashed.encode())
    except ValueError:
        return False


def issue_session(response: Response, user: dict) -> None:
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {
            "sub": user["id"],
            "ver": user.get("session_version", 0),
            "iat": now,
            "exp": now + timedelta(days=settings.session_days),
        },
        settings.jwt_secret,
        algorithm=JWT_ALG,
    )
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=settings.session_days * 86400,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
        path="/",
    )


def clear_session(response: Response) -> None:
    response.delete_cookie(COOKIE_NAME, path="/", secure=settings.secure_cookies, samesite="lax")


async def current_user(request: Request) -> dict:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        raise HTTPException(status_code=401, detail="Accesso richiesto")
    try:
        claims = jwt.decode(token, settings.jwt_secret, algorithms=[JWT_ALG])
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Sessione scaduta, accedi di nuovo")
    user = await database.db.users.find_one({"id": claims.get("sub")}, {"_id": 0, "password_hash": 0})
    if not user or user.get("session_version", 0) != claims.get("ver"):
        raise HTTPException(status_code=401, detail="Sessione scaduta, accedi di nuovo")
    return user


class RateLimiter:
    """Small in-memory sliding window, enough for a single-process demo."""

    def __init__(self, limit: int, window_s: int):
        self.limit, self.window_s = limit, window_s
        self.hits: dict[str, deque] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.monotonic()
        hits = self.hits[key]
        while hits and now - hits[0] > self.window_s:
            hits.popleft()
        if len(hits) >= self.limit:
            raise HTTPException(status_code=429, detail="Troppi tentativi. Riprova tra qualche minuto.")
        hits.append(now)

    def reset(self, key: str) -> None:
        self.hits.pop(key, None)


login_limiter = RateLimiter(limit=10, window_s=15 * 60)
register_limiter = RateLimiter(limit=20, window_s=60 * 60)


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"
