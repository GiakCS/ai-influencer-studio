import os
import base64
import asyncio
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, APIRouter, HTTPException
from fastapi.responses import FileResponse, Response
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorGridFSBucket
from pydantic import BaseModel, Field, field_validator

import image_gen
import video_gen

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

mongo_url = os.environ["MONGO_URL"]
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ["DB_NAME"]]
media_bucket = AsyncIOMotorGridFSBucket(db, bucket_name="generated_media")

app = FastAPI()
api_router = APIRouter(prefix="/api")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BATCH_SIZE = 10
MAX_PROFILES = 10


# ---------------- Models ----------------
class CharacterCreate(BaseModel):
    name: str
    age: int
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
        "video_generating": doc.get("video_generating", False),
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
    doc = await db.images.find_one({"id": image_id})
    if not doc:
        return None, None
    if doc.get("gridfs_id") is not None:
        stream = await media_bucket.open_download_stream(doc["gridfs_id"])
        return await stream.read(), doc.get("mime", "video/mp4")
    return base64.b64decode(doc["data"]), doc.get("mime", "image/png")


# ---------------- Batch generation ----------------
async def _run_batch(character_id: str, count: int = BATCH_SIZE, theme: str = ""):
    char = await db.characters.find_one({"id": character_id})
    if not char:
        return
    cover_doc = await db.images.find_one({"id": f"cover-{character_id}"})
    if not cover_doc:
        await db.characters.update_one({"id": character_id}, {"$set": {"batch_generating": False}})
        return
    cover_b64 = cover_doc["data"]
    scenes = image_gen.theme_scenes(theme, count) if theme else image_gen.batch_scenes(count)
    batch_id = str(uuid.uuid4())
    for scene in scenes:
        try:
            img_b64, mime = await image_gen.generate_scene(char, cover_b64, scene)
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
            await db.characters.update_one({"id": character_id}, {"$inc": {"batch_done": 1}})
    await db.characters.update_one({"id": character_id}, {"$set": {"batch_generating": False}})


async def _run_video(character_id: str, photo_id: str, duration: int):
    try:
        source = await db.images.find_one(
            {"id": photo_id, "character_id": character_id, "kind": "photo"},
            {"_id": 0, "data": 1, "mime": 1},
        )
        if not source:
            raise RuntimeError("Foto sorgente non trovata")
        video_bytes, mime = await asyncio.to_thread(
            video_gen.generate_video,
            source["data"],
            source.get("mime", "image/jpeg"),
            duration,
        )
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
            {"$inc": {"video_count": 1}, "$set": {"video_generating": False, "video_error": None}},
        )
    except Exception as exc:
        logger.error("Errore generazione video: %s", exc)
        await db.characters.update_one(
            {"id": character_id},
            {"$set": {"video_generating": False, "video_error": str(exc)[:240]}},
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
        "video_generating": False,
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
    asyncio.create_task(_run_batch(char_id))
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
    doc = await db.characters.find_one({"id": character_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Personaggio non trovato")
    if doc.get("batch_generating"):
        raise HTTPException(status_code=409, detail="Un batch è già in generazione.")
    await db.characters.update_one(
        {"id": character_id},
        {"$set": {
            "batch_generating": True,
            "batch_done": 0,
            "batch_total": payload.count,
            "batch_theme": " ".join(payload.theme.strip().split()),
        }},
    )
    asyncio.create_task(_run_batch(character_id, payload.count, payload.theme))
    return {"ok": True}


@api_router.post(
    "/characters/{character_id}/generate-video",
    response_model=AcceptedResponse,
    status_code=202,
)
async def generate_video(character_id: str, payload: VideoGenerationRequest):
    doc = await db.characters.find_one({"id": character_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Personaggio non trovato")
    if doc.get("video_generating"):
        raise HTTPException(status_code=409, detail="Un video è già in generazione.")
    source = await db.photos.find_one(
        {"id": payload.photo_id, "character_id": character_id},
        {"_id": 0, "id": 1},
    )
    if not source:
        raise HTTPException(status_code=404, detail="Foto selezionata non trovata")
    await db.characters.update_one(
        {"id": character_id},
        {"$set": {
            "video_generating": True,
            "video_error": None,
            "video_source_photo_id": payload.photo_id,
        }},
    )
    asyncio.create_task(_run_video(character_id, payload.photo_id, payload.duration))
    return {"ok": True}


@api_router.get("/characters/{character_id}/cover")
async def get_cover(character_id: str):
    data, mime = await _get_image(f"cover-{character_id}")
    if data is None:
        raise HTTPException(status_code=404, detail="Cover non trovata")
    return Response(content=data, media_type=mime)


@api_router.get("/photos/{photo_id}")
async def get_photo(photo_id: str):
    data, mime = await _get_image(photo_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Foto non trovata")
    return Response(content=data, media_type=mime)


@api_router.get("/videos/{video_id}")
async def get_video(video_id: str):
    data, mime = await _get_image(video_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Video non trovato")
    return Response(content=data, media_type=mime)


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

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
