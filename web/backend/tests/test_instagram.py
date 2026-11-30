"""Condivisione manuale su Instagram: il server prepara la foto nelle proporzioni del feed."""
import io
from datetime import datetime, timezone

import pytest
from PIL import Image

from app.config import settings
from app.instagram import fit_for_instagram
from tests.conftest import signup

ADMIN = "camilla-admin@example.com"


@pytest.fixture(autouse=True)
def blog_settings(monkeypatch):
    monkeypatch.setattr(settings, "blog_admin_emails", [ADMIN])


def jpeg(width: int, height: int) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(buffer, format="JPEG")
    return buffer.getvalue()


def size_of(data: bytes) -> tuple[int, int]:
    image = Image.open(io.BytesIO(data))
    assert image.format == "JPEG"
    return image.size


def test_portrait_3_4_is_cropped_to_4_5():
    # Le foto generate sono 3:4: il feed accetta al massimo 4:5 in verticale
    assert size_of(fit_for_instagram(jpeg(900, 1200))) == (900, 1125)


def test_wide_landscape_is_cropped_to_1_91_and_resized():
    width, height = size_of(fit_for_instagram(jpeg(3000, 1000)))
    assert width == 1440
    assert abs(width / height - 1.91) < 0.01


def test_accepted_ratio_keeps_its_size():
    assert size_of(fit_for_instagram(jpeg(1000, 1000))) == (1000, 1000)


async def seed_post(db, post_id="p1", status="published"):
    await db.images.insert_one({"id": f"img-{post_id}", "data": jpeg(900, 1200), "kind": "blog", "mime": "image/jpeg"})
    now = datetime.now(timezone.utc)
    await db.blog_posts.insert_one({
        "id": post_id, "image_id": f"img-{post_id}", "caption": "Ciao Roma", "scene": "",
        "status": status, "created_at": now, "published_at": now,
    })


@pytest.mark.asyncio
async def test_admin_downloads_feed_ready_photo(client, db):
    await signup(client, email=ADMIN)
    await seed_post(db)

    response = await client.get("/api/blog/admin/posts/p1/instagram.jpg")

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    assert 'filename="instagram-p1.jpg"' in response.headers["content-disposition"]
    assert size_of(response.content) == (900, 1125)


@pytest.mark.asyncio
async def test_instagram_photo_is_admin_only(client, db):
    await seed_post(db)
    assert (await client.get("/api/blog/admin/posts/p1/instagram.jpg")).status_code == 401
    await signup(client, email="other@example.com")
    assert (await client.get("/api/blog/admin/posts/p1/instagram.jpg")).status_code == 403


@pytest.mark.asyncio
async def test_instagram_photo_of_missing_post_is_404(client, db):
    await signup(client, email=ADMIN)
    assert (await client.get("/api/blog/admin/posts/nope/instagram.jpg")).status_code == 404
