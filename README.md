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

The Sign in flow requests and verifies an email one-time code through the FastAPI
backend. OTP delivery currently uses Brevo's HTTPS API. Create a Brevo API key,
verify a sender address or domain, and configure the backend environment:

```dotenv
BREVO_API_KEY=xkeysib_your_api_key
EMAIL_FROM_ADDRESS="no-reply@example.com"
```

`EMAIL_FROM_ADDRESS` must use a verified Brevo sender address or domain. Brevo
quotas and pricing may vary, so check the current limits in your Brevo account.
For Render, add `BREVO_API_KEY` and `EMAIL_FROM_ADDRESS` to the FastAPI service's
environment variables. For local development, put them in the repository `.env`
file.

If Brevo is not configured, the backend can use SMTP instead. Configure
`SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM_EMAIL`, and, when required, `SMTP_USERNAME`
and `SMTP_PASSWORD`. Set `SMTP_USE_SSL=true` for SMTP over SSL; otherwise the
backend uses STARTTLS.

The database is PostgreSQL hosted by Neon and served through the Render backend.
Add Neon's PostgreSQL connection string to the FastAPI service as `DATABASE_URL`.
Neon normally provides a `postgresql://...` or `postgresql+asyncpg://...` connection
string; copy it directly from Neon and set it as a secret in Render.

### Sign-up trials and billing

New users sign up with an email address, verify it with the emailed one-time code,
and select a billing region. New accounts receive a 30-day trial. After the trial,
the app requires a paid subscription to generate or publish content:
Accounts that existed before this billing migration keep their current access.

| Billing region | Monthly price | Provider |
| --- | ---: | --- |
| APAC | ₹1,500 | Razorpay |
| US | $500 | Stripe |
| EMEA | €500 | Stripe |

Set up the matching monthly plans in each payment provider before enabling
checkout. Add these secrets/IDs to the Render FastAPI service environment (and
to the local backend `.env` for development):

```dotenv
RAZORPAY_KEY_ID=...
RAZORPAY_KEY_SECRET=...
RAZORPAY_PLAN_ID=...
RAZORPAY_WEBHOOK_SECRET=...

STRIPE_SECRET_KEY=...
STRIPE_PRICE_USD_ID=...
STRIPE_PRICE_EUR_ID=...
STRIPE_WEBHOOK_SECRET=...
```

Configure the provider webhooks to call
`https://<your-render-backend>/billing/webhooks/razorpay` and
`https://<your-render-backend>/billing/webhooks/stripe`, respectively, and
subscribe to subscription activation/charge/cancellation events for Razorpay
and checkout completion, subscription updates/deletion, and invoice paid/failed
events for Stripe. The webhook secrets must match the signing secrets configured
at each provider. Razorpay's plan and Stripe's price IDs must correspond to the
monthly amounts in the table.

Apply the database migration before starting the backend. Alembic reads
`DATABASE_URL` from the environment or `.env` and converts PostgreSQL URLs to the
synchronous `psycopg` driver; the API uses its configured asynchronous database
driver:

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

The OTP API is available at `POST /auth/email/send-otp` and
`POST /auth/email/verify-otp`. Codes expire after 10 minutes, are single-use,
and have a resend cooldown and failed-attempt limit. The verification endpoint
creates new accounts and starts a server-side session for both sign-up and sign-in.
The billing API exposes `POST /billing/status` and `POST /billing/checkout`.
Configure Meta's OAuth redirect URI to match `META_REDIRECT_URI`, and set
`FRONTEND_URL` to the Streamlit URL so the OAuth callback can return to the UI.
Instagram, X, LinkedIn, and Pinterest are displayed as coming soon.

### Staying signed in across the Facebook redirect

Connecting Facebook is a full-page redirect to Meta and back, which starts a new
Streamlit session. Connfas therefore keeps the sign-in server-side (`app_sessions`
table, 12 hour lifetime) and carries an opaque token in the UI URL as `?sid=...`.
The Meta OAuth `state` is stored in the `oauth_states` table, so a backend reload
cannot break an in-flight login. Run `uv run alembic upgrade head` after pulling
these changes. If Facebook is cancelled or fails, the user returns to the
workspace (still signed in) with a message instead of the sign-in page.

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
