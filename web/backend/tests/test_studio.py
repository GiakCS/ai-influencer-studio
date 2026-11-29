import asyncio
from datetime import datetime, timedelta, timezone

from app import studio, video_gen
from app.config import settings
from tests.conftest import make_client, make_subscriber, signup

CHARACTER = {"name": "Giulia", "age": 24}


async def _wait_batches():
    for _ in range(50):
        if not studio._background_tasks:
            return
        await asyncio.sleep(0.01)


async def test_studio_requires_subscription(client, fake_images):
    await signup(client)
    response = await client.post("/api/characters", json=CHARACTER)
    assert response.status_code == 402


async def test_billing_disabled_lets_everyone_in(client, fake_images, monkeypatch):
    monkeypatch.setattr(settings, "billing_disabled", True)
    await signup(client)
    assert (await client.post("/api/characters", json=CHARACTER)).status_code == 201


async def test_minors_are_rejected(client, db, fake_images):
    user = await signup(client)
    await make_subscriber(db, user["id"])
    assert (await client.post("/api/characters", json={"name": "X", "age": 17})).status_code == 422


async def test_create_character_runs_batch_and_counts_usage(client, db, fake_images):
    user = await signup(client)
    await make_subscriber(db, user["id"])
    created = await client.post("/api/characters", json=CHARACTER)
    assert created.status_code == 201
    await _wait_batches()
    detail = (await client.get(f"/api/characters/{created.json()['id']}")).json()
    assert detail["photo_count"] == 3 and detail["batch_generating"] is False
    usage = (await client.get("/api/billing/status")).json()["usage"]
    assert usage["photos"] == 4  # cover + 3


async def test_failed_photos_are_refunded(client, db, fake_images):
    user = await signup(client)
    await make_subscriber(db, user["id"])
    fake_images["fail_scenes"] = 2
    created = (await client.post("/api/characters", json=CHARACTER)).json()
    await _wait_batches()
    detail = (await client.get(f"/api/characters/{created['id']}")).json()
    assert detail["photo_count"] == 1 and detail["batch_failed"] == 2
    assert (await client.get("/api/billing/status")).json()["usage"]["photos"] == 2


async def test_monthly_photo_limit(client, db, fake_images, monkeypatch):
    monkeypatch.setattr(settings, "monthly_photo_limit", 6)
    user = await signup(client)
    await make_subscriber(db, user["id"])
    char = (await client.post("/api/characters", json=CHARACTER)).json()  # uses 4
    await _wait_batches()
    over = await client.post(f"/api/characters/{char['id']}/generate-photos", json={"count": 3, "theme": "Capri"})
    assert over.status_code == 402
    ok = await client.post(f"/api/characters/{char['id']}/generate-photos", json={"count": 1, "theme": "Capri"})
    assert ok.status_code == 202


async def test_users_cannot_see_each_other(client, db, fake_images):
    owner = await signup(client)
    await make_subscriber(db, owner["id"])
    char = (await client.post("/api/characters", json=CHARACTER)).json()
    await _wait_batches()
    photo_id = (await client.get(f"/api/characters/{char['id']}")).json()["photos"][0]["id"]

    async with make_client() as intruder:
        await signup(intruder, "eve@example.com")
        assert (await intruder.get("/api/characters")).json()["characters"] == []
        assert (await intruder.get(f"/api/characters/{char['id']}")).status_code == 404
        assert (await intruder.get(f"/api/photos/{photo_id}")).status_code == 404
        assert (await intruder.get(f"/api/characters/{char['id']}/cover")).status_code == 404
        assert (await intruder.delete(f"/api/characters/{char['id']}")).status_code == 404
    assert (await client.get(f"/api/photos/{photo_id}")).status_code == 200


async def test_video_job_success_failure_and_refund(client, db, fake_images, monkeypatch):
    user = await signup(client)
    await make_subscriber(db, user["id"])
    char = (await client.post("/api/characters", json=CHARACTER)).json()
    await _wait_batches()
    photo_id = (await client.get(f"/api/characters/{char['id']}")).json()["photos"][0]["id"]

    styles = []

    def fake_video(image, duration, on_status, style="standard"):
        styles.append(style)
        on_status("processing")
        return b"0123456789" * 100, "video/mp4"

    monkeypatch.setattr(video_gen, "generate_video", fake_video)
    started = await client.post(
        f"/api/characters/{char['id']}/generate-video", json={"photo_id": photo_id, "duration": 5, "style": "sexy"}
    )
    assert started.status_code == 202
    await _wait_batches()
    detail = (await client.get(f"/api/characters/{char['id']}")).json()
    assert detail["video_count"] == 1 and detail["video_generating"] is False
    assert styles == ["sexy"]
    video_id = detail["videos"][0]["id"]

    part = await client.get(f"/api/videos/{video_id}", headers={"Range": "bytes=0-9"})
    assert part.status_code == 206 and part.content == b"0123456789"

    def broken(*args):
        raise video_gen.InsufficientCreditsError("Credito insufficiente per generare il video")

    monkeypatch.setattr(video_gen, "generate_video", broken)
    await client.post(f"/api/characters/{char['id']}/generate-video", json={"photo_id": photo_id, "duration": 3})
    await _wait_batches()
    detail = (await client.get(f"/api/characters/{char['id']}")).json()
    assert detail["video_error"].startswith("Credito insufficiente")
    assert (await client.get("/api/billing/status")).json()["usage"]["videos"] == 1  # failed one refunded


