"""database.py - SQLAlchemy engine + session factory.

Supports PostgreSQL (Supabase or any Postgres server, via psycopg 3) and SQLite
(dev/test). MySQL is no longer the supported target; PyMySQL support can be
re-added by returning to the pool_recycle / SSL block for the mysql dialect.
"""
from __future__ import annotations

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings

_connect_args: dict = {}
_engine_kwargs: dict = {"pool_pre_ping": True}
if settings.is_sqlite:
    _connect_args = {"check_same_thread": False}
elif settings.is_postgres:
    # Postgres drops idle connections on the Supabase pooler / network; pool_pre_ping
    # (above) is the important part. Keep the pool small: the pooler already multiplexes.
    _engine_kwargs.update(pool_size=5, max_overflow=5, pool_recycle=1800, pool_timeout=30)
    # Supabase's transaction pooler (port 6543) hands out a different server connection per
    # transaction, so psycopg's server-side prepared statements break. Disable them: works
    # on the transaction pooler, the session pooler (5432) and a direct Postgres connection.
    _connect_args["prepare_threshold"] = None
    if settings.DB_SSL_CA:
        _connect_args["ssl"] = {"ca": settings.DB_SSL_CA}
    elif settings.DB_SSL:
        import ssl as _ssl
        _connect_args["ssl"] = _ssl.create_default_context()
else:  # MySQL (legacy path only)
    _engine_kwargs.update(pool_recycle=280, pool_size=10, max_overflow=10)
    if settings.DB_SSL_CA:
        _connect_args["ssl"] = {"ca": settings.DB_SSL_CA}
    elif settings.DB_SSL:
        import ssl as _ssl
        _connect_args["ssl"] = _ssl.create_default_context()

engine = create_engine(settings.DATABASE_URL, connect_args=_connect_args, **_engine_kwargs)

if settings.is_sqlite:
    @event.listens_for(engine, "connect")
    def _sqlite_fk(dbapi_conn, _):                       # enforce foreign keys on SQLite like MySQL does
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    """FastAPI dependency: one DB session per request, always closed."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
