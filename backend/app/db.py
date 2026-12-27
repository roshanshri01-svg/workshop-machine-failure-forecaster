"""SQLAlchemy database engine and session management.

Supports SQLite for local development (with foreign keys enforced on every
connection) and PostgreSQL for production via DATABASE_URL.
"""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import Config


class Base(DeclarativeBase):
    """Declarative base shared by all relational ORM models."""


def _is_sqlite(url: str) -> bool:
    return url.startswith("sqlite:")


def create_db_engine(database_url: str | None = None) -> Engine:
    """Create a configured SQLAlchemy engine with FK enforcement for SQLite."""
    url = database_url or Config.SQLALCHEMY_DATABASE_URI

    if _is_sqlite(url) and ":memory:" not in url:
        raw_path = url.removeprefix("sqlite:///")
        if raw_path:
            Path(raw_path).parent.mkdir(parents=True, exist_ok=True)

    connect_args = {"check_same_thread": False} if _is_sqlite(url) else {}
    engine = create_engine(url, echo=False, future=True, pool_pre_ping=not _is_sqlite(url), connect_args=connect_args)

    if _is_sqlite(url):
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragmas(dbapi_conn, _connection_record) -> None:
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.close()

    return engine


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False, future=True)


@contextmanager
def session_scope(session_factory: sessionmaker[Session]) -> Generator[Session, None, None]:
    """Provide a transactional scope around a series of database operations."""
    session = session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
