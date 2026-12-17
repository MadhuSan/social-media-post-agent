import hashlib
import hmac
import json
import logging
import time
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..db.database import get_db
from ..db.models import Subscription
from ..services.billing import subscription_has_access
from ..services.billing_rules import PRICES
from ..services.sessions import resolve_session


router = APIRouter(prefix="/billing", tags=["Billing"])
logger = logging.getLogger(__name__)
STRIPE_SIGNATURE_TOLERANCE_SECONDS = 300


class BillingSessionRequest(BaseModel):
    session_token: str = Field(min_length=32, max_length=128)


class CheckoutResponse(BaseModel):
    checkout_url: str
    provider: str


class BillingStatusResponse(BaseModel):
    status: str
    billing_region: str
    currency: str
    amount_minor: int
    trial_ends_at: datetime | None
    current_period_ends_at: datetime | None
    has_access: bool


async def _load_billing_session(
    token: str,
    db: AsyncSession,
) -> tuple[UUID, str | None]:
    session = await resolve_session(db, token)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your session has expired. Please sign in again.",
        )
    return session.user_id, session.email


def _price_id(currency: str) -> str | None:
    return {
        "USD": settings.STRIPE_PRICE_USD_ID,
        "EUR": settings.STRIPE_PRICE_EUR_ID,
    }.get(currency)


@router.post("/status", response_model=BillingStatusResponse)
async def get_billing_status(
    request: BillingSessionRequest,
    db: AsyncSession = Depends(get_db),
):
    user_id, _ = await _load_billing_session(request.session_token, db)
    subscription = await db.scalar(
        select(Subscription).where(Subscription.user_id == user_id)
    )
    if subscription is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account does not have a billing record.",
        )

    state = subscription.status
    if state in {"trial", "active"} and not subscription_has_access(subscription):
        state = "expired"
    return BillingStatusResponse(
        status=state,
        billing_region=subscription.billing_region,
        currency=subscription.currency,
        amount_minor=subscription.amount_minor,
        trial_ends_at=subscription.trial_ends_at,
        current_period_ends_at=subscription.current_period_ends_at,
        has_access=subscription_has_access(subscription),
    )


@router.post("/checkout", response_model=CheckoutResponse)
async def create_checkout(
    request: BillingSessionRequest,
    db: AsyncSession = Depends(get_db),
):
    user_id, email = await _load_billing_session(request.session_token, db)
    subscription = await db.scalar(
        select(Subscription).where(Subscription.user_id == user_id)
    )
    if subscription is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account does not have a billing record.",
        )
    if subscription.status == "active" and subscription_has_access(subscription):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Your subscription is already active.",
        )

    pricing = PRICES.get(subscription.billing_region)
    if pricing is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This account does not have a supported billing region.",
        )
    provider = pricing[2]
    if provider == "razorpay":
        if not (
            settings.RAZORPAY_KEY_ID
            and settings.RAZORPAY_KEY_SECRET
            and settings.RAZORPAY_PLAN_ID
        ):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Razorpay billing is not configured.",
            )
        endpoint = "https://api.razorpay.com/v1/subscriptions"
        payload: dict[str, Any] = {
            "plan_id": settings.RAZORPAY_PLAN_ID,
            "customer_notify": 1,
            "notes": {
                "subscription_id": str(subscription.id),
                "user_id": str(user_id),
            },
        }
        auth = (settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET)
    else:
        price_id = _price_id(subscription.currency)
        if not settings.STRIPE_SECRET_KEY or not price_id:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Stripe billing is not configured for this region.",
            )
        endpoint = "https://api.stripe.com/v1/checkout/sessions"
        payload = {
            "mode": "subscription",
            "success_url": f"{settings.FRONTEND_URL}?billing=success",
            "cancel_url": f"{settings.FRONTEND_URL}?billing=cancelled",
            "client_reference_id": str(user_id),
            "line_items[0][price]": price_id,
            "line_items[0][quantity]": "1",
            "metadata[subscription_id]": str(subscription.id),
            "subscription_data[metadata][subscription_id]": str(subscription.id),
        }
        if email:
            payload["customer_email"] = email
        auth = (settings.STRIPE_SECRET_KEY, "")

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            if provider == "razorpay":
                response = await client.post(
                    endpoint,
                    json=payload,
                    auth=auth,
                )
            else:
                response = await client.post(
                    endpoint,
                    data=payload,
                    auth=auth,
                )
        response.raise_for_status()
        provider_data = response.json()
    except (httpx.HTTPError, ValueError):
        logger.exception("Payment provider failed to create a checkout")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not start checkout. Please try again later.",
        ) from None

    if not isinstance(provider_data, dict):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The payment provider returned an invalid checkout response.",
        )
    checkout_url = provider_data.get("short_url") or provider_data.get("url")
    checkout_id = provider_data.get("id")
    if not checkout_url or not checkout_id:
        logger.error("Payment provider returned an incomplete checkout response")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The payment provider returned an invalid checkout response.",
        )

    subscription.payment_provider = provider
    subscription.provider_checkout_id = checkout_id
    if provider == "razorpay":
        subscription.provider_subscription_id = checkout_id
    subscription.status = "pending"
    await db.commit()
    return CheckoutResponse(checkout_url=checkout_url, provider=provider)


