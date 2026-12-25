import os
import sys

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://postgres:@127.0.0.1:54402/postgres")
os.environ.setdefault("APP_ENV", "development")

from alembic import command
from alembic.config import Config

cfg = Config("alembic.ini")
cfg.set_main_option("script_location", "migrations")
command.upgrade(cfg, "head")
command.current(cfg)
print("UPGRADE OK")