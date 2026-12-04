
# automation/auto_enqueue.py

import argparse
import sqlite3

from contextlib import closing
from pathlib import Path


TRIGGER_NAME = "trg_incident_ai_enqueue"

TRIGGER_SQL = """
CREATE TRIGGER trg_incident_ai_enqueue
AFTER INSERT ON incidents
BEGIN
    INSERT INTO ai_analysis_queue (
        incident_id,
        status
    )
    VALUES (
        printf('INC-%06d', NEW.id),
        'PENDING'
    )
    ON CONFLICT(incident_id) DO NOTHING;
END;
"""


def install_trigger(db_path):
    # Convert the supplied path into a Path object.
    db_path = Path(db_path).resolve()

    # Protect against accidentally creating an empty DB.
    if not db_path.is_file():
        raise FileNotFoundError(
            f"Existing database not found: {db_path}"
        )

    # rw = open existing database for reading and writing.
    uri = db_path.as_uri() + "?mode=rw"

    with closing(
        sqlite3.connect(uri, uri=True, timeout=10)
    ) as db:

        # Start an explicit SQLite transaction.
        db.execute("BEGIN IMMEDIATE")

        try:
            # Check the required existing table columns.
            required_tables = {
                "incidents": {"id"},
                "ai_analysis_queue": {
                    "incident_id",
                    "status"
                }
            }

            for table, required in required_tables.items():
                columns = {
                    row[1]
                    for row in db.execute(
                        f"PRAGMA table_info({table})"
                    )
                }

                if not required.issubset(columns):
                    raise RuntimeError(
                        f"Unexpected schema for {table}: "
                        f"{columns}"
                    )

            # Find any trigger already using our name.
            existing = db.execute(
                """
                SELECT sql
                FROM sqlite_master
                WHERE type = 'trigger'
                  AND name = ?
                """,
                (TRIGGER_NAME,)
            ).fetchone()

            if existing is not None:
                print("Trigger already exists.")
                print("Review existing SQL before changing it.")
                print(existing[0])
                db.commit()
                return

            # Install the automatic queue trigger.
            db.execute(TRIGGER_SQL)

            db.commit()

            print("Automatic queue trigger installed.")
            print("Database:", db_path)

        except Exception:
            db.rollback()
            raise


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--db",
        required=True,
        help="Path to existing SQLite database"
    )

    args = parser.parse_args()

    install_trigger(args.db)


if __name__ == "__main__":
    main()
