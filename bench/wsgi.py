"""Gunicorn WSGI entrypoint for benchmarking JobBoard-Placement-Portal.

Uses the isolated benchmark SQLite database (bench/bench.db by default) and
disables login rate limiting for benchmark setup only, without modifying
application logic.
"""

import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from app import create_app  # noqa: E402

BENCH_DB = Path(os.environ.get("BENCH_DB_PATH", Path(__file__).resolve().parent / "bench.db")).resolve()

app, _ = create_app(
    {
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{BENCH_DB}",
        "SECRET_KEY": os.environ.get("SECRET_KEY", "bench-only-secret-key"),
        "ADMIN_PASSWORD": os.environ.get("ADMIN_PASSWORD", "bench-admin-password"),
        "RATELIMIT_ENABLED": False,
    }
)
