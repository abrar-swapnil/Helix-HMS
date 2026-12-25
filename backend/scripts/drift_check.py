"""Schema drift guard: fail if the checked-in Alembic migrations don't match app/models.py.

Read-only and safe to run against any Postgres database that already has the migrations applied:
  1. CI (or you) applies `alembic upgrade head` to a throwaway Postgres database.
  2. This script compares Base.metadata (models.py) with that live schema using Alembic's
     autogenerate diff API, prints every difference, and exits 1 if there is any drift.

Connection URL: DATABASE_URL (what CI exports) -> HELIX_PG_URL -> local default.
"""
import os
import sys

# Run as `python scripts/drift_check.py` from backend/: Python puts scripts/ (not the
# backend root) on sys.path, so add the backend root to import the `app` package.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

url = (os.environ.get("DATABASE_URL") or os.environ.get("HELIX_PG_URL")
       or "postgresql+psycopg://postgres:@127.0.0.1:52544/postgres")
# app.config / app.database are imported below, so point them at the same database first.
os.environ["DATABASE_URL"] = url
os.environ.setdefault("APP_ENV", "development")

from alembic.autogenerate import compare_metadata  # noqa: E402
from alembic.migration import MigrationContext  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402

import app.models  # noqa: E402,F401  (registers every table on Base.metadata)
from app.database import Base  # noqa: E402

engine = create_engine(url, pool_pre_ping=True)
with engine.connect() as conn:
    context = MigrationContext.configure(
        conn, opts={"compare_type": True, "compare_server_default": True}
    )
    diffs = compare_metadata(context, Base.metadata)

if diffs:
    print(f"SCHEMA DRIFT: {len(diffs)} difference(s) between models.py and the Alembic migrations:")
    for diff in diffs:
        print("  -", diff)
    print("Fix: update migrations (or models.py) so `alembic upgrade head` matches the models.")
    sys.exit(1)

print("SCHEMA OK: Alembic migrations match models.py")
