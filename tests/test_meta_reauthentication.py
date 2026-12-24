import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

os.environ.setdefault("META_APP_ID", "test-app")
os.environ.setdefault("META_APP_SECRET", "test-secret")
os.environ.setdefault("META_REDIRECT_URI", "http://localhost/callback")
os.environ.setdefault("DATABASE_URL", "postgresql://test:test@localhost/test")
os.environ.setdefault("TOKEN_ENCRYPTION_KEY", "test-encryption-key")

from fastapi import HTTPException

from backend.app.routes.meta_auth import meta_login


class FakeDatabase:
    async def get(self, model, identity):
        return object()

    async def execute(self, statement):
        return None

    def add(self, entity):
        pass

    async def commit(self):
        pass


class MetaReauthenticationTests(unittest.IsolatedAsyncioTestCase):
    async def test_signup_oauth_requests_meta_reauthentication(self):
        user_id = uuid4()
        session = SimpleNamespace(user_id=user_id)
        with patch(
            "backend.app.routes.meta_auth.resolve_session",
            new=AsyncMock(return_value=session),
        ):
            response = await meta_login(
                user_id=user_id,
                frontend=True,
                session_token="s" * 32,
                reauthenticate=True,
                db=FakeDatabase(),
            )

        query = parse_qs(urlparse(response.headers["location"]).query)
        self.assertEqual(query["auth_type"], ["reauthenticate"])

    async def test_regular_oauth_does_not_force_reauthentication(self):
        user_id = uuid4()
        session = SimpleNamespace(user_id=user_id)
        with patch(
            "backend.app.routes.meta_auth.resolve_session",
            new=AsyncMock(return_value=session),
        ):
            response = await meta_login(
                user_id=user_id,
                frontend=True,
                session_token="s" * 32,
                reauthenticate=False,
                db=FakeDatabase(),
            )

        query = parse_qs(urlparse(response.headers["location"]).query)
        self.assertNotIn("auth_type", query)

    async def test_frontend_oauth_rejects_another_users_session(self):
        user_id = uuid4()
        session = SimpleNamespace(user_id=uuid4())
        with patch(
            "backend.app.routes.meta_auth.resolve_session",
            new=AsyncMock(return_value=session),
        ):
            with self.assertRaises(HTTPException) as error:
                await meta_login(
                    user_id=user_id,
                    frontend=True,
                    session_token="s" * 32,
                    reauthenticate=True,
                    db=FakeDatabase(),
                )

        self.assertEqual(error.exception.status_code, 401)


if __name__ == "__main__":
    unittest.main()
