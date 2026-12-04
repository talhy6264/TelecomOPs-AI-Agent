
# File: automation/queue_operations.py
# TelecomOps AI Agent - Durable SQLite Queue

import re
import sqlite3
import uuid

from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path


# --------------------------------------------------
# 1. CONFIGURATION
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[1]

DEFAULT_DB = PROJECT_ROOT / "data" / "telecomops.db"

MAX_ATTEMPTS = 3


# --------------------------------------------------
# 2. TIME AND INCIDENT ID HELPERS
# --------------------------------------------------

def utc_now():
    """Return the current timezone-aware UTC time."""
    return datetime.now(timezone.utc)


def as_text(value):
    """Convert a datetime to a consistent SQLite text format."""
    return value.isoformat(timespec="microseconds")


def incident_number(incident_id):
    """Convert INC-000001 into the integer 1."""

    if not isinstance(incident_id, str):
        raise ValueError("Incident ID must be a string.")

    if re.fullmatch(r"INC-[0-9]{6,}", incident_id) is None:
        raise ValueError(
            "Incident ID must look like INC-000001."
        )

    number = int(incident_id[4:])

    if number < 1 or incident_id != f"INC-{number:06d}":
        raise ValueError("Invalid canonical incident ID.")

    return number


# --------------------------------------------------
# 3. QUEUE CLASS
# --------------------------------------------------

