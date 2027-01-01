"""Public legal pages. Meta's app settings link to these.

Keep the privacy policy in step with what the code actually collects and which
services it sends data to.
"""

import html
import json
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import HTMLResponse


router = APIRouter(tags=["Legal"], default_response_class=HTMLResponse)

ASSETS_DIR = Path(__file__).resolve().parents[3] / "assets"
BUSINESS = json.loads((ASSETS_DIR / "business.json").read_text(encoding="utf-8"))
OPERATOR = BUSINESS["name"]
CONTACT_EMAIL = BUSINESS["email"]
CONTACT_PHONE = BUSINESS["phone"]
BUSINESS_ADDRESS = BUSINESS["address"]
DELETION_DAYS = 30
LAST_UPDATED = "30 December 2026"

_CONTACT_LINK = f'<a href="mailto:{CONTACT_EMAIL}">{CONTACT_EMAIL}</a>'

LOGO_SVG = (ASSETS_DIR / "connfas-logo.svg").read_text(encoding="utf-8")
THEME_TOKENS = (ASSETS_DIR / "theme.css").read_text(encoding="utf-8")

_BUSINESS_BLOCK = f"""<address class="business">
    <strong>{OPERATOR}</strong><br>
    {html.escape(BUSINESS_ADDRESS)}<br>
    Email: {_CONTACT_LINK}<br>
    Phone: <a href="tel:+91{CONTACT_PHONE}">{CONTACT_PHONE}</a>
  </address>"""

_FOOTER_LINKS = """<a href="/privacy-policy">Privacy Policy</a> |
    <a href="/terms">Terms of Service</a> |
    <a href="/data-deletion">Data Deletion</a>"""


def _page(title: str, body: str, heading: str | None = None) -> str:
    # Every public page is built here, so new pages get the logo and theme by default.
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title} - Connfas</title>
  <meta name="description" content="Connfas helps you draft posts and publish them to your social media accounts.">
  <style>
    {THEME_TOKENS}
    body {{ font-family: var(--cf-font); line-height: 1.6; color: var(--cf-ink);
           background: var(--cf-page-bg) fixed; margin: 0; min-height: 100vh; }}
    main {{ background: var(--cf-surface); border: 1px solid var(--cf-line);
           border-radius: var(--cf-radius); box-shadow: var(--cf-shadow);
           max-width: 46rem; margin: 2rem auto; padding: 2rem; }}
    a {{ color: var(--cf-blue); }}
    .brand {{ display: block; width: 5.5rem; margin-bottom: 1rem; }}
    .brand svg {{ display: block; width: 100%; height: auto; }}
    h1 {{ font-size: 2.4rem; letter-spacing: -0.03em; margin: 0 0 0.5rem; }}
    h2 {{ margin-top: 2rem; font-size: 1.3rem; }}
    address.business {{ font-style: normal; margin-bottom: 0.75rem; }}
    .button {{ display: inline-block; background: var(--cf-blue); color: #fff;
              padding: 0.7rem 1.4rem; border-radius: var(--cf-radius);
              text-decoration: none; font-weight: 600; margin-right: 0.5rem; }}
    footer {{ margin-top: 3rem; font-size: 0.9rem; color: var(--cf-muted); }}
    @media (max-width: 600px) {{ main {{ margin: 0; border-radius: 0; padding: 1.25rem; }} }}
  </style>
</head>
<body>
<main>
  <div class="brand" role="img" aria-label="Connfas">{LOGO_SVG}</div>
  <h1>{heading or title}</h1>
  {"" if heading else f"<p>Last updated: {LAST_UPDATED}</p>"}
  {body}
  <footer>
    {_BUSINESS_BLOCK}
    {_FOOTER_LINKS}
  </footer>
