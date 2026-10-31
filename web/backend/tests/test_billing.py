import hashlib
import hmac
import json
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import stripe

from app import billing
from tests.conftest import signup

PERIOD_END = int((datetime.now(timezone.utc) + timedelta(days=30)).timestamp())


def _sub(status="active", customer="cus_1"):
    return {"id": "sub_1", "status": status, "customer": customer, "cancel_at_period_end": False,
            "metadata": {}, "items": {"data": [{"current_period_end": PERIOD_END}]}}


class FakeStripeObject(SimpleNamespace):
    def to_dict(self):
        return dict(self.__dict__)


async def test_checkout_creates_customer_once(client, db, monkeypatch):
    user = await signup(client)
    created = []
    monkeypatch.setattr(stripe.Customer, "create", lambda **kw: created.append(kw) or SimpleNamespace(id="cus_1"))
    sessions = []
    monkeypatch.setattr(stripe.checkout.Session, "create", lambda **kw: sessions.append(kw) or SimpleNamespace(url="https://checkout.stripe.test/s"))
    for _ in range(2):
        response = await client.post("/api/billing/checkout")
        assert response.json() == {"url": "https://checkout.stripe.test/s"}
    assert len(created) == 1
    params = sessions[0]
    assert params["mode"] == "subscription" and params["client_reference_id"] == user["id"]
    assert params["line_items"][0]["price_data"]["unit_amount"] == 500
    assert params["line_items"][0]["price_data"]["recurring"] == {"interval": "month"}


async def test_sync_activates_subscription(client, db, monkeypatch):
    user = await signup(client)
    monkeypatch.setattr(
        stripe.checkout.Session, "retrieve",
        lambda sid: FakeStripeObject(client_reference_id=user["id"], subscription="sub_1"),
    )

    async def retrieve(sub_id):
        return _sub()

    monkeypatch.setattr(billing, "_retrieve_subscription", retrieve)
    response = await client.post("/api/billing/sync", json={"session_id": "cs_test_1234567890"})
    assert response.status_code == 200 and response.json()["active"] is True


async def test_sync_rejects_someone_elses_session(client, monkeypatch):
    await signup(client)
    monkeypatch.setattr(
        stripe.checkout.Session, "retrieve",
        lambda sid: FakeStripeObject(client_reference_id="other-user", subscription="sub_1"),
    )
    response = await client.post("/api/billing/sync", json={"session_id": "cs_test_1234567890"})
    assert response.status_code == 403


def _signed(payload: dict, secret="whsec_test"):
    body = json.dumps(payload)
    ts = int(time.time())
    sig = hmac.new(secret.encode(), f"{ts}.{body}".encode(), hashlib.sha256).hexdigest()
    return body, {"stripe-signature": f"t={ts},v1={sig}", "content-type": "application/json"}


async def test_webhook_updates_subscription(client, db, monkeypatch):
    user = await signup(client)
    await db.users.update_one({"id": user["id"]}, {"$set": {"stripe_customer_id": "cus_1"}})
    state = {"status": "active"}

    async def retrieve(sub_id):
        return _sub(state["status"])

    monkeypatch.setattr(billing, "_retrieve_subscription", retrieve)
    event = {"id": "evt_1", "object": "event", "type": "customer.subscription.updated",
             "data": {"object": {"id": "sub_1", "object": "subscription"}}}
    body, headers = _signed(event)
    assert (await client.post("/api/billing/webhook", content=body, headers=headers)).status_code == 200
    assert (await client.get("/api/billing/status")).json()["active"] is True

    state["status"] = "canceled"
    body, headers = _signed({**event, "id": "evt_2", "type": "customer.subscription.deleted"})
    await client.post("/api/billing/webhook", content=body, headers=headers)
    assert (await db.users.find_one({"id": user["id"]}))["subscription_status"] == "canceled"


async def test_webhook_rejects_bad_signature(client):
    body, headers = _signed({"id": "evt", "type": "x", "data": {"object": {}}}, secret="whsec_wrong")
    assert (await client.post("/api/billing/webhook", content=body, headers=headers)).status_code == 400
