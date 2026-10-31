"""Monthly subscription with Stripe Checkout, plus the monthly photo/video allowance.

The subscription state is cached on the user document. It is updated by the Stripe
webhook when one is configured, and otherwise refreshed from the Stripe API when
the user comes back from Checkout or when the cached state is stale. That way a
local demo works without exposing a webhook endpoint.
"""
import asyncio
import logging
from datetime import datetime, timedelta, timezone

import stripe
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from . import db as database
from .config import settings
from .security import current_user

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/billing", tags=["billing"])

ACTIVE_STATUSES = {"active", "trialing"}
REFRESH_AFTER = timedelta(minutes=10)
KINDS = {"photo": "photos", "video": "videos"}


# ---------------- Allowance ----------------
def current_period(now: datetime | None = None) -> str:
    return (now or datetime.now(timezone.utc)).strftime("%Y-%m")


def _limit(kind: str) -> int:
    return settings.monthly_photo_limit if kind == "photo" else settings.monthly_video_limit


async def get_usage(user_id: str) -> dict:
    doc = await database.db.usage.find_one({"user_id": user_id, "period": current_period()}) or {}
    return {
        "period": current_period(),
        "photos": doc.get("photos", 0),
        "videos": doc.get("videos", 0),
        "photo_limit": settings.monthly_photo_limit,
        "video_limit": settings.monthly_video_limit,
    }


async def reserve(user_id: str, kind: str, wanted: int, minimum: int | None = None) -> int:
    """Atomically take up to `wanted` units of this month's allowance.

    Returns how many were reserved (at least `minimum`, default `wanted`),
    or raises 402 when not enough is left.
    """
    field, limit = KINDS[kind], _limit(kind)
    minimum = wanted if minimum is None else minimum
    period = current_period()
    await database.db.usage.update_one(
        {"user_id": user_id, "period": period},
        {"$setOnInsert": {"photos": 0, "videos": 0}},
        upsert=True,
    )
    for _ in range(5):  # retry if another request changed the counter meanwhile
        doc = await database.db.usage.find_one({"user_id": user_id, "period": period})
        used = doc.get(field, 0)
        take = min(wanted, limit - used)
        if take < max(minimum, 1):
            noun = "foto" if kind == "photo" else "video"
            raise HTTPException(
                status_code=402,
                detail=f"Hai esaurito i {noun} inclusi questo mese ({limit}). Si rinnovano il mese prossimo.",
            )
        updated = await database.db.usage.update_one(
            {"user_id": user_id, "period": period, field: used},
            {"$inc": {field: take}},
        )
        if updated.modified_count:
            return take
    raise HTTPException(status_code=409, detail="Troppe richieste in contemporanea, riprova")


async def refund(user_id: str, kind: str, amount: int, period: str | None = None) -> None:
    if amount > 0:
        await database.db.usage.update_one(
            {"user_id": user_id, "period": period or current_period()},
            {"$inc": {KINDS[kind]: -amount}},
        )


# ---------------- Subscription state ----------------
def _stripe_ready() -> None:
    if not settings.stripe_secret_key:
        raise HTTPException(status_code=503, detail="Pagamenti non configurati sul server (STRIPE_SECRET_KEY)")
    stripe.api_key = settings.stripe_secret_key


def _subscription_fields(sub: dict) -> dict:
    items = (sub.get("items") or {}).get("data") or [{}]
    # Newer Stripe API versions moved the period end onto the subscription item
    period_end = sub.get("current_period_end") or items[0].get("current_period_end")
    return {
        "subscription_id": sub.get("id"),
        "subscription_status": sub.get("status"),
        "current_period_end": (
            datetime.fromtimestamp(period_end, tz=timezone.utc) if period_end else None
        ),
        "cancel_at_period_end": bool(sub.get("cancel_at_period_end")),
        "subscription_checked_at": datetime.now(timezone.utc),
    }


async def _store_subscription(user_id: str, sub: dict) -> dict:
    fields = _subscription_fields(sub)
    if sub.get("customer"):
        fields["stripe_customer_id"] = sub["customer"]
    await database.db.users.update_one({"id": user_id}, {"$set": fields})
    return fields


async def _retrieve_subscription(subscription_id: str) -> dict:
    _stripe_ready()
    sub = await asyncio.to_thread(stripe.Subscription.retrieve, subscription_id)
    return sub.to_dict()


def _aware(value):
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)  # Mongo returns naive UTC datetimes
    return value


async def refresh_subscription(user: dict, force: bool = False) -> dict:
    """Re-read the subscription from Stripe when the cached copy may be outdated."""
    if not user.get("subscription_id") or not settings.stripe_secret_key:
        return user
    checked = _aware(user.get("subscription_checked_at"))
    period_end = _aware(user.get("current_period_end"))
    now = datetime.now(timezone.utc)
    stale = not checked or now - checked > REFRESH_AFTER
    expired = period_end is not None and period_end < now
    if not (force or stale or expired):
        return user
    try:
        sub = await _retrieve_subscription(user["subscription_id"])
    except stripe.StripeError as exc:
        logger.warning("Aggiornamento abbonamento non riuscito: %s", exc)
        return user
    return {**user, **await _store_subscription(user["id"], sub)}


def is_active(user: dict) -> bool:
    if settings.billing_disabled:
        return True
    period_end = _aware(user.get("current_period_end"))
    return user.get("subscription_status") in ACTIVE_STATUSES and (
        period_end is None or period_end > datetime.now(timezone.utc)
    )


async def require_subscriber(user: dict = Depends(current_user)) -> dict:
    if is_active(user):
        return user
    user = await refresh_subscription(user)
    if not is_active(user):
        raise HTTPException(status_code=402, detail="Serve un abbonamento attivo per usare lo studio")
    return user


