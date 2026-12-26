"""End-to-end checks of signup, sign-in and Facebook connection.

They write rows, so point TEST_DATABASE_URL at a throwaway PostgreSQL database
that has been migrated with `alembic upgrade head`. Email and Meta are faked.
"""

import os
import secrets
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")

if TEST_DATABASE_URL:
    os.environ.update(
        DATABASE_URL=TEST_DATABASE_URL,
        TOKEN_ENCRYPTION_KEY="MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
        META_APP_ID="test-app",
        META_APP_SECRET="test-secret",
        META_REDIRECT_URI="http://testserver/auth/meta/callback",
        FRONTEND_URL="http://ui.test",
    )

    import httpx
    from fastapi import HTTPException
    from fastapi.testclient import TestClient

    from backend.app.main import app


class FakeMeta:
    def __init__(self):
        self.user_id = "fb-user-1"
        self.page_batches = [["page-1"], ["page-2"]]
        self.pages_available = True

    async def get(self, client, url, params=None, **kwargs):
        request = httpx.Request("GET", url, params=params)
        query = dict(request.url.params)
        path = request.url.path.split("/", 2)[2]
        if path == "oauth/access_token":
            if query.get("grant_type") == "fb_exchange_token":
                body = {"access_token": "long-token", "expires_in": 5184000}
            else:
                body = {"access_token": "short-token", "expires_in": 3600}
        elif path == "me":
            body = {"id": self.user_id}
        elif not self.pages_available:
            return httpx.Response(400, json={"error": {}}, request=request)
        else:
            index = int(query.get("after", 0))
            body = {
                "data": [
                    {"id": page, "name": page.title(), "access_token": "page-token"}
                    for page in self.page_batches[index]
                ]
            }
            if index + 1 < len(self.page_batches):
                body["paging"] = {"next": f"{url.split('?')[0]}?after={index + 1}"}
        return httpx.Response(200, json=body, request=request)


