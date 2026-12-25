import calendar
import logging
import secrets
from datetime import datetime, timedelta, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from ..config import settings
from ..db.database import get_db
from ..db.models import PendingSignup, User
from ..services.passwords import hash_password, verify_password
from ..services.sessions import create_session
from .email_auth import (
    OTP_MAX_ATTEMPTS,
    OTP_RESEND_COOLDOWN,
    OTP_TTL,
    _hash_otp,
    _normalize_email,
    _send_otp_email,
)


router = APIRouter(prefix="/auth", tags=["Signup and Password Authentication"])
logger = logging.getLogger(__name__)

# Time allowed to finish signup (optional phone check, password) after verifying email.
SIGNUP_COMPLETION_TTL = timedelta(minutes=30)


class SignupOtpRequest(BaseModel):
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    phone: str = Field(pattern=r"^\+[1-9]\d{7,14}$")
    location_latitude: float = Field(ge=-90, le=90)
    location_longitude: float = Field(ge=-180, le=180)

    @field_validator("first_name", "last_name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Name cannot be blank.")
        return value


class SignupOtpVerifyRequest(BaseModel):
    email: EmailStr
    channel: str = Field(pattern=r"^(email|phone)$")
    code: str = Field(pattern=r"^\d{6}$")


class SignupPhoneOtpRequest(BaseModel):
    email: EmailStr


class SignupCompleteRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class PasswordLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class SignupOtpResponse(BaseModel):
    message: str


class SignupPhoneOtpResponse(BaseModel):
    message: str


class SignupVerifyResponse(BaseModel):
    verified: bool
    channel: str


class SignupCompleteResponse(BaseModel):
    user_id: str
    email: str
    session_token: str
    trial_started_at: datetime
    trial_ends_at: datetime


class PasswordLoginResponse(BaseModel):
    user_id: str
    email: str
    session_token: str


def _one_calendar_month_after(value: datetime) -> datetime:
    month_index = value.month
    year = value.year + (month_index // 12)
    month = (month_index % 12) + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return value.replace(year=year, month=month, day=day)


async def _send_phone_otp(phone: str, code: str) -> None:
    if not (
        settings.TWILIO_ACCOUNT_SID
        and settings.TWILIO_AUTH_TOKEN
        and settings.TWILIO_FROM_PHONE
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Phone verification is not configured.",
        )

    endpoint = (
        "https://api.twilio.com/2010-04-01/Accounts/"
        f"{settings.TWILIO_ACCOUNT_SID}/Messages.json"
    )
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(
                endpoint,
                auth=(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN),
                data={
                    "From": settings.TWILIO_FROM_PHONE,
                    "To": phone,
                    "Body": (
                        f"Your Connfas verification code is {code}. "
                        "It expires in 10 minutes."
                    ),
                },
            )
        response.raise_for_status()
    except httpx.HTTPStatusError as error:
        logger.error(
            "Twilio rejected signup verification SMS with HTTP %s",
            error.response.status_code,
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The phone verification code could not be sent.",
        ) from None
    except httpx.RequestError:
        logger.exception("Twilio request failed while sending signup verification SMS")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The phone verification code could not be sent.",
        ) from None


@router.post("/signup/send-otps", response_model=SignupOtpResponse)
async def send_signup_otps(
    request: SignupOtpRequest,
    db: AsyncSession = Depends(get_db),
):
    email = _normalize_email(str(request.email))
    now = datetime.now(timezone.utc)
    existing_user = await db.scalar(
        select(User.id).where(
            (func.lower(User.email) == email) | (User.phone == request.phone)
        )
    )
    if existing_user is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account already exists with this email address or phone number.",
        )

    await db.execute(delete(PendingSignup).where(PendingSignup.expires_at <= now))
    pending = await db.get(PendingSignup, email)
    if pending is not None and now - pending.created_at < OTP_RESEND_COOLDOWN:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Please wait before requesting new verification codes.",
        )

    same_phone = await db.scalar(
        select(PendingSignup).where(
            PendingSignup.phone == request.phone,
            PendingSignup.email != email,
        )
    )
    if same_phone is not None:
        if same_phone.email_verified or now - same_phone.created_at < OTP_RESEND_COOLDOWN:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A signup is already pending for this phone number.",
            )
        # Most likely the same person correcting a mistyped email address.
        await db.delete(same_phone)
        await db.flush()

    email_code = f"{secrets.randbelow(10**6):06d}"
    if pending is None:
        pending = PendingSignup(
            email=email,
            phone=request.phone,
            first_name=request.first_name,
            last_name=request.last_name,
            location_latitude=request.location_latitude,
            location_longitude=request.location_longitude,
            email_otp_hash=_hash_otp(email, email_code),
            phone_otp_hash=None,
            expires_at=now + OTP_TTL,
            created_at=now,
        )
        db.add(pending)
    else:
        pending.phone = request.phone
        pending.first_name = request.first_name
        pending.last_name = request.last_name
        pending.location_latitude = request.location_latitude
        pending.location_longitude = request.location_longitude
        pending.email_otp_hash = _hash_otp(email, email_code)
        pending.phone_otp_hash = None
        pending.email_verified = False
        pending.phone_verified = False
        pending.failed_email_attempts = 0
        pending.failed_phone_attempts = 0
        pending.expires_at = now + OTP_TTL
        pending.created_at = now

    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A signup is already pending for this email address or phone number.",
        ) from None
    try:
        await _send_otp_email(email, email_code)
    except HTTPException:
        # Otherwise the resend cooldown would block an immediate retry.
        await db.execute(delete(PendingSignup).where(PendingSignup.email == email))
        await db.commit()
        raise
    return SignupOtpResponse(
        message="An email verification code has been sent."
    )


