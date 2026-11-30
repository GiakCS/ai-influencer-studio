"""Blog pubblico del personaggio (es. Camilla) + pannello admin per bozze giornaliere.

Stesso contratto API del blog originale su Emergent (/api/blog/...), ma l'admin è
protetto dalla sessione (cookie JWT) di un utente presente in BLOG_ADMIN_EMAILS,
non più da un PIN scritto nel codice del browser.
"""
import asyncio
import logging
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from . import blog_gen, image_gen, instagram
from . import db as database
from .config import settings
from .security import current_user
from .studio import spawn

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/blog", tags=["blog"])

PUBLIC_CACHE = "public, max-age=86400"
# Il ritratto è la cover del personaggio e si può sostituire dallo Studio: cache breve
PORTRAIT_CACHE = "public, max-age=300"
MAX_UPLOAD_BYTES = 15 * 1024 * 1024
POST_FIELDS = {"_id": 0, "id": 1, "image_id": 1, "caption": 1, "scene": 1, "status": 1, "created_at": 1, "published_at": 1}

DEFAULT_SETTINGS = {
    "display_name": "Camilla",
    "tagline": "American student in Rome, growing a garden and a wardrobe one day at a time",
    "bio": (
        "Camilla is a 19-year-old American exchange student who moved to Rome to study and never "
        "looked back. Between classes she tends a tiny terrace garden, hunts vintage fashion markets, "
        "and documents the small, golden moments of her Roman life."
    ),
    "location": "Rome, Italy",
    "instagram_url": "",
    "fanvue_url": "",
}


# ---------------- Auth ----------------
async def require_blog_admin(user: dict = Depends(current_user)) -> dict:
    if user.get("email", "").lower() not in settings.blog_admin_emails:
        raise HTTPException(status_code=403, detail="Accesso riservato all'amministratore del blog")
    return user


# ---------------- Helpers ----------------
async def load_settings() -> dict:
    doc = await database.db.blog_settings.find_one({"id": "singleton"}, {"_id": 0})
    merged = {**DEFAULT_SETTINGS, "character_id": settings.blog_character_id, **(doc or {})}
    merged["id"] = "singleton"
    return merged


async def load_status() -> dict:
    doc = await database.db.blog_status.find_one({"id": "singleton"}, {"_id": 0})
    return {"id": "singleton", "generating": False, "done": 0, "total": 0, "failed": 0,
            "started_at": None, "last_run_at": None, **(doc or {})}


async def _set_status(**fields):
    await database.db.blog_status.update_one({"id": "singleton"}, {"$set": fields}, upsert=True)


async def _post_or_404(post_id: str, public: bool = False) -> dict:
    query = {"id": post_id}
    if public:
        query["status"] = "published"
    doc = await database.db.blog_posts.find_one(query, POST_FIELDS)
    if not doc:
        raise HTTPException(status_code=404, detail="Post non trovato")
    return doc


async def _store_blog_image(data: bytes, mime: str, scene: str = "") -> str:
    image_id = str(uuid.uuid4())
    await database.db.images.insert_one({
        "id": image_id, "data": data, "kind": "blog", "mime": mime, "scene": scene,
        "created_at": datetime.now(timezone.utc),
    })
    return image_id


# ---------------- Public ----------------
@router.get("/profile")
async def profile():
    s = await load_settings()
    count = await database.db.blog_posts.count_documents({"status": "published"})
    has_cover = bool(s.get("character_id")) and bool(
        await database.db.images.find_one({"id": f"cover-{s['character_id']}"}, {"_id": 1})
    )
    keys = ("display_name", "tagline", "bio", "location", "instagram_url", "fanvue_url")
    return {**{k: s.get(k, "") for k in keys}, "post_count": count, "has_portrait": has_cover}


@router.get("/posts")
async def list_posts(limit: int = 30):
    limit = max(1, min(limit, 100))
    posts = await database.db.blog_posts.find({"status": "published"}, POST_FIELDS).sort("published_at", -1).to_list(limit)
    return {"posts": posts}


@router.get("/posts/{post_id}")
async def get_post(post_id: str):
    return await _post_or_404(post_id, public=True)