async def billing_summary(user: dict) -> dict:
    user = await refresh_subscription(user)
    return {
        "active": is_active(user),
        "billing_disabled": settings.billing_disabled,
        "status": user.get("subscription_status"),
        "current_period_end": user.get("current_period_end"),
        "cancel_at_period_end": user.get("cancel_at_period_end", False),
        "price_cents": settings.price_cents,
        "usage": await get_usage(user["id"]),
    }


# ---------------- Routes ----------------
class SyncRequest(BaseModel):
    session_id: str = Field(min_length=10, max_length=200)


@router.get("/status")
async def status(user: dict = Depends(current_user)):
    return await billing_summary(user)


@router.post("/checkout")
async def create_checkout(user: dict = Depends(current_user)):
    _stripe_ready()
    if is_active(await refresh_subscription(user, force=True)):
        raise HTTPException(status_code=409, detail="Hai già un abbonamento attivo")
    customer_id = user.get("stripe_customer_id")
    try:
        if not customer_id:
            customer = await asyncio.to_thread(
                stripe.Customer.create,
                email=user["email"],
                metadata={"user_id": user["id"]},
                idempotency_key=f"customer-{user['id']}",
            )
            customer_id = customer.id
            await database.db.users.update_one({"id": user["id"]}, {"$set": {"stripe_customer_id": customer_id}})
        if settings.stripe_price_id:
            line_item = {"price": settings.stripe_price_id, "quantity": 1}
        else:
            line_item = {
                "quantity": 1,
                "price_data": {
                    "currency": "eur",
                    "unit_amount": settings.price_cents,
                    "recurring": {"interval": "month"},
                    "product_data": {"name": "AI Influencer Studio · abbonamento mensile"},
                },
            }
        session = await asyncio.to_thread(
            stripe.checkout.Session.create,
            mode="subscription",
            customer=customer_id,
            client_reference_id=user["id"],
            line_items=[line_item],
            metadata={"user_id": user["id"]},
            subscription_data={"metadata": {"user_id": user["id"]}},
            success_url=f"{settings.app_url}/abbonamento/ok?session_id={{CHECKOUT_SESSION_ID}}",
            cancel_url=f"{settings.app_url}/abbonamento",
            locale="it",
        )
    except stripe.StripeError as exc:
        logger.error("Checkout Stripe non riuscito: %s", exc)
        raise HTTPException(status_code=502, detail="Impossibile aprire il pagamento. Riprova.")
    return {"url": session.url}


@router.post("/sync")
async def sync_checkout(payload: SyncRequest, user: dict = Depends(current_user)):
    """Called by the success page: confirms the payment straight with Stripe."""
    _stripe_ready()
    try:
        session = (await asyncio.to_thread(stripe.checkout.Session.retrieve, payload.session_id)).to_dict()
    except stripe.StripeError:
        raise HTTPException(status_code=404, detail="Pagamento non trovato")
    if session.get("client_reference_id") != user["id"]:
        raise HTTPException(status_code=403, detail="Questo pagamento non appartiene al tuo account")
    if session.get("subscription"):
        sub = await _retrieve_subscription(session["subscription"])
        await _store_subscription(user["id"], sub)
    fresh = await database.db.users.find_one({"id": user["id"]}, {"_id": 0, "password_hash": 0})
    return await billing_summary(fresh)


@router.post("/portal")
async def customer_portal(user: dict = Depends(current_user)):
    _stripe_ready()
    if not user.get("stripe_customer_id"):
        raise HTTPException(status_code=400, detail="Nessun abbonamento da gestire")
    try:
        session = await asyncio.to_thread(
            stripe.billing_portal.Session.create,
            customer=user["stripe_customer_id"],
            return_url=f"{settings.app_url}/account",
        )
    except stripe.StripeError as exc:
        logger.error("Portale Stripe non disponibile: %s", exc)
        raise HTTPException(
            status_code=502,
            detail="Portale abbonamento non disponibile. Attivalo nella dashboard Stripe (Impostazioni → Customer portal).",
        )
    return {"url": session.url}


@router.post("/webhook", include_in_schema=False)
async def webhook(request: Request):
    if not settings.stripe_webhook_secret:
        raise HTTPException(status_code=404, detail="Webhook non configurato")
    _stripe_ready()
    body = await request.body()
    try:
        event = stripe.Webhook.construct_event(
            body, request.headers.get("stripe-signature", ""), settings.stripe_webhook_secret
        )
    except (ValueError, stripe.SignatureVerificationError):
        raise HTTPException(status_code=400, detail="Firma non valida")
    event = event.to_dict()
    obj = event["data"]["object"]
    kind = event["type"]
    subscription_id = None
    user = None
    if kind == "checkout.session.completed":
        subscription_id = obj.get("subscription")
        user = await database.db.users.find_one({"id": obj.get("client_reference_id")})
    elif kind.startswith("customer.subscription."):
        subscription_id = obj.get("id")
    elif kind in {"invoice.paid", "invoice.payment_failed"}:
        subscription_id = obj.get("subscription") or (
            ((obj.get("parent") or {}).get("subscription_details") or {}).get("subscription")
        )
    if subscription_id:
        # Always read the latest state: events can arrive out of order
        sub = await _retrieve_subscription(subscription_id)
        if not user:
            user = await database.db.users.find_one({"stripe_customer_id": sub.get("customer")})
        if not user and (sub.get("metadata") or {}).get("user_id"):
            user = await database.db.users.find_one({"id": sub["metadata"]["user_id"]})
        if user:
            await _store_subscription(user["id"], sub)
        else:
            logger.warning("Webhook %s: nessun utente per l'abbonamento %s", kind, subscription_id)
    return {"received": True}
