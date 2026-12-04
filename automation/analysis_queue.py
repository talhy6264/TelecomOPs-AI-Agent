
# File: automation/analysis_queue.py

import sqlite3
from pathlib import Path


# Find our project directory automatically.
PROJECT_ROOT = Path(__file__).resolve().parents[1]

# Use the existing local SQLite database.
DATABASE_PATH = PROJECT_ROOT / "data" / "telecomops.db"


def initialize_queue():
    # Never silently create a new incident database.
    if not DATABASE_PATH.is_file():
        raise FileNotFoundError(
            f"Existing database not found: {DATABASE_PATH}"
        )

    # Open SQLite and allow up to 10 seconds for a database lock.
    connection = sqlite3.connect(DATABASE_PATH, timeout=10)

    try:
        # Verify that our existing incident system is present.
        incident_table = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table' AND name = 'incidents'
            """
        ).fetchone()

        if incident_table is None:
            raise RuntimeError(
                "Existing incidents table not found. "
                "Queue initialization stopped."
            )

        # Add a separate table without replacing existing tables.
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS ai_analysis_queue (
                job_id INTEGER PRIMARY KEY AUTOINCREMENT,
                incident_id TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL DEFAULT 'PENDING'
                    CHECK (status IN (
                        'PENDING', 'RUNNING', 'COMPLETED', 'FAILED'
                    )),
                attempts INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
                    DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
            )
            """
        )

        # Make the new table durable.
        connection.commit()

        # Count the jobs currently waiting.
        pending = connection.execute(
            """
            SELECT COUNT(*)
            FROM ai_analysis_queue
            WHERE status = 'PENDING'
            """
        ).fetchone()[0]

        print("Queue table initialized successfully.")
        print("Pending AI jobs:", pending)

    finally:
        # Close the database even if an error occurs.
        connection.close()


if __name__ == "__main__":
    initialize_queue()
