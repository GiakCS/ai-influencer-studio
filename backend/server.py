import os
import base64
import asyncio
import inspect
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, Response, StreamingResponse
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorGridFSBucket
from pydantic import BaseModel, Field, field_validator

import image_gen
import video_gen

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

mongo_url = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ.get("DB_NAME", "ai_influencer_studio")]
media_bucket = AsyncIOMotorGridFSBucket(db, bucket_name="generated_media")

app = FastAPI()
api_router = APIRouter(prefix="/api")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BATCH_SIZE = 10
MAX_PROFILES = 10
MEDIA_CACHE = "public, max-age=31536000, immutable"
STREAM_CHUNK = 1024 * 1024
INTERRUPTED_MSG = "Generazione interrotta dal riavvio del server. Riprova."

# Strong references to running background jobs, so they are not garbage-collected
_background_tasks: set[asyncio.Task] = set()


def _spawn(coro) -> asyncio.Task:
    task = asyncio.create_task(coro)
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)
    return task


# ---------------- Models ----------------
class CharacterCreate(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    age: int = Field(ge=18, le=99)
    ethnicity: str = "Italian"
    body: str = "slim athletic"
    height: str = "170 cm"
    hair: str = "jet black · long straight"
    eyes: str = "bright blue"
    skin: str = "fair porcelain"
    personality: str = "elegant, refined"
    niche: str = "swimsuit model"
    aesthetic: str = "boho chic"


class PhotoGenerationRequest(BaseModel):
    count: Literal[1, 3, 5]
    theme: str = Field(min_length=3, max_length=600)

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


class AcceptedResponse(BaseModel):
    ok: bool


def _char_public(doc: dict) -> dict:
    return {
        "id": doc["id"],
        "name": doc["name"],
        "age": doc["age"],
        "ethnicity": doc.get("ethnicity"),
        "body": doc.get("body"),
        "height": doc.get("height"),
        "hair": doc.get("hair"),
        "eyes": doc.get("eyes"),
        "skin": doc.get("skin"),
        "personality": doc.get("personality"),
        "niche": doc.get("niche"),
        "aesthetic": doc.get("aesthetic"),
        "photo_count": doc.get("photo_count", 0),
        "video_count": doc.get("video_count", 0),
        "batch_generating": doc.get("batch_generating", False),
        "batch_done": doc.get("batch_done", 0),
        "batch_total": doc.get("batch_total", 0),
        "batch_theme": doc.get("batch_theme", ""),
        "batch_failed": doc.get("batch_failed", 0),
        "video_generating": doc.get("video_generating", False),
        "video_status": doc.get("video_status"),
        "video_error": doc.get("video_error"),
        "video_source_photo_id": doc.get("video_source_photo_id"),
        "created_at": doc.get("created_at"),
    }


# ---------------- Image storage helpers ----------------
async def _store_image(image_id: str, b64: str, character_id: str, kind: str, scene: str = "", mime: str = "image/png"):
    await db.images.update_one(
        {"id": image_id},
        {"$set": {"id": image_id, "data": b64, "character_id": character_id, "kind": kind, "scene": scene, "mime": mime}},
        upsert=True,
    )


async def _store_video(video_id: str, data: bytes, character_id: str, mime: str):
    file_id = await media_bucket.upload_from_stream(
        f"{video_id}.mp4",
        data,
        metadata={"character_id": character_id, "mime": mime},
    )
    await db.images.insert_one({
        "id": video_id,
        "gridfs_id": file_id,
        "character_id": character_id,
        "kind": "video",
        "mime": mime,
    })


async def _get_image(image_id: str):
    doc = await db.images.find_one({"id": image_id, "gridfs_id": {"$exists": False}})
    if not doc:
        return None, None
    return base64.b64decode(doc["data"]), doc.get("mime", "image/png")


def _parse_range(header: str | None, size: int) -> tuple[int, int] | None:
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


# ---------------- Batch generation ----------------
async def _run_batch(character_id: str, count: int = BATCH_SIZE, theme: str = ""):
    try:
        await _run_batch_inner(character_id, count, theme)
    except Exception:
        logger.exception("Batch foto interrotto")
    finally:
        await db.characters.update_one({"id": character_id}, {"$set": {"batch_generating": False}})


async def _run_batch_inner(character_id: str, count: int, theme: str):
    char = await db.characters.find_one({"id": character_id})
    if not char:
        return
    cover_doc = await db.images.find_one({"id": f"cover-{character_id}"})
    if not cover_doc:
        return
    cover_b64 = cover_doc["data"]
    scenes = image_gen.theme_scenes(theme, count) if theme else image_gen.batch_scenes(count)
    batch_id = str(uuid.uuid4())
    for scene in scenes:
        try:
            img_b64, mime = await image_gen.generate_scene(char, cover_b64, scene)
            if not await db.characters.find_one({"id": character_id}, {"_id": 1}):
                return  # character deleted meanwhile
            photo_id = str(uuid.uuid4())
            await _store_image(photo_id, img_b64, character_id, "photo", scene, mime)
            await db.photos.insert_one({
                "id": photo_id,
                "character_id": character_id,
                "scene": scene,
                "batch_id": batch_id,
                "created_at": datetime.now(timezone.utc),
            })
            await db.characters.update_one(
                {"id": character_id},
                {"$inc": {"batch_done": 1, "photo_count": 1}},
            )
        except Exception as e:
            logger.error(f"Errore generazione scena: {e}")
            await db.characters.update_one(
                {"id": character_id}, {"$inc": {"batch_done": 1, "batch_failed": 1}}
            )


async def _set_video_status(character_id: str, status: str):
    await db.characters.update_one(
        {"id": character_id, "video_generating": True}, {"$set": {"video_status": status}}
    )


async def _run_video(character_id: str, photo_id: str, duration: int):
    loop = asyncio.get_running_loop()

    def on_status(status: str):
        # called from the worker thread
        asyncio.run_coroutine_threadsafe(_set_video_status(character_id, status), loop)

    try:
        source = await db.images.find_one(
            {"id": photo_id, "character_id": character_id, "kind": "photo"},
            {"_id": 0, "data": 1, "mime": 1},
        )
        if not source:
            raise video_gen.VideoGenerationError("Foto sorgente non trovata")
        video_bytes, mime = await asyncio.to_thread(
            video_gen.generate_video,
            source["data"],
            source.get("mime", "image/jpeg"),
            duration,
            on_status,
        )
        if not await db.characters.find_one({"id": character_id}, {"_id": 1}):
            logger.info("Personaggio eliminato durante la generazione: video scartato")
            return
        video_id = str(uuid.uuid4())
        await _store_video(video_id, video_bytes, character_id, mime)
        await db.videos.insert_one({
            "id": video_id,
            "character_id": character_id,
            "source_photo_id": photo_id,
            "duration": duration,
            "created_at": datetime.now(timezone.utc),
        })
        await db.characters.update_one(
            {"id": character_id},
            {"$inc": {"video_count": 1}, "$set": {"video_generating": False, "video_status": None, "video_error": None}},
        )
    except video_gen.VideoGenerationError as exc:
        logger.error("Errore generazione video: %s", exc)
        await _fail_video(character_id, str(exc)[:240])
    except Exception:
        logger.exception("Errore imprevisto generazione video")
        await _fail_video(character_id, "Errore interno durante la generazione del video. Riprova.")


async def _fail_video(character_id: str, message: str):
    await db.characters.update_one(
        {"id": character_id},
        {"$set": {"video_generating": False, "video_status": None, "video_error": message}},
    )


# ---------------- Routes ----------------
@api_router.get("/")
async def root():
    return {"message": "AI Influencer Studio API"}


@api_router.get("/characters")
async def list_characters():
    docs = await db.characters.find().sort("created_at", 1).to_list(100)
    return {"characters": [_char_public(d) for d in docs], "max": MAX_PROFILES}


@api_router.post("/characters")
async def create_character(payload: CharacterCreate):
    count = await db.characters.count_documents({})
    if count >= MAX_PROFILES:
        raise HTTPException(status_code=400, detail=f"Limite massimo di {MAX_PROFILES} personaggi raggiunto.")
    char_id = str(uuid.uuid4())
    doc = payload.dict()
    doc.update({
        "id": char_id,
        "photo_count": 0,
        "video_count": 0,
        "batch_generating": True,
        "batch_done": 0,
        "batch_total": BATCH_SIZE,
        "batch_theme": "",
        "batch_failed": 0,
        "video_generating": False,
        "video_status": None,
        "video_error": None,
        "created_at": datetime.now(timezone.utc),
    })
    # generate cover synchronously so a face reference / cover exists
    try:
        cover_b64, cover_mime = await image_gen.generate_cover(doc)
    except Exception as e:
        logger.error(f"Errore generazione cover: {e}")
        raise HTTPException(status_code=502, detail="Generazione immagine non riuscita. Riprova.")
    await _store_image(f"cover-{char_id}", cover_b64, char_id, "cover", "", cover_mime)
    await db.characters.insert_one(doc)
    # start batch generation in background
    _spawn(_run_batch(char_id))
    return _char_public(doc)


@api_router.get("/characters/{character_id}")
async def get_character(character_id: str):
    doc = await db.characters.find_one({"id": character_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Personaggio non trovato")
    photos = await db.photos.find({"character_id": character_id}, {"_id": 0}).sort("created_at", -1).to_list(500)
    videos = await db.videos.find({"character_id": character_id}, {"_id": 0}).sort("created_at", -1).to_list(200)
    photo_list = [
        {"id": p["id"], "kind": "photo", "scene": p.get("scene", ""), "created_at": p.get("created_at")}
        for p in photos
    ]
    video_list = [
        {
            "id": v["id"],
            "kind": "video",
            "source_photo_id": v.get("source_photo_id"),
            "duration": v.get("duration"),
            "created_at": v.get("created_at"),
        }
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


@api_router.delete("/characters/{character_id}")
async def delete_character(character_id: str):
    doc = await db.characters.find_one({"id": character_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Personaggio non trovato")
    await db.characters.delete_one({"id": character_id})
    await db.photos.delete_many({"character_id": character_id})
    await db.videos.delete_many({"character_id": character_id})
    media_docs = await db.images.find(
        {"character_id": character_id, "gridfs_id": {"$exists": True}},
        {"_id": 0, "gridfs_id": 1},
    ).to_list(500)
    for media_doc in media_docs:
        await media_bucket.delete(media_doc["gridfs_id"])
    await db.images.delete_many({"character_id": character_id})
    return {"ok": True}


@api_router.post(
    "/characters/{character_id}/generate-photos",
    response_model=AcceptedResponse,
    status_code=202,
)
async def generate_photos(character_id: str, payload: PhotoGenerationRequest):
    # atomic claim: two concurrent requests cannot both start a batch
    claimed = await db.characters.find_one_and_update(
        {"id": character_id, "batch_generating": {"$ne": True}},
        {"$set": {
            "batch_generating": True,
            "batch_done": 0,
            "batch_failed": 0,
            "batch_total": payload.count,
            "batch_theme": payload.theme,
        }},
    )
    if not claimed:
        if not await db.characters.find_one({"id": character_id}, {"_id": 1}):
            raise HTTPException(status_code=404, detail="Personaggio non trovato")
        raise HTTPException(status_code=409, detail="Un batch è già in generazione.")
    _spawn(_run_batch(character_id, payload.count, payload.theme))
    return {"ok": True}


@api_router.post(
    "/characters/{character_id}/generate-video",
    response_model=AcceptedResponse,
    status_code=202,
)
async def generate_video(character_id: str, payload: VideoGenerationRequest):
    doc = await db.characters.find_one({"id": character_id}, {"_id": 0, "id": 1})
    if not doc:
        raise HTTPException(status_code=404, detail="Personaggio non trovato")
    source = await db.photos.find_one(
        {"id": payload.photo_id, "character_id": character_id},
        {"_id": 0, "id": 1},
    )
    if not source:
        raise HTTPException(status_code=404, detail="Foto selezionata non trovata")
    # atomic claim: two concurrent requests cannot both start (and pay for) a video
    claimed = await db.characters.find_one_and_update(
        {"id": character_id, "video_generating": {"$ne": True}},
        {"$set": {
            "video_generating": True,
            "video_status": video_gen.STATUS_SUBMITTING,
            "video_error": None,
            "video_source_photo_id": payload.photo_id,
        }},
    )
    if not claimed:
        raise HTTPException(status_code=409, detail="Un video è già in generazione.")
    _spawn(_run_video(character_id, payload.photo_id, payload.duration))
    return {"ok": True}


@api_router.get("/characters/{character_id}/cover")
async def get_cover(character_id: str):
    data, mime = await _get_image(f"cover-{character_id}")
    if data is None:
        raise HTTPException(status_code=404, detail="Cover non trovata")
    return Response(content=data, media_type=mime, headers={"Cache-Control": "no-cache"})


@api_router.get("/photos/{photo_id}")
async def get_photo(photo_id: str):
    data, mime = await _get_image(photo_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Foto non trovata")
    return Response(content=data, media_type=mime, headers={"Cache-Control": MEDIA_CACHE})


@api_router.get("/videos/{video_id}")
async def get_video(video_id: str, request: Request):
    """Stream a video from GridFS with HTTP Range support (needed by Safari/iOS for seeking)."""
    doc = await db.images.find_one({"id": video_id, "kind": "video"})
    if not doc or doc.get("gridfs_id") is None:
        raise HTTPException(status_code=404, detail="Video non trovato")
    try:
        grid_out = await media_bucket.open_download_stream(doc["gridfs_id"])
    except Exception:
        raise HTTPException(status_code=404, detail="Video non trovato")
    size = grid_out.length
    headers = {"Accept-Ranges": "bytes", "Cache-Control": MEDIA_CACHE}
    byte_range = _parse_range(request.headers.get("range"), size) if size else None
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


@api_router.get("/source-code")
async def download_source_code():
    archive_path = ROOT_DIR.parent / "ai-influencer-studio-source.zip"
    if not archive_path.exists():
        raise HTTPException(status_code=404, detail="Archivio sorgente non disponibile")
    return FileResponse(
        archive_path,
        media_type="application/zip",
        filename="ai-influencer-studio-source.zip",
    )


app.include_router(api_router)

cors_origins = [o.strip() for o in os.environ.get("CORS_ORIGINS", "*").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_credentials="*" not in cors_origins,
    allow_origins=cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Range", "Accept-Ranges", "Content-Length"],
)


@app.on_event("startup")
async def startup():
    await db.images.create_index("id", unique=True)
    await db.photos.create_index([("character_id", 1), ("created_at", -1)])
    await db.videos.create_index([("character_id", 1), ("created_at", -1)])
    # Background jobs do not survive a restart: release flags left by a previous process
    await db.characters.update_many(
        {"batch_generating": True}, {"$set": {"batch_generating": False}}
    )
    await db.characters.update_many(
        {"video_generating": True},
        {"$set": {"video_generating": False, "video_status": None, "video_error": INTERRUPTED_MSG}},
    )


@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
