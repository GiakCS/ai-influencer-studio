"""Instagram: ritaglio delle foto, collegamento OAuth e pubblicazione, contro un finto server Meta."""
import io

import pytest
from PIL import Image

from app import instagram
from tests.test_blog import seed_post


def _jpeg(width, height):
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), (200, 120, 90)).save(buffer, format="JPEG")
    return buffer.getvalue()


def _size(data):
    image = Image.open(io.BytesIO(data))
    assert image.format == "JPEG"
    return image.size


# ---------------- Ritaglio ----------------
def test_fit_crops_portrait_3_4_to_4_5():
    width, height = _size(instagram.fit_for_instagram(_jpeg(900, 1200)))
    assert width == 900
    assert abs(width / height - 0.8) < 0.01


def test_fit_crops_panorama_to_1_91():
    width, height = _size(instagram.fit_for_instagram(_jpeg(3000, 1000)))
    assert abs(width / height - 1.91) < 0.01


def test_fit_keeps_square_and_shrinks_large_images():
    assert _size(instagram.fit_for_instagram(_jpeg(500, 500))) == (500, 500)
    width, height = _size(instagram.fit_for_instagram(_jpeg(2880, 2880)))
    assert (width, height) == (1440, 1440)


@pytest.mark.asyncio
async def test_public_instagram_media_only_for_published_posts(client, db):
    await seed_post(db, "p1")
    await seed_post(db, "d1", status="draft")
    await db.images.update_one({"id": "img-p1"}, {"$set": {"data": _jpeg(600, 800)}})

    response = await client.get("/api/integrations/instagram/media/img-p1.jpg")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    width, height = _size(response.content)
    assert abs(width / height - 0.8) < 0.01
    assert (await client.get("/api/integrations/instagram/media/img-d1.jpg")).status_code == 404
    assert (await client.get("/api/integrations/instagram/media/nope.jpg")).status_code == 404


# ---------------- Finto server Meta ----------------
import json
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import httpx

from app.config import settings
from tests.conftest import ORIGIN, signup
from tests.test_blog import ADMIN

APP_ID = "1234567890"
REDIRECT = f"{ORIGIN}/api/integrations/instagram/callback"


class FakeMeta:
    """Risponde come le API Meta documentate e registra le richieste ricevute."""

    def __init__(self):
        self.requests = []
        self.status_codes = ["IN_PROGRESS", "FINISHED"]
        self.fail = {}  # percorso -> (status, body)
        self.long_token = "LONG-1"

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path
        if path in self.fail:
            status, body = self.fail[path]
            return httpx.Response(status, json=body)
        host = request.url.host
        if host == "api.instagram.com" and path == "/oauth/access_token":
            form = parse_qs(request.content.decode())
            assert form["grant_type"] == ["authorization_code"]
            assert form["redirect_uri"] == [REDIRECT]
            return httpx.Response(200, json={"data": [{"access_token": "SHORT", "user_id": "17841", "permissions": "x"}]})
        if host == "graph.instagram.com" and path == "/access_token":
            assert request.url.params["grant_type"] == "ig_exchange_token"
            return httpx.Response(200, json={"access_token": self.long_token, "token_type": "bearer", "expires_in": 5183944})
        if host == "graph.instagram.com" and path == "/refresh_access_token":
            assert request.url.params["grant_type"] == "ig_refresh_token"
            return httpx.Response(200, json={"access_token": "LONG-2", "token_type": "bearer", "expires_in": 5183944})
        if host == "graph.instagram.com" and path.endswith("/me"):
            return httpx.Response(200, json={"data": [{"user_id": "17841", "username": "camilla.rome"}]})
        if host == "graph.instagram.com" and path.endswith("/17841/media"):
            return httpx.Response(200, json={"id": "container-1"})
        if host == "graph.instagram.com" and path.endswith("/container-1"):
            return httpx.Response(200, json={"status_code": self.status_codes.pop(0), "id": "container-1"})
        if host == "graph.instagram.com" and path.endswith("/17841/media_publish"):
            return httpx.Response(200, json={"id": "media-9"})
        if host == "graph.instagram.com" and path.endswith("/media-9"):
            return httpx.Response(200, json={"permalink": "https://www.instagram.com/p/ABC/", "id": "media-9"})
        return httpx.Response(404, json={"error": {"message": f"unexpected {request.method} {request.url}"}})

    def paths(self):
        return [r.url.path for r in self.requests]


@pytest.fixture
def meta(monkeypatch):
    fake = FakeMeta()
    monkeypatch.setattr(instagram, "_transport", httpx.MockTransport(fake.handler))
    monkeypatch.setattr(instagram, "POLL_INTERVAL_S", 0)
    monkeypatch.setattr(settings, "instagram_app_id", APP_ID)
    monkeypatch.setattr(settings, "instagram_app_secret", "app-secret")
    monkeypatch.setattr(settings, "blog_admin_emails", [ADMIN])
    return fake