@router.post(
    "/signup/send-phone-otp",
    response_model=SignupPhoneOtpResponse,
)
async def send_signup_phone_otp(
    request: SignupPhoneOtpRequest,
    db: AsyncSession = Depends(get_db),
):
    if not (
        settings.TWILIO_ACCOUNT_SID
        and settings.TWILIO_AUTH_TOKEN
        and settings.TWILIO_FROM_PHONE
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Optional phone verification is not configured.",
        )

    email = _normalize_email(str(request.email))
    pending = await db.get(PendingSignup, email)
    now = datetime.now(timezone.utc)
    if (
        pending is None
        or pending.expires_at <= now
        or not pending.email_verified
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verify your email before requesting phone verification.",
        )
    if pending.phone_verified:
        return SignupPhoneOtpResponse(message="This phone number is already verified.")
    if (
        pending.phone_otp_hash is not None
        and now - pending.created_at < OTP_RESEND_COOLDOWN
    ):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Please wait before requesting another phone verification code.",
        )

    phone_code = f"{secrets.randbelow(10**6):06d}"
    pending.phone_otp_hash = _hash_otp(pending.phone, phone_code)
    pending.failed_phone_attempts = 0
    pending.created_at = now
    await db.commit()
    await _send_phone_otp(pending.phone, phone_code)
    return SignupPhoneOtpResponse(message="A phone verification code has been sent.")


@router.post("/signup/verify-otp", response_model=SignupVerifyResponse)
async def verify_signup_otp(
    request: SignupOtpVerifyRequest,
    db: AsyncSession = Depends(get_db),
):
    email = _normalize_email(str(request.email))
    pending = await db.scalar(
        select(PendingSignup)
        .where(PendingSignup.email == email)
        .with_for_update()
    )
    now = datetime.now(timezone.utc)
    if pending is None or pending.expires_at <= now:
        if pending is not None:
            await db.delete(pending)
            await db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The signup verification code is invalid or expired.",
        )

    is_email = request.channel == "email"
    verified = pending.email_verified if is_email else pending.phone_verified
    otp_hash = pending.email_otp_hash if is_email else pending.phone_otp_hash
    attempts = (
        pending.failed_email_attempts if is_email else pending.failed_phone_attempts
    )
    if verified:
        return SignupVerifyResponse(verified=True, channel=request.channel)
    if attempts >= OTP_MAX_ATTEMPTS or otp_hash is None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many incorrect codes. Restart signup to request new codes.",
        )

    identifier = email if is_email else pending.phone
    if not secrets.compare_digest(otp_hash, _hash_otp(identifier, request.code)):
        if is_email:
            pending.failed_email_attempts += 1
        else:
            pending.failed_phone_attempts += 1
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The signup verification code is invalid or expired.",
        )

    if is_email:
        pending.email_verified = True
        pending.email_otp_hash = None
        pending.expires_at = now + SIGNUP_COMPLETION_TTL
    else:
        pending.phone_verified = True
        pending.phone_otp_hash = None
    await db.commit()
    return SignupVerifyResponse(verified=True, channel=request.channel)


@router.post("/signup/complete", response_model=SignupCompleteResponse)
async def complete_signup(
    request: SignupCompleteRequest,
    db: AsyncSession = Depends(get_db),
):
    email = _normalize_email(str(request.email))
    pending = await db.scalar(
        select(PendingSignup)
        .where(PendingSignup.email == email)
        .with_for_update()
    )
    now = datetime.now(timezone.utc)
    if (
        pending is None
        or pending.expires_at <= now
        or not pending.email_verified
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verify your email before creating your account.",
        )

    password_hash = await run_in_threadpool(hash_password, request.password)
    user = User(
        name=f"{pending.first_name} {pending.last_name}",
        first_name=pending.first_name,
        last_name=pending.last_name,
        email=email,
        phone=pending.phone,
        phone_verified=pending.phone_verified,
        password_hash=password_hash,
        location_latitude=pending.location_latitude,
        location_longitude=pending.location_longitude,
        trial_started_at=now,
        trial_ends_at=_one_calendar_month_after(now),
    )
    db.add(user)
    await db.delete(pending)
    try:
        await db.flush()
        session_token = await create_session(db, user.id)
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account already exists with this email address or phone number.",
        ) from None

    return SignupCompleteResponse(
        user_id=str(user.id),
        email=email,
        session_token=session_token,
        trial_started_at=user.trial_started_at,
        trial_ends_at=user.trial_ends_at,
    )


@router.post("/password/login", response_model=PasswordLoginResponse)
async def password_login(
    request: PasswordLoginRequest,
    db: AsyncSession = Depends(get_db),
):
    email = _normalize_email(str(request.email))
    user = await db.scalar(
        select(User).where(func.lower(User.email) == email).limit(1)
    )
    if user is None or user.password_hash is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The email address or password is incorrect.",
        )
    if not await run_in_threadpool(
        verify_password,
        request.password,
        user.password_hash,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The email address or password is incorrect.",
        )

    session_token = await create_session(db, user.id)
    await db.commit()
    return PasswordLoginResponse(
        user_id=str(user.id),
        email=email,
        session_token=session_token,
    )
