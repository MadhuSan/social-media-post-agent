import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from streamlit.testing.v1 import AppTest


APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
PAGES = [
    {"id": "1", "page_id": "p1", "page_name": "First"},
    {"id": "2", "page_id": "p2", "page_name": "Second"},
]


def _button(app, label):
    return next(button for button in app.button if button.label == label)


def _fake_backend(method, url, **kwargs):
    if url.endswith("/auth/meta/login"):
        return httpx.Response(302, headers={"location": "https://facebook.test/"})
    return httpx.Response(200, json=[])


class StreamlitAppTests(unittest.TestCase):
    def test_sign_in_opens_on_the_first_click(self):
        app = AppTest.from_file(APP, default_timeout=30).run()

        _button(app, "Sign in").click().run()

        self.assertEqual([radio.label for radio in app.radio], ["Sign in with"])

    @patch("httpx.request", _fake_backend)
    @patch(
        "httpx.post",
        lambda url, **kwargs: httpx.Response(
            200,
            json={"user_id": "user", "email": "a@b.com", "social_account_id": "account"},
        ),
    )
    def test_return_from_facebook_without_pages_shows_how_to_create_one(self):
        app = AppTest.from_file(APP, default_timeout=30)
        app.query_params["sid"] = "token"
        app.query_params["meta_status"] = "success"

        app.run()

        self.assertIn(
            "Facebook Pages are not available for this Facebook account.",
            [warning.value for warning in app.warning],
        )
        self.assertTrue(
            any("Create a Facebook Page" in item.value for item in app.markdown)
        )

    @patch("httpx.request", _fake_backend)
    def test_another_page_can_be_chosen_after_going_back(self):
        app = AppTest.from_file(APP, default_timeout=30)
        app.session_state["otp_verified"] = True
        app.session_state["user_id"] = "user"
        app.session_state["session_token"] = "token"
        app.session_state["facebook_social_account_id"] = "account"
        app.session_state["facebook_pages"] = PAGES
        app.session_state["current_page"] = "page_selection"
        app.run()

        _button(app, "Continue to content creation").click().run()
        _button(app, "Back to Page Selection").click().run()
        app.radio[0].set_value("2").run()

        self.assertEqual(app.radio[0].value, "2")
        self.assertFalse(app.exception)


if __name__ == "__main__":
    unittest.main()