async def connect(client):
    url = (await client.get("/api/integrations/instagram/connect")).json()["url"]
    state = parse_qs(urlparse(url).query)["state"][0]
    return await client.get("/api/integrations/instagram/callback", params={"code": "CODE", "state": state})


# ---------------- Collegamento ----------------
@pytest.mark.asyncio
async def test_connect_requires_blog_admin(client, db, meta):
    assert (await client.get("/api/integrations/instagram/connect")).status_code == 401
    await signup(client, email="other@example.com")
    assert (await client.get("/api/integrations/instagram/connect")).status_code == 403


@pytest.mark.asyncio
async def test_connect_url_asks_only_needed_permissions(client, db, meta):
    await signup(client, email=ADMIN)
    url = urlparse((await client.get("/api/integrations/instagram/connect")).json()["url"])
    query = parse_qs(url.query)
    assert f"{url.scheme}://{url.netloc}{url.path}" == "https://www.instagram.com/oauth/authorize"
    assert query["client_id"] == [APP_ID]
    assert query["redirect_uri"] == [REDIRECT]
    assert query["response_type"] == ["code"]
    assert query["scope"] == ["instagram_business_basic,instagram_business_content_publish"]
    assert query["state"][0]


@pytest.mark.asyncio
async def test_status_when_app_not_configured(client, db, monkeypatch):
    monkeypatch.setattr(settings, "blog_admin_emails", [ADMIN])
    monkeypatch.setattr(settings, "instagram_app_id", "")
    await signup(client, email=ADMIN)
    status = (await client.get("/api/integrations/instagram/status")).json()
    assert status == {"configured": False, "connected": False, "username": None, "expires_at": None, "redirect_uri": REDIRECT}
    assert (await client.get("/api/integrations/instagram/connect")).status_code == 503


@pytest.mark.asyncio
async def test_callback_stores_encrypted_long_lived_token(client, db, meta):
    await signup(client, email=ADMIN)
    response = await connect(client)
    assert response.status_code == 307
    assert response.headers["location"] == f"{ORIGIN}/admin/collegamenti?instagram=ok"

    doc = await db.integrations.find_one({"id": "instagram"})
    assert doc["ig_user_id"] == "17841" and doc["username"] == "camilla.rome"
    assert "LONG-1" not in json.dumps(doc, default=str)          # mai in chiaro nel database
    assert instagram.decrypt_token(doc["token"]) == "LONG-1"
    status = (await client.get("/api/integrations/instagram/status")).json()
    assert status["connected"] is True and status["username"] == "camilla.rome"
    assert status["expires_at"]


@pytest.mark.asyncio
async def test_callback_rejects_forged_state(client, db, meta):
    await signup(client, email=ADMIN)
    response = await client.get("/api/integrations/instagram/callback", params={"code": "CODE", "state": "forged"})
    assert response.status_code == 307
    assert "instagram=errore" in response.headers["location"]
    assert meta.requests == []                                    # nessuno scambio di token
    assert await db.integrations.find_one({"id": "instagram"}) is None


@pytest.mark.asyncio
async def test_callback_when_user_denies(client, db, meta):
    await signup(client, email=ADMIN)
    response = await client.get("/api/integrations/instagram/callback",
                                params={"error": "access_denied", "error_reason": "user_denied"})
    assert "instagram=annullato" in response.headers["location"]
    assert meta.requests == []


@pytest.mark.asyncio
async def test_callback_reports_meta_error(client, db, meta):
    await signup(client, email=ADMIN)
    meta.fail["/oauth/access_token"] = (400, {"error_type": "OAuthException", "code": 400,
                                               "error_message": "Matching code was not found or was already used"})
    response = await connect(client)
    assert "instagram=errore" in response.headers["location"]
    assert await db.integrations.find_one({"id": "instagram"}) is None


@pytest.mark.asyncio
async def test_disconnect_removes_token(client, db, meta):
    await signup(client, email=ADMIN)
    await connect(client)
    assert (await client.post("/api/integrations/instagram/disconnect")).status_code == 200
    assert await db.integrations.find_one({"id": "instagram"}) is None
    assert (await client.get("/api/integrations/instagram/status")).json()["connected"] is False


@pytest.mark.asyncio
async def test_token_older_than_a_day_is_refreshed(client, db, meta):
    await signup(client, email=ADMIN)
    await connect(client)
    old = datetime.now(timezone.utc) - timedelta(days=2)
    await db.integrations.update_one({"id": "instagram"}, {"$set": {"refreshed_at": old}})

    assert await instagram.current_token() == "LONG-2"
    doc = await db.integrations.find_one({"id": "instagram"})
    assert instagram.decrypt_token(doc["token"]) == "LONG-2"
    assert "/refresh_access_token" in meta.paths()


