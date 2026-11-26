"""Sign-up, login, logout and the current account."""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field, field_validator
from pymongo.errors import DuplicateKeyError

from . import db as database
from .billing import billing_summary
from .config import settings
from .security import (
    clear_session,
    client_ip,
    current_user,
    hash_password,
    issue_session,
    login_limiter,
    register_limiter,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    accept_terms: bool

    @field_validator("password")
    @classmethod
    def password_bytes(cls, value: str) -> str:
        if len(value.encode()) > 72:
            raise ValueError("La password è troppo lunga")
        return value


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


def public_user(user: dict) -> dict:
    return {"id": user["id"], "email": user["email"], "created_at": user.get("created_at")}


@router.post("/register", status_code=201)
async def register(payload: RegisterRequest, request: Request, response: Response):
    register_limiter.check(client_ip(request))
    if settings.registration_disabled:
        raise HTTPException(status_code=403, detail="Le registrazioni sono chiuse")
    if not payload.accept_terms:
        raise HTTPException(status_code=400, detail="Devi confermare di essere maggiorenne e accettare i termini")
    now = datetime.now(timezone.utc)
    user = {
        "id": str(uuid.uuid4()),
        "email": payload.email.lower(),
        "password_hash": hash_password(payload.password),
        "session_version": 0,
        "terms_accepted_at": now,
        "created_at": now,
    }
    try:
        await database.db.users.insert_one(user)
    except DuplicateKeyError:
        raise HTTPException(status_code=409, detail="Esiste già un account con questa email")
    issue_session(response, user)
    return {"user": public_user(user)}


@router.post("/login")
async def login(payload: LoginRequest, request: Request, response: Response):
    email = payload.email.lower()
    key = f"{client_ip(request)}|{email}"
    login_limiter.check(key)
    user = await database.db.users.find_one({"email": email})
    if not verify_password(payload.password, user.get("password_hash") if user else None):
        raise HTTPException(status_code=401, detail="Email o password non corretti")
    login_limiter.reset(key)
    issue_session(response, user)
    return {"user": public_user(user)}


@router.post("/logout")
async def logout(response: Response):
    clear_session(response)
    return {"ok": True}


@router.post("/logout-all")
async def logout_all(response: Response, user: dict = Depends(current_user)):
    """End every open session of this account (e.g. after using a shared computer)."""
    await database.db.users.update_one({"id": user["id"]}, {"$inc": {"session_version": 1}})
    clear_session(response)
    return {"ok": True}


@router.get("/me")
async def me(user: dict = Depends(current_user)):
    return {"user": public_user(user), "billing": await billing_summary(user)}
