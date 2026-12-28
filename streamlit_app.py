import base64
import html
import os
from pathlib import Path
import re

import httpx
import streamlit as st
import streamlit.components.v1 as components


BACKGROUND_IMAGE = Path(__file__).parent / "assets" / "connfas-network.jpg"
LOGO_IMAGE = Path(__file__).parent / "assets" / "connfas-logo.svg"
BACKEND_API_URL = os.getenv("CONNFAS_API_URL", "http://localhost:8000").rstrip("/")
browser_location = components.declare_component(
    "connfas_browser_location",
    path=str(Path(__file__).parent / "components" / "browser_location"),
)

st.set_page_config(
    page_title="Connfas",
    page_icon="C",
    layout="wide",
    initial_sidebar_state="collapsed",
)

_NO_PAGES_HELP = """
<div class="page-help">
  <h4>Create a Facebook Page</h4>
  <ol>
    <li>Open <a href="https://www.facebook.com/pages/create" target="_blank">facebook.com/pages/create</a>
        and log in with the same Facebook account you connected to Connfas.
        In the Facebook mobile app, go to Menu, then Pages, then Create.</li>
    <li>Enter a Page name and choose a category. A bio is optional.</li>
    <li>Select <strong>Create Page</strong>. Contact details and photos can be added later.</li>
    <li>Return to Connfas and select <strong>Reconnect Facebook</strong> below.</li>
    <li>On Facebook's permission screen, edit the access if asked, select your new Page
        and continue.</li>
  </ol>
  <p><strong>Already have a Page?</strong> Reconnect Facebook and make sure the Page is
     selected on the permission screen. You need full control of the Page.</p>
</div>
"""


def _error_detail(response: httpx.Response, fallback: str) -> str:
    try:
        detail = response.json().get("detail")
    except ValueError:
        detail = None
    if isinstance(detail, list) and detail:
        # FastAPI validation errors.
        field = str(detail[0].get("loc", ["value"])[-1]).replace("_", " ")
        return f"Check the {field}: {detail[0].get('msg', 'it is not valid')}"
    return detail if isinstance(detail, str) else fallback


def _clear_user_state() -> None:
    st.query_params.clear()
    for key in (
        "session_token",
        "otp_email",
        "otp_verified",
        "existing_user",
        "selected_platform",
        "current_page",
        "show_sign_in",
        "show_signup",
        "registration_notice",
        "user_id",
        "facebook_social_account_id",
        "facebook_pages",
        "selected_facebook_page_id",
        "facebook_draft",
        "facebook_publish_result",
        "meta_notice",
    ):
        st.session_state.pop(key, None)


def _authorized_request(method: str, path: str, **kwargs) -> httpx.Response:
    """Call the backend as the signed-in user."""
    token = st.session_state.get("session_token")
    response = httpx.request(
        method,
        f"{BACKEND_API_URL}{path}",
        headers={"Authorization": f"Bearer {token}"} if token else {},
        **kwargs,
    )
    if response.status_code == 401:
        _clear_user_state()
        st.session_state["meta_notice"] = "Your session has expired. Please sign in again."
        st.rerun()
    return response


def _restore_session(token: str) -> tuple[dict | None, str | None, bool]:
    """Exchange a session token for the signed-in user.

    Returns (session, error_message, token_is_invalid).
    """
    try:
        response = httpx.post(
            f"{BACKEND_API_URL}/auth/session/restore",
            json={"token": token},
            timeout=10,
        )
    except httpx.RequestError:
        return (
            None,
            "Connfas could not reach the backend to restore your session. "
            "Check that it is running, then refresh this page.",
            False,
        )
    if response.is_success:
        try:
            return response.json(), None, False
        except ValueError:
            return None, "Connfas returned an invalid session response.", False
    return (
        None,
        _error_detail(response, "Your session has expired. Please sign in again."),
        response.status_code in (400, 401),
    )


def _apply_session(session: dict, token: str) -> None:
    st.session_state["otp_verified"] = True
    st.session_state["otp_email"] = session.get("email") or ""
    st.session_state["existing_user"] = True
    st.session_state["user_id"] = session["user_id"]
    st.session_state["session_token"] = token
    if session.get("social_account_id"):
        st.session_state["facebook_social_account_id"] = session["social_account_id"]
    else:
        st.session_state.pop("facebook_social_account_id", None)
    st.session_state["selected_platform"] = "Facebook"
    for key in ("facebook_pages", "facebook_draft", "selected_facebook_page_id"):
        st.session_state.pop(key, None)


@st.fragment(run_every="4m")
def _render_facebook_connect_link(label: str) -> None:
    # Each link holds a single-use OAuth state that expires after 10 minutes,
    # so the link is refreshed while the page stays open.
    try:
        response = _authorized_request(
            "GET",
            "/auth/meta/login",
            params={"frontend": "true"},
            timeout=10,
        )
    except httpx.RequestError:
        st.error("Could not connect to Connfas. Check that the backend is running.")
        return
    if response.status_code != 302:
        st.error(_error_detail(response, "Could not start the Facebook connection."))
        return
    st.markdown(
        f'<a class="oauth-connect-button" '
        f'href="{html.escape(response.headers["location"], quote=True)}" '
        f'target="_self">{label}</a>',
        unsafe_allow_html=True,
    )


