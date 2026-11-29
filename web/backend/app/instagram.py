"""Collegamento con Instagram (API di Instagram con login Instagram) e pubblicazione dei post del blog.

Flusso, dalla documentazione Meta:
1. l'admin apre https://www.instagram.com/oauth/authorize e autorizza l'app;
2. Instagram torna su /api/integrations/instagram/callback con un `code` (valido 1 ora, monouso);
3. il server scambia il code con un token breve, poi con un token da 60 giorni, che rinnova da solo;
4. per pubblicare: contenitore (POST /{ig_id}/media con image_url) → attesa di status_code
   FINISHED → POST /{ig_id}/media_publish.

Instagram scarica la foto da un indirizzo pubblico e accetta solo JPEG con proporzioni tra
4:5 e 1.91:1: le foto del blog sono 3:4, quindi /media/{id}.jpg le ritaglia al centro.
"""
import asyncio
import base64
import hashlib
import io
import logging
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx
import jwt
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse, Response

from . import db as database
from .blog import require_blog_admin
from .config import settings

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/integrations/instagram", tags=["instagram"])

AUTHORIZE_URL = "https://www.instagram.com/oauth/authorize"
TOKEN_URL = "https://api.instagram.com/oauth/access_token"
GRAPH = "https://graph.instagram.com"
API_VERSION = "v27.0"
SCOPES = "instagram_business_basic,instagram_business_content_publish"
STATE_PURPOSE = "instagram-connect"
STATE_TTL = timedelta(minutes=10)
REFRESH_AFTER = timedelta(days=1)   # Meta rinnova solo token vecchi di almeno 24 ore
HTTP_TIMEOUT_S = 30
POLL_INTERVAL_S = 3                 # attesa tra due controlli dello stato del contenitore
POLL_ATTEMPTS = 20                  # circa un minuto, poi si rinuncia
_transport = None                   # nei test: httpx.MockTransport con un finto server Meta

MIN_RATIO = 4 / 5      # verticale massimo accettato nel feed
MAX_RATIO = 1.91       # orizzontale massimo accettato nel feed
MAX_SIDE = 1440        # oltre questa larghezza Instagram ridimensiona comunque
JPEG_QUALITY = 90


# ---------------- Immagini ----------------
def fit_for_instagram(data: bytes) -> bytes:
    """Ritaglia al centro nelle proporzioni accettate dal feed e rimpicciolisce oltre 1440 px."""
    from PIL import Image

    image = Image.open(io.BytesIO(data)).convert("RGB")
    width, height = image.size
    ratio = width / height
    if ratio < MIN_RATIO:      # troppo verticale: taglia sopra e sotto
        new_height = round(width / MIN_RATIO)
        top = (height - new_height) // 2
        image = image.crop((0, top, width, top + new_height))
    elif ratio > MAX_RATIO:    # troppo orizzontale: taglia ai lati
        new_width = round(height * MAX_RATIO)
        left = (width - new_width) // 2
        image = image.crop((left, 0, left + new_width, height))
    if image.width > MAX_SIDE:
        image = image.resize((MAX_SIDE, round(image.height * MAX_SIDE / image.width)), Image.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=JPEG_QUALITY, optimize=True)
    return buffer.getvalue()