</main>
</body>
</html>"""


def landing_page(sign_in_url: str) -> str:
    # Mirrors the Streamlit home screen: full-viewport gradient, centred hero, no card.
    separator = "&" if "?" in sign_in_url else "?"
    sign_in = html.escape(f"{sign_in_url}{separator}auth=sign-in")
    sign_up = html.escape(f"{sign_in_url}{separator}auth=sign-up")
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Connfas</title>
  <meta name="description" content="Connfas helps you draft posts and publish them to your social media accounts.">
  <style>
    {THEME_TOKENS}
    * {{ box-sizing: border-box; }}
    html, body {{ margin: 0; min-height: 100vh; }}
    body {{ font-family: var(--cf-font); color: var(--cf-ink); line-height: 1.6;
           background: var(--cf-page-bg) fixed; display: flex; flex-direction: column;
           align-items: center; }}
    main {{ flex: 1; width: 100%; max-width: 900px; padding: 2.5rem 1.5rem 1rem;
           text-align: center; display: flex; flex-direction: column;
           justify-content: center; }}
    a {{ color: var(--cf-blue); }}
    .kicker {{ color: var(--cf-blue); font-size: 0.82rem; font-weight: 700;
              letter-spacing: 0.22em; text-transform: uppercase; margin: 0 0 0.8rem; }}
    .logo {{ width: clamp(9rem, 28vw, 13rem); margin: 0 auto 1.1rem; }}
    .logo svg {{ display: block; width: 100%; height: auto; }}
    .copy {{ color: var(--cf-muted); font-size: clamp(1.05rem, 2.5vw, 1.3rem);
            margin: 0 auto 2.5rem; max-width: 40rem; }}
    .actions {{ display: grid; grid-template-columns: 1fr 1fr; gap: 2.5rem; }}
    .button {{ display: flex; align-items: center; justify-content: center;
              min-height: 3.2rem; border: 2px solid var(--cf-blue);
              border-radius: var(--cf-radius-sm); font-size: 1.05rem; font-weight: 700;
              text-decoration: none; transition: transform 150ms ease, background-color 150ms ease; }}
    .button:hover {{ transform: translateY(-2px); }}
    .primary {{ background: var(--cf-blue); color: #fff; }}
    .primary:hover {{ background: var(--cf-blue-dark); border-color: var(--cf-blue-dark); }}
    .secondary {{ background: var(--cf-surface); color: var(--cf-blue); }}
    footer {{ width: 100%; max-width: 900px; padding: 1.25rem 1.5rem 2rem;
             margin-top: 3rem; border-top: 1px solid var(--cf-line);
             color: var(--cf-muted); font-size: 0.9rem; text-align: center; }}
    footer address {{ font-style: normal; }}
    footer strong {{ color: var(--cf-ink); }}
    @media (max-width: 600px) {{ .actions {{ grid-template-columns: 1fr; gap: 1rem; }} }}
  </style>
</head>
<body>
<main>
  <div class="kicker">Social, made simpler</div>
  <div class="logo" role="img" aria-label="Connfas">{LOGO_SVG}</div>
  <h1 hidden>Connfas</h1>
  <p class="copy">Turn your ideas into thoughtful posts and share them with the people
  who matter. {OPERATOR} drafts posts with AI and publishes them to the social media accounts
  you manage, once you review and approve each one.</p>
  <div class="actions">
    <a class="button primary" href="{sign_in}">Sign in</a>
    <a class="button secondary" href="{sign_up}">Sign up</a>
  </div>
</main>
<footer>
  <strong>{OPERATOR}</strong>
  <address>{html.escape(BUSINESS_ADDRESS)}</address>
  <div>{_CONTACT_LINK} &middot; <a href="tel:+91{CONTACT_PHONE}">{CONTACT_PHONE}</a></div>
  <div>{_FOOTER_LINKS}</div>
</footer>
</body>
</html>"""

_PRIVACY_POLICY = f"""
<p>{OPERATOR} ("we") runs the Connfas application at
<a href="{BUSINESS['website']}">{BUSINESS['website']}</a>, which helps you draft posts
and publish them to your social media accounts, such as Facebook Pages today and other platforms we add in future. This policy explains what we collect,
why, who receives it and how to have it deleted.</p>

<h2>Who we are</h2>
<p>The data controller is {OPERATOR}, {html.escape(BUSINESS_ADDRESS)}. Contact:
{_CONTACT_LINK}, phone {CONTACT_PHONE}.</p>

<h2>Information we collect</h2>
<ul>
  <li><strong>Account details:</strong> first and last name, email address, phone
      number, whether the phone number was verified, and your trial dates.</li>
  <li><strong>Password:</strong> stored only as a salted hash, never as plain text.</li>
  <li><strong>Location:</strong> the latitude and longitude your browser provides,
      with your permission, when you sign up.</li>
  <li><strong>Verification codes:</strong> one-time codes are stored as hashes and
      expire after 10 minutes. Details from an unfinished signup are held
      temporarily and removed after they expire.</li>
  <li><strong>Posts:</strong> the drafts created for you, their publishing status,
      the platform post ID and any publishing error.</li>
  <li><strong>Sign-in and technical data:</strong> a hashed sign-in token that
      lasts up to 12 hours, and server logs kept by our hosting providers, such as
      IP address, time and pages requested.</li>
</ul>

<h2>Information from social media platforms</h2>
<p>When you connect a social media account, we receive only the data needed to publish for you. For Facebook, we request the
<code>pages_show_list</code>, <code>pages_read_engagement</code> and
<code>pages_manage_posts</code> permissions and store:</p>
<ul>
  <li>the Facebook user ID issued to our application;</li>
  <li>access tokens for your account and for the Pages you share, stored
      encrypted;</li>
  <li>the ID and name of each Page you share.</li>
</ul>
<p>We do not receive your Facebook password, and we do not collect your friends
list or messages.</p>
<p><strong>How we use social media data.</strong> We use account and Page data only to show you
your Pages and to publish the posts you create and approve. We do not sell it,
share it with data brokers, use it for advertising, or use it to build profiles.
We comply with the Meta Platform Terms and Developer Policies. You can revoke our
access at any time in Facebook under Business integrations, and ask us to delete
what we stored (see <a href="/data-deletion">Data Deletion</a>).</p>

<h2>How we use information</h2>
<p>We use it to create and secure your account, verify your email or phone,
show your connected social media accounts and Pages, create post drafts, publish a post when you choose to
publish it, manage your trial and fix problems. We do not sell your personal
information or use social media data for advertising.</p>

<h2>Who receives information</h2>
<ul>
  <li><strong>Social media platforms you connect (currently Meta/Facebook):</strong> to connect your account, list your accounts or Pages
      and publish your posts.</li>
  <li><strong>Our email delivery provider (such as Brevo):</strong> your email
      address and verification code.</li>
  <li><strong>Twilio:</strong> your phone number and code, only if you choose SMS
      verification.</li>
  <li><strong>DuckDuckGo:</strong> the post topic you enter, as a web search.</li>
  <li><strong>Groq:</strong> the post topic and search results, to write the draft
      using an AI model.</li>
  <li><strong>LangSmith (LangChain):</strong> may record topics and drafts so we
      can monitor how drafts are generated.</li>
  <li><strong>Hosting providers (such as Render):</strong> they store and process
      data needed to run the application.</li>
  <li><strong>Streamlit:</strong> the framework behind our web interface may
      collect anonymous usage statistics.</li>
</ul>
<p>We may also disclose information when the law requires it. These providers may
process data outside your country and apply their own privacy policies. Please
do not include personal or confidential information in post topics.</p>

<h2>How long we keep information</h2>
<p>We keep your account, social media connections and drafts until you ask us to
delete them. A Page you stop sharing is removed the next time we refresh your
Pages. Removing our application inside a social media platform ends our access but does not by
itself delete what we already stored. See
<a href="/data-deletion">Data Deletion</a>.</p>

<h2>Security</h2>
<p>Social media access tokens are encrypted and passwords are hashed. No system is
completely secure. While you are signed in, the application's web address
contains your sign-in token, so do not share it or include it in screenshots.</p>

<h2>Your rights</h2>
<p>You can ask to see, correct or delete your personal information by emailing
{_CONTACT_LINK} or call {CONTACT_PHONE}. We respond within {DELETION_DAYS} days.</p>

<h2>Children</h2>
<p>Connfas is not intended for anyone under 18.</p>

<h2>Changes</h2>
<p>We will post changes on this page and update the date above.</p>
"""