def _clear_signup_state() -> None:
    for key in (
        "signup_stage",
        "signup_data",
        "signup_location",
        "signup_email",
        "signup_phone",
        "signup_browser_location",
        "signup_first_name",
        "signup_last_name",
        "signup_email_input",
        "signup_phone_input",
        "signup_password",
        "signup_confirm_password",
    ):
        st.session_state.pop(key, None)


def _render_signup_page() -> None:
    st.markdown(
        """
        <div class="app-heading">
            <div class="brand-kicker">Create your Connfas account</div>
            <h1>Sign up</h1>
        </div>
        <p class="app-description">Verify your email to start your one-month trial. Phone verification is optional.</p>
        """,
        unsafe_allow_html=True,
    )

    stage = st.session_state.setdefault("signup_stage", "details")
    if stage == "details":
        location = browser_location(key="signup_browser_location", default=None)
        if isinstance(location, dict):
            if location.get("status") == "ready":
                st.session_state["signup_location"] = location
            elif location.get("status") == "error":
                st.warning(
                    "Connfas needs browser location access to capture your location. "
                    "Allow access and try again."
                )

        signup_location = st.session_state.get("signup_location")
        if signup_location:
            st.success(
                "Location captured automatically "
                f"({signup_location['latitude']:.4f}, {signup_location['longitude']:.4f})."
            )
        else:
            st.info("Requesting your location from the browser…")

        with st.form("signup_details_form"):
            first_name_column, last_name_column = st.columns(2)
            with first_name_column:
                first_name = st.text_input(
                    "First name",
                    max_chars=100,
                    key="signup_first_name",
                )
            with last_name_column:
                last_name = st.text_input(
                    "Last name",
                    max_chars=100,
                    key="signup_last_name",
                )
            email = st.text_input(
                "Email address",
                placeholder="you@example.com",
                autocomplete="email",
                key="signup_email_input",
            )
            phone = st.text_input(
                "Phone number",
                placeholder="+14155552671",
                help="Include the country code, for example +1 415 555 2671.",
                key="signup_phone_input",
            )
            request_codes = st.form_submit_button(
                "Send email verification code",
                type="primary",
                use_container_width=True,
                disabled=not signup_location,
            )

        if request_codes:
            payload = {
                "first_name": first_name.strip(),
                "last_name": last_name.strip(),
                "email": email.strip().lower(),
                "phone": re.sub(r"[\s().-]", "", phone),
                "location_latitude": signup_location["latitude"],
                "location_longitude": signup_location["longitude"],
            }
            if not (payload["first_name"] and payload["last_name"] and payload["email"]):
                st.error("Enter your first name, last name and email address.")
                return
            if not re.fullmatch(r"\+[1-9]\d{7,14}", payload["phone"]):
                st.error(
                    "Enter your phone number with its country code, "
                    "for example +14155552671."
                )
                return
            try:
                response = httpx.post(
                    f"{BACKEND_API_URL}/auth/signup/send-otps",
                    json=payload,
                    timeout=30,
                )
            except httpx.RequestError:
                st.error("Could not connect to Connfas. Check that the backend is running.")
            else:
                if response.is_success:
                    st.session_state["signup_data"] = payload
                    st.session_state["signup_email"] = payload["email"]
                    st.session_state["signup_phone"] = payload["phone"]
                    st.session_state["signup_stage"] = "verify_email"
                    st.rerun()
                else:
                    st.error(
                        _error_detail(
                            response,
                            f"Could not send verification codes (HTTP {response.status_code}).",
                        )
                    )

    elif stage == "verify_email":
        channel = "email"
        destination = st.session_state["signup_email"]
        st.caption(f"Enter the six-digit code sent to {destination}.")
        with st.form(f"signup_{channel}_otp_form"):
            code = st.text_input(
                "Verification code",
                max_chars=6,
                autocomplete="one-time-code",
            )
            verify = st.form_submit_button(
                f"Verify {channel}",
                type="primary",
                use_container_width=True,
            )
        if verify:
            try:
                response = httpx.post(
                    f"{BACKEND_API_URL}/auth/signup/verify-otp",
                    json={
                        "email": st.session_state["signup_email"],
                        "channel": channel,
                        "code": code,
                    },
                    timeout=20,
                )
            except httpx.RequestError:
                st.error("Could not connect to Connfas. Check that the backend is running.")
            else:
                if response.is_success:
                    st.session_state["signup_stage"] = "optional_phone"
                    st.rerun()
                else:
                    st.error(
                        _error_detail(
                            response,
                            f"Could not verify the code (HTTP {response.status_code}).",
                        )
                    )

        if st.button("Resend code", key="resend_signup_code"):
            try:
                response = httpx.post(
                    f"{BACKEND_API_URL}/auth/signup/send-otps",
                    json=st.session_state["signup_data"],
                    timeout=30,
                )
            except httpx.RequestError:
                st.error("Could not connect to Connfas. Check that the backend is running.")
            else:
                if response.is_success:
                    st.success("A new verification code has been sent.")
                else:
                    st.error(
                        _error_detail(
                            response,
                            f"Could not resend the code (HTTP {response.status_code}).",
                        )
                    )

    elif stage == "optional_phone":
        st.success("Your email address is verified.")
        st.caption(
            f"Verify {st.session_state['signup_phone']} by SMS, or skip phone "
            "verification and continue."
        )
        st.caption("Optional SMS verification requires Twilio to be configured.")
        verify_column, skip_column = st.columns(2)
        with verify_column:
            verify_phone = st.button(
                "Verify phone (optional)",
                type="primary",
                use_container_width=True,
            )
        with skip_column:
            skip_phone = st.button(
                "Skip for now",
                use_container_width=True,
            )

        if verify_phone:
            try:
                response = httpx.post(
                    f"{BACKEND_API_URL}/auth/signup/send-phone-otp",
                    json={"email": st.session_state["signup_email"]},
                    timeout=30,
                )
            except httpx.RequestError:
                st.error("Could not connect to Connfas. Check that the backend is running.")
            else:
                if response.is_success:
                    st.session_state["signup_stage"] = "verify_phone"
                    st.rerun()
                else:
                    st.error(
                        _error_detail(
                            response,
                            f"Could not send the phone verification code "
                            f"(HTTP {response.status_code}).",
                        )
                    )
        if skip_phone:
            st.session_state["signup_stage"] = "set_password"
            st.rerun()

    elif stage == "verify_phone":
        st.caption(
            f"Enter the six-digit code sent to {st.session_state['signup_phone']}."
        )
        with st.form("signup_phone_otp_form"):
            code = st.text_input(
                "Phone verification code",
                max_chars=6,
                autocomplete="one-time-code",
            )
            verify = st.form_submit_button(
                "Verify phone",
                type="primary",
                use_container_width=True,
            )
        if verify:
            try:
                response = httpx.post(
                    f"{BACKEND_API_URL}/auth/signup/verify-otp",
                    json={
                        "email": st.session_state["signup_email"],
                        "channel": "phone",
                        "code": code,
                    },
                    timeout=20,
                )
            except httpx.RequestError:
                st.error("Could not connect to Connfas. Check that the backend is running.")
            else:
                if response.is_success:
                    st.session_state["signup_stage"] = "set_password"
                    st.rerun()
                else:
                    st.error(
                        _error_detail(
                            response,
                            f"Could not verify the code (HTTP {response.status_code}).",
                        )
                    )

        if st.button("Skip phone verification", key="skip_phone_otp"):
            st.session_state["signup_stage"] = "set_password"
            st.rerun()

    elif stage == "set_password":
        st.success(
            "Your email address is verified. Phone verification is optional."
        )
        with st.form("signup_password_form"):
            password = st.text_input(
                "Create password",
                type="password",
                help="Use at least 8 characters.",
                key="signup_password",
            )
            confirm_password = st.text_input(
                "Confirm password",
                type="password",
                key="signup_confirm_password",
            )
            complete = st.form_submit_button(
                "Create account",
                type="primary",
                use_container_width=True,
            )

        if complete:
            if password != confirm_password:
                st.error("The passwords do not match.")
            elif len(password) < 8:
                st.error("Your password must contain at least 8 characters.")
            else:
                try:
                    response = httpx.post(
                        f"{BACKEND_API_URL}/auth/signup/complete",
                        json={
                            "email": st.session_state["signup_email"],
                            "password": password,
                        },
                        timeout=30,
                    )
                except httpx.RequestError:
                    st.error(
                        "Could not connect to Connfas. Check that the backend is running."
                    )
                else:
                    if response.is_success:
                        result = response.json()
                        token = result["session_token"]
                        st.session_state["otp_verified"] = True
                        st.session_state["otp_email"] = result["email"]
                        st.session_state["existing_user"] = True
                        st.session_state["user_id"] = result["user_id"]
                        st.session_state["session_token"] = token
                        st.session_state["current_page"] = "home"
                        st.session_state["registration_notice"] = (
                            "Your Connfas account is ready. Your one-month free trial "
                            f"is active through {result['trial_ends_at'][:10]}."
                        )
                        st.session_state.pop("show_signup", None)
                        st.session_state["_clear_signup_on_rerun"] = True
                        st.query_params["sid"] = token
                        st.rerun()
                    else:
                        st.error(
                            _error_detail(
                                response,
                                f"Could not create your account (HTTP {response.status_code}).",
                            )
                        )

    if stage != "details":
        st.button(
            "Start signup over",
            key="restart_signup",
            on_click=_clear_signup_state,
        )


