"""Draft generation through the real agent graph, with external calls faked."""

import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

# Settings and models read these at import time; nothing connects to them.
for name, value in {
    "DATABASE_URL": "postgresql+asyncpg://user:pass@localhost/test",
    "TOKEN_ENCRYPTION_KEY": "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
    "META_APP_ID": "test-app",
    "META_APP_SECRET": "test-secret",
    "META_REDIRECT_URI": "http://testserver/auth/meta/callback",
    "GROQ_API_KEY": "test-key",
}.items():
    os.environ.setdefault(name, value)

import agent
from backend.app.routes.content_drafts import ContentDraftCreate, create_content_draft


class CreateContentDraftTests(unittest.IsolatedAsyncioTestCase):
    async def test_runs_async_graph_and_returns_saved_draft(self):
        user_id, account_id, draft_id = uuid4(), uuid4(), uuid4()
        draft = SimpleNamespace(id=draft_id, user_id=user_id)

        accounts = MagicMock()
        accounts.scalar_one_or_none.return_value = SimpleNamespace(id=account_id)
        db = AsyncMock()
        db.execute.return_value = accounts
        db.get.side_effect = [SimpleNamespace(id=user_id), draft]

        search = AsyncMock()
        search.ainvoke.return_value = "facts"
        model = AsyncMock()
        model.ainvoke.return_value = SimpleNamespace(content="post")
        save = AsyncMock()
        save.ainvoke.return_value = {"id": str(draft_id)}

        with patch.object(agent, "search", search), patch.object(
            agent, "model", model
        ), patch.object(agent, "save_content_draft", save):
            result = await create_content_draft(
                user_id,
                ContentDraftCreate(social_account_id=account_id, search_query="owls"),
                db,
            )

        self.assertIs(result, draft)
        save.ainvoke.assert_awaited_once_with(
            {"social_account_id": str(account_id), "content": "post"}
        )


if __name__ == "__main__":
    unittest.main()
