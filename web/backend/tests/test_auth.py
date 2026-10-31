from tests.conftest import make_client, signup


async def test_register_login_logout_flow(client):
    user = await signup(client, "Anna@Example.com")
    assert user["email"] == "anna@example.com"
    me = await client.get("/api/auth/me")
    assert me.status_code == 200 and me.json()["billing"]["active"] is False

    await client.post("/api/auth/logout")
    client.cookies.clear()
    assert (await client.get("/api/auth/me")).status_code == 401

    bad = await client.post("/api/auth/login", json={"email": "anna@example.com", "password": "wrongpass"})
    assert bad.status_code == 401
    ok = await client.post("/api/auth/login", json={"email": "ANNA@example.com", "password": "password123"})
    assert ok.status_code == 200
    assert (await client.get("/api/auth/me")).status_code == 200


async def test_password_hash_is_not_exposed_or_stored_plain(client, db):
    await signup(client)
    stored = await db.users.find_one({"email": "anna@example.com"})
    assert stored["password_hash"].startswith("$2")
    assert "password" not in (await client.get("/api/auth/me")).text.lower().replace("password_", "")


async def test_duplicate_email_and_validation(client):
    await signup(client)
    dup = await client.post("/api/auth/register", json={"email": "anna@example.com", "password": "password123", "accept_terms": True})
    assert dup.status_code == 409
    short = await client.post("/api/auth/register", json={"email": "b@example.com", "password": "short", "accept_terms": True})
    assert short.status_code == 422
    no_terms = await client.post("/api/auth/register", json={"email": "c@example.com", "password": "password123", "accept_terms": False})
    assert no_terms.status_code == 400


async def test_login_is_rate_limited(client):
    await signup(client)
    for _ in range(10):
        await client.post("/api/auth/login", json={"email": "anna@example.com", "password": "nope-nope"})
    blocked = await client.post("/api/auth/login", json={"email": "anna@example.com", "password": "password123"})
    assert blocked.status_code == 429


async def test_logout_all_invalidates_other_sessions(client, db):
    await signup(client)
    async with make_client() as other:
        await other.post("/api/auth/login", json={"email": "anna@example.com", "password": "password123"})
        assert (await other.get("/api/auth/me")).status_code == 200
        await client.post("/api/auth/logout-all")
        assert (await other.get("/api/auth/me")).status_code == 401


async def test_foreign_origin_is_refused(client):
    response = await client.post(
        "/api/auth/login",
        json={"email": "anna@example.com", "password": "password123"},
        headers={"Origin": "https://evil.example"},
    )
    assert response.status_code == 403
