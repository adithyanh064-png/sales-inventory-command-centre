"""Database engine management with Neon scale-to-zero resilience."""

from __future__ import annotations

import logging
import time
from collections.abc import Generator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings

logger = logging.getLogger(__name__)

_engine: Engine | None = None
_engine_url: str | None = None


class DatabaseUnavailableError(RuntimeError):
    """Raised when the PostgreSQL database is unconfigured or unreachable."""


def get_engine() -> Engine:
    """Return a cached SQLAlchemy engine configured for psycopg 3 and Neon."""
    global _engine, _engine_url
    url = get_settings().database_url
    if not url:
        raise DatabaseUnavailableError(
            "DATABASE_URL is not configured. Set DATABASE_URL in your environment or .env file."
        )

    if _engine is None or _engine_url != url:
        _engine = create_engine(
            url,
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=5,
            pool_recycle=300,
        )
        _engine_url = url
    return _engine


def reset_engine() -> None:
    """Dispose the cached engine (useful in tests when DATABASE_URL changes)."""
    global _engine, _engine_url
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _engine_url = None


@contextmanager
def get_session() -> Generator[Session, None, None]:
    """Yield a SQLAlchemy session, retrying once on initial connection failure for Neon wake-up."""
    engine = get_engine()
    last_error: Exception | None = None
    for attempt in range(2):
        session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
        session = session_factory()
        try:
            session.execute(text("SELECT 1"))
            break
        except OperationalError as exc:
            session.close()
            last_error = exc
            logger.warning("Database connection attempt %d failed: %s", attempt + 1, exc)
            if attempt == 0:
                time.sleep(1.5)
        except SQLAlchemyError as exc:
            session.close()
            raise DatabaseUnavailableError("Could not connect to PostgreSQL.") from exc
    else:
        raise DatabaseUnavailableError(
            "Database is unreachable right now. If using Neon, it may still be waking up."
        ) from last_error

    try:
        yield session
    finally:
        session.close()
