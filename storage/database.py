
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from simulator.alarm_simulator import validate_alarm
from simulator.severity_engine import classify_severity


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "telecomops.db"


def utc_now():
    """Return a timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc).isoformat()


class TelecomDatabase:
    """Persistent storage for TelecomOps alarm processing."""

    def __init__(self, db_path=DEFAULT_DB_PATH):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def connect(self):
        """Open a SQLite connection with integrity settings."""
        conn = sqlite3.connect(
            self.db_path,
            timeout=10
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 10000")
        return conn

    def initialize(self):
        """Create required tables without deleting existing data."""

        with closing(self.connect()) as conn:
            with conn:
                conn.executescript("""
                    CREATE TABLE IF NOT EXISTS alarms (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        source TEXT NOT NULL,
                        alarm_id TEXT NOT NULL,
                        tower_id TEXT NOT NULL,
                        alarm_type TEXT NOT NULL,
                        alarm_status TEXT NOT NULL,
                        priority TEXT,
                        payload_json TEXT NOT NULL,
                        received_at TEXT NOT NULL,
                        UNIQUE(source, alarm_id)
                    );

                    CREATE TABLE IF NOT EXISTS incidents (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        alarm_row_id INTEGER NOT NULL UNIQUE,
                        tower_id TEXT NOT NULL,
                        priority TEXT NOT NULL,
                        status TEXT NOT NULL DEFAULT 'OPEN',
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        FOREIGN KEY(alarm_row_id)
                            REFERENCES alarms(id)
                    );

                    CREATE TABLE IF NOT EXISTS audit_events (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        event_type TEXT NOT NULL,
                        source TEXT NOT NULL,
                        alarm_id TEXT NOT NULL,
                        details TEXT,
                        created_at TEXT NOT NULL
                    );

                    CREATE INDEX IF NOT EXISTS idx_alarm_tower
                        ON alarms(tower_id);

                    CREATE INDEX IF NOT EXISTS idx_incident_status
                        ON incidents(status);
                """)

    def process_alarm(self, alarm):
        """Validate and persist a new alarm transactionally."""

        valid, message = validate_alarm(alarm)

        if not valid:
            return {
                "status": "REJECTED",
                "reason": message
            }

        classification = classify_severity(alarm)

        if not classification["success"]:
            return {
                "status": "REJECTED",
                "reason": classification["reason"]
            }

        # Canonical JSON makes identical payload comparisons stable.
        payload = json.dumps(
            alarm,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False
        )

        source = alarm["source"]
        alarm_id = alarm["alarm_id"]
        timestamp = utc_now()

        with closing(self.connect()) as conn:
            with conn:
                # Reserve the write transaction before checking duplicates.
                conn.execute("BEGIN IMMEDIATE")

                existing = conn.execute(
                    """
                    SELECT id, payload_json
                    FROM alarms
                    WHERE source = ? AND alarm_id = ?
                    """,
                    (source, alarm_id)
                ).fetchone()

                if existing is not None:
                    if existing["payload_json"] == payload:
                        status = "DUPLICATE"
                        reason = "Event already stored"
                    else:
                        status = "CONFLICT"
                        reason = "Event ID reused with changed payload"

                    conn.execute(
                        """
                        INSERT INTO audit_events
                        (event_type, source, alarm_id,
                         details, created_at)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (status, source, alarm_id, reason, timestamp)
                    )

                    return {
                        "status": status,
                        "alarm_id": alarm_id,
                        "reason": reason
                    }

                cursor = conn.execute(
                    """
                    INSERT INTO alarms (
                        source, alarm_id, tower_id,
                        alarm_type, alarm_status, priority,
                        payload_json, received_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        source,
                        alarm_id,
                        alarm["tower_id"],
                        alarm["alarm_type"],
                        alarm["alarm_status"],
                        classification["priority"],
                        payload,
                        timestamp
                    )
                )

                alarm_row_id = cursor.lastrowid
                incident_id = None

                # Cleared events are stored but do not open new tickets.
                if alarm["alarm_status"] == "RAISED":
                    cursor = conn.execute(
                        """
                        INSERT INTO incidents (
                            alarm_row_id, tower_id, priority,
                            status, created_at, updated_at
                        )
                        VALUES (?, ?, ?, 'OPEN', ?, ?)
                        """,
                        (
                            alarm_row_id,
                            alarm["tower_id"],
                            classification["priority"],
                            timestamp,
                            timestamp
                        )
                    )

                    incident_id = f"INC-{cursor.lastrowid:06d}"

                conn.execute(
                    """
                    INSERT INTO audit_events (
                        event_type, source, alarm_id,
                        details, created_at
                    )
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        "ALARM_PROCESSED",
                        source,
                        alarm_id,
                        classification["rule_id"],
                        timestamp
                    )
                )

                return {
                    "status": "PROCESSED",
                    "alarm_id": alarm_id,
                    "tower_id": alarm["tower_id"],
                    "priority": classification["priority"],
                    "rule_id": classification["rule_id"],
                    "incident_id": incident_id
                }

    def get_alarm_count(self):
        """Count unique stored alarm events."""
        with closing(self.connect()) as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS total FROM alarms"
            ).fetchone()
            return row["total"]

    def get_incident_count(self):
        """Count stored incident tickets."""
        with closing(self.connect()) as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS total FROM incidents"
            ).fetchone()
            return row["total"]

    def list_incidents(self):
        """Retrieve stored tickets and their source alarm IDs."""
        with closing(self.connect()) as conn:
            rows = conn.execute("""
                SELECT
                    i.id,
                    a.alarm_id,
                    i.tower_id,
                    i.priority,
                    i.status,
                    i.created_at
                FROM incidents AS i
                JOIN alarms AS a ON a.id = i.alarm_row_id
                ORDER BY i.id
            """).fetchall()

            return [
                {
                    "incident_id": f"INC-{r['id']:06d}",
                    "alarm_id": r["alarm_id"],
                    "tower_id": r["tower_id"],
                    "priority": r["priority"],
                    "status": r["status"],
                    "created_at": r["created_at"]
                }
                for r in rows
            ]

    def list_audit_events(self):
        """Retrieve recorded processing outcomes."""
        with closing(self.connect()) as conn:
            rows = conn.execute("""
                SELECT event_type, source, alarm_id,
                       details, created_at
                FROM audit_events
                ORDER BY id
            """).fetchall()
            return [dict(row) for row in rows]
