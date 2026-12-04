
import json
import os
import sqlite3
import sys

from datetime import datetime, timezone
from pathlib import Path

from monitoring.heartbeat import HEARTBEAT_PATH


MAX_AGE_SECONDS = int(
    os.getenv("TELECOM_HEARTBEAT_MAX_AGE", "60")
)

DB_PATH = Path(
    os.getenv(
        "TELECOM_DB_PATH",
        "/app/data/telecomops.db"
    )
)


def check_health():
    """Check recent worker progress and SQLite availability."""

    if not HEARTBEAT_PATH.is_file():
        raise RuntimeError("Heartbeat file missing")

    with HEARTBEAT_PATH.open(
        "r",
        encoding="utf-8"
    ) as file:
        heartbeat = json.load(file)

    last_cycle = datetime.fromisoformat(
        heartbeat["last_cycle_utc"]
    )

    if last_cycle.tzinfo is None:
        raise RuntimeError("Heartbeat has no timezone")

    age = (
        datetime.now(timezone.utc) -
        last_cycle.astimezone(timezone.utc)
    ).total_seconds()

    if age < -5:
        raise RuntimeError("Heartbeat timestamp is in the future")

    if age > MAX_AGE_SECONDS:
        raise RuntimeError(
            f"Worker heartbeat stale: {age:.1f} seconds"
        )

    if not DB_PATH.is_file():
        raise RuntimeError("SQLite database missing")

    # Read-only connection: do not create or modify the database.
    db_uri = DB_PATH.resolve().as_uri() + "?mode=ro"

    with sqlite3.connect(
        db_uri,
        uri=True,
        timeout=3
    ) as conn:

        conn.execute("SELECT 1").fetchone()

        # Confirm the expected application table is readable.
        conn.execute(
            "SELECT COUNT(*) FROM alarms"
        ).fetchone()

    print(
        f"HEALTHY: heartbeat_age={age:.1f}s "
        f"last_result={heartbeat['last_result']}"
    )


if __name__ == "__main__":
    try:
        check_health()
    except Exception as error:
        print(
            f"UNHEALTHY: {error}",
            file=sys.stderr
        )
        raise SystemExit(1)
