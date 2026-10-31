"""API behaviour with an in-memory MongoDB and fake generators (no external calls)."""
import asyncio
import base64
import sys
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from mongomock_motor import AsyncMongoMockClient

sys.path.append(str(Path(__file__).resolve().parents[1]))
import server  # noqa: E402

pytestmark = pytest.mark.asyncio

VIDEO_BYTES = bytes(range(256)) * 40  # 10 240 bytes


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


@pytest_asyncio.fixture
async def api(monkeypatch):
    db = AsyncMongoMockClient()["test"]
    monkeypatch.setattr(server, "db", db)
    monkeypatch.setattr(server, "media_bucket", FakeBucket())
    transport = httpx.ASGITransport(app=server.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client, db


async def _character(db, **extra):
    doc = {"id": "c1", "name": "Giulia", "age": 24, "batch_generating": False, "video_generating": False}
    doc.update(extra)
    await db.characters.insert_one(doc)
    await db.photos.insert_one({"id": "p1", "character_id": "c1"})
    await db.images.insert_one({"id": "p1", "character_id": "c1", "kind": "photo",
                                "data": base64.b64encode(b"img").decode(), "mime": "image/jpeg"})


async def test_minors_cannot_be_created(api):
    client, _ = api
    response = await client.post("/api/characters", json={"name": "X", "age": 16})
    assert response.status_code == 422


async def test_second_video_request_is_rejected_while_first_runs(api, monkeypatch):
    client, db = api
    await _character(db)
    release = asyncio.Event()

    async def slow_video(*args):
        await release.wait()

    monkeypatch.setattr(server, "_run_video", slow_video)
    payload = {"photo_id": "p1", "duration": 3}
    first, second = await asyncio.gather(
        client.post("/api/characters/c1/generate-video", json=payload),
        client.post("/api/characters/c1/generate-video", json=payload),
    )
    assert sorted([first.status_code, second.status_code]) == [202, 409]
    release.set()


async def test_video_job_stores_result_and_clears_flags(api, monkeypatch):
    _, db = api
    await _character(db, video_generating=True)

    def fake_generate(image_b64, mime, duration, on_status):
        on_status("processing")
        return VIDEO_BYTES, "video/mp4"

    monkeypatch.setattr(server.video_gen, "generate_video", fake_generate)
    await server._run_video("c1", "p1", 5)
    char = await db.characters.find_one({"id": "c1"})
    assert char["video_generating"] is False and char["video_error"] is None
    assert char["video_count"] == 1
    assert await db.videos.count_documents({"character_id": "c1", "duration": 5}) == 1


async def test_video_job_failure_sets_readable_error(api, monkeypatch):
    _, db = api
    await _character(db, video_generating=True)

    def broken(*args):
        raise KeyError("boom")

    monkeypatch.setattr(server.video_gen, "generate_video", broken)
    await server._run_video("c1", "p1", 3)
    char = await db.characters.find_one({"id": "c1"})
    assert char["video_generating"] is False
    assert char["video_error"].startswith("Errore interno")


async def test_batch_flag_is_released_even_on_crash(api, monkeypatch):
    _, db = api
    await _character(db, batch_generating=True)

    async def crash(*args):
        raise RuntimeError("db down")

    monkeypatch.setattr(server, "_run_batch_inner", crash)
    await server._run_batch("c1", 3, "tema")
    assert (await db.characters.find_one({"id": "c1"}))["batch_generating"] is False


async def test_startup_releases_stale_flags(api):
    _, db = api
    await _character(db, batch_generating=True, video_generating=True)
    await server.startup()
    char = await db.characters.find_one({"id": "c1"})
    assert char["batch_generating"] is False and char["video_generating"] is False
    assert char["video_error"] == server.INTERRUPTED_MSG


async def test_video_streaming_supports_range_requests(api):
    client, db = api
    file_id = await server.media_bucket.upload_from_stream("v.mp4", VIDEO_BYTES)
    await db.images.insert_one({"id": "v1", "gridfs_id": file_id, "character_id": "c1",
                                "kind": "video", "mime": "video/mp4"})
    full = await client.get("/api/videos/v1")
    assert full.status_code == 200 and full.content == VIDEO_BYTES
    assert full.headers["accept-ranges"] == "bytes"

    part = await client.get("/api/videos/v1", headers={"Range": "bytes=100-199"})
    assert part.status_code == 206 and part.content == VIDEO_BYTES[100:200]
    assert part.headers["content-range"] == f"bytes 100-199/{len(VIDEO_BYTES)}"

    tail = await client.get("/api/videos/v1", headers={"Range": "bytes=-10"})
    assert tail.content == VIDEO_BYTES[-10:]

    bad = await client.get("/api/videos/v1", headers={"Range": "bytes=999999-"})
    assert bad.status_code == 416


async def test_photo_endpoint_does_not_serve_videos(api):
    client, db = api
    await db.images.insert_one({"id": "v2", "gridfs_id": "x", "kind": "video"})
    assert (await client.get("/api/photos/v2")).status_code == 404
