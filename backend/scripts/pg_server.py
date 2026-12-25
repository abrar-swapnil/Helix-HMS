"""Start the embedded PostgreSQL server (from pgserver) in the background and keep it alive."""
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "venv", "Lib", "site-packages"))
os.environ.setdefault("PYTHONPATH", r"C:\Users\User\AppData\Local\Temp\pgserver")

from pgserver import get_server  # noqa: E402

data = os.environ.get("HELIX_PGDATA", os.path.join(os.path.expanduser("~"), ".helix_pgdata"))
srv = get_server(data)
print(srv.get_uri(), flush=True)
while True:
    time.sleep(3600)