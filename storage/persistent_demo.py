
import json
from datetime import datetime, timedelta, timezone

from simulator.alarm_processor import make_alarm
from storage.database import TelecomDatabase


def generate_test_batch():
    """Generate repeatable alarms for restart testing."""

    pkt = timezone(timedelta(hours=5))
    base_time = datetime(
        2026, 11, 19, 10, 0, tzinfo=pkt
    )

    power = make_alarm(
        base_time,
        "ALM-1001",
        "PK-ISB-102",
        "POWER_FAILURE",
        "OFFLINE",
        12,
        1500
    )

    related_link = make_alarm(
        base_time,
        "ALM-1002",
        "PK-ISB-102",
        "LINK_DOWN",
        "OFFLINE",
        3,
        1500,
        minute_offset=3
    )

    lahore_link = make_alarm(
        base_time,
        "ALM-1003",
        "PK-LHR-205",
        "LINK_DOWN",
        "DEGRADED",
        5,
        400,
        minute_offset=4
    )

    karachi_temperature = make_alarm(
        base_time,
        "ALM-1004",
        "PK-KHI-310",
        "HIGH_TEMPERATURE",
        "OPERATIONAL",
        8,
        0,
        minute_offset=5
    )

    return [
        power,
        related_link,
        lahore_link,
        karachi_temperature,
        power.copy()
    ]


def main():
    database = TelecomDatabase()

    print("\n=== TELECOMOPS PERSISTENT STORAGE ===")

    for alarm in generate_test_batch():
        result = database.process_alarm(alarm)
        print(json.dumps(result, indent=2))

    print("\n=== DATABASE SUMMARY ===")
    print("Stored alarms:", database.get_alarm_count())
    print("Incident tickets:", database.get_incident_count())

    print("\n=== INCIDENT RECORDS ===")

    for incident in database.list_incidents():
        print(json.dumps(incident, indent=2))


if __name__ == "__main__":
    main()