@pytest.mark.asyncio
async def test_expired_token_asks_to_reconnect(client, db, meta):
    await signup(client, email=ADMIN)
    await connect(client)
    await db.integrations.update_one({"id": "instagram"}, {"$set": {"expires_at": datetime.now(timezone.utc) - timedelta(minutes=1)}})
    with pytest.raises(instagram.InstagramError, match="scaduto"):
        await instagram.current_token()


# ---------------- Pubblicazione ----------------
def _json(request):
    return json.loads(request.content.decode())


@pytest.mark.asyncio
async def test_publish_post_to_instagram(client, db, meta):
    await signup(client, email=ADMIN)
    await connect(client)
    await seed_post(db, "p1")
    meta.requests.clear()

    response = await client.post("/api/integrations/instagram/posts/p1")
    assert response.status_code == 200, response.text
    assert response.json()["permalink"] == "https://www.instagram.com/p/ABC/"

    container = meta.requests[0]
    assert container.url.path == f"/{instagram.API_VERSION}/17841/media"
    assert container.headers["authorization"] == "Bearer LONG-1"
    assert _json(container) == {
        "image_url": f"{ORIGIN}/api/integrations/instagram/media/img-p1.jpg",
        "caption": "caption p1",
        "is_ai_generated": True,
    }
    publish = next(r for r in meta.requests if r.url.path.endswith("/media_publish"))
    assert _json(publish) == {"creation_id": "container-1"}
    assert meta.paths().count(f"/{instagram.API_VERSION}/container-1") == 2   # IN_PROGRESS, poi FINISHED

    post = await db.blog_posts.find_one({"id": "p1"})
    assert post["instagram"]["media_id"] == "media-9"
    assert post["instagram"]["permalink"] == "https://www.instagram.com/p/ABC/"
    admin_post = next(p for p in (await client.get("/api/blog/admin/posts")).json()["posts"] if p["id"] == "p1")
    assert admin_post["instagram"]["permalink"] == "https://www.instagram.com/p/ABC/"


@pytest.mark.asyncio
async def test_publish_twice_is_refused(client, db, meta):
    await signup(client, email=ADMIN)
    await connect(client)
    await seed_post(db, "p1")
    assert (await client.post("/api/integrations/instagram/posts/p1")).status_code == 200
    meta.requests.clear()
    response = await client.post("/api/integrations/instagram/posts/p1")
    assert response.status_code == 409
    assert meta.requests == []


@pytest.mark.asyncio
async def test_only_published_blog_posts_can_go_to_instagram(client, db, meta):
    await signup(client, email=ADMIN)
    await connect(client)
    await seed_post(db, "d1", status="draft")
    assert (await client.post("/api/integrations/instagram/posts/d1")).status_code == 409
    assert (await client.post("/api/integrations/instagram/posts/missing")).status_code == 404


@pytest.mark.asyncio
async def test_sexy_photos_never_go_to_instagram(client, db, meta):
    await signup(client, email=ADMIN)
    await connect(client)
    await seed_post(db, "p1")
    await db.blog_posts.update_one({"id": "p1"}, {"$set": {"style": "sexy"}})
    meta.requests.clear()
    assert (await client.post("/api/integrations/instagram/posts/p1")).status_code == 400
    assert meta.requests == []


@pytest.mark.asyncio
async def test_publish_requires_connection_and_admin(client, db, meta):
    await seed_post(db, "p1")
    assert (await client.post("/api/integrations/instagram/posts/p1")).status_code == 401
    await signup(client, email=ADMIN)
    response = await client.post("/api/integrations/instagram/posts/p1")
    assert response.status_code == 409
    assert "non è collegato" in response.json()["detail"]


@pytest.mark.asyncio
async def test_failed_container_can_be_retried(client, db, meta):
    await signup(client, email=ADMIN)
    await connect(client)
    await seed_post(db, "p1")
    meta.status_codes = ["ERROR"]
    response = await client.post("/api/integrations/instagram/posts/p1")
    assert response.status_code == 502
    assert "Instagram" in response.json()["detail"]
    assert "instagram" not in await db.blog_posts.find_one({"id": "p1"})

    meta.status_codes = ["FINISHED"]
    assert (await client.post("/api/integrations/instagram/posts/p1")).status_code == 200


@pytest.mark.asyncio
async def test_meta_error_message_is_shown(client, db, meta):
    await signup(client, email=ADMIN)
    await connect(client)
    await seed_post(db, "p1")
    meta.fail[f"/{instagram.API_VERSION}/17841/media"] = (400, {"error": {"message": "The aspect ratio is not supported.", "code": 36003}})
    response = await client.post("/api/integrations/instagram/posts/p1")
    assert response.status_code == 502
    assert "aspect ratio" in response.json()["detail"]
