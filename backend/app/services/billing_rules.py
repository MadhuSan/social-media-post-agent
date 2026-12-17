from datetime import datetime, timedelta, timezone


TRIAL_DURATION = timedelta(days=30)
PRICES = {
    "APAC": ("INR", 150_000, "razorpay"),
    "US": ("USD", 50_000, "stripe"),
    "EMEA": ("EUR", 50_000, "stripe"),
}


def trial_end(started_at: datetime) -> datetime:
    return started_at + TRIAL_DURATION


def has_access(
    subscription_status: str,
    billing_region: str,
    trial_ends_at: datetime | None,
    current_period_ends_at: datetime | None,
    now: datetime | None = None,
) -> bool:
    now = now or datetime.now(timezone.utc)
    if subscription_status == "trial":
        return trial_ends_at is not None and trial_ends_at > now
    if subscription_status != "active":
        return False
    if billing_region == "LEGACY":
        return True
    return current_period_ends_at is not None and current_period_ends_at > now