async def test_second_video_request_is_rejected(client, db, fake_images, monkeypatch):
    user = await signup(client)
    await make_subscriber(db, user["id"])
    char = (await client.post("/api/characters", json=CHARACTER)).json()
    await _wait_batches()
    photo_id = (await client.get(f"/api/characters/{char['id']}")).json()["photos"][0]["id"]
    release = asyncio.Event()

    async def slow(*args):
        await release.wait()

    monkeypatch.setattr(studio, "run_video", slow)
    payload = {"photo_id": photo_id, "duration": 3}
    first, second = await asyncio.gather(
        client.post(f"/api/characters/{char['id']}/generate-video", json=payload),
        client.post(f"/api/characters/{char['id']}/generate-video", json=payload),
    )
    assert sorted([first.status_code, second.status_code]) == [202, 409]
    assert (await client.get("/api/billing/status")).json()["usage"]["videos"] == 1
    release.set()


async def test_restart_releases_stuck_jobs(db):
    await db.characters.insert_one({"id": "c", "batch_generating": True, "video_generating": True})
    await studio.release_interrupted_jobs(db)
    doc = await db.characters.find_one({"id": "c"})
    assert not doc["batch_generating"] and not doc["video_generating"]
    assert doc["video_error"] == studio.INTERRUPTED_MSG


async def test_expired_subscription_is_refreshed_from_stripe(client, db, fake_images, monkeypatch):
    from app import billing

    user = await signup(client)
    await db.users.update_one({"id": user["id"]}, {"$set": {
        "subscription_id": "sub_1", "subscription_status": "active",
        "current_period_end": datetime.now(timezone.utc) - timedelta(days=1),
        "subscription_checked_at": datetime.now(timezone.utc),
    }})

    async def renewed(sub_id):
        end = int((datetime.now(timezone.utc) + timedelta(days=30)).timestamp())
        return {"id": sub_id, "status": "active", "customer": "cus_1",
                "items": {"data": [{"current_period_end": end}]}}

    monkeypatch.setattr(billing, "_retrieve_subscription", renewed)
    assert (await client.post("/api/characters", json=CHARACTER)).status_code == 201


def _png(color=(200, 120, 90)) -> bytes:
    import io

    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (40, 50), color).save(buffer, format="PNG")
    return buffer.getvalue()


async def test_replace_cover_with_own_photo(client, db, fake_images):
    owner = await signup(client)
    await make_subscriber(db, owner["id"])
    char = (await client.post("/api/characters", json=CHARACTER)).json()
    await _wait_batches()

    response = await client.put(
        f"/api/characters/{char['id']}/cover", files={"file": ("camilla.png", _png(), "image/png")}
    )
    assert response.status_code == 200, response.text
    assert response.json()["cover_version"]

    cover = await client.get(f"/api/characters/{char['id']}/cover")
    assert cover.content.startswith(b"\xff\xd8")  # convertita in JPEG
    assert cover.content != b"\xff\xd8cover"  # non è più quella generata


async def test_replace_cover_rejects_non_images(client, db, fake_images):
    owner = await signup(client)
    await make_subscriber(db, owner["id"])
    char = (await client.post("/api/characters", json=CHARACTER)).json()
    url = f"/api/characters/{char['id']}/cover"

    gif = await client.put(url, files={"file": ("x.gif", b"GIF89a", "image/gif")})
    assert gif.status_code == 400
    fake = await client.put(url, files={"file": ("x.png", b"non sono un'immagine", "image/png")})
    assert fake.status_code == 400
    cover = await client.get(f"/api/characters/{char['id']}/cover")
    assert cover.content == b"\xff\xd8cover"  # la cover originale resta


async def test_replace_cover_only_by_owner(client, db, fake_images):
    owner = await signup(client)
    await make_subscriber(db, owner["id"])
    char = (await client.post("/api/characters", json=CHARACTER)).json()

    async with make_client() as intruder:
        await signup(intruder, "eve@example.com")
        response = await intruder.put(
            f"/api/characters/{char['id']}/cover", files={"file": ("x.png", _png(), "image/png")}
        )
        assert response.status_code == 404
    assert (await client.get(f"/api/characters/{char['id']}/cover")).content == b"\xff\xd8cover"
