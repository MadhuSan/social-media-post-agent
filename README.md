# social-post-assistant

A Managed Deep Agent built with [`managed-deepagents`](https://github.com/langchain-ai/managed-deepagents-sdk).

## Content generation model

Content generation uses GroqCloud's OpenAI-compatible API with the
`openai/gpt-oss-20b` model. Create an API key at
<https://console.groq.com/keys> and set `GROQ_API_KEY` in the repository `.env`
file for local development or in the backend hosting provider's secret settings
for deployment. GroqCloud has a free plan with rate limits; check the current
limits in your GroqCloud account.

## Connfas landing page

The initial Streamlit landing-page UI uses the Connfas network image as its background.
Run it locally with:

```bash
uv run streamlit run streamlit_app.py
```

The sign-in and signup flows send email one-time codes through the FastAPI
backend. Configure email delivery with a Brevo API key and sender address, or
with the SMTP settings supported in `backend/app/config.py`:

```dotenv
BREVO_API_KEY=your_brevo_api_key
EMAIL_FROM_ADDRESS=no-reply@mail.example.com
```

`EMAIL_FROM_ADDRESS` must be authorized by your email provider. Email
verification is required for signup. Phone verification is optional; configure
Twilio Programmable Messaging only if you want to enable the SMS verification
choice:

```dotenv
TWILIO_ACCOUNT_SID=AC...
TWILIO_AUTH_TOKEN=...
TWILIO_FROM_PHONE=+15551234567
```

Do not commit provider credentials. For Render, add these variables to the
FastAPI service's environment; for local development, put them in `.env`.
Browser location is requested through the browser's geolocation permission and
requires HTTPS outside localhost.

Apply the database migration before starting the backend. Alembic reads
`DATABASE_URL` from the environment or `.env` and
converts PostgreSQL URLs to the synchronous `psycopg` driver; the API uses its
configured asynchronous database driver:

```bash
uv run alembic upgrade head
```

The Streamlit UI calls `http://localhost:8000` by default. If the backend runs at a
different URL, set `CONNFAS_API_URL` in the Streamlit process environment.
For local development, run the backend and UI in separate terminals:

```bash
uv run uvicorn backend.app.main:app --reload --port 8000
uv run streamlit run streamlit_app.py
```

Signup collects a name, email, E.164 phone number, and browser location. Email OTP
verification is required; phone OTP verification can be skipped. After email
verification, users create a password. New accounts receive a one-calendar-month
trial and are signed in automatically. Passwords are stored as scrypt hashes.
Existing accounts can sign in with their password or the existing email OTP flow.
Apply `uv run alembic upgrade head` to add signup and trial fields before
deploying.

After sign-in, the UI displays a platform-selection home page. For an existing
Connfas user, selecting Facebook starts Meta OAuth, loads the user's Facebook
Pages, generates a post draft from a topic, and publishes the reviewed draft to
the selected Page. Connecting exchanges Meta's token for a long-lived one and
saves the Pages to `facebook_pages`; if Meta cannot be reached later, the saved
Pages are shown. Configure Meta's OAuth redirect URI to match
`META_REDIRECT_URI`, and set `FRONTEND_URL` to the Streamlit URL so the OAuth
callback can return to the UI. Instagram, X, LinkedIn, and Pinterest are displayed
as coming soon.

### Staying signed in across the Facebook redirect

Connecting Facebook is a full-page redirect to Meta and back, which starts a new
Streamlit session. Connfas therefore keeps the sign-in server-side (`app_sessions`
table, 12 hour lifetime) and carries an opaque token in the UI URL as `?sid=...`.
The Meta OAuth `state` is stored in the `oauth_states` table, so a backend reload
cannot break an in-flight login. Run `uv run alembic upgrade head` after pulling
these changes. If Facebook is cancelled or fails, the user returns to the
workspace (still signed in) with a message instead of the sign-in page.

### API authentication

The Facebook connect, social account, Facebook Page and content draft endpoints
require the session token returned by sign-in or signup, sent as
`Authorization: Bearer <token>`. A user can only access their own data.

### Legal pages and deletion requests

The backend serves `/privacy-policy`, `/terms` and `/data-deletion` from
`backend/app/routes/legal.py`. Use these URLs in the Meta app settings, and
update the policy when the data collected or the services used change.

To fulfil a deletion request, confirm the sender owns the account, then run:

```sql
DELETE FROM users WHERE lower(email) = 'person@example.com';
DELETE FROM email_otps WHERE email = 'person@example.com';
DELETE FROM pending_signups WHERE email = 'person@example.com';
```

Deleting the user also removes their social accounts, Pages, drafts and sessions.

### Tests

```bash
uv run python -m unittest discover -s tests
```

The user flow tests are skipped unless `TEST_DATABASE_URL` points to a PostgreSQL
database migrated with `alembic upgrade head`. They write rows, so use a
throwaway database. Email and Meta calls are faked.

## Project structure

```text
social-post-assistant/
  agent.py             # define_deep_agent(...) — required `name` is the deploy id
  instructions.md      # always-loaded system prompt
  pyproject.toml       # project dependencies
  .env                 # API keys (LangSmith + model providers); never commit
  identity.py          # managed authentication
  sandbox/__init__.py  # managed LangSmith sandbox (delete `sandbox/` to opt out)
  tools/               # optional custom tools
  middleware/          # optional middleware
  skills/              # optional skills synced to Context Hub
  connectors/          # optional MCP server declaration
```

## Install

```bash
uv sync
```

## Evaluate

Managed Deep Agent evals are Harbor evals. Author full Harbor tasks directly under
`evals/tasks/<task>/`. To start from a minimal task, run:

```bash
mda evals init my-task
```

This creates the optional scaffold `evals/scaffold/my-task/` with an `instruction.md` and a language
verifier. Run the same command with another name to add more scaffolds. At compile
time MDA copies selected scaffolds to `evals/tasks/` and preserves
every other task. Compile the managed agent, then run Harbor yourself:

```bash
mda evals compile ./social-post-assistant                  # all tasks
mda evals compile ./social-post-assistant --task my-task   # only my-task
# follow the printed `harbor run` command
```

## Develop

Edit `agent.py` to configure your model, tools, and middleware, and edit
`instructions.md` to shape the system prompt.

Run the compiled app on the local LangGraph dev server:

```bash
mda dev
```

For Python projects, `mda dev` requires `uv` on `PATH`, but it resolves the local LangGraph dev server automatically; you do not need to install a global `langgraph` command.

## Identity

`identity.py` enables managed authentication: threads are owned
per caller. Set `auth` to one or more `auth.*` entries if browsers call
the deployment directly. Durable memory is declared separately.

## Memory

This project declares no memory, so nothing is kept between runs. Add
`memory.py` exporting `defineMemory({ scope: "agent" })` (or
`define_memory(scope="agent")`) to mount one deployment-shared tree at
`/memories/agent/`.

## Sandbox

`sandbox/__init__.py` declares a managed LangSmith sandbox. MDA only enables the
sandbox when this declaration is present — remove the `sandbox/` directory to
opt out (for example for chat-only agents). If `sandbox/setup.sh` exists, MDA
embeds it and runs it once when the sandbox is first provisioned.

## Optional Runtime Pieces

Add `connectors/mcp.py` to attach MCP servers. The file must export a named
`connector` declaration.

## Deploy

Compile and deploy the project to LangSmith:

```bash
mda deploy
```

This copies your files verbatim, generates a managed entry module, and writes a
deployable build (including `langgraph.json`) to `.mda/build`. The CLI uploads
that build to LangSmith to run your agent on the managed runtime.

Common options:

```bash
mda deploy --name social-post-assistant-dev --deployment-type dev
mda deploy --workspace-id "$LANGSMITH_WORKSPACE_ID"
mda deploy --no-wait
```

Deploy prints both the Agent Server URL to call and the LangSmith dashboard URL
to inspect.

## Logs

Read the deployed agent's server logs:

```bash
mda logs
mda logs --lines 200 --level error
```

In a terminal this streams new output until you press Ctrl-C. When the output is
piped or redirected it prints the most recent lines (1000 by default) and exits.

## Delete

Remove the deployment and the LangSmith resources it created:

```bash
mda delete
```

This deletes the deployment, the tracing project created alongside it, the
Context Hub repo holding this agent's context and memory, and the managed
sandboxes this agent created. It asks first; pass `--yes` to skip the prompt.
Agent memory and thread history are not recoverable afterwards.

## Environment

`mda deploy` loads `.env`, uses `LANGSMITH_API_KEY` for LangSmith, and forwards
model provider keys such as `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` as deployment
secrets. Provider keys must be in `.env` or configured as LangSmith workspace
secrets — a value exported in your shell is not read. Set
`LANGSMITH_WORKSPACE_ID` or pass `--workspace-id` if your LangSmith API key
requires a workspace selection.
