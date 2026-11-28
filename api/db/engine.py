"""
Database engine configuration.
Supports PostgreSQL (Neon, Supabase, self-hosted) with NullPool for serverless,
falling back to local SQLite (./sqam_local.db) for zero-setup local execution and offline tests.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from sqlalchemy.pool import NullPool, StaticPool

logger = logging.getLogger("sqam_db")

Base = declarative_base()

_engine: Engine | None = None
_SessionFactory: sessionmaker[Session] | None = None
_initialized_url: str | None = None


def reset_engine() -> None:
    """Dispose cached engine and reset initialization state (useful for tests)."""
    global _engine, _SessionFactory, _initialized_url
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _SessionFactory = None
    _initialized_url = None


def normalize_database_url(url: str) -> str:
    """Normalize postgres:// and postgresql:// URLs to postgresql+psycopg://."""
    trimmed = url.strip()
    if trimmed.startswith("postgres://"):
        return "postgresql+psycopg://" + trimmed[len("postgres://"):]
    if trimmed.startswith("postgresql://") and not trimmed.startswith("postgresql+"):
        return "postgresql+psycopg://" + trimmed[len("postgresql://"):]
    return trimmed


def get_database_url() -> str:
    """Get database URL from environment or return default SQLite URL."""
    env_url = (
        os.getenv("DATABASE_URL")
        or os.getenv("POSTGRES_URL")
        or os.getenv("POSTGRES_PRISMA_URL")
        or os.getenv("POSTGRES_URL_NON_POOLING")
    )
    if env_url:
        return normalize_database_url(env_url)

    # SQLite local file path (use /tmp when running on read-only Vercel filesystem without DATABASE_URL)
    default_sqlite = "/tmp/sqam_local.db" if os.getenv("VERCEL") else "./sqam_local.db"
    db_path = Path(os.getenv("SQAM_DB_PATH", default_sqlite)).resolve()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{db_path}"


def create_db_engine(db_url: str | None = None, echo: bool = False) -> Engine:
    """Create a SQLAlchemy engine configured for the target database and environment."""
    url = normalize_database_url(db_url) if db_url else get_database_url()

    is_sqlite = url.startswith("sqlite")
    is_memory = ":memory:" in url or "mode=memory" in url

    if is_sqlite:
        connect_args = {"check_same_thread": False}
        if is_memory:
            return create_engine(
                url,
                connect_args=connect_args,
                poolclass=StaticPool,
                echo=echo,
            )
        return create_engine(
            url,
            connect_args=connect_args,
            echo=echo,
        )

    # PostgreSQL / Neon configuration
    # In Vercel serverless functions, NullPool prevents connection hoarding
    return create_engine(
        url,
        poolclass=NullPool,
        pool_pre_ping=True,
        echo=echo,
    )


def get_engine(db_url: str | None = None) -> Engine:
    """Get or create singleton engine."""
    global _engine
    if db_url is not None:
        return create_db_engine(db_url)
    if _engine is None:
        _engine = create_db_engine()
    return _engine


def get_session_factory(engine: Engine | None = None) -> sessionmaker[Session]:
    """Get or create sessionmaker."""
    global _SessionFactory
    eng = engine or get_engine()
    if _SessionFactory is None or engine is not None:
        factory = sessionmaker(bind=eng, autoflush=False, autocommit=False, expire_on_commit=False)
        if engine is None:
            _SessionFactory = factory
        return factory
    return _SessionFactory


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency for obtaining a database session."""
    eng = get_engine()
    if _initialized_url != str(eng.url):
        init_db(eng)
    factory = get_session_factory(eng)
    session = factory()
    try:
        yield session
    finally:
        session.close()


def init_db(engine: Engine | None = None) -> None:
    """Initialize database tables (idempotent)."""
    global _initialized_url
    eng = engine or get_engine()
    from api.db.models import SRSDocumentModel, RequirementModel  # noqa: F401
    Base.metadata.create_all(bind=eng)
    _initialized_url = str(eng.url)
    logger.info("Database tables initialized successfully on %s", eng.dialect.name)


def get_db_info(engine: Engine | None = None) -> dict:
    """Return runtime database status and dialect information for /api/health/db."""
    eng = engine or get_engine()
    dialect = eng.dialect.name

    # Mask password in URL for display
    url_str = str(eng.url)
    if eng.url.password:
        url_str = url_str.replace(eng.url.password, "******")

    connected = False
    error = None
    try:
        with eng.connect() as conn:
            conn.execute(text("SELECT 1"))
            connected = True
    except Exception as exc:
        error = str(exc)

    return {
        "status": "healthy" if connected else "degraded",
        "connected": connected,
        "dialect": dialect,
        "url": url_str,
        "pool": eng.pool.__class__.__name__,
        "error": error,
    }