class AnalysisQueue:

    def __init__(self, db_path=DEFAULT_DB):
        """Use an existing SQLite database."""

        self.db_path = Path(db_path)

        if not self.db_path.is_file():
            raise FileNotFoundError(
                f"Existing database not found: {self.db_path}"
            )

    def connect(self):
        """Open a SQLite connection."""

        db = sqlite3.connect(
            self.db_path,
            timeout=10
        )

        db.row_factory = sqlite3.Row

        return db

    # ----------------------------------------------
    # 4. INITIALIZE QUEUE TABLE
    # ----------------------------------------------

    def initialize(self):
        """Verify and upgrade the existing queue table."""

        extra_columns = {
            "lease_token": "TEXT",
            "lease_until": "TEXT",
            "next_attempt_at": "TEXT",
            "last_error": "TEXT",
            "completed_at": "TEXT",
        }

        with closing(self.connect()) as db:
            with db:
                db.execute("BEGIN IMMEDIATE")

                tables = {
                    row["name"]
                    for row in db.execute(
                        """
                        SELECT name
                        FROM sqlite_master
                        WHERE type = 'table'
                        """
                    )
                }

                required_tables = {
                    "incidents",
                    "alarms",
                    "ai_analysis_queue",
                }

                if not required_tables.issubset(tables):
                    raise RuntimeError(
                        "Required database tables are missing. "
                        "Run Lesson 4.1 first."
                    )

                incident_columns = {
                    row["name"]
                    for row in db.execute(
                        "PRAGMA table_info(incidents)"
                    )
                }

                if not {"id", "alarm_row_id"}.issubset(
                    incident_columns
                ):
                    raise RuntimeError(
                        "Unexpected incidents table schema."
                    )

                queue_columns = {
                    row["name"]
                    for row in db.execute(
                        "PRAGMA table_info(ai_analysis_queue)"
                    )
                }

                required_columns = {
                    "job_id",
                    "incident_id",
                    "status",
                    "attempts",
                    "created_at",
                }

                if not required_columns.issubset(
                    queue_columns
                ):
                    raise RuntimeError(
                        "Unexpected AI queue table schema."
                    )

                for name, column_type in extra_columns.items():
                    if name not in queue_columns:
                        db.execute(
                            f"ALTER TABLE ai_analysis_queue "
                            f"ADD COLUMN {name} {column_type}"
                        )

        print("AI analysis queue initialized.")

    # ----------------------------------------------
    # 5. ADD A JOB
    # ----------------------------------------------

    
    def enqueue(self, incident_id):
        # Require our standard display format: INC-000001.
        if not isinstance(incident_id, str):
            raise ValueError("Incident ID must be a string.")

        if not incident_id.startswith("INC-"):
            raise ValueError("Invalid incident ID format.")

        number = incident_id[4:]

        if not number.isdigit():
            raise ValueError("Incident ID must contain digits.")

        incident_number = int(number)

        if f"INC-{incident_number:06d}" != incident_id:
            raise ValueError("Incident ID is not canonical.")

        with closing(self.connect()) as db:
            with db:
                db.execute("BEGIN IMMEDIATE")

                # Our actual incidents table uses integer 'id'.
                incident = db.execute(
                    """
                    SELECT id
                    FROM incidents
                    WHERE id = ?
                    """,
                    (incident_number,),
                ).fetchone()

                if incident is None:
                    raise ValueError(
                        f"Incident not found: {incident_id}"
                    )

                # Add a job without changing the incident.
                cursor = db.execute(
                    """
                    INSERT OR IGNORE INTO ai_analysis_queue
                        (incident_id, status)
                    VALUES (?, 'PENDING')
                    """,
                    (incident_id,),
                )

                return cursor.rowcount == 1


    # ----------------------------------------------
    # 6. CLAIM THE NEXT JOB
    # ----------------------------------------------

    def claim_next(self, lease_seconds=600):
        """Claim one eligible job with temporary ownership."""

        if not isinstance(lease_seconds, int):
            raise ValueError("Lease must be an integer.")

        if lease_seconds <= 0:
            raise ValueError("Lease must be positive.")

        now_dt = utc_now()
        now = as_text(now_dt)

        expiry = as_text(
            now_dt + timedelta(seconds=lease_seconds)
        )

        with closing(self.connect()) as db:
            with db:
                db.execute("BEGIN IMMEDIATE")

                # Recover abandoned jobs with attempts left.
                db.execute(
                    """
                    UPDATE ai_analysis_queue
                    SET status = 'PENDING',
                        lease_token = NULL,
                        lease_until = NULL,
                        next_attempt_at = NULL,
                        last_error = 'Previous worker lease expired'
                    WHERE status = 'RUNNING'
                      AND lease_until IS NOT NULL
                      AND lease_until <= ?
                      AND attempts < ?
                    """,
                    (now, MAX_ATTEMPTS)
                )

                # Stop jobs that have exhausted attempts.
                db.execute(
                    """
                    UPDATE ai_analysis_queue
                    SET status = 'FAILED',
                        lease_token = NULL,
                        lease_until = NULL,
                        last_error = 'Worker lease expired; attempts exhausted'
                    WHERE status = 'RUNNING'
                      AND lease_until IS NOT NULL
                      AND lease_until <= ?
                      AND attempts >= ?
                    """,
                    (now, MAX_ATTEMPTS)
                )

                # Choose the oldest eligible pending job.
                job = db.execute(
                    """
                    SELECT job_id, incident_id
                    FROM ai_analysis_queue
                    WHERE status = 'PENDING'
                      AND attempts < ?
                      AND (
                          next_attempt_at IS NULL
                          OR next_attempt_at <= ?
                      )
                    ORDER BY job_id ASC
                    LIMIT 1
                    """,
                    (MAX_ATTEMPTS, now)
                ).fetchone()

                if job is None:
                    return None

                token = str(uuid.uuid4())

                cursor = db.execute(
                    """
                    UPDATE ai_analysis_queue
                    SET status = 'RUNNING',
                        attempts = attempts + 1,
                        lease_token = ?,
                        lease_until = ?,
                        next_attempt_at = NULL,
                        last_error = NULL
                    WHERE job_id = ?
                      AND status = 'PENDING'
                    """,
                    (
                        token,
                        expiry,
                        job["job_id"]
                    )
                )

                if cursor.rowcount != 1:
                    raise RuntimeError(
                        "Failed to claim the selected job."
                    )

                return {
                    "job_id": job["job_id"],
                    "incident_id": job["incident_id"],
                    "lease_token": token,
                    "lease_until": expiry,
                }

    # ----------------------------------------------
    # 7. COMPLETE A JOB
    # ----------------------------------------------

    def complete(self, job_id, lease_token):
        """Complete a job only while its lease is valid."""

        now = as_text(utc_now())

        with closing(self.connect()) as db:
            with db:
                db.execute("BEGIN IMMEDIATE")

                cursor = db.execute(
                    """
                    UPDATE ai_analysis_queue
                    SET status = 'COMPLETED',
                        completed_at = ?,
                        lease_token = NULL,
                        lease_until = NULL,
                        last_error = NULL
                    WHERE job_id = ?
                      AND lease_token = ?
                      AND status = 'RUNNING'
                      AND lease_until > ?
                    """,
                    (
                        now,
                        job_id,
                        lease_token,
                        now
                    )
                )

                if cursor.rowcount != 1:
                    raise RuntimeError(
                        "Cannot complete job: "
                        "invalid token or expired lease."
                    )

        return True

    # ----------------------------------------------
    # 8. RETRY OR FAIL A JOB
    # ----------------------------------------------

    def retry_or_fail(
        self,
        job_id,
        lease_token,
        error
    ):
        """Retry a failed job or mark it permanently failed."""

        now_dt = utc_now()
        now = as_text(now_dt)

        with closing(self.connect()) as db:
            with db:
                db.execute("BEGIN IMMEDIATE")

                job = db.execute(
                    """
                    SELECT attempts, lease_until
                    FROM ai_analysis_queue
                    WHERE job_id = ?
                      AND lease_token = ?
                      AND status = 'RUNNING'
                    """,
                    (
                        job_id,
                        lease_token
                    )
                ).fetchone()

                if job is None:
                    raise RuntimeError(
                        "Worker does not own this job."
                    )

                if (
                    job["lease_until"] is None
                    or job["lease_until"] <= now
                ):
                    raise RuntimeError(
                        "Job lease has expired."
                    )

                attempts = job["attempts"]

                if attempts >= MAX_ATTEMPTS:
                    new_status = "FAILED"
                    retry_at = None

                else:
                    new_status = "PENDING"

                    delay = 2 ** attempts

                    retry_at = as_text(
                        now_dt + timedelta(seconds=delay)
                    )

                cursor = db.execute(
                    """
                    UPDATE ai_analysis_queue
                    SET status = ?,
                        next_attempt_at = ?,
                        last_error = ?,
                        lease_token = NULL,
                        lease_until = NULL
                    WHERE job_id = ?
                      AND lease_token = ?
                      AND status = 'RUNNING'
                    """,
                    (
                        new_status,
                        retry_at,
                        str(error)[:500],
                        job_id,
                        lease_token
                    )
                )

                if cursor.rowcount != 1:
                    raise RuntimeError(
                        "Failed to update job status."
                    )

                return new_status

    # ----------------------------------------------
    # 9. DISPLAY EXISTING JOBS
    # ----------------------------------------------

    def list_jobs(self):
        """Return all queue jobs as Python dictionaries."""

        with closing(self.connect()) as db:
            rows = db.execute(
                """
                SELECT
                    job_id,
                    incident_id,
                    status,
                    attempts,
                    created_at,
                    lease_token,
                    lease_until,
                    next_attempt_at,
                    last_error,
                    completed_at
                FROM ai_analysis_queue
                ORDER BY job_id
                """
            ).fetchall()

            return [
                dict(row)
                for row in rows
            ]