_DATA_DELETION = f"""
<h2>Delete your Connfas data</h2>
<ol>
  <li>Email {_CONTACT_LINK} (or call {CONTACT_PHONE}) from the address registered with Connfas, with the
      subject <strong>Delete my data</strong>.</li>
  <li>We may ask you to confirm that the account is yours.</li>
  <li>Within {DELETION_DAYS} days we delete your account details, social media
      connection and tokens, Page details and post drafts, and confirm by email.</li>
</ol>
<p>Copies in server logs or backups may remain for a limited time. Posts already
published to a social media platform stay there; delete them on that platform.</p>

<h2>Remove Connfas's access on social media platforms</h2>
<ol>
  <li>In Facebook, open <strong>Settings &amp; privacy</strong>, then
      <strong>Settings</strong>.</li>
  <li>Open <strong>Business integrations</strong> (or <strong>Apps and
      websites</strong>).</li>
  <li>Select the Connfas application, which may be listed as "social media post
      agent", and choose <strong>Remove</strong>.</li>
</ol>
<p>This stops our access. To delete the data we already stored, also send the
email described above.</p>
"""


_TERMS = f"""
<p>These terms apply when you use the Connfas application run by {OPERATOR}
("we"). By creating an account you agree to them.</p>

<h2>Your account</h2>
<p>You must be at least 18, give accurate details and keep your password and
sign-in links private. You are responsible for activity on your account.</p>

<h2>Social media accounts and your content</h2>
<p>Connect only accounts and Pages you are authorised to manage, and follow
the terms and policies of each platform (for Facebook, Meta's). Drafts are generated by AI and may be wrong or
unsuitable. Review each draft before publishing it. You are responsible for what
you publish.</p>

<h2>Acceptable use</h2>
<p>Do not use Connfas to publish unlawful, misleading, hateful or infringing
content, to send spam, or to interfere with the service or other users.</p>

<h2>Free trial</h2>
<p>New accounts receive a one-month free trial. We will tell you about any charges
before they apply.</p>

<h2>Suspension and closing your account</h2>
<p>We may suspend accounts that break these terms. You can close your account at
any time; see <a href="/data-deletion">Data Deletion</a>.</p>

<h2>Disclaimer and liability</h2>
<p>Connfas is provided "as is". We do not guarantee that it, or any social media platform, will
always be available or error free. To the extent the law allows, we are not
liable for indirect or consequential losses from using the service.</p>

<h2>Changes and contact</h2>
<p>We will post changes on this page and update the date above. Questions:
{_CONTACT_LINK}.</p>
"""


@router.get("/privacy-policy")
async def privacy_policy():
    return _page("Privacy Policy", _PRIVACY_POLICY)


@router.get("/terms")
async def terms_of_service():
    return _page("Terms of Service", _TERMS)


@router.get("/data-deletion")
async def data_deletion():
    return _page("Data Deletion", _DATA_DELETION)
