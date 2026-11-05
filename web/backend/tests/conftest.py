"""Shared fixtures: in-memory MongoDB, fake GridFS and an HTTP client on the app."""
import httpx
import pytest
import pytest_asyncio
from mongomock_motor import AsyncMongoMockClient

from app import db as database
from app import image_gen, security
from app.config import settings
from app.main import app

ORIGIN = "http://localhost:8000"


class FakeGridOut:
    def __init__(self, data):
        self.data, self.pos, self.length = data, 0, len(data)

    def seek(self, pos):
        self.pos = pos

    async def read(self, size=-1):
        chunk = self.data[self.pos:] if size < 0 else self.data[self.pos:self.pos + size]
        self.pos += len(chunk)
        return chunk


class FakeBucket:
    def __init__(self):
        self.files = {}

    async def upload_from_stream(self, name, data, metadata=None):
        file_id = f"f{len(self.files)}"
        self.files[file_id] = bytes(data)
        return file_id

    async def open_download_stream(self, file_id):
        return FakeGridOut(self.files[file_id])

    async def delete(self, file_id):
        self.files.pop(file_id, None)


@pytest.fixture(autouse=True)
def test_settings(monkeypatch):
    monkeypatch.setattr(settings, "app_url", ORIGIN)
    monkeypatch.setattr(settings, "billing_disabled", False)
    monkeypatch.setattr(settings, "stripe_secret_key", "sk_test_dummy")
    monkeypatch.setattr(settings, "stripe_webhook_secret", "whsec_test")
    monkeypatch.setattr(settings, "monthly_photo_limit", 20)
    monkeypatch.setattr(settings, "monthly_video_limit", 2)
    monkeypatch.setattr(settings, "initial_batch", 3)
    security.login_limiter.hits.clear()
    security.register_limiter.hits.clear()


@pytest_asyncio.fixture
async def db(monkeypatch):
    fake_db = AsyncMongoMockClient()["test"]
    await database.create_indexes(fake_db)
    monkeypatch.setattr(database, "db", fake_db)
    monkeypatch.setattr(database, "media_bucket", FakeBucket())
    return fake_db


@pytest.fixture
def fake_images(monkeypatch):
    calls = {"scenes": 0, "fail_scenes": 0}

    async def cover(character):
        return b"\xff\xd8cover"

    async def scene(character, cover_jpeg, text, style="standard"):
        calls["scenes"] += 1
        calls.setdefault("styles", []).append(style)
        if calls["fail_scenes"]:
            calls["fail_scenes"] -= 1
            raise RuntimeError("model down")
        return b"\xff\xd8scene"

    monkeypatch.setattr(image_gen, "generate_cover", cover)
    monkeypatch.setattr(image_gen, "generate_scene", scene)
    return calls


def make_client():
    transport = httpx.ASGITransport(app=app)
    return httpx.AsyncClient(transport=transport, base_url=ORIGIN, headers={"Origin": ORIGIN})


@pytest_asyncio.fixture
async def client(db):
    async with make_client() as c:
        yield c


async def signup(client, email="anna@example.com", password="password123"):
    response = await client.post(
        "/api/auth/register", json={"email": email, "password": password, "accept_terms": True}
    )
    assert response.status_code == 201, response.text
    return response.json()["user"]


async def make_subscriber(db, user_id):
    from datetime import datetime, timedelta, timezone

    await db.users.update_one(
        {"id": user_id},
        {"$set": {
            "subscription_id": "sub_1", "subscription_status": "active",
            "current_period_end": datetime.now(timezone.utc) + timedelta(days=20),
            "subscription_checked_at": datetime.now(timezone.utc),
        }},
    )
