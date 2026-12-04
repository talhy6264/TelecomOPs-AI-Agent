
import json
from datetime import datetime, timezone, timedelta

ALARM_TYPES = {
    "POWER_FAILURE",
    "LINK_DOWN",
    "HIGH_TEMPERATURE",
    "FIBER_CUT",
    "HIGH_LATENCY",
    "PACKET_LOSS",
    "BATTERY_LOW",
    "TRANSMISSION_DEGRADED",
    "BACKHAUL_CONGESTION",
}

SERVICE_STATES = {"OFFLINE", "DEGRADED", "OPERATIONAL"}
ALARM_STATUSES = {"RAISED", "CLEARED"}


def generate_alarm():
    """Create a synthetic telecom network alarm."""

    pakistan_time = timezone(timedelta(hours=5))

    alarm = {
        "schema_version": "1.0",
        "alarm_id": "ALM-1001",
        "source": "telecom_simulator",
        "tower_id": "PK-ISB-102",
        "timestamp": datetime.now(pakistan_time).isoformat(),
        "alarm_type": "POWER_FAILURE",
        "alarm_status": "RAISED",
        "service_state": "OFFLINE",
        "duration_minutes": 12,
        "impacted_subscribers": 1500,
    }

    return alarm


def validate_alarm(alarm):
    """Check the alarm against our first input contract."""

    required_fields = {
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
    }

    if not isinstance(alarm, dict):
        return False, "Alarm must be a JSON object"

    missing = required_fields - alarm.keys()

    if missing:
        return False, f"Missing fields: {sorted(missing)}"

    if alarm["schema_version"] != "1.0":
        return False, "Unsupported schema version"

    for field in ("alarm_id", "source", "tower_id"):
        if not isinstance(alarm[field], str) or not alarm[field].strip():
            return False, f"Invalid {field}"

    if alarm["source"] not in {
        "telecom_simulator",
        "simulator",
        "file_import",
        "approved_nms",
    }:
        return False, "Unsupported alarm source"

    if alarm["alarm_type"] not in ALARM_TYPES:
        return False, "Unsupported alarm type"

    if alarm["alarm_status"] not in ALARM_STATUSES:
        return False, "Invalid alarm status"

    if alarm["service_state"] not in SERVICE_STATES:
        return False, "Invalid service state"

    try:
        timestamp = datetime.fromisoformat(alarm["timestamp"])
        if timestamp.tzinfo is None:
            return False, "Timestamp must include a timezone"
    except (TypeError, ValueError):
        return False, "Invalid timestamp"

    duration = alarm["duration_minutes"]

    if type(duration) not in (int, float) or not 0 <= duration < float("inf"):
        return False, "Invalid alarm duration"

    subscribers = alarm["impacted_subscribers"]

    if subscribers is not None:
        if type(subscribers) is not int or subscribers < 0:
            return False, "Invalid subscriber count"

    return True, "Alarm validation successful"


if __name__ == "__main__":
    alarm = generate_alarm()
    valid, message = validate_alarm(alarm)

    print("\n=== TELECOMOPS ALARM SIMULATOR ===")
    print(json.dumps(alarm, indent=4))
    print("\nValidation:", message)

    if not valid:
        raise SystemExit(1)
