
import json
from datetime import datetime, timedelta, timezone

from simulator.alarm_simulator import generate_alarm, validate_alarm
from simulator.severity_engine import classify_severity


CORRELATION_WINDOW_MINUTES = 10


def make_alarm(base_time, alarm_id, tower_id, alarm_type,
               service_state, duration, subscribers,
               minute_offset=0):
    """Create one synthetic alarm with a unique event ID."""

    alarm = generate_alarm()

    alarm.update({
        "alarm_id": alarm_id,
        "tower_id": tower_id,
        "alarm_type": alarm_type,
        "service_state": service_state,
        "duration_minutes": duration,
        "impacted_subscribers": subscribers,
        "timestamp": (
            base_time + timedelta(minutes=minute_offset)
        ).isoformat(),
    })

    return alarm


def generate_multi_tower_alarms():
    """Generate a repeatable demonstration incident batch."""

    pkt = timezone(timedelta(hours=5))
    base_time = datetime.now(pkt).replace(microsecond=0)

    power_alarm = make_alarm(
        base_time, "ALM-1001", "PK-ISB-102",
        "POWER_FAILURE", "OFFLINE", 12, 1500
    )

    link_alarm = make_alarm(
        base_time, "ALM-1002", "PK-ISB-102",
        "LINK_DOWN", "OFFLINE", 3, 1500,
        minute_offset=3
    )

    lahore_alarm = make_alarm(
        base_time, "ALM-1003", "PK-LHR-205",
        "LINK_DOWN", "DEGRADED", 5, 400,
        minute_offset=4
    )

    karachi_alarm = make_alarm(
        base_time, "ALM-1004", "PK-KHI-310",
        "HIGH_TEMPERATURE", "OPERATIONAL", 8, 0,
        minute_offset=5
    )

    # Simulate a retry of the original alarm.
    duplicate_alarm = power_alarm.copy()

    return [
        power_alarm,
        link_alarm,
        lahore_alarm,
        karachi_alarm,
        duplicate_alarm,
    ]


def are_correlated(first, second):
    """Identify a possible relationship between two alarms."""

    if first["tower_id"] != second["tower_id"]:
        return False

    if (first["alarm_status"] != "RAISED" or
            second["alarm_status"] != "RAISED"):
        return False

    compatible_types = {
        "POWER_FAILURE",
        "LINK_DOWN",
    }

    alarm_types = {
        first["alarm_type"],
        second["alarm_type"],
    }

    if alarm_types != compatible_types:
        return False

    first_time = datetime.fromisoformat(first["timestamp"])
    second_time = datetime.fromisoformat(second["timestamp"])

    difference = abs((second_time - first_time).total_seconds())

    return difference <= CORRELATION_WINDOW_MINUTES * 60


class AlarmProcessor:
    """Validate, deduplicate and classify incoming alarms."""

    def __init__(self):
        self.seen_alarms = {}
        self.accepted_alarms = []

    def process(self, alarm):
        """Process a single alarm and return its result."""

        valid, message = validate_alarm(alarm)

        if not valid:
            return {
                "status": "REJECTED",
                "reason": message,
            }

        event_key = (alarm["source"], alarm["alarm_id"])

        if event_key in self.seen_alarms:
            original = self.seen_alarms[event_key]

            # Same event ID but different payload is suspicious.
            if original != alarm:
                return {
                    "status": "CONFLICT",
                    "alarm_id": alarm["alarm_id"],
                    "reason": "Event ID reused with changed payload",
                }

            return {
                "status": "DUPLICATE",
                "alarm_id": alarm["alarm_id"],
                "reason": "Identical event already processed",
            }

        classification = classify_severity(alarm)

        if not classification["success"]:
            return {
                "status": "REJECTED",
                "reason": classification["reason"],
            }

        related_ids = []

        for previous in self.accepted_alarms:
            if are_correlated(previous, alarm):
                related_ids.append(previous["alarm_id"])

        # Store the accepted original event.
        self.seen_alarms[event_key] = alarm.copy()
        self.accepted_alarms.append(alarm.copy())

        return {
            "status": "PROCESSED",
            "alarm_id": alarm["alarm_id"],
            "tower_id": alarm["tower_id"],
            "priority": classification["priority"],
            "rule_id": classification["rule_id"],
            "related_alarm_ids": related_ids,
            "correlation_status": (
                "POTENTIALLY_RELATED"
                if related_ids else "NONE"
            ),
        }


def main():
    processor = AlarmProcessor()
    alarms = generate_multi_tower_alarms()

    print("\n=== TELECOMOPS MULTI-TOWER PROCESSOR ===")

    for alarm in alarms:
        result = processor.process(alarm)

        print("\nAlarm:", alarm["alarm_id"])
        print(json.dumps(result, indent=4))

    print("\n=== PROCESSING SUMMARY ===")
    print("Total deliveries:", len(alarms))
    print("Unique accepted alarms:", len(processor.accepted_alarms))
    print("Duplicate deliveries:", len(alarms) - len(processor.accepted_alarms))


if __name__ == "__main__":
    main()
