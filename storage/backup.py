
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SOURCE_DB = Path("/app/data/telecomops.db")
BACKUP_DIR = Path("/backup")


def create_backup():
    """Create and verify a SQLite database backup."""

    if not SOURCE_DB.is_file():
        raise FileNotFoundError(
            f"Database not found: {SOURCE_DB}"
        )

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now(timezone.utc).strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    backup_file = BACKUP_DIR / f"telecomops_{timestamp}.db"

    try:
        source_uri = SOURCE_DB.resolve().as_uri() + "?mode=ro"

        with sqlite3.connect(
            source_uri,
            uri=True,
            timeout=10
        ) as source:

            with sqlite3.connect(backup_file) as destination:
                source.backup(destination)

        with sqlite3.connect(backup_file) as check:
            integrity = check.execute(
                "PRAGMA integrity_check"
            ).fetchone()[0]

        if integrity != "ok":
            raise RuntimeError(
                f"Backup integrity check failed: {integrity}"
            )

        print("BACKUP SUCCESSFUL")
        print("Backup file:", backup_file)
        print("Integrity:", integrity)

    except Exception:
        backup_file.unlink(missing_ok=True)
        raise


if __name__ == "__main__":
    create_backup()
