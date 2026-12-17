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
    STRIPE_SECRET_KEY: str | None = None
    STRIPE_PRICE_USD_ID: str | None = None
    STRIPE_PRICE_EUR_ID: str | None = None
    STRIPE_WEBHOOK_SECRET: str | None = None
    RAZORPAY_KEY_ID: str | None = None
    RAZORPAY_KEY_SECRET: str | None = None
    RAZORPAY_PLAN_ID: str | None = None
    RAZORPAY_WEBHOOK_SECRET: str | None = None

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        case_sensitive=True,
        extra="ignore",
    )


settings = Settings()