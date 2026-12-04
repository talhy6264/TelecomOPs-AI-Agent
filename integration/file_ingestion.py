
# integration/file_ingestion.py

import argparse
import csv
import json

from datetime import datetime
from pathlib import Path


REQUIRED_FIELDS = (
    "schema_version",
    "alarm_id",
    "source",
    "tower_id",
    "timestamp",
    "alarm_type",
    "alarm_status",
    "service_state",
    "duration_minutes",
    "impacted_subscribers",
)

LAB_SOURCES = {"telecom_simulator"}

MAX_FILE_BYTES = 2_000_000
MAX_RECORDS = 1000


def load_report(file_path, file_format):
    """Read a JSON or CSV report into Python dictionaries."""

    path = Path(file_path)

    if not path.is_file():
        raise FileNotFoundError(f"Report not found: {path}")

    if path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError("Report exceeds 2 MB limit.")

    if file_format == "json":
        with path.open("r", encoding="utf-8-sig") as file:
            records = json.load(file)

    elif file_format == "csv":
        with path.open(
            "r",
            encoding="utf-8-sig",
            newline=""
        ) as file:
            reader = csv.DictReader(file)

            if reader.fieldnames is None:
                raise ValueError("CSV header is missing.")

            if (
                len(reader.fieldnames) != len(set(reader.fieldnames))
                or set(reader.fieldnames) != set(REQUIRED_FIELDS)
            ):
                raise ValueError(
                    "CSV headers must match the required fields."
                )

            records = list(reader)

    else:
        raise ValueError("Supported formats: json and csv.")

    if not isinstance(records, list):
        raise ValueError("Report must contain a list of alarms.")

    if not 1 <= len(records) <= MAX_RECORDS:
        raise ValueError("Report must contain 1 to 1000 alarms.")

    return records


def require_integer(value, field):
    """Convert a valid numeric field into an integer."""

    if isinstance(value, bool):
        raise ValueError(f"{field} must be an integer.")

    if isinstance(value, int):
        number = value

    elif isinstance(value, str) and value.isdecimal():
        number = int(value)

    else:
        raise ValueError(f"{field} must be an integer.")

    if number < 0:
        raise ValueError(f"{field} cannot be negative.")

    return number


def normalize_alarm(record, allowed_sources=None):
    """Check one alarm and return a clean dictionary."""

    if not isinstance(record, dict):
        raise ValueError("Each alarm must be a JSON object.")

    if set(record) != set(REQUIRED_FIELDS):
        missing = set(REQUIRED_FIELDS) - set(record)
        extra = set(record) - set(REQUIRED_FIELDS)

        raise ValueError(
            f"Missing fields: {sorted(missing)}; "
            f"unexpected fields: {sorted(extra)}"
        )

    clean = {}

    for field in REQUIRED_FIELDS:
        value = record[field]

        if field in (
            "duration_minutes",
            "impacted_subscribers"
        ):
            clean[field] = require_integer(value, field)

        else:
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Invalid text field: {field}")

            clean[field] = value.strip()

    if clean["schema_version"] != "1.0":
        raise ValueError("Unsupported schema version.")
    sources = LAB_SOURCES if allowed_sources is None else allowed_sources

    if clean["source"] not in sources:
        raise ValueError(
            "Source not approved for this laboratory importer."
        )

    if clean["alarm_status"] not in ("RAISED", "CLEARED"):
        raise ValueError("Invalid alarm status.")

    if clean["service_state"] not in (
        "OFFLINE", "DEGRADED", "OPERATIONAL"
    ):
        raise ValueError("Invalid service state.")

    # Validate the timestamp and its timezone.
    try:
        event_time = datetime.fromisoformat(
            clean["timestamp"].replace("Z", "+00:00")
        )
    except ValueError as error:
        raise ValueError("Invalid timestamp.") from error

    if event_time.utcoffset() is None:
        raise ValueError("Timestamp must include a timezone.")

    return clean


def validate_report(records):
    """Validate every alarm and reject duplicates in one file."""

    normalized = []
    seen = set()

    for number, record in enumerate(records, start=1):
        try:
            alarm = normalize_alarm(record)

            key = (alarm["source"], alarm["alarm_id"])

            if key in seen:
                raise ValueError("Duplicate alarm in report.")

            seen.add(key)
            normalized.append(alarm)

        except ValueError as error:
            raise ValueError(
                f"Record {number}: {error}"
            ) from error

    return normalized


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--file",
        required=True,
        help="Path of the input report"
    )

    parser.add_argument(
        "--format",
        choices=("json", "csv"),
        required=True
    )

    args = parser.parse_args()

    records = load_report(args.file, args.format)
    alarms = validate_report(records)

    print("VALIDATION PASSED")
    print("Total alarms:", len(alarms))

    for alarm in alarms:
        print(json.dumps(alarm, indent=2))

    print("Read-only preview completed.")
    print("No SQLite records were changed.")


if __name__ == "__main__":
    main()