@unittest.skipUnless(TEST_DATABASE_URL, "TEST_DATABASE_URL is not set")
class UserFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)

    def setUp(self):
        self.codes = {}
        self.email_fails = False
        self.meta = FakeMeta()

        async def send_email(email, code):
            if self.email_fails:
                raise HTTPException(502, "The verification email could not be sent.")
            self.codes[email] = code

        async def meta_get(client, url, params=None, **kwargs):
            return await self.meta.get(client, url, params=params, **kwargs)

        for patcher in (
            patch("backend.app.routes.signup._send_otp_email", send_email),
            patch("httpx.AsyncClient.get", meta_get),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def _details(self, **overrides):
        details = {
            "first_name": "Test",
            "last_name": "User",
            "email": f"{secrets.token_hex(6)}@example.com",
            "phone": f"+91{secrets.randbelow(10**10):010d}",
            "location_latitude": 12.97,
            "location_longitude": 77.59,
        }
        details.update(overrides)
        return details

    def _sign_up(self):
        details = self._details()
        email = details["email"]
        self.assertEqual(
            self.client.post("/auth/signup/send-otps", json=details).status_code, 200
        )
        verified = self.client.post(
            "/auth/signup/verify-otp",
            json={"email": email, "channel": "email", "code": self.codes[email]},
        )
        self.assertEqual(verified.status_code, 200)
        created = self.client.post(
            "/auth/signup/complete",
            json={"email": email, "password": "a-long-password"},
        )
        self.assertEqual(created.status_code, 200)
        result = created.json()
        result["auth"] = {"Authorization": f"Bearer {result['session_token']}"}
        return result

    def _start_oauth(self, user):
        response = self.client.get(
            "/auth/meta/login",
            params={"frontend": "true"},
            headers=user["auth"],
            follow_redirects=False,
        )
        self.assertEqual(response.status_code, 302)
        return parse_qs(urlsplit(response.headers["location"]).query)["state"][0]

    def _connect_facebook(self, user):
        response = self.client.get(
            "/auth/meta/callback",
            params={"code": "code", "state": self._start_oauth(user)},
            follow_redirects=False,
        )
        self.assertIn("meta_status=success", response.headers["location"])
        session = self.client.post(
            "/auth/session/restore", json={"token": user["session_token"]}
        )
        return session.json()["social_account_id"]

    def _pages(self, user, account_id):
        return self.client.get(
            f"/social-accounts/{account_id}/facebook-pages", headers=user["auth"]
        )

    def _query(self, sql, **params):
        from sqlalchemy import text

        from backend.app.db.database import AsyncSessionLocal

        async def run():
            async with AsyncSessionLocal() as db:
                return (await db.execute(text(sql), params)).all()

        return self.client.portal.call(run)

    def _saved_page_ids(self, account_id):
        rows = self._query(
            "select page_id from facebook_pages "
            "where social_account_id = :id order by page_id",
            id=account_id,
        )
        return [row.page_id for row in rows]

    def test_signup_stores_the_user_details(self):
        user = self._sign_up()

        row = self._query(
            "select first_name, last_name, email, phone, location_latitude, "
            "password_hash from users where id = :id",
            id=user["user_id"],
        )[0]

        self.assertEqual((row.first_name, row.last_name), ("Test", "User"))
        self.assertEqual(row.email, user["email"])
        self.assertTrue(row.phone.startswith("+91"))
        self.assertEqual(row.location_latitude, 12.97)
        self.assertTrue(row.password_hash.startswith("scrypt$"))

    def test_signup_can_be_retried_at_once_after_email_failure(self):
        details = self._details()
        self.email_fails = True
        self.assertEqual(
            self.client.post("/auth/signup/send-otps", json=details).status_code, 502
        )

        self.email_fails = False
        retry = self.client.post("/auth/signup/send-otps", json=details)

        self.assertEqual(retry.status_code, 200)

    def test_mistyped_email_does_not_keep_the_phone_number_locked(self):
        details = self._details()
        self.client.post("/auth/signup/send-otps", json=details)
        corrected = dict(details, email=f"{secrets.token_hex(6)}@example.com")
        too_soon = self.client.post("/auth/signup/send-otps", json=corrected)
        self.assertEqual(too_soon.status_code, 409)

        with patch(
            "backend.app.routes.signup.OTP_RESEND_COOLDOWN", timedelta(seconds=0)
        ):
            later = self.client.post("/auth/signup/send-otps", json=corrected)

        self.assertEqual(later.status_code, 200)

    def test_user_endpoints_require_the_owner(self):
        owner = self._sign_up()
        other = self._sign_up()
        account_id = self._connect_facebook(owner)
        drafts = f"/users/{owner['user_id']}/content-drafts"

        anonymous_connect = self.client.get(
            "/auth/meta/login",
            params={"user_id": owner["user_id"]},
            follow_redirects=False,
        )
        self.assertEqual(anonymous_connect.status_code, 401)
        self.assertEqual(self.client.get(drafts).status_code, 401)
        self.assertEqual(
            self.client.get(drafts, headers=other["auth"]).status_code, 403
        )
        self.assertEqual(self._pages(other, account_id).status_code, 404)
        overwrite = self.client.post(
            f"/users/{owner['user_id']}/social-accounts",
            headers=other["auth"],
            json={
                "provider": "facebook",
                "provider_user_id": "intruder",
                "access_token": "token",
            },
        )
        self.assertEqual(overwrite.status_code, 403)
        self.assertEqual(
            self.client.get(drafts, headers=owner["auth"]).status_code, 200
        )

    def test_connecting_saves_long_lived_token_and_every_page(self):
        account_id = self._connect_facebook(self._sign_up())

        self.assertEqual(self._saved_page_ids(account_id), ["page-1", "page-2"])
        expires_at = self._query(
            "select token_expires_at from social_accounts where id = :id",
            id=account_id,
        )[0].token_expires_at
        self.assertGreater(expires_at, datetime.now(timezone.utc) + timedelta(days=59))

    def test_account_is_saved_when_facebook_has_no_pages(self):
        user = self._sign_up()
        self.meta.page_batches = [[]]

        account_id = self._connect_facebook(user)

        self.assertIsNotNone(account_id)
        self.assertEqual(self._pages(user, account_id).json(), [])

    def test_saved_pages_are_shown_when_facebook_fails(self):
        user = self._sign_up()
        account_id = self._connect_facebook(user)
        self.meta.pages_available = False

        response = self._pages(user, account_id)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            sorted(page["page_id"] for page in response.json()), ["page-1", "page-2"]
        )

    def test_pages_no_longer_shared_are_removed(self):
        user = self._sign_up()
        account_id = self._connect_facebook(user)
        self.meta.page_batches = [["page-2"]]

        self.assertEqual(self._pages(user, account_id).status_code, 200)

        self.assertEqual(self._saved_page_ids(account_id), ["page-2"])

    def test_switching_facebook_account_drops_the_previous_pages(self):
        user = self._sign_up()
        account_id = self._connect_facebook(user)
        self.meta.user_id = "fb-user-2"
        self.meta.pages_available = False

        self._connect_facebook(user)

        self.assertEqual(self._saved_page_ids(account_id), [])


if __name__ == "__main__":
    unittest.main()
