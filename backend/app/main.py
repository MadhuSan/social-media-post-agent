from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from .config import settings
from .routes.email_auth import router as email_auth_router
from .routes.meta_auth import router as meta_auth_router
from .routes.content_drafts import router as content_drafts_router
from .routes.legal import landing_page, router as legal_router
from .routes.sessions import router as sessions_router
from .routes.signup import router as signup_router
from .routes.social_accounts import router as social_accounts_router
from .routes.users import router as users_router


app = FastAPI(
    title="Social Media Agent API",
    version="1.0.0"
)


app.include_router(meta_auth_router)
app.include_router(email_auth_router)
app.include_router(sessions_router)
app.include_router(signup_router)
app.include_router(content_drafts_router)
app.include_router(social_accounts_router)
app.include_router(users_router)
app.include_router(legal_router)


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def root():
    return landing_page(settings.FRONTEND_URL)


@app.get("/health")
async def health_check():
    return {
        "status": "healthy"
    }

