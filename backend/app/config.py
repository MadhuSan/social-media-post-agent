from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    META_APP_ID: str
    META_APP_SECRET: str
    META_REDIRECT_URI: str
    META_API_VERSION: str = "v26.0"
    FRONTEND_URL: str = "http://localhost:8501"
    DATABASE_URL: str
    TOKEN_ENCRYPTION_KEY: str
    RESEND_API_KEY: str | None = None
    EMAIL_FROM_ADDRESS: str | None = None
    SMTP_HOST: str | None = None
    SMTP_PORT: int = 587
    SMTP_USERNAME: str | None = None
    SMTP_PASSWORD: str | None = None
    SMTP_FROM_EMAIL: str | None = None
    SMTP_USE_SSL: bool = False
    BREVO_API_KEY: str | None = None
    TWILIO_ACCOUNT_SID: str | None = None
    TWILIO_AUTH_TOKEN: str | None = None
    TWILIO_FROM_PHONE: str | None = None

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        case_sensitive=True,
        extra="ignore",
    )


settings = Settings()