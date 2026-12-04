
import json

from simulator.alarm_simulator import generate_alarm, validate_alarm


POLICY_VERSION = "TELECOM-SEVERITY-V1"


def classify_severity(alarm):
    """Classify a validated telecom alarm using fixed rules."""

    valid, message = validate_alarm(alarm)

    # Never classify invalid input as a normal incident.
    if not valid:
        return {
            "success": False,
            "priority": None,
            "rule_id": "INVALID_INPUT",
            "reason": message,
            "policy_version": POLICY_VERSION,
        }

    # A cleared alarm belongs to the recovery workflow.
    if alarm["alarm_status"] == "CLEARED":
        return {
            "success": True,
            "priority": None,
            "rule_id": "ALARM_CLEARED",
            "reason": "Verify service recovery before closing the incident",
            "policy_version": POLICY_VERSION,
        }

    service_state = alarm["service_state"]
    subscribers = alarm["impacted_subscribers"]
    duration = alarm["duration_minutes"]

    # Unknown subscriber impact requires investigation.
    if subscribers is None:
        priority = "INDETERMINATE"
        rule_id = "R-00"
        reason = "Subscriber impact is unknown"

    # Operational service with reported impact is contradictory.
    elif service_state == "OPERATIONAL" and subscribers > 0:
        priority = "INDETERMINATE"
        rule_id = "R-00"
        reason = "Service state contradicts reported impact"

    # Highest-priority rule.
    elif service_state == "OFFLINE" and (
        subscribers >= 1000 or duration >= 30
    ):
        priority = "CRITICAL"
        rule_id = "R-01"
        reason = "Offline service with high impact or long duration"

    # Offline with confirmed subscriber impact.
    elif service_state == "OFFLINE" and subscribers > 0:
        priority = "MAJOR"
        rule_id = "R-02"
        reason = "Offline service with confirmed subscriber impact"

    # Degraded service with high impact.
    elif service_state == "DEGRADED" and subscribers >= 1000:
        priority = "MAJOR"
        rule_id = "R-03"
        reason = "Degraded service with high subscriber impact"

    # Other valid degraded-service alarms.
    elif service_state == "DEGRADED":
        priority = "MINOR"
        rule_id = "R-04"
        reason = "Degraded service below the major-impact threshold"

    # Active alarm but no confirmed service disruption.
    elif service_state == "OPERATIONAL" and subscribers == 0:
        priority = "WARNING"
        rule_id = "R-05"
        reason = "Active alarm with no confirmed subscriber impact"

    # Any remaining case requires investigation.
    else:
        priority = "INDETERMINATE"
        rule_id = "R-00"
        reason = "No severity rule matched"

    return {
        "success": True,
        "priority": priority,
        "rule_id": rule_id,
        "reason": reason,
        "policy_version": POLICY_VERSION,
    }


if __name__ == "__main__":
    alarm = generate_alarm()

    result = classify_severity(alarm)

    print("\n=== TELECOMOPS SEVERITY ENGINE ===")
    print("Tower:", alarm["tower_id"])
    print("Alarm:", alarm["alarm_type"])
    print("Service:", alarm["service_state"])
    print("Subscribers:", alarm["impacted_subscribers"])
    print("Duration:", alarm["duration_minutes"], "minutes")

    print("\n=== CLASSIFICATION RESULT ===")
    print(json.dumps(result, indent=4))

    if not result["success"]:
        raise SystemExit(1)
