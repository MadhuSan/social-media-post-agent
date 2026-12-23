import json
from uuid import UUID

import httpx
from langchain_core.tools import tool
from sqlalchemy import select

from backend.app.config import settings
from backend.app.db.database import AsyncSessionLocal
from backend.app.db.models import ContentDraft, FacebookPage, SocialAccount
from backend.app.services.token_encryption import decrypt_token


async def _get_facebook_pages_info(social_account_id: UUID) -> list[dict[str, str]]:
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(FacebookPage)
            .where(FacebookPage.social_account_id == social_account_id)
            .order_by(FacebookPage.created_at)
        )
        pages = result.scalars().all()
        if not pages:
            raise RuntimeError("No Facebook page is stored for this social account")

        return [
            {
                "id": page.page_id,
                "name": page.page_name or "",
                "access_token": decrypt_token(page.page_access_token_encrypted),
            }
            for page in pages
        ]


@tool
async def get_facebook_pages(social_account_id: str) -> list[dict[str, str]]:
    """Get all stored Facebook pages so the user can select one."""
    return await _get_facebook_pages_info(UUID(social_account_id))


@tool
async def get_facebook_page_info(social_account_id: str, page_id: str | None = None) -> dict[str, str]:
    """Get the selected Facebook page (or first stored page) for a social account."""
    pages = await _get_facebook_pages_info(UUID(social_account_id))
    if page_id is None:
        return pages[0]
    for page in pages:
        if page["id"] == page_id:
            return page
    raise ValueError(f"Facebook page '{page_id}' is not available for this social account")


@tool
async def post_content(page_id: str, access_token: str, content: str | None) -> dict:
    """Post content to the Facebook page using the Graph API."""
    if content is None:
        content = "Content is provided by LLM."
    url = f"https://graph.facebook.com/{settings.META_API_VERSION}/{page_id}/feed"

    data = {
        "message": content,
        "access_token": access_token,
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(url, data=data)

    if not response.is_success:
        try:
            response_data = response.json()
        except json.JSONDecodeError:
            response_data = response.text
        raise RuntimeError(f"Facebook post failed: {response_data}")

    return response.json()


async def _save_content_draft(social_account_id: UUID, content: str) -> dict[str, str]:
    async with AsyncSessionLocal() as db:
        account = await db.get(SocialAccount, social_account_id)
        if account is None:
            raise RuntimeError("Social account was not found")

        print("draft content:", len(content), repr(content))
        draft = ContentDraft(user_id=account.user_id, content=content)
        db.add(draft)
        await db.commit()
        await db.refresh(draft)
        return {
            "id": str(draft.id),
            "status": draft.status,
        }


@tool
async def save_content_draft(social_account_id: str, content: str) -> dict[str, str]:
    """Save generated content for user review before Facebook publication."""
    return await _save_content_draft(UUID(social_account_id), content)
