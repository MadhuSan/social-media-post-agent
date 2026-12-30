from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import get_current_user_id, require_same_user
from ..db.database import get_db
from ..db.models import FacebookPage, SocialAccount
from ..services.facebook import (
    FacebookSyncError,
    reauth_required_detail,
    sync_facebook_pages,
)
from ..services.social_accounts import upsert_social_account
from ..services.token_encryption import encrypt_token


router = APIRouter(tags=["Social Accounts"])


class SocialAccountCreate(BaseModel):
    provider: str = Field(min_length=1, max_length=50)
    provider_user_id: str = Field(min_length=1, max_length=255)
    access_token: str = Field(min_length=1)
    token_expires_at: datetime | None = None


class SocialAccountResponse(BaseModel):
    id: UUID
    user_id: UUID
    provider: str
    provider_user_id: str
    token_expires_at: datetime | None

    model_config = {"from_attributes": True}


class FacebookPageResponse(BaseModel):
    id: UUID
    social_account_id: UUID
    page_id: str
    page_name: str | None

    model_config = {"from_attributes": True}


@router.post(
    "/users/{user_id}/social-accounts",
    response_model=SocialAccountResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_same_user)],
)
async def create_social_account(
    user_id: UUID,
    account_data: SocialAccountCreate,
    db: AsyncSession = Depends(get_db),
):
    social_account = await upsert_social_account(
        db,
        user_id=user_id,
        provider=account_data.provider,
        provider_user_id=account_data.provider_user_id,
        access_token_encrypted=encrypt_token(account_data.access_token),
        token_expires_at=account_data.token_expires_at,
    )
    await db.commit()
    return social_account


@router.get(
    "/social-accounts/{social_account_id}/facebook-pages",
    response_model=list[FacebookPageResponse],
)
async def get_facebook_pages(
    social_account_id: UUID,
    current_user_id: UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    social_account = await db.get(SocialAccount, social_account_id)
    if social_account is None or social_account.user_id != current_user_id:
        raise HTTPException(status_code=404, detail="Social account not found")

    if social_account.provider.lower() != "facebook":
        raise HTTPException(
            status_code=400,
            detail="The social account provider must be facebook.",
        )

    try:
        pages = await sync_facebook_pages(db, social_account)
    except FacebookSyncError as error:
        if error.token_invalid:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=reauth_required_detail(),
            ) from None
        # Still show an existing user the Page details saved earlier.
        saved_pages = (
            await db.scalars(
                select(FacebookPage)
                .where(FacebookPage.social_account_id == social_account_id)
                .order_by(FacebookPage.created_at)
            )
        ).all()
        if not saved_pages:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=(
                    "Facebook returned an error while loading page details. "
                    "Try reconnecting Facebook."
                ),
            ) from None
        return saved_pages

    await db.commit()
    return pages