def _verify_stripe_signature(payload: bytes, signature_header: str | None) -> bool:
    if not settings.STRIPE_WEBHOOK_SECRET or not signature_header:
        return False

    values = {}
    for item in signature_header.split(","):
        key, separator, value = item.partition("=")
        if separator:
            values.setdefault(key, []).append(value)
    timestamps = values.get("t", [])
    signatures = values.get("v1", [])
    if not timestamps or not signatures:
        return False
    try:
        timestamp = int(timestamps[0])
    except ValueError:
        return False
    if abs(time.time() - timestamp) > STRIPE_SIGNATURE_TOLERANCE_SECONDS:
        return False

    signed_payload = str(timestamp).encode() + b"." + payload
    expected = hmac.new(
        settings.STRIPE_WEBHOOK_SECRET.encode(),
        signed_payload,
        hashlib.sha256,
    ).hexdigest()
    return any(hmac.compare_digest(expected, signature) for signature in signatures)


def _epoch_datetime(value: Any) -> datetime | None:
    if not isinstance(value, (int, float)):
        return None
    return datetime.fromtimestamp(value, tz=timezone.utc)


@router.post("/webhooks/stripe")
async def stripe_webhook(
    request: Request,
    stripe_signature: str | None = Header(default=None, alias="Stripe-Signature"),
    db: AsyncSession = Depends(get_db),
):
    payload = await request.body()
    if not _verify_stripe_signature(payload, stripe_signature):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid Stripe webhook signature.",
        )
    try:
        event = json.loads(payload)
        event_type = event["type"]
        obj = event["data"]["object"]
    except (ValueError, KeyError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid Stripe webhook payload.",
        ) from None

    if not isinstance(obj, dict):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid Stripe webhook payload.",
        )
    metadata = obj.get("metadata")
    subscription_id = (
        metadata.get("subscription_id")
        if isinstance(metadata, dict)
        else None
    )
    if not subscription_id and obj.get("subscription"):
        subscription = await db.scalar(
            select(Subscription).where(
                Subscription.provider_subscription_id == obj["subscription"]
            )
        )
    else:
        try:
            subscription = await db.get(Subscription, UUID(subscription_id))
        except (ValueError, TypeError):
            subscription = None

    if subscription is None:
        if event_type in {
            "checkout.session.completed",
            "customer.subscription.created",
            "customer.subscription.updated",
            "customer.subscription.deleted",
            "invoice.paid",
            "invoice.payment_failed",
        }:
            logger.warning("Stripe webhook did not match a Connfas subscription")
        return {"received": True}

    if event_type == "checkout.session.completed":
        subscription.provider_subscription_id = obj.get("subscription")
        subscription.status = "pending"
    elif event_type in {
        "customer.subscription.created",
        "customer.subscription.updated",
    }:
        subscription.provider_subscription_id = obj.get("id")
        provider_status = obj.get("status")
        subscription.status = (
            "active" if provider_status in {"active", "trialing"} else "past_due"
        )
        subscription.current_period_ends_at = _epoch_datetime(
            obj.get("current_period_end")
        )
    elif event_type == "customer.subscription.deleted":
        subscription.status = "canceled"
    elif event_type == "invoice.paid":
        if subscription.status != "canceled":
            subscription.status = "active"
            line_period_ends = [
                line.get("period", {}).get("end")
                for line in obj.get("lines", {}).get("data", [])
                if isinstance(line.get("period", {}).get("end"), (int, float))
            ]
            if line_period_ends:
                subscription.current_period_ends_at = _epoch_datetime(
                    max(line_period_ends)
                )
    elif event_type == "invoice.payment_failed":
        subscription.status = "past_due"

    await db.commit()
    return {"received": True}


@router.post("/webhooks/razorpay")
async def razorpay_webhook(
    request: Request,
    razorpay_signature: str | None = Header(default=None, alias="X-Razorpay-Signature"),
    db: AsyncSession = Depends(get_db),
):
    payload = await request.body()
    if not settings.RAZORPAY_WEBHOOK_SECRET or not razorpay_signature:
        valid_signature = False
    else:
        expected = hmac.new(
            settings.RAZORPAY_WEBHOOK_SECRET.encode(),
            payload,
            hashlib.sha256,
        ).hexdigest()
        valid_signature = hmac.compare_digest(expected, razorpay_signature)
    if not valid_signature:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid Razorpay webhook signature.",
        )
    try:
        event = json.loads(payload)
        event_type = event["event"]
        entity = event["payload"]["subscription"]["entity"]
        provider_subscription_id = entity["id"]
    except (ValueError, KeyError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid Razorpay webhook payload.",
        ) from None

    subscription = await db.scalar(
        select(Subscription).where(
            Subscription.provider_subscription_id == provider_subscription_id
        )
    )
    if subscription is None:
        logger.warning("Razorpay webhook did not match a Connfas subscription")
        return {"received": True}

    if event_type == "subscription.activated":
        subscription.status = "pending"
    elif event_type == "subscription.charged":
        subscription.status = "active"
        subscription.current_period_ends_at = _epoch_datetime(
            entity.get("current_end")
        )
    elif event_type == "subscription.cancelled":
        subscription.status = "canceled"
    elif event_type == "subscription.halted":
        subscription.status = "past_due"

    await db.commit()
    return {"received": True}