# Remove form values on the first run after successful account creation; Streamlit
# does not allow a widget's state to be changed after that widget is rendered.
if st.session_state.pop("_clear_signup_on_rerun", False):
    _clear_signup_state()


# A full-page trip to Facebook and back starts a NEW Streamlit session, so
# st.session_state is empty when the user returns. The login is therefore kept
# server-side and its token travels in the URL (?sid=...), which survives the
# redirect, a page refresh and a reconnecting tab.
meta_status = st.query_params.get("meta_status")
session_token = st.query_params.get("sid")

if session_token and not st.session_state.get("otp_verified"):
    session, error_message, token_is_invalid = _restore_session(session_token)
    if session is not None:
        _apply_session(session, session_token)
    else:
        st.session_state["meta_notice"] = error_message
        if token_is_invalid:
            del st.query_params["sid"]

if meta_status:
    if meta_status == "success":
        if st.session_state.get("otp_verified"):
            st.session_state["meta_notice"] = "Facebook connected successfully."
            st.session_state["current_page"] = "page_selection"
        else:
            st.session_state.setdefault(
                "meta_notice",
                "Facebook connected, but Connfas could not restore your session. "
                "Please sign in again.",
            )
    elif meta_status == "denied":
        st.session_state["meta_notice"] = "Facebook connection was cancelled."
        if st.session_state.get("otp_verified"):
            st.session_state["current_page"] = "page_selection"
    else:
        st.session_state["meta_notice"] = (
            "Facebook connection failed. Check your Meta app settings and try again."
        )
        if st.session_state.get("otp_verified"):
            st.session_state["current_page"] = "page_selection"
    del st.query_params["meta_status"]