@router.get("/media/{image_id}")
async def media(image_id: str):
    # Solo le immagini di post pubblicati sono visibili a tutti
    if not await database.db.blog_posts.find_one({"image_id": image_id, "status": "published"}, {"_id": 1}):
        raise HTTPException(status_code=404, detail="Immagine non trovata")
    doc = await database.db.images.find_one({"id": image_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Immagine non trovata")
    return Response(content=bytes(doc["data"]), media_type=doc.get("mime", "image/jpeg"), headers={"Cache-Control": PUBLIC_CACHE})


@router.get("/portrait")
async def portrait():
    s = await load_settings()
    doc = await database.db.images.find_one({"id": f"cover-{s.get('character_id')}"}) if s.get("character_id") else None
    if not doc:
        raise HTTPException(status_code=404, detail="Ritratto non disponibile")
    return Response(content=bytes(doc["data"]), media_type=doc.get("mime", "image/jpeg"), headers={"Cache-Control": PORTRAIT_CACHE})


# ---------------- Admin ----------------
class CaptionUpdate(BaseModel):
    caption: str = Field(min_length=1, max_length=1000)


class GenerateRequest(BaseModel):
    count: int = Field(default=10, ge=1, le=20)


class SettingsUpdate(BaseModel):
    display_name: str = Field(min_length=1, max_length=60)
    tagline: str = Field(max_length=200)
    bio: str = Field(max_length=2000)
    location: str = Field(max_length=100)
    instagram_url: str = Field(default="", max_length=300)
    fanvue_url: str = Field(default="", max_length=300)
    character_id: str = Field(default="", max_length=100)


@router.get("/admin/me")
async def admin_me(user: dict = Depends(require_blog_admin)):
    return {"email": user["email"]}


@router.get("/admin/drafts")
async def admin_drafts(_: dict = Depends(require_blog_admin)):
    posts = await database.db.blog_posts.find({"status": "draft"}, POST_FIELDS).sort("created_at", -1).to_list(500)
    return {"posts": posts}


@router.get("/admin/posts")
async def admin_posts(_: dict = Depends(require_blog_admin)):
    posts = await database.db.blog_posts.find({}, POST_FIELDS).sort("created_at", -1).to_list(1000)
    return {"posts": posts}


@router.get("/admin/media/{image_id}")
async def admin_media(image_id: str, _: dict = Depends(require_blog_admin)):
    doc = await database.db.images.find_one({"id": image_id, "kind": "blog"})
    if not doc:
        raise HTTPException(status_code=404, detail="Immagine non trovata")
    return Response(content=bytes(doc["data"]), media_type=doc.get("mime", "image/jpeg"), headers={"Cache-Control": "private, max-age=3600"})


@router.get("/admin/posts/{post_id}/instagram.jpg")
async def admin_instagram_photo(post_id: str, _: dict = Depends(require_blog_admin)):
    """Foto del post ritagliata per il feed: l'admin la condivide a mano su Instagram."""
    post = await _post_or_404(post_id)
    doc = await database.db.images.find_one({"id": post["image_id"], "kind": "blog"})
    if not doc:
        raise HTTPException(status_code=404, detail="Immagine non trovata")
    return Response(
        content=instagram.fit_for_instagram(bytes(doc["data"])), media_type="image/jpeg",
        headers={"Content-Disposition": f'attachment; filename="instagram-{post_id}.jpg"',
                 "Cache-Control": "private, max-age=3600"},
    )


@router.get("/admin/status")
async def admin_status(_: dict = Depends(require_blog_admin)):
    return await load_status()


@router.post("/admin/generate", status_code=202)
async def admin_generate(payload: GenerateRequest, _: dict = Depends(require_blog_admin)):
    if not await start_generation(payload.count):
        raise HTTPException(status_code=409, detail="Una generazione è già in corso")
    return {"started": True, "total": payload.count}


@router.post("/admin/posts/{post_id}/publish")
async def admin_publish(post_id: str, _: dict = Depends(require_blog_admin)):
    await _post_or_404(post_id)
    now = datetime.now(timezone.utc)
    await database.db.blog_posts.update_one({"id": post_id}, {"$set": {"status": "published", "published_at": now}})
    return await _post_or_404(post_id)


@router.post("/admin/posts/{post_id}/unpublish")
async def admin_unpublish(post_id: str, _: dict = Depends(require_blog_admin)):
    await _post_or_404(post_id)
    await database.db.blog_posts.update_one({"id": post_id}, {"$set": {"status": "draft", "published_at": None}})
    return await _post_or_404(post_id)


@router.patch("/admin/posts/{post_id}")
async def admin_update(post_id: str, payload: CaptionUpdate, _: dict = Depends(require_blog_admin)):
    await _post_or_404(post_id)
    await database.db.blog_posts.update_one({"id": post_id}, {"$set": {"caption": payload.caption.strip()}})
    return await _post_or_404(post_id)


@router.delete("/admin/posts/{post_id}")
async def admin_delete(post_id: str, _: dict = Depends(require_blog_admin)):
    post = await _post_or_404(post_id)
    await database.db.blog_posts.delete_one({"id": post_id})
    await database.db.images.delete_one({"id": post["image_id"], "kind": "blog"})
    return {"deleted": True}


@router.post("/admin/upload", status_code=201)
async def admin_upload(
    file: UploadFile = File(...),
    caption: str = Form(..., min_length=1, max_length=1000),
    publish: bool = Form(False),
    _: dict = Depends(require_blog_admin),
):
    """Carica una foto esistente (es. migrazione da Emergent) come bozza o post pubblicato."""
    if file.content_type not in {"image/jpeg", "image/png", "image/webp"}:
        raise HTTPException(status_code=400, detail="Formato non supportato: usa JPEG, PNG o WebP")
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Immagine troppo grande (max 15 MB)")
    jpeg = image_gen.to_jpeg(data)
    image_id = await _store_blog_image(jpeg, "image/jpeg")
    now = datetime.now(timezone.utc)
    post = {
        "id": str(uuid.uuid4()), "image_id": image_id, "caption": caption.strip(), "scene": "",
        "status": "published" if publish else "draft", "created_at": now,
        "published_at": now if publish else None,
    }
    await database.db.blog_posts.insert_one(post)
    return await _post_or_404(post["id"])


@router.get("/admin/settings")
async def admin_get_settings(_: dict = Depends(require_blog_admin)):
    return await load_settings()


@router.put("/admin/settings")
async def admin_put_settings(payload: SettingsUpdate, _: dict = Depends(require_blog_admin)):
    fields = payload.model_dump()
    if not fields["character_id"]:
        fields.pop("character_id")
    fields["updated_at"] = datetime.now(timezone.utc)
    await database.db.blog_settings.update_one({"id": "singleton"}, {"$set": fields}, upsert=True)
    return await load_settings()


# ---------------- Generation ----------------
_generation_lock = asyncio.Lock()


async def start_generation(count: int) -> bool:
    """Avvia la generazione in background. False se ce n'è già una in corso."""
    async with _generation_lock:
        if (await load_status()).get("generating"):
            return False
        now = datetime.now(timezone.utc)
        await _set_status(generating=True, done=0, total=count, failed=0, started_at=now)
    spawn(run_generation(count))
    return True


async def run_generation(count: int) -> None:
    try:
        s = await load_settings()
        character = await database.db.characters.find_one({"id": s.get("character_id")}) if s.get("character_id") else None
        cover = await database.db.images.find_one({"id": f"cover-{s.get('character_id')}"}) if character else None
        if not character or not cover:
            logger.error("Generazione blog: personaggio o cover non trovati (BLOG_CHARACTER_ID)")
            await _set_status(failed=count, done=count)
            return
        recent = [p["scene"] for p in await database.db.blog_posts.find({}, {"scene": 1}).sort("created_at", -1).to_list(30)]
        for scene in blog_gen.pick_scenes(count, recent):
            try:
                photo = await image_gen.generate_scene(character, bytes(cover["data"]), blog_gen.build_photo_scene(scene))
                caption = await blog_gen.generate_caption(character, scene)
            except Exception as exc:
                logger.error("Bozza non generata: %s", exc)
                await database.db.blog_status.update_one({"id": "singleton"}, {"$inc": {"done": 1, "failed": 1}})
                continue
            image_id = await _store_blog_image(photo, "image/jpeg", scene)
            await database.db.blog_posts.insert_one({
                "id": str(uuid.uuid4()), "image_id": image_id, "caption": caption, "scene": scene,
                "status": "draft", "created_at": datetime.now(timezone.utc), "published_at": None,
            })
            await database.db.blog_status.update_one({"id": "singleton"}, {"$inc": {"done": 1}})
    finally:
        await _set_status(generating=False, last_run_at=datetime.now(timezone.utc))


async def release_interrupted_generation() -> None:
    """Dopo un riavvio una generazione 'in corso' non esiste più: sblocca lo stato."""
    await database.db.blog_status.update_one({"id": "singleton", "generating": True}, {"$set": {"generating": False}})


def seconds_until_next_run(now: datetime | None = None) -> float:
    tz = ZoneInfo(settings.blog_timezone)
    now = (now or datetime.now(timezone.utc)).astimezone(tz)
    target = now.replace(hour=settings.blog_daily_hour, minute=0, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return (target - now).total_seconds()


async def daily_scheduler() -> None:
    """Ogni giorno all'ora BLOG_DAILY_HOUR (fuso BLOG_TIMEZONE) crea BLOG_DAILY_COUNT bozze."""
    while True:
        await asyncio.sleep(seconds_until_next_run())
        try:
            started = await start_generation(settings.blog_daily_count)
            logger.info("Generazione giornaliera del blog %s", "avviata" if started else "saltata (già in corso)")
        except Exception as exc:
            logger.error("Generazione giornaliera non avviata: %s", exc)
        await asyncio.sleep(60)  # evita doppi avvii nello stesso minuto
