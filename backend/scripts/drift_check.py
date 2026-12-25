import os

os.environ["DATABASE_URL"] = os.environ.get("HELIX_PG_URL", "postgresql+psycopg://postgres:@127.0.0.1:52544/postgres")
os.environ.setdefault("APP_ENV", "development")

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

cfg = Config("alembic.ini")
cfg.set_main_option("script_location", "migrations")
e = create_engine(os.environ["DATABASE_URL"])
with e.begin() as c:
    c.execute(text("drop table if exists alembic_version"))
    for t in ("medical_documents", "appointments", "otp_challenges", "patients", "rooms", "doctors", "users"):
        c.execute(text(f"drop table if exists {t} cascade"))
command.upgrade(cfg, "head")
command.revision(cfg, autogenerate=True, message="_drift_check")
print("AUTOGEN DONE")