requested_screen = st.query_params.get("screen")
if requested_screen in {"home", "page_selection", "content_creation"}:
    st.session_state["current_page"] = requested_screen
if page_id := st.query_params.get("facebook_page_id"):
    st.session_state["selected_facebook_page_id"] = page_id

image_data = base64.b64encode(BACKGROUND_IMAGE.read_bytes()).decode("ascii")
logo_data = base64.b64encode(LOGO_IMAGE.read_bytes()).decode("ascii")

st.markdown(
    f"""
    <style>
        #MainMenu, footer, [data-testid="stHeader"] {{
            visibility: hidden;
        }}

        [data-testid="stAppViewContainer"] {{
            min-height: 100vh;
            background:
                linear-gradient(115deg, rgba(3, 12, 25, 0.82), rgba(4, 31, 54, 0.54)),
                url("data:image/jpeg;base64,{image_data}") center / cover fixed;
        }}

        .connfas-logo {{
            position: fixed;
            top: 1rem;
            left: 1.25rem;
            width: 5.5rem;
            aspect-ratio: 620 / 770;
            background: url("data:image/svg+xml;base64,{logo_data}") left top / contain no-repeat;
            pointer-events: none;
            z-index: 1000;
        }}

        [data-testid="stMain"] {{
            background: transparent;
        }}

        .block-container {{
            max-width: 900px;
            min-height: 100vh;
            padding: 1.5rem;
            display: flex;
            flex-direction: column;
            justify-content: center;
        }}

        .brand-kicker {{
            color: #9be7ff;
            font-size: 0.82rem;
            font-weight: 700;
            letter-spacing: 0.28em;
            margin: 0 0 0.8rem;
            text-transform: uppercase;
        }}

        .hero-content {{
            margin: 0 auto;
            text-align: center;
            width: 100%;
        }}

        .hero-title {{
            color: #ffffff !important;
            font-size: clamp(3.5rem, 12vw, 6.5rem) !important;
            font-weight: 750 !important;
            letter-spacing: -0.065em !important;
            line-height: 1 !important;
            margin: 0 0 1.1rem !important;
        }}

        .hero-copy {{
            box-sizing: border-box;
            color: rgba(239, 248, 255, 0.86);
            margin: 0 auto 2.5rem;
            font-size: clamp(1rem, 2.5vw, 1.25rem);
            line-height: 1.65;
            max-width: none;
            text-align: center !important;
            overflow-wrap: anywhere;
            width: 100%;
        }}

        [data-testid="stButton"] button {{
            border: 1px solid rgba(255, 255, 255, 0.7);
            border-radius: 999px;
            font-weight: 650;
            min-height: 3.15rem;
            transition: transform 150ms ease, background-color 150ms ease;
        }}

        [data-testid="stButton"] button:hover {{
            transform: translateY(-2px);
        }}

        [data-testid="stButton"] button[kind="primary"] {{
            background: #b9efff;
            border-color: #b9efff;
            color: #08243a;
        }}

        [data-testid="stButton"] button[kind="secondary"] {{
            background: rgba(4, 19, 35, 0.26);
            color: #ffffff;
        }}

        [data-testid="stAlert"] {{
            background: rgba(7, 25, 42, 0.88);
            color: #ffffff;
        }}

        [data-testid="stForm"] {{
            background: rgba(5, 20, 36, 0.55);
            border: 1px solid rgba(185, 239, 255, 0.24);
            border-radius: 1rem;
            margin: 1.5rem auto 0;
            max-width: 34rem;
            padding: 1.25rem;
        }}

        [data-testid="stForm"] label {{
            color: #ffffff;
        }}

        .oauth-connect-button {{
            align-items: center;
            background: #1877f2;
            border: 1px solid #1877f2;
            border-radius: 999px;
            color: #ffffff !important;
            display: flex;
            font-weight: 650;
            justify-content: center;
            margin-top: 0.5rem;
            min-height: 3.15rem;
            text-decoration: none !important;
            transition: background-color 150ms ease, transform 150ms ease;
            width: 100%;
        }}

        .oauth-connect-button:hover {{
            background: #1669d8;
            transform: translateY(-2px);
        }}

        .home-heading {{
            color: #ffffff;
            margin: 0 0 0.4rem;
        }}

        .home-heading h1 {{
            color: #ffffff;
        }}

        .home-description {{
            color: rgba(239, 248, 255, 0.82);
            margin: 0 0 1rem;
        }}

        .app-heading {{
            color: #ffffff !important;
            margin: 0 0 0.35rem;
        }}

        .app-heading h1, .app-heading h2 {{
            color: #ffffff !important;
            margin-bottom: 0.35rem;
        }}

        .app-description {{
            color: rgba(239, 248, 255, 0.82) !important;
            margin: 0 0 1rem;
        }}

        [data-testid="stVerticalBlockBorderWrapper"] {{
            background: rgba(5, 20, 36, 0.72);
            border-color: rgba(185, 239, 255, 0.28);
            border-radius: 1rem;
        }}

        .verified-email {{
            background: rgba(5, 20, 36, 0.72);
            border: 1px solid rgba(185, 239, 255, 0.3);
            border-radius: 0.65rem;
            color: #ffffff;
            display: inline-block;
            margin: 0 0 1.5rem;
            padding: 0.55rem 0.85rem;
        }}

        .verified-email strong {{
            color: #9be7ff;
        }}

        .platform-name {{
            color: #ffffff;
            font-size: 1.1rem;
            font-weight: 700;
            margin: 0 0 0.2rem;
        }}

        .platform-description {{
            color: rgba(239, 248, 255, 0.75);
            font-size: 0.85rem;
            min-height: 1.4rem;
        }}

        [data-testid="stRadio"] > label {{
            color: #ffffff !important;
            font-weight: 650;
        }}

        [data-testid="stRadio"] [role="radio"],
        [data-testid="stRadio"] [role="radio"] *,
        [data-testid="stRadio"] [data-testid="stMarkdownContainer"] p {{
            color: #ffffff !important;
        }}

        [data-testid="stCaptionContainer"] {{
            color: #ffffff !important;
        }}

        [data-testid="stRadio"] [role="radiogroup"] {{
            gap: 0.5rem;
        }}

        [data-testid="stRadio"] [role="radio"] {{
            background: rgba(5, 20, 36, 0.45);
            border: 1px solid rgba(185, 239, 255, 0.2);
            border-radius: 0.7rem;
            padding: 0.65rem 0.85rem;
        }}

        [data-testid="stRadio"] [role="radio"][aria-checked="true"] {{
            background: rgba(31, 111, 153, 0.5);
            border-color: #9be7ff;
        }}

        .draft-content {{
            background: #ffffff;
            border: 1px solid rgba(8, 36, 58, 0.16);
            border-radius: 0.7rem;
            color: #172b3a;
            line-height: 1.65;
            overflow-wrap: anywhere;
            padding: 1rem 1.1rem;
            white-space: pre-wrap;
        }}

        .page-help {{
            background: rgba(5, 20, 36, 0.72);
            border: 1px solid rgba(155, 231, 255, 0.42);
            border-radius: 0.7rem;
            color: #ffffff;
            margin: 0.75rem 0 1.25rem;
            padding: 0.85rem 1rem;
        }}

        .page-help h4 {{
            color: #9be7ff;
        }}

        .page-help a {{
            color: #9be7ff;
        }}

        .selected-page {{
            background: rgba(5, 20, 36, 0.72);
            border: 1px solid rgba(155, 231, 255, 0.42);
            border-radius: 0.7rem;
            color: #ffffff;
            margin: 0.75rem 0 1.25rem;
            padding: 0.85rem 1rem;
        }}

        .selected-page-name {{
            color: #9be7ff;
            font-size: 1.05rem;
            font-weight: 700;
        }}

        .selected-page-id {{
            color: #ffffff;
            font-size: 0.85rem;
            margin-top: 0.2rem;
        }}

        @media (max-width: 1100px) {{
            .block-container {{
                justify-content: flex-start;
                padding-top: 8.5rem;
            }}
        }}

        @media (max-width: 520px) {{
            .block-container {{
                padding: 8.5rem 1rem 1rem;
                justify-content: flex-start;
            }}

            .hero-title {{
                font-size: clamp(3rem, 18vw, 4.5rem) !important;
            }}

            .hero-copy {{
                white-space: normal;
            }}
        }}
    </style>
    <div class="connfas-logo" role="img" aria-label="Connfas"></div>
    """,
    unsafe_allow_html=True,
)

