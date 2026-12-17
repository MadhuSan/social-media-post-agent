from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import Subscription
from .sessions import resolve_session
from .billing_rules import PRICES, has_access, trial_end


def new_trial_subscription(user_id: UUID, billing_region: str) -> Subscription:
    price = PRICES.get(billing_region)
    if price is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Select a supported billing region: APAC, US, or EMEA.",
        )

    currency, amount_minor, _ = price
    return Subscription(
        user_id=user_id,
        status="trial",
        billing_region=billing_region,
        currency=currency,
        amount_minor=amount_minor,
        trial_ends_at=trial_end(datetime.now(timezone.utc)),
    )


def subscription_has_access(subscription: Subscription | None) -> bool:
    if subscription is None:
        return False

    return has_access(
        subscription.status,
        subscription.billing_region,
        subscription.trial_ends_at,
        subscription.current_period_ends_at,
    )


async def require_subscription_access(
    db: AsyncSession,
    user_id: UUID,
) -> Subscription:
    subscription = await db.scalar(
        select(Subscription).where(Subscription.user_id == user_id)
    )
    if not subscription_has_access(subscription):
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="Your free trial has ended. Choose a subscription plan to continue.",
        )
    return subscription


async def require_authenticated_user(
    db: AsyncSession,
    authorization: str | None,
) -> UUID:
    scheme, separator, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not separator or not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sign in to continue.",
        )
    session = await resolve_session(db, token)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your session has expired. Please sign in again.",
        )
    return session.user_id


async def require_user_access(
    db: AsyncSession,
    user_id: UUID,
    authorization: str | None,
) -> Subscription:
    authenticated_user_id = await require_authenticated_user(db, authorization)
    if authenticated_user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You cannot access another user's account.",
        )
    return await require_subscription_access(db, user_id)
