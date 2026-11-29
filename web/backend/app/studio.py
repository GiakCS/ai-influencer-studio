"""Characters, photo batches, videos and media streaming. Every query is scoped to the owner."""
import asyncio
import inspect
import logging
import uuid
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field, field_validator

from . import db as database
from . import image_gen, video_gen
from .billing import current_period, refund, require_subscriber, reserve
from .config import settings
from .security import current_user

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["studio"])

MEDIA_CACHE = "private, max-age=31536000, immutable"
STREAM_CHUNK = 1024 * 1024
INTERRUPTED_MSG = "Generazione interrotta dal riavvio del server. Riprova."

# Strong references to running background jobs, so they are not garbage-collected
_background_tasks: set[asyncio.Task] = set()


def spawn(coro) -> asyncio.Task:
    task = asyncio.create_task(coro)
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)
    return task


# ---------------- Models ----------------
def _text(default: str, max_length: int = 120):
    return Field(default=default, min_length=1, max_length=max_length)


class CharacterCreate(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    age: int = Field(ge=18, le=99)
    ethnicity: str = _text("Italian")
    body: str = _text("slim athletic")
    height: str = _text("170 cm", 20)
    hair: str = _text("jet black · long straight")
    eyes: str = _text("bright blue")
    skin: str = _text("fair porcelain")
    personality: str = _text("elegant, refined")
    niche: str = _text("swimsuit model")
    aesthetic: str = _text("boho chic")


Style = Literal["standard", "sexy"]


class PhotoGenerationRequest(BaseModel):
    count: Literal[1, 3, 5]
    theme: str = Field(min_length=3, max_length=600)
    style: Style = "standard"

    @field_validator("theme")
    @classmethod
    def validate_theme(cls, value: str) -> str:
        cleaned = " ".join(value.strip().split())
        if len(cleaned) < 3:
            raise ValueError("Il tema deve contenere almeno 3 caratteri")
        return cleaned


class VideoGenerationRequest(BaseModel):
    photo_id: str = Field(min_length=1, max_length=100)
    duration: Literal[3, 5]
    style: Style = "standard"


IDENTITY_FIELDS = ("ethnicity", "body", "height", "hair", "eyes", "skin", "personality", "niche", "aesthetic")


def _char_public(doc: dict) -> dict:
    result = {"id": doc["id"], "name": doc["name"], "age": doc["age"]}
    result.update({k: doc.get(k) for k in IDENTITY_FIELDS})
    result.update({
        "photo_count": doc.get("photo_count", 0),
        "video_count": doc.get("video_count", 0),
        "batch_generating": doc.get("batch_generating", False),
        "batch_done": doc.get("batch_done", 0),
        "batch_total": doc.get("batch_total", 0),
        "batch_failed": doc.get("batch_failed", 0),
        "batch_theme": doc.get("batch_theme", ""),
        "video_generating": doc.get("video_generating", False),
        "video_status": doc.get("video_status"),
        "video_error": doc.get("video_error"),
        "video_source_photo_id": doc.get("video_source_photo_id"),
        "created_at": doc.get("created_at"),
    })
    return result


async def _owned_character(character_id: str, user: dict) -> dict:
    doc = await database.db.characters.find_one({"id": character_id, "owner_id": user["id"]})
    if not doc:
        raise HTTPException(status_code=404, detail="Personaggio non trovato")
    return doc


# ---------------- Storage ----------------
async def _store_image(image_id: str, data: bytes, owner_id: str, character_id: str, kind: str, scene: str = ""):
    await database.db.images.update_one(
        {"id": image_id},
        {"$set": {
            "id": image_id, "data": data, "owner_id": owner_id, "character_id": character_id,
            "kind": kind, "scene": scene, "mime": "image/jpeg",
        }},
        upsert=True,
    )


async def _store_video(video_id: str, data: bytes, owner_id: str, character_id: str, mime: str):
    file_id = await database.media_bucket.upload_from_stream(
        f"{video_id}.mp4", data, metadata={"owner_id": owner_id, "character_id": character_id, "mime": mime}
    )
    await database.db.images.insert_one({
        "id": video_id, "gridfs_id": file_id, "owner_id": owner_id,
        "character_id": character_id, "kind": "video", "mime": mime,
    })


# ---------------- Background jobs ----------------
async def run_batch(owner_id: str, character_id: str, count: int, theme: str, period: str, style: str = "standard"):
    """Generate `count` photos. Failed photos are refunded to the monthly allowance."""
    produced = 0
    try:
        char = await database.db.characters.find_one({"id": character_id})
        cover = await database.db.images.find_one({"id": f"cover-{character_id}"})
        if not char or not cover:
            return
        if theme:
            scenes = image_gen.theme_scenes(theme, count, style=style)
        else:
            scenes = image_gen.batch_scenes(count, style=style)
        batch_id = str(uuid.uuid4())
        for scene in scenes:
            try:
                data = await image_gen.generate_scene(char, bytes(cover["data"]), scene, style)
            except Exception as exc:
                logger.error("Errore generazione scena: %s", exc)
                await database.db.characters.update_one(
                    {"id": character_id}, {"$inc": {"batch_done": 1, "batch_failed": 1}}
                )
                continue
            if not await database.db.characters.find_one({"id": character_id}, {"_id": 1}):
                return  # character deleted meanwhile
            photo_id = str(uuid.uuid4())
            await _store_image(photo_id, data, owner_id, character_id, "photo", scene)
            await database.db.photos.insert_one({
                "id": photo_id, "owner_id": owner_id, "character_id": character_id, "scene": scene,
                "style": style, "batch_id": batch_id, "created_at": datetime.now(timezone.utc),
            })
            produced += 1
            await database.db.characters.update_one(
                {"id": character_id}, {"$inc": {"batch_done": 1, "photo_count": 1}}
            )
    except Exception:
        logger.exception("Batch foto interrotto")
    finally:
        await refund(owner_id, "photo", count - produced, period)
        await database.db.characters.update_one({"id": character_id}, {"$set": {"batch_generating": False}})


async def _set_video_status(character_id: str, status: str):
    await database.db.characters.update_one(
        {"id": character_id, "video_generating": True}, {"$set": {"video_status": status}}
    )


async def _fail_video(character_id: str, message: str):
    await database.db.characters.update_one(
        {"id": character_id},
        {"$set": {"video_generating": False, "video_status": None, "video_error": message}},
    )


async def run_video(owner_id: str, character_id: str, photo_id: str, duration: int, period: str, style: str = "standard"):
    loop = asyncio.get_running_loop()

    def on_status(status: str):
        # called from the worker thread
        asyncio.run_coroutine_threadsafe(_set_video_status(character_id, status), loop)

    try:
        source = await database.db.images.find_one(
            {"id": photo_id, "character_id": character_id, "kind": "photo"}, {"_id": 0, "data": 1}
        )
        if not source:
            raise video_gen.VideoGenerationError("Foto sorgente non trovata")
        video_bytes, mime = await asyncio.to_thread(
            video_gen.generate_video, bytes(source["data"]), duration, on_status, style
        )
        if not await database.db.characters.find_one({"id": character_id}, {"_id": 1}):
            logger.info("Personaggio eliminato durante la generazione: video scartato")
            return
        video_id = str(uuid.uuid4())
        await _store_video(video_id, video_bytes, owner_id, character_id, mime)
        await database.db.videos.insert_one({
            "id": video_id, "owner_id": owner_id, "character_id": character_id,
            "source_photo_id": photo_id, "duration": duration, "style": style,
            "created_at": datetime.now(timezone.utc),
        })
        await database.db.characters.update_one(
            {"id": character_id},
            {"$inc": {"video_count": 1}, "$set": {"video_generating": False, "video_status": None, "video_error": None}},
        )
    except video_gen.VideoGenerationError as exc:
        logger.error("Errore generazione video: %s", exc)
        await refund(owner_id, "video", 1, period)
        await _fail_video(character_id, str(exc)[:240])
    except Exception:
        logger.exception("Errore imprevisto generazione video")
        await refund(owner_id, "video", 1, period)
        await _fail_video(character_id, "Errore interno durante la generazione del video. Riprova.")


async def release_interrupted_jobs(database_) -> None:
    """Background jobs do not survive a restart: release flags left by a previous process."""
    await database_.characters.update_many({"batch_generating": True}, {"$set": {"batch_generating": False}})
    await database_.characters.update_many(
        {"video_generating": True},
        {"$set": {"video_generating": False, "video_status": None, "video_error": INTERRUPTED_MSG}},
    )


# ---------------- Character routes ----------------
@router.get("/characters")
async def list_characters(user: dict = Depends(current_user)):
    docs = await database.db.characters.find({"owner_id": user["id"]}).sort("created_at", 1).to_list(100)
    return {"characters": [_char_public(d) for d in docs], "max": settings.max_profiles}


@router.post("/characters", status_code=201)
async def create_character(payload: CharacterCreate, user: dict = Depends(require_subscriber)):
    if await database.db.characters.count_documents({"owner_id": user["id"]}) >= settings.max_profiles:
        raise HTTPException(status_code=400, detail=f"Limite massimo di {settings.max_profiles} personaggi raggiunto.")
    period = current_period()
    # cover + initial batch; the batch shrinks if the allowance is nearly used up
    reserved = await reserve(user["id"], "photo", 1 + settings.initial_batch, minimum=1)
    batch = reserved - 1
    char_id = str(uuid.uuid4())
    doc = payload.model_dump()
    doc.update({
        "id": char_id, "owner_id": user["id"], "photo_count": 0, "video_count": 0,
        "batch_generating": batch > 0, "batch_done": 0, "batch_total": batch, "batch_failed": 0,
        "batch_theme": "", "video_generating": False, "video_status": None, "video_error": None,
        "created_at": datetime.now(timezone.utc),
    })
    try:
        cover = await image_gen.generate_cover(doc)
    except Exception as exc:
        logger.error("Errore generazione cover: %s", exc)
        await refund(user["id"], "photo", reserved, period)
        raise HTTPException(status_code=502, detail="Generazione immagine non riuscita. Riprova.")
    await _store_image(f"cover-{char_id}", cover, user["id"], char_id, "cover")
    await database.db.characters.insert_one(doc)
    if batch > 0:
        spawn(run_batch(user["id"], char_id, batch, "", period))
    return _char_public(doc)


@router.get("/characters/{character_id}")
async def get_character(character_id: str, user: dict = Depends(current_user)):
    doc = await _owned_character(character_id, user)
    photos = await database.db.photos.find({"character_id": character_id}, {"_id": 0}).sort("created_at", -1).to_list(1000)
    videos = await database.db.videos.find({"character_id": character_id}, {"_id": 0}).sort("created_at", -1).to_list(500)
    photo_list = [
        {"id": p["id"], "kind": "photo", "scene": p.get("scene", ""), "created_at": p.get("created_at")}
        for p in photos
    ]
    video_list = [
        {"id": v["id"], "kind": "video", "source_photo_id": v.get("source_photo_id"),
         "duration": v.get("duration"), "created_at": v.get("created_at")}
        for v in videos
    ]
    result = _char_public(doc)
    result["photos"] = photo_list
    result["videos"] = video_list
    result["media"] = sorted(
        photo_list + video_list,
        key=lambda item: item.get("created_at") or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    return result


@router.delete("/characters/{character_id}")
async def delete_character(character_id: str, user: dict = Depends(current_user)):
    await _owned_character(character_id, user)
    await database.db.characters.delete_one({"id": character_id})
    await database.db.photos.delete_many({"character_id": character_id})
    await database.db.videos.delete_many({"character_id": character_id})
    media_docs = await database.db.images.find(
        {"character_id": character_id, "gridfs_id": {"$exists": True}}, {"_id": 0, "gridfs_id": 1}
    ).to_list(1000)
    for media_doc in media_docs:
        try:
            await database.media_bucket.delete(media_doc["gridfs_id"])
        except Exception:
            logger.warning("File video già rimosso: %s", media_doc["gridfs_id"])
    await database.db.images.delete_many({"character_id": character_id})
    return {"ok": True}


@router.post("/characters/{character_id}/generate-photos", status_code=202)
async def generate_photos(character_id: str, payload: PhotoGenerationRequest, user: dict = Depends(require_subscriber)):
    await _owned_character(character_id, user)
    period = current_period()
    await reserve(user["id"], "photo", payload.count)
    # atomic claim: two concurrent requests cannot both start a batch
    claimed = await database.db.characters.find_one_and_update(
        {"id": character_id, "owner_id": user["id"], "batch_generating": {"$ne": True}},
        {"$set": {
            "batch_generating": True, "batch_done": 0, "batch_failed": 0,
            "batch_total": payload.count, "batch_theme": payload.theme,
        }},
    )
    if not claimed:
        await refund(user["id"], "photo", payload.count, period)
        raise HTTPException(status_code=409, detail="Un batch è già in generazione.")
    spawn(run_batch(user["id"], character_id, payload.count, payload.theme, period, payload.style))
    return {"ok": True}


@router.post("/characters/{character_id}/generate-video", status_code=202)
async def generate_video(character_id: str, payload: VideoGenerationRequest, user: dict = Depends(require_subscriber)):
    await _owned_character(character_id, user)
    if not await database.db.photos.find_one({"id": payload.photo_id, "character_id": character_id}, {"_id": 1}):
        raise HTTPException(status_code=404, detail="Foto selezionata non trovata")
    period = current_period()
    await reserve(user["id"], "video", 1)
    # atomic claim: two concurrent requests cannot both start (and pay for) a video
    claimed = await database.db.characters.find_one_and_update(
        {"id": character_id, "owner_id": user["id"], "video_generating": {"$ne": True}},
        {"$set": {
            "video_generating": True, "video_status": video_gen.STATUS_SUBMITTING,
            "video_error": None, "video_source_photo_id": payload.photo_id,
        }},
    )
    if not claimed:
        await refund(user["id"], "video", 1, period)
        raise HTTPException(status_code=409, detail="Un video è già in generazione.")
    spawn(run_video(user["id"], character_id, payload.photo_id, payload.duration, period, payload.style))
    return {"ok": True}


# ---------------- Media ----------------
async def _owned_image(image_id: str, user: dict, kinds: tuple) -> dict:
    doc = await database.db.images.find_one({"id": image_id, "owner_id": user["id"], "kind": {"$in": list(kinds)}})
    if not doc:
        raise HTTPException(status_code=404, detail="Contenuto non trovato")
    return doc


@router.get("/characters/{character_id}/cover")
async def get_cover(character_id: str, user: dict = Depends(current_user)):
    doc = await _owned_image(f"cover-{character_id}", user, ("cover",))
    return Response(content=bytes(doc["data"]), media_type=doc.get("mime", "image/jpeg"), headers={"Cache-Control": "private, no-cache"})


COVER_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_COVER_BYTES = 15 * 1024 * 1024


def _is_image(data: bytes) -> bool:
    import io

    from PIL import Image

    try:
        Image.open(io.BytesIO(data)).verify()
        return True
    except Exception:
        return False


@router.put("/characters/{character_id}/cover")
async def replace_cover(character_id: str, file: UploadFile = File(...), user: dict = Depends(current_user)):
    """Sostituisce la cover con una foto vera del personaggio: è il riferimento del volto per
    tutte le foto future (Studio e blog). Non consuma generazioni, quindi niente abbonamento."""
    await _owned_character(character_id, user)
    if file.content_type not in COVER_TYPES:
        raise HTTPException(status_code=400, detail="Formato non supportato: usa JPEG, PNG o WebP")
    data = await file.read(MAX_COVER_BYTES + 1)
    if len(data) > MAX_COVER_BYTES:
        raise HTTPException(status_code=413, detail="Immagine troppo grande (max 15 MB)")
    if not _is_image(data):
        raise HTTPException(status_code=400, detail="Il file non è un'immagine valida")
    await _store_image(f"cover-{character_id}", image_gen.to_jpeg(data), user["id"], character_id, "cover")
    version = datetime.now(timezone.utc).isoformat()
    await database.db.characters.update_one({"id": character_id}, {"$set": {"cover_updated_at": version}})
    return {"ok": True, "cover_version": version}


@router.get("/photos/{photo_id}")
async def get_photo(photo_id: str, user: dict = Depends(current_user)):
    doc = await _owned_image(photo_id, user, ("photo",))
    return Response(content=bytes(doc["data"]), media_type=doc.get("mime", "image/jpeg"), headers={"Cache-Control": MEDIA_CACHE})


def parse_range(header: str | None, size: int) -> tuple[int, int] | None:
    """Parse a single 'bytes=start-end' range. Returns None for a full response."""
    if not header or not header.startswith("bytes=") or "," in header:
        return None
    start_s, _, end_s = header[6:].strip().partition("-")
    try:
        if start_s == "":
            length = int(end_s)
            if length <= 0:
                raise ValueError
            start, end = max(size - length, 0), size - 1
        else:
            start = int(start_s)
            end = int(end_s) if end_s else size - 1
    except ValueError:
        raise HTTPException(status_code=416, headers={"Content-Range": f"bytes */{size}"})
    end = min(end, size - 1)
    if start > end or start >= size:
        raise HTTPException(status_code=416, headers={"Content-Range": f"bytes */{size}"})
    return start, end


async def _stream_gridfs(grid_out, start: int, length: int):
    seeked = grid_out.seek(start)
    if inspect.isawaitable(seeked):  # sync in Motor, async in some drivers
        await seeked
    remaining = length
    while remaining > 0:
        chunk = await grid_out.read(min(STREAM_CHUNK, remaining))
        if not chunk:
            break
        remaining -= len(chunk)
        yield chunk


@router.get("/videos/{video_id}")
async def get_video(video_id: str, request: Request, user: dict = Depends(current_user)):
    """Stream a video from GridFS with HTTP Range support (needed by Safari/iOS for seeking)."""
    doc = await _owned_image(video_id, user, ("video",))
    try:
        grid_out = await database.media_bucket.open_download_stream(doc["gridfs_id"])
    except Exception:
        raise HTTPException(status_code=404, detail="Contenuto non trovato")
    size = grid_out.length
    headers = {"Accept-Ranges": "bytes", "Cache-Control": MEDIA_CACHE}
    byte_range = parse_range(request.headers.get("range"), size) if size else None
    if byte_range:
        start, end = byte_range
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
        status = 206
    else:
        start, end, status = 0, size - 1, 200
    length = end - start + 1 if size else 0
    headers["Content-Length"] = str(length)
    return StreamingResponse(
        _stream_gridfs(grid_out, start, length),
        status_code=status,
        media_type=doc.get("mime", "video/mp4"),
        headers=headers,
    )