if notice := st.session_state.pop("meta_notice", None):
    if "successfully" in notice:
        st.success(notice)
    else:
        st.warning(notice)
if notice := st.session_state.pop("registration_notice", None):
    st.success(notice)

if st.session_state.get("otp_verified"):
    current_page = st.session_state.setdefault("current_page", "home")
    if current_page == "home":
        st.markdown(
            """
            <div class="app-heading">
                <div class="brand-kicker">Connfas workspace</div>
                <h1>Home</h1>
            </div>
            <p class="app-description">Choose a social platform to get started.</p>
            """,
            unsafe_allow_html=True,
        )
        st.markdown(
            f'<div class="verified-email"><strong>Email verified:</strong> '
            f'{html.escape(st.session_state["otp_email"])}</div>',
            unsafe_allow_html=True,
        )

        platforms = (
            ("Facebook", "f", "Connect a Facebook Page", True),
            ("Instagram", "◎", "Instagram account connection coming soon", False),
            ("X", "𝕏", "X account connection coming soon", False),
            ("LinkedIn", "in", "LinkedIn account connection coming soon", False),
            ("Pinterest", "P", "Pinterest account connection coming soon", False),
        )

        for row_start in range(0, len(platforms), 2):
            provider_columns = st.columns(2, gap="medium")
            for platform, column in zip(
                platforms[row_start : row_start + 2], provider_columns
            ):
                name, mark, description, available = platform
                with column:
                    with st.container(border=True):
                        st.markdown(
                            f'<div class="platform-name"><span aria-hidden="true">{mark}</span> '
                            f'&nbsp;{name}</div>'
                            f'<div class="platform-description">{description}</div>',
                            unsafe_allow_html=True,
                        )
                        if st.button(
                            f"Select {name}",
                            key=f"select_platform_{name}",
                            type="secondary",
                            use_container_width=True,
                            disabled=not available,
                        ):
                            st.session_state["selected_platform"] = name
                            st.session_state["current_page"] = "page_selection"
                            st.query_params["screen"] = "page_selection"
                            st.query_params.pop("facebook_page_id", None)
                            st.rerun()

    elif current_page == "page_selection":
        st.markdown(
            """
            <div class="app-heading">
                <div class="brand-kicker">Facebook</div>
                <h1>Select a Page</h1>
            </div>
            <p class="app-description">Choose where your approved post will be published.</p>
            """,
            unsafe_allow_html=True,
        )
        social_account_id = st.session_state.get("facebook_social_account_id")

        if not social_account_id:
            st.markdown(
                "Connect the Facebook account that manages the Page you want to publish to. "
                "The Page selector will appear here after the connection completes."
            )
            _render_facebook_connect_link("Connect Facebook")
        else:
            pages = st.session_state.get("facebook_pages")
            if pages is None:
                try:
                    response = _authorized_request(
                        "GET",
                        f"/social-accounts/{social_account_id}/facebook-pages",
                        timeout=35,
                    )
                except httpx.RequestError:
                    st.error("Could not connect to Connfas. Check that the backend is running.")
                else:
                    if response.is_success:
                        pages = response.json()
                        st.session_state["facebook_pages"] = pages
                    else:
                        try:
                            detail = response.json().get("detail")
                        except ValueError:
                            detail = None
                        st.error(
                            detail
                            if isinstance(detail, str)
                            else f"Could not load Facebook Pages (HTTP {response.status_code})."
                        )

            if pages:
                page_by_id = {page["id"]: page for page in pages}
                if st.session_state.get("selected_facebook_page_id") not in page_by_id:
                    st.session_state["selected_facebook_page_id"] = pages[0]["id"]

                with st.container(border=True):
                    st.markdown("#### Available Pages")
                    st.caption(
                        f"{len(pages)} Page{'s' if len(pages) != 1 else ''} available. "
                        "Select where Connfas should publish."
                    )
                    selected_page_id = st.radio(
                        "Available Facebook Pages",
                        options=list(page_by_id),
                        format_func=lambda page_id: (
                            f"{page_by_id[page_id].get('page_name') or 'Facebook Page'}"
                            f"  |  Page ID: {page_by_id[page_id]['page_id']}"
                        ),
                        key="selected_facebook_page_id",
                        label_visibility="collapsed",
                    )
                selected_page = page_by_id[selected_page_id]
                st.markdown(
                    f'<div class="selected-page">'
                    f'<div class="selected-page-name">Selected Page: '
                    f'{html.escape(selected_page.get("page_name") or "Facebook Page")}</div>'
                    f'<div class="selected-page-id">Page ID: '
                    f'{html.escape(selected_page["page_id"])}</div></div>',
                    unsafe_allow_html=True,
                )

                if st.button(
                    "Continue to content creation",
                    type="primary",
                    use_container_width=True,
                ):
                    st.session_state["current_page"] = "content_creation"
                    st.query_params["screen"] = "content_creation"
                    st.query_params["facebook_page_id"] = selected_page_id
                    st.rerun()
            elif pages == []:
                st.warning("Facebook Pages are not available for this Facebook account.")
                st.markdown(_NO_PAGES_HELP, unsafe_allow_html=True)
            if st.button("Refresh Facebook Pages"):
                st.session_state.pop("facebook_pages", None)
                st.rerun()

        back_column, _ = st.columns(2)
        with back_column:
            if st.button("Back to Home", use_container_width=True):
                st.session_state["current_page"] = "home"
                st.session_state.pop("selected_platform", None)
                st.query_params["screen"] = "home"
                st.query_params.pop("facebook_page_id", None)
                st.rerun()
            if social_account_id:
                _render_facebook_connect_link("Reconnect Facebook")

    elif current_page == "content_creation":
        user_id = st.session_state.get("user_id")
        social_account_id = st.session_state.get("facebook_social_account_id")
        if not user_id or not social_account_id:
            st.session_state["current_page"] = "page_selection"
            st.query_params["screen"] = "page_selection"
            st.rerun()

        pages = st.session_state.get("facebook_pages")
        if pages is None and social_account_id:
            try:
                response = _authorized_request(
                    "GET",
                    f"/social-accounts/{social_account_id}/facebook-pages",
                    timeout=35,
                )
            except httpx.RequestError:
                st.error("Could not connect to Connfas. Check that the backend is running.")
                pages = []
            else:
                if response.is_success:
                    pages = response.json()
                    st.session_state["facebook_pages"] = pages
                else:
                    st.error(
                        _error_detail(
                            response,
                            f"Could not load Facebook Pages (HTTP {response.status_code}).",
                        )
                    )
                    pages = []

        pages = pages or []
        if not pages:
            st.error(
                "Could not restore the selected Facebook Page. Retry loading Pages "
                "or return to Page selection."
            )
            retry_column, back_column = st.columns(2)
            with retry_column:
                if st.button("Retry loading Facebook Pages", use_container_width=True):
                    st.session_state.pop("facebook_pages", None)
                    st.rerun()
            with back_column:
                if st.button("Back to Page Selection", use_container_width=True):
                    st.session_state["current_page"] = "page_selection"
                    st.query_params["screen"] = "page_selection"
                    st.rerun()
            st.stop()

        selected_page_id = (
            st.query_params.get("facebook_page_id")
            or st.session_state.get("selected_facebook_page_id")
        )
        selected_page = next(
            (page for page in pages if page["id"] == selected_page_id),
            None,
        )

        if pages and not selected_page:
            st.session_state["current_page"] = "page_selection"
            st.query_params["screen"] = "page_selection"
            st.query_params.pop("facebook_page_id", None)
            st.rerun()

        st.markdown(
            """
            <div class="app-heading">
                <div class="brand-kicker">Facebook</div>
                <h1>Content Creation</h1>
            </div>
            <p class="app-description">Create and review a post before publishing it.</p>
            """,
            unsafe_allow_html=True,
        )
        st.markdown(
            f'<div class="selected-page">'
            f'<div class="selected-page-name">Publishing to '
            f'{html.escape(selected_page.get("page_name") or "Facebook Page")}</div>'
            f'<div class="selected-page-id">Page ID: '
            f'{html.escape(selected_page["page_id"])}</div></div>',
            unsafe_allow_html=True,
        )

        with st.form("generate_facebook_draft_form"):
            search_query = st.text_input(
                "What would you like to post about?",
                placeholder="Enter a topic for your Facebook post",
            )
            generate_draft = st.form_submit_button(
                "Generate post draft",
                type="primary",
                use_container_width=True,
            )

        if generate_draft:
            if not search_query.strip():
                st.warning("Enter a topic before generating a post.")
            else:
                with st.spinner("Generating your post draft. This may take a few minutes..."):
                    try:
                        response = _authorized_request(
                            "POST",
                            f"/users/{user_id}/content-drafts",
                            json={
                                "social_account_id": social_account_id,
                                "search_query": search_query.strip(),
                            },
                            timeout=300,
                        )
                    except httpx.RequestError:
                        st.error(
                            "Could not connect to Connfas. Check that the backend is running."
                        )
                    else:
                        if response.is_success:
                            st.session_state["facebook_draft"] = response.json()
                            st.session_state.pop("facebook_publish_result", None)
                            st.rerun()
                        else:
                            st.error(
                                _error_detail(
                                    response,
                                    f"Could not generate a post (HTTP {response.status_code}).",
                                )
                            )

        draft = st.session_state.get("facebook_draft")
        if draft is None and user_id:
            try:
                response = _authorized_request(
                    "GET",
                    f"/users/{user_id}/content-drafts",
                    params={"status": "pending"},
                    timeout=20,
                )
            except httpx.RequestError:
                st.warning("Could not check for a previously saved draft.")
            else:
                if response.is_success:
                    drafts = response.json()
                    if drafts:
                        draft = drafts[0]
                        st.session_state["facebook_draft"] = draft
                else:
                    st.warning(
                        _error_detail(response, "Could not load your saved drafts.")
                    )

        if draft:
            st.markdown("#### Review your draft")
            with st.container(border=True):
                st.markdown(
                    f'<div class="draft-content">{html.escape(draft["content"])}</div>',
                    unsafe_allow_html=True,
                )
            if draft.get("status") == "published":
                st.success("Post published to Facebook.")
            else:
                if st.button(
                    f"Publish to {selected_page.get('page_name') or 'Facebook Page'}",
                    type="primary",
                    use_container_width=True,
                ):
                    try:
                        response = _authorized_request(
                            "POST",
                            f"/users/{user_id}/content-drafts/{draft['id']}/approve",
                            json={"facebook_page_id": selected_page["id"]},
                            timeout=45,
                        )
                    except httpx.RequestError:
                        st.error(
                            "Could not connect to Connfas. Check that the backend is running."
                        )
                    else:
                        if response.is_success:
                            st.session_state["facebook_draft"] = response.json()
                            st.rerun()
                        else:
                            try:
                                detail = response.json().get("detail")
                            except ValueError:
                                detail = None
                            st.error(
                                detail
                                if isinstance(detail, str)
                                else f"Could not publish the post (HTTP {response.status_code})."
                            )

        back_column, _ = st.columns(2)
        with back_column:
            if st.button("Back to Page Selection", use_container_width=True):
                st.session_state["current_page"] = "page_selection"
                st.query_params["screen"] = "page_selection"
                # Left in the URL, this would override every new Page choice.
                st.query_params.pop("facebook_page_id", None)
                st.session_state["selected_facebook_page_id"] = selected_page["id"]
                st.rerun()

    else:
        st.session_state["current_page"] = "home"
        st.rerun()

    if st.button("Sign out", key="sign_out"):
        if token := st.session_state.get("session_token"):
            try:
                httpx.post(
                    f"{BACKEND_API_URL}/auth/session/logout",
                    json={"token": token},
                    timeout=10,
                )
            except httpx.RequestError:
                pass
        _clear_user_state()
        st.rerun()
