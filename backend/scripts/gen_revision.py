"""Generate a new Alembic revision by diffing models.py against a throwaway SQLite database."""
import os
import sys
import tempfile

_tmp_db = os.path.join(tempfile.gettempdir(), "helix_autogen_check.sqlite")
if os.path.exists(_tmp_db):
    os.remove(_tmp_db)
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_tmp_db.replace(os.sep, '/')}")
os.environ.setdefault("APP_ENV", "development")

from alembic import command
from alembic.config import Config

sys.path.insert(0, os.getcwd())
cfg = Config("alembic.ini")
cfg.set_main_option("script_location", "migrations")
command.revision(cfg, autogenerate=True, message="initial schema")
if os.path.exists(_tmp_db):
    os.remove(_tmp_db)
print("OK")
