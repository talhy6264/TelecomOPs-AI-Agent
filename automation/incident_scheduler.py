
# automation/incident_scheduler.py

import argparse
import inspect
import sqlite3
import time
import uuid

from datetime import datetime, timezone
from pathlib import Path

from simulator.alarm_simulator import generate_alarm
from storage.database import TelecomDatabase


# Five different synthetic alarm scenarios.
SCENARIOS = [
    ("PK-ISB-102", "POWER_FAILURE", "OFFLINE", 1500),
    ("PK-LHR-205", "LINK_DOWN", "OFFLINE", 850),
    ("PK-KHI-301", "POWER_FAILURE", "DEGRADED", 400),
    ("PK-RWP-110", "LINK_DOWN", "DEGRADED", 250),
    ("PK-FSD-401", "POWER_FAILURE", "OFFLINE", 1200),
]


def verify_database(db_path):
    """Check the existing database and automatic queue trigger."""

    path = Path(db_path).resolve()

    if not path.is_file():
        raise FileNotFoundError(
            f"Existing database not found: {path}"
        )

    uri = path.as_uri() + "?mode=ro"

    with sqlite3.connect(uri, uri=True) as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }

        required = {
            "alarms",
            "incidents",
            "ai_analysis_queue",
        }

        if not required.issubset(tables):
            raise RuntimeError(
                "Required incident or queue tables are missing."
            )

        trigger = connection.execute(
            """
            SELECT 1 FROM sqlite_master
            WHERE type = 'trigger'
              AND name = 'trg_incident_ai_enqueue'
            """
        ).fetchone()

        if trigger is None:
            raise RuntimeError(
                "Automatic enqueue trigger is missing. "
                "Complete Lesson 4.4 first."
            )

    return path


def make_batch():
    """Prepare five simulated alarms with unique identifiers."""

    batch = []
    batch_id = uuid.uuid4().hex[:12]

    for index, scenario in enumerate(SCENARIOS, start=1):
        tower, alarm_type, state, subscribers = scenario

        alarm = generate_alarm()

        alarm["alarm_id"] = (
            f"SIM-{batch_id}-{index:02d}"
        )
        alarm["source"] = "telecom_simulator"
        alarm["tower_id"] = tower
        alarm["timestamp"] = datetime.now(
            timezone.utc
        ).isoformat()
        alarm["alarm_type"] = alarm_type
        alarm["alarm_status"] = "RAISED"
        alarm["service_state"] = state
        alarm["duration_minutes"] = 12
        alarm["impacted_subscribers"] = subscribers

        batch.append(alarm)

    return batch


def run_batch(database):
    """Submit five simulated alarms to the existing processor."""

    alarms = make_batch()
    processed = 0

    for alarm in alarms:
        result = database.process_alarm(alarm)

        print(
            "Alarm:", alarm["alarm_id"],
            "| Tower:", alarm["tower_id"],
            "| Result:", result,
            flush=True
        )

        if (
            isinstance(result, dict)
            and result.get("status") == "PROCESSED"
        ):
            processed += 1

    print(
        f"Batch finished: {processed}/5 newly processed.",
        flush=True
    )

    if processed != 5:
        print(
            "WARNING: Not all five alarms created new records. "
            "Inspect results before the next batch.",
            flush=True
        )


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--db", required=True)
    parser.add_argument("--once", action="store_true")
    parser.add_argument(
        "--interval-minutes",
        type=float,
        default=10.0
    )

    args = parser.parse_args()

    if args.interval_minutes <= 0:
        parser.error("Interval must be positive.")

    path = verify_database(args.db)

    # Avoid guessing how the existing database class is configured.
    parameters = inspect.signature(
        TelecomDatabase
    ).parameters

    if "db_path" not in parameters:
        raise RuntimeError(
            "TelecomDatabase does not expose db_path. "
            "Check its actual constructor before connecting."
        )

    database = TelecomDatabase(db_path=path)

    print("Automatic Telecom Incident Scheduler")
    print("Database:", path)
    print("Incidents per batch: 5")

    if args.once:
        run_batch(database)
        return

    interval = args.interval_minutes * 60

    print("Interval:", args.interval_minutes, "minutes")
    print("First batch will start after one interval.")
    print("Press Ctrl+C to stop.")

    try:
        while True:
            time.sleep(interval)
            run_batch(database)

    except KeyboardInterrupt:
        print("\nScheduler stopped safely.")


if __name__ == "__main__":
    main()
