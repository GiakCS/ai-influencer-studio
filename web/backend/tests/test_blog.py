"""Blog: il pubblico vede solo i post pubblicati, l'admin richiede una sessione autorizzata."""
import asyncio
from datetime import datetime, timezone

import pytest

from app import blog, blog_gen
from app.config import settings
from tests.conftest import make_client, signup

ADMIN = "camilla-admin@example.com"
CHAR_ID = "char-camilla"


@pytest.fixture(autouse=True)
def blog_settings(monkeypatch):
    monkeypatch.setattr(settings, "blog_admin_emails", [ADMIN])
    monkeypatch.setattr(settings, "blog_character_id", CHAR_ID)


async def seed_post(db, post_id, status="published", image_id=None):
    image_id = image_id or f"img-{post_id}"
    await db.images.insert_one({"id": image_id, "data": b"\xff\xd8jpg", "kind": "blog", "mime": "image/jpeg"})
    now = datetime.now(timezone.utc)
    await db.blog_posts.insert_one({
        "id": post_id, "image_id": image_id, "caption": f"caption {post_id}", "scene": "scene",
        "status": status, "created_at": now, "published_at": now if status == "published" else None,
    })


async def seed_character(db):
    await db.characters.insert_one({"id": CHAR_ID, "name": "Camilla", "age": 19, "hair": "blonde"})
    await db.images.insert_one({"id": f"cover-{CHAR_ID}", "data": b"\xff\xd8cover", "kind": "cover", "mime": "image/jpeg"})


@pytest.mark.asyncio
async def test_public_sees_only_published(client, db):
    await seed_post(db, "p1")
    await seed_post(db, "d1", status="draft")

    posts = (await client.get("/api/blog/posts")).json()["posts"]
    assert [p["id"] for p in posts] == ["p1"]
    assert (await client.get("/api/blog/posts/d1")).status_code == 404
    assert (await client.get("/api/blog/media/img-d1")).status_code == 404
    media = await client.get("/api/blog/media/img-p1")
    assert media.status_code == 200 and media.headers["content-type"] == "image/jpeg"
    assert (await client.get("/api/blog/profile")).json()["post_count"] == 1


@pytest.mark.asyncio
async def test_admin_requires_allowed_user(client, db):
    assert (await client.get("/api/blog/admin/drafts")).status_code == 401
    await signup(client, email="other@example.com")
    assert (await client.get("/api/blog/admin/drafts")).status_code == 403


@pytest.mark.asyncio
async def test_admin_publish_edit_delete(client, db):
    await signup(client, email=ADMIN)
    await seed_post(db, "d1", status="draft")

    assert [p["id"] for p in (await client.get("/api/blog/admin/drafts")).json()["posts"]] == ["d1"]
    edited = await client.patch("/api/blog/admin/posts/d1", json={"caption": "  Nuova didascalia  "})
    assert edited.json()["caption"] == "Nuova didascalia"
    published = await client.post("/api/blog/admin/posts/d1/publish")
    assert published.json()["status"] == "published" and published.json()["published_at"]
    assert (await client.get("/api/blog/posts/d1")).status_code == 200

    assert (await client.delete("/api/blog/admin/posts/d1")).json() == {"deleted": True}
    assert await db.images.find_one({"id": "img-d1"}) is None


@pytest.mark.asyncio
async def test_admin_upload_and_settings(client, db):
    await signup(client, email=ADMIN)
    response = await client.post(
        "/api/blog/admin/upload",
        files={"file": ("foto.jpg", b"\xff\xd8not-really-a-jpeg", "image/jpeg")},
        data={"caption": "Cornetto in hand", "publish": "true"},
    )
    assert response.status_code == 201, response.text
    assert response.json()["status"] == "published"
    bad = await client.post(
        "/api/blog/admin/upload", files={"file": ("x.gif", b"GIF89a", "image/gif")}, data={"caption": "x"}
    )
    assert bad.status_code == 400

    saved = await client.put("/api/blog/admin/settings", json={
        "display_name": "Camilla", "tagline": "Ciao", "bio": "Bio", "location": "Roma",
        "instagram_url": "https://instagram.com/x", "fanvue_url": "",
    })
    assert saved.json()["tagline"] == "Ciao" and saved.json()["character_id"] == CHAR_ID
    assert (await client.get("/api/blog/profile")).json()["tagline"] == "Ciao"


@pytest.mark.asyncio
async def test_generation_creates_drafts(client, db, fake_images, monkeypatch):
    async def caption(character, scene):
        return f"caption for {scene}"

    monkeypatch.setattr(blog_gen, "generate_caption", caption)
    await seed_character(db)
    await signup(client, email=ADMIN)
    fake_images["fail_scenes"] = 1

    assert (await client.post("/api/blog/admin/generate", json={"count": 3})).status_code == 202
    for _ in range(50):
        status = (await client.get("/api/blog/admin/status")).json()
        if not status["generating"]:
            break
        await asyncio.sleep(0.02)

    assert status["done"] == 3 and status["failed"] == 1
    drafts = (await client.get("/api/blog/admin/drafts")).json()["posts"]
    assert len(drafts) == 2 and all(p["status"] == "draft" for p in drafts)
    assert (await client.get("/api/blog/posts")).json()["posts"] == []


@pytest.mark.asyncio
async def test_generation_rejects_parallel_runs(client, db):
    await signup(client, email=ADMIN)
    await db.blog_status.insert_one({"id": "singleton", "generating": True})
    assert (await client.post("/api/blog/admin/generate", json={"count": 1})).status_code == 409


def test_next_run_is_7am_rome(monkeypatch):
    monkeypatch.setattr(settings, "blog_daily_hour", 7)
    monkeypatch.setattr(settings, "blog_timezone", "Europe/Rome")
    # 05:00 UTC = 06:00 a Roma (ora solare) -> mancano 60 minuti
    assert blog.seconds_until_next_run(datetime(2026, 11, 26, 5, 0, tzinfo=timezone.utc)) == 3600
    # 07:30 a Roma -> domani alle 7:00
    assert blog.seconds_until_next_run(datetime(2026, 11, 26, 6, 30, tzinfo=timezone.utc)) == 23.5 * 3600


def test_pick_scenes_avoids_recent():
    recent = blog_gen.DAILY_SCENES[:5]
    picked = blog_gen.pick_scenes(10, recent)
    assert len(set(picked)) == 10 and not set(picked) & set(recent)


@pytest.mark.asyncio
async def test_registration_can_be_closed(client, db, monkeypatch):
    monkeypatch.setattr(settings, "registration_disabled", True)
    response = await client.post(
        "/api/auth/register", json={"email": "x@example.com", "password": "password123", "accept_terms": True}
    )
    assert response.status_code == 403