@router.get("/media/{image_id}.jpg")
async def instagram_media(image_id: str):
    """Versione per Instagram della foto di un post pubblicato: Meta la scarica da qui."""
    if not await database.db.blog_posts.find_one({"image_id": image_id, "status": "published"}, {"_id": 1}):
        raise HTTPException(status_code=404, detail="Immagine non trovata")
    doc = await database.db.images.find_one({"id": image_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Immagine non trovata")
    return Response(content=fit_for_instagram(bytes(doc["data"])), media_type="image/jpeg",
                    headers={"Cache-Control": "public, max-age=3600"})


# ---------------- Errori e HTTP ----------------
class InstagramError(Exception):
    pass


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=HTTP_TIMEOUT_S, transport=_transport)


def _unwrap(body: dict) -> dict:
    """Alcune risposte Meta (token, /me) sono racchiuse in {"data": [ {...} ]}."""
    data = body.get("data") if isinstance(body, dict) else None
    if isinstance(data, list) and data and isinstance(data[0], dict):
        return data[0]
    return body


def _meta_error(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return f"HTTP {response.status_code}"
    error = body.get("error")
    if isinstance(error, dict) and error.get("message"):
        return error["message"]
    return body.get("error_message") or f"HTTP {response.status_code}"


async def _call(method: str, url: str, **kwargs) -> dict:
    try:
        async with _client() as http:
            response = await http.request(method, url, **kwargs)
    except httpx.HTTPError as exc:
        raise InstagramError(f"Instagram non raggiungibile ({exc.__class__.__name__})") from exc
    if response.status_code >= 400:
        raise InstagramError(_meta_error(response))
    return _unwrap(response.json())


# ---------------- Token cifrato ----------------
def _fernet() -> Fernet:
    # Chiave derivata da JWT_SECRET: se lo cambi, basta ricollegare Instagram
    digest = hashlib.sha256(b"instagram-token:" + settings.jwt_secret.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_token(token: str) -> str:
    return _fernet().encrypt(token.encode()).decode()


def decrypt_token(value: str) -> str:
    try:
        return _fernet().decrypt(value.encode()).decode()
    except InvalidToken as exc:
        raise InstagramError("Token non leggibile (JWT_SECRET cambiato?): ricollega Instagram") from exc


def _aware(value: datetime | None) -> datetime | None:
    # MongoDB restituisce date senza fuso: sono sempre UTC
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


async def _save_token(token: str, expires_in: int, **extra) -> None:
    now = datetime.now(timezone.utc)
    await database.db.integrations.update_one(
        {"id": "instagram"},
        {"$set": {"token": encrypt_token(token), "expires_at": now + timedelta(seconds=int(expires_in)),
                  "refreshed_at": now, **extra}},
        upsert=True,
    )


async def current_token() -> str:
    """Token valido per le chiamate: lo rinnova se ha più di un giorno (dura 60 giorni)."""
    doc = await database.db.integrations.find_one({"id": "instagram"})
    if not doc:
        raise InstagramError("Instagram non è collegato")
    now = datetime.now(timezone.utc)
    if _aware(doc["expires_at"]) <= now:
        raise InstagramError("Il collegamento con Instagram è scaduto: ricollega l'account")
    token = decrypt_token(doc["token"])
    if now - _aware(doc["refreshed_at"]) >= REFRESH_AFTER:
        try:
            body = await _call("GET", f"{GRAPH}/refresh_access_token",
                               params={"grant_type": "ig_refresh_token", "access_token": token})
            token = body["access_token"]
            await _save_token(token, body["expires_in"])
        except (InstagramError, KeyError) as exc:   # il token attuale vale ancora
            logger.warning("Rinnovo del token Instagram non riuscito: %s", exc)
    return token


# ---------------- Collegamento (OAuth) ----------------
def redirect_uri() -> str:
    return f"{settings.app_url}/api/integrations/instagram/callback"


def _configured() -> bool:
    return bool(settings.instagram_app_id and settings.instagram_app_secret)


def _back(result: str) -> RedirectResponse:
    return RedirectResponse(f"{settings.app_url}/admin/collegamenti?instagram={result}")


@router.get("/status")
async def status(_: dict = Depends(require_blog_admin)):
    doc = await database.db.integrations.find_one({"id": "instagram"})
    return {
        "configured": _configured(),
        "connected": bool(doc),
        "username": doc.get("username") if doc else None,
        "expires_at": _aware(doc.get("expires_at")) if doc else None,
        "redirect_uri": redirect_uri(),
    }


@router.get("/connect")
async def connect(user: dict = Depends(require_blog_admin)):
    if not _configured():
        raise HTTPException(status_code=503, detail="Mancano INSTAGRAM_APP_ID e INSTAGRAM_APP_SECRET sul server")
    # state firmato: lega la risposta di Instagram a questo admin e scade in 10 minuti (anti-CSRF)
    state = jwt.encode({"sub": user["id"], "purpose": STATE_PURPOSE,
                        "exp": datetime.now(timezone.utc) + STATE_TTL}, settings.jwt_secret, algorithm="HS256")
    query = urlencode({"client_id": settings.instagram_app_id, "redirect_uri": redirect_uri(),
                       "response_type": "code", "scope": SCOPES, "state": state})
    return {"url": f"{AUTHORIZE_URL}?{query}"}


async def _state_owner_is_admin(state: str) -> bool:
    try:
        claims = jwt.decode(state, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        return False
    if claims.get("purpose") != STATE_PURPOSE:
        return False
    user = await database.db.users.find_one({"id": claims.get("sub")}, {"email": 1})
    return bool(user) and user.get("email", "").lower() in settings.blog_admin_emails


@router.get("/callback")
async def callback(code: str = "", state: str = "", error: str = ""):
    """Ritorno da Instagram. Niente cookie richiesto: l'utente è identificato dallo state firmato,
    così funziona anche se il login era su un altro dominio del sito."""
    if error:
        return _back("annullato")
    if not code or not await _state_owner_is_admin(state):
        return _back("errore")
    try:
        short = await _call("POST", TOKEN_URL, data={
            "client_id": settings.instagram_app_id, "client_secret": settings.instagram_app_secret,
            "grant_type": "authorization_code", "redirect_uri": redirect_uri(), "code": code,
        })
        long = await _call("GET", f"{GRAPH}/access_token", params={
            "grant_type": "ig_exchange_token", "client_secret": settings.instagram_app_secret,
            "access_token": short["access_token"],
        })
        me = await _call("GET", f"{GRAPH}/{API_VERSION}/me",
                         params={"fields": "user_id,username", "access_token": long["access_token"]})
        await _save_token(long["access_token"], long["expires_in"], ig_user_id=str(me["user_id"]),
                          username=me.get("username", ""), connected_at=datetime.now(timezone.utc))
    except (InstagramError, KeyError) as exc:
        logger.error("Collegamento Instagram non riuscito: %s", exc)
        return _back("errore")
    logger.info("Instagram collegato: @%s", me.get("username"))
    return _back("ok")


@router.post("/disconnect")
async def disconnect(_: dict = Depends(require_blog_admin)):
    await database.db.integrations.delete_one({"id": "instagram"})
    return {"connected": False}


# ---------------- Pubblicazione ----------------
LOCK_TTL = timedelta(minutes=5)     # un blocco più vecchio è di una pubblicazione interrotta


async def _wait_until_ready(container_id: str, token: str) -> None:
    for _ in range(POLL_ATTEMPTS):
        body = await _call("GET", f"{GRAPH}/{API_VERSION}/{container_id}",
                           params={"fields": "status_code"}, headers={"Authorization": f"Bearer {token}"})
        code = body.get("status_code")
        if code == "FINISHED":
            return
        if code in {"ERROR", "EXPIRED"}:
            raise InstagramError(f"Instagram non ha accettato la foto (stato {code})")
        await asyncio.sleep(POLL_INTERVAL_S)
    raise InstagramError("Instagram sta ancora elaborando la foto: riprova tra qualche minuto")


async def publish_photo(image_url: str, caption: str) -> dict:
    """Contenitore → attesa FINISHED → media_publish. Restituisce media_id e permalink."""
    token = await current_token()
    doc = await database.db.integrations.find_one({"id": "instagram"}, {"ig_user_id": 1})
    auth = {"Authorization": f"Bearer {token}"}
    base = f"{GRAPH}/{API_VERSION}"
    container = await _call("POST", f"{base}/{doc['ig_user_id']}/media", headers=auth, json={
        "image_url": image_url,
        "caption": caption,
        "is_ai_generated": True,   # etichetta "Info AI" di Instagram (obbligatoria per foto generate)
    })
    await _wait_until_ready(container["id"], token)
    media = await _call("POST", f"{base}/{doc['ig_user_id']}/media_publish", headers=auth,
                        json={"creation_id": container["id"]})
    try:
        details = await _call("GET", f"{base}/{media['id']}", params={"fields": "permalink"}, headers=auth)
        permalink = details.get("permalink", "")
    except InstagramError:   # il post è comunque online
        permalink = ""
    return {"media_id": media["id"], "permalink": permalink}


@router.post("/posts/{post_id}")
async def publish_post(post_id: str, _: dict = Depends(require_blog_admin)):
    posts = database.db.blog_posts
    post = await posts.find_one({"id": post_id})
    if not post:
        raise HTTPException(status_code=404, detail="Post non trovato")
    if post.get("status") != "published":
        raise HTTPException(status_code=409, detail="Pubblica prima il post sul blog: Instagram scarica la foto da lì")
    if post.get("style") == "sexy":
        raise HTTPException(status_code=400, detail="Le foto in stile Sexy non vanno su Instagram")
    if post.get("instagram"):
        raise HTTPException(status_code=409, detail="Post già pubblicato su Instagram")
    try:
        await current_token()
    except InstagramError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    # Blocco atomico: due clic ravvicinati non creano due post su Instagram
    now = datetime.now(timezone.utc)
    locked = await posts.update_one(
        {"id": post_id, "instagram": {"$exists": False},
         "$or": [{"instagram_lock_at": {"$exists": False}}, {"instagram_lock_at": {"$lt": now - LOCK_TTL}}]},
        {"$set": {"instagram_lock_at": now}},
    )
    if not locked.modified_count:
        raise HTTPException(status_code=409, detail="Pubblicazione su Instagram già in corso")
    try:
        image_url = f"{settings.app_url}/api/integrations/instagram/media/{post['image_id']}.jpg"
        result = await publish_photo(image_url, post.get("caption", ""))
    except (InstagramError, KeyError) as exc:
        await posts.update_one({"id": post_id}, {"$unset": {"instagram_lock_at": ""}})
        logger.error("Pubblicazione su Instagram non riuscita (post %s): %s", post_id, exc)
        raise HTTPException(status_code=502, detail=f"Instagram: {exc}") from exc
    record = {**result, "published_at": datetime.now(timezone.utc)}
    await posts.update_one({"id": post_id}, {"$set": {"instagram": record}, "$unset": {"instagram_lock_at": ""}})
    logger.info("Post %s pubblicato su Instagram: %s", post_id, result["permalink"] or result["media_id"])
    return record
