
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path


HEARTBEAT_PATH = Path(
    os.getenv(
        "TELECOM_HEARTBEAT_PATH",
        "/app/data/worker_heartbeat.json"
    )
)


def write_heartbeat(result_status):
    """Atomically record a completed monitoring cycle."""

    HEARTBEAT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    heartbeat = {
        "last_cycle_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "status": "RUNNING",
        "last_result": result_status,
    }

    # Write a temporary file, then replace the previous file.
    fd, temporary_path = tempfile.mkstemp(
        prefix=".heartbeat-",
        suffix=".tmp",
        dir=HEARTBEAT_PATH.parent,
    )

    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(heartbeat, file)
            file.flush()
            os.fsync(file.fileno())

        os.replace(temporary_path, HEARTBEAT_PATH)

    finally:
        if os.path.exists(temporary_path):
            os.unlink(temporary_path)
