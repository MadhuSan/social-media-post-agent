from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..db.models import FacebookPage, SocialAccount
from .social_accounts import upsert_facebook_page
from .token_encryption import decrypt_token, encrypt_token


REAUTH_REQUIRED_CODE = "facebook_reauth_required"
REAUTH_REQUIRED_MESSAGE = (
    "Your Facebook session has expired, usually because the Facebook password "
    "was changed. Reconnect Facebook to continue."
)


def reauth_required_detail() -> dict:
    return {"code": REAUTH_REQUIRED_CODE, "message": REAUTH_REQUIRED_MESSAGE}


def is_invalid_token_response(response: httpx.Response) -> bool:
    """True when Meta rejected the access token (error code 190)."""
    try:
        return response.json().get("error", {}).get("code") == 190
    except (ValueError, AttributeError):
        return False


class FacebookSyncError(Exception):
    """Facebook Pages could not be loaded from Meta."""

    def __init__(self, message: str, token_invalid: bool = False):
        super().__init__(message)
        self.token_invalid = token_invalid


def _graph_url(path: str) -> str:
    return f"https://graph.facebook.com/{settings.META_API_VERSION}/{path}"


def expiry_from(expires_in: int | None) -> datetime | None:
    if not expires_in:
        return None
    return datetime.now(timezone.utc) + timedelta(seconds=int(expires_in))


async def exchange_for_long_lived_token(
    client: httpx.AsyncClient,
    token: str,
) -> dict | None:
    """Return Meta's long-lived token response, or None if the exchange failed."""
    try:
        response = await client.get(
            _graph_url("oauth/access_token"),
            params={
                "grant_type": "fb_exchange_token",
                "client_id": settings.META_APP_ID,
                "client_secret": settings.META_APP_SECRET,
                "fb_exchange_token": token,
            },
            timeout=30.0,
        )
        if response.status_code != 200:
            return None
        data = response.json()
    except (httpx.HTTPError, ValueError):
        return None
    return data if data.get("access_token") else None


async def _fetch_pages(access_token: str) -> list[dict]:
    url = _graph_url("me/accounts")
    params = {"fields": "id,name,access_token", "access_token": access_token}
    pages = []
    try:
        async with httpx.AsyncClient() as client:
            while url:
                response = await client.get(url, params=params, timeout=30.0)
                if response.status_code != 200:
                    raise FacebookSyncError(
                        f"HTTP {response.status_code}",
                        token_invalid=is_invalid_token_response(response),
                    )
                body = response.json()
                pages.extend(body.get("data", []))
                # The "next" URL already carries every query parameter.
                url = body.get("paging", {}).get("next")
                params = None
    except (httpx.HTTPError, ValueError) as error:
        raise FacebookSyncError(type(error).__name__) from error
    return pages


async def sync_facebook_pages(
    db: AsyncSession,
    social_account: SocialAccount,
) -> list[FacebookPage]:
    """Make facebook_pages match what Meta currently shares for this account.

    Raises FacebookSyncError before touching the database. The caller commits.
    """
    pages = await _fetch_pages(decrypt_token(social_account.access_token_encrypted))

    saved_pages = []
    for page_data in pages:
        page_id = page_data.get("id")
        page_access_token = page_data.get("access_token")
        if not page_id or not page_access_token:
            continue
        saved_pages.append(
            await upsert_facebook_page(
                db,
                social_account_id=social_account.id,
                page_id=page_id,
                page_name=page_data.get("name"),
                page_access_token_encrypted=encrypt_token(page_access_token),
            )
        )

    await db.execute(
        delete(FacebookPage).where(
            FacebookPage.social_account_id == social_account.id,
            FacebookPage.page_id.not_in(
                [page["id"] for page in pages if page.get("id")]
            ),
        )
    )
    return saved_pages
