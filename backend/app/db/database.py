from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError
from ..config import settings


def _async_database_url_and_args(database_url: str) -> tuple[URL, dict]:
    try:
        url = make_url(database_url.strip())
    except ArgumentError as error:
        raise ValueError(
            "DATABASE_URL must contain only a valid PostgreSQL connection URL. "
            "In Render, copy the database's Internal Database URL into the "
            "environment variable value without adding 'DATABASE_URL=' or quotes."
        ) from error

    if url.drivername not in {
        "postgres",
        "postgresql",
        "postgresql+asyncpg",
        "postgresql+psycopg",
        "postgresql+psycopg2",
    }:
        raise ValueError("DATABASE_URL must use PostgreSQL.")

    query = dict(url.query)
    connect_args = {}

    # Translate sslmode / ssl into asyncpg's expected connect_args format
    sslmode = query.pop("sslmode", None)
    ssl_param = query.pop("ssl", None)
    query.pop("channel_binding", None)  # Not supported by asyncpg

    if sslmode in {"require", "verify-ca", "verify-full"} or ssl_param in {"require", "true", "1"}:
        connect_args["ssl"] = "require"

    clean_url = url.set(drivername="postgresql+asyncpg", query=query)
    return clean_url, connect_args


async_url, connect_args = _async_database_url_and_args(settings.DATABASE_URL)

engine = create_async_engine(
    async_url,
    echo=False,
    connect_args=connect_args,
    pool_pre_ping=True,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session
