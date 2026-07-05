from collections.abc import Generator
from urllib.parse import unquote, urlparse

from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings


class Base(DeclarativeBase):
    pass


def _build_database_url() -> URL:
    if not settings.DATABASE_URL:
        raise RuntimeError(
            "DATABASE_URL is not set. Add the Session pooler URI from "
            "Supabase → Project Settings → Database → Connection string."
        )
    parsed = urlparse(settings.DATABASE_URL)
    return URL.create(
        drivername="postgresql",
        username=parsed.username,
        password=unquote(parsed.password or ""),
        host=parsed.hostname,
        port=parsed.port,
        database=(parsed.path or "/postgres").lstrip("/"),
        query=dict(p.split("=", 1) for p in (parsed.query or "").split("&") if "=" in p)
        or None,
    )


engine = create_engine(
    _build_database_url(),
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()