else:
    if st.session_state.get("show_signup"):
        if st.button("Back to Connfas"):
            st.session_state.pop("show_signup", None)
            _clear_signup_state()
            st.rerun()
        _render_signup_page()
    elif st.session_state.get("show_sign_in"):
        if st.button("Back to Connfas"):
            st.session_state.pop("show_sign_in", None)
            st.session_state.pop("otp_email", None)
            st.rerun()
        sign_in_method = st.radio(
            "Sign in with",
            ("Email code", "Password"),
            horizontal=True,
            key="sign_in_method",
        )
        if sign_in_method == "Password":
            with st.form("password_login_form"):
                email = st.text_input(
                    "Email address",
                    placeholder="you@example.com",
                    autocomplete="email",
                )
                password = st.text_input(
                    "Password",
                    type="password",
                    autocomplete="current-password",
                )
                login = st.form_submit_button(
                    "Sign in",
                    type="primary",
                    use_container_width=True,
                )
            if login:
                try:
                    response = httpx.post(
                        f"{BACKEND_API_URL}/auth/password/login",
                        json={"email": email, "password": password},
                        timeout=30,
                    )
                except httpx.RequestError:
                    st.error("Could not connect to Connfas. Check that the backend is running.")
                else:
                    if response.is_success:
                        result = response.json()
                        session, error_message, _ = _restore_session(
                            result["session_token"]
                        )
                        if session is not None:
                            _apply_session(session, result["session_token"])
                            st.session_state["current_page"] = "home"
                            st.session_state.pop("show_sign_in", None)
                            st.query_params["sid"] = result["session_token"]
                            st.rerun()
                        st.error(error_message or "Could not restore your Connfas session.")
                    else:
                        st.error(
                            _error_detail(
                                response,
                                "Could not sign in. Check your email and password.",
                            )
                        )
        else:
            otp_email = st.session_state.get("otp_email")

            if otp_email is None:
                with st.form("request_email_otp_form"):
                    email = st.text_input(
                        "Email address",
                        placeholder="Enter your email address",
                        autocomplete="email",
                    )
                    request_otp = st.form_submit_button(
                        "Send verification code",
                        type="primary",
                        use_container_width=True,
                    )

                if request_otp:
                    try:
                        response = httpx.post(
                            f"{BACKEND_API_URL}/auth/email/send-otp",
                            json={"email": email},
                            timeout=20,
                        )
                    except httpx.RequestError:
                        st.error(
                            "Could not connect to Connfas. Check that the backend is running."
                        )
                    else:
                        if response.is_success:
                            st.session_state["otp_email"] = email.strip().lower()
                            st.session_state.pop("otp_verified", None)
                            st.success(
                                "If the address can receive email, a verification code has been sent."
                            )
                            st.rerun()
                        else:
                            st.error(
                                _error_detail(
                                    response,
                                    "Could not send a verification code "
                                    f"(HTTP {response.status_code}).",
                                )
                            )
            else:
                st.caption(f"Enter the verification code sent to {otp_email}.")
                with st.form("verify_email_otp_form"):
                    code = st.text_input(
                        "Verification code",
                        placeholder="Enter the 6-digit code",
                        max_chars=6,
                        autocomplete="one-time-code",
                    )
                    verify_otp = st.form_submit_button(
                        "Verify email",
                        type="primary",
                        use_container_width=True,
                    )

                if verify_otp:
                    try:
                        response = httpx.post(
                            f"{BACKEND_API_URL}/auth/email/verify-otp",
                            json={"email": otp_email, "code": code},
                            timeout=20,
                        )
                    except httpx.RequestError:
                        st.error(
                            "Could not connect to Connfas. Check that the backend is running."
                        )
                    else:
                        if response.is_success:
                            result = response.json()
                            if not result["existing_user"]:
                                st.session_state.pop("otp_email", None)
                                st.session_state.pop("show_sign_in", None)
                                _clear_signup_state()
                                st.session_state["signup_email_input"] = otp_email
                                st.session_state["show_signup"] = True
                                st.session_state["meta_notice"] = (
                                    "No Connfas account exists for this email yet. "
                                    "Please sign up."
                                )
                                st.rerun()
                            st.session_state["otp_verified"] = result["verified"]
                            st.session_state["existing_user"] = result["existing_user"]
                            st.session_state["user_id"] = result["user_id"]
                            st.session_state["current_page"] = "home"
                            st.session_state.pop("selected_platform", None)
                            if token := result.get("session_token"):
                                session, _, _ = _restore_session(token)
                                if session is not None:
                                    _apply_session(session, token)
                                else:
                                    st.session_state["session_token"] = token
                                st.query_params["sid"] = token
                            st.rerun()
                        else:
                            st.error(
                                _error_detail(
                                    response,
                                    f"Could not verify the code (HTTP {response.status_code}).",
                                )
                            )

                resend_column, change_email_column = st.columns(2)
                with resend_column:
                    resend_otp = st.button("Resend code", use_container_width=True)
                with change_email_column:
                    change_email = st.button("Change email", use_container_width=True)

                if resend_otp:
                    try:
                        response = httpx.post(
                            f"{BACKEND_API_URL}/auth/email/send-otp",
                            json={"email": otp_email},
                            timeout=20,
                        )
                    except httpx.RequestError:
                        st.error(
                            "Could not connect to Connfas. Check that the backend is running."
                        )
                    else:
                        if response.is_success:
                            st.success(
                                "If the address can receive email, a verification code has been sent."
                            )
                        else:
                            st.error(
                                _error_detail(
                                    response,
                                    f"Could not resend the code (HTTP {response.status_code}).",
                                )
                            )

                if change_email:
                    st.session_state.pop("otp_email", None)
                    st.rerun()
    else:
        st.markdown(
            """
            <div class="hero-content">
                <div class="brand-kicker">Social, made simpler</div>
                <h1 class="hero-title">Connfas</h1>
                <p class="hero-copy">Turn your ideas into thoughtful posts and share them with the people who matter.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        sign_in_column, sign_up_column = st.columns(2, gap="medium")
        with sign_in_column:
            sign_in_clicked = st.button(
                "Sign in",
                type="primary",
                use_container_width=True,
            )
        with sign_up_column:
            sign_up_clicked = st.button(
                "Sign up",
                type="secondary",
                use_container_width=True,
            )

        if sign_in_clicked:
            st.session_state["show_sign_in"] = True
            st.session_state.pop("otp_email", None)
            st.session_state.pop("otp_verified", None)
            st.session_state.pop("current_page", None)
            st.rerun()
        elif sign_up_clicked:
            st.session_state["show_signup"] = True
            st.session_state.pop("show_sign_in", None)
            _clear_signup_state()
            st.rerun()
