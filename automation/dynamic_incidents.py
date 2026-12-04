
# automation/dynamic_incidents.py

import random
import uuid

from datetime import datetime, timezone


# Simulated regional tower inventory.
# No actual operator/customer site information.
REGIONS = {
    "Lahore": {
        "prefix": "LHR",
        "sites": 30,
    },
    "Karachi": {
        "prefix": "KHI",
        "sites": 40,
    },
    "Islamabad": {
        "prefix": "ISB",
        "sites": 15,
    },
    "Rawalpindi": {
        "prefix": "RWP",
        "sites": 18,
    },
    "Multan": {
        "prefix": "MUX",
        "sites": 12,
    },
    "Faisalabad": {
        "prefix": "FSD",
        "sites": 15,
    },
    "Peshawar": {
        "prefix": "PEW",
        "sites": 12,
    },
    "Quetta": {
        "prefix": "UET",
        "sites": 10,
    },
    "Sialkot": {
        "prefix": "SKT",
        "sites": 8,
    },
    "Gujranwala": {
        "prefix": "GUJ",
        "sites": 10,
    },
}


# Plausible telecom fault categories.
# Relative weights define simulation frequency.
ALARM_TYPES = [
    ("POWER_FAILURE", 12),
    ("LINK_DOWN", 12),
    ("FIBER_CUT", 8),
    ("HIGH_LATENCY", 15),
    ("PACKET_LOSS", 13),
    ("BATTERY_LOW", 10),
    ("HIGH_TEMPERATURE", 10),
    ("TRANSMISSION_DEGRADED", 12),
    ("BACKHAUL_CONGESTION", 8),
]


def classify_severity(
    impacted_subscribers,
    duration_minutes,
    service_state,
):
    """
    Transparent simulation severity policy.

    This is a lab rule, not an operator-approved
    telecom severity/SLA standard.
    """

    if service_state == "OFFLINE":
        if (
            impacted_subscribers >= 1000
            or duration_minutes >= 30
        ):
            return "CRITICAL"

        return "MAJOR"

    if service_state == "DEGRADED":
        if impacted_subscribers >= 1000:
            return "MAJOR"

        return "MINOR"

    if service_state == "OPERATIONAL" and impacted_subscribers == 0:
        return "WARNING"

    return "INDETERMINATE"


def generate_dynamic_alarm(rng=None):
    rng = rng or random.SystemRandom()

    city = rng.choice(list(REGIONS))
    region = REGIONS[city]

    site_number = rng.randint(1, region["sites"])

    tower_id = (
        f"PK-{region['prefix']}-{site_number:03d}"
    )

    alarm_type = rng.choices(
        [a[0] for a in ALARM_TYPES],
        weights=[a[1] for a in ALARM_TYPES],
        k=1,
    )[0]

    service_state = rng.choices(
        ["OFFLINE", "DEGRADED", "OPERATIONAL"],
        weights=[20, 55, 25],
        k=1,
    )[0]

    if service_state == "OFFLINE":
        duration = rng.randint(5, 180)
        subscribers = rng.randint(100, 5000)

    elif service_state == "DEGRADED":
        duration = rng.randint(1, 120)
        subscribers = rng.randint(20, 3000)

    else:
        duration = rng.randint(1, 15)
        subscribers = 0

    severity = classify_severity(
        subscribers,
        duration,
        service_state,
    )

    return {
        "schema_version": "1.0",
        "alarm_id": f"SIM-{uuid.uuid4().hex[:16].upper()}",
        "source": "simulator",
        "tower_id": tower_id,
        "city": city,
        "timestamp": datetime.now(
            timezone.utc
        ).isoformat(),
        "alarm_type": alarm_type,
        "alarm_status": "RAISED",
        "service_state": service_state,
        "duration_minutes": duration,
        "impacted_subscribers": subscribers,
        "priority": severity,
        "severity": severity,
    }


def make_batch(count=5, rng=None):
    if not 1 <= count <= 100:
        raise ValueError("Batch size must be between 1 and 100.")

    rng = rng or random.SystemRandom()

    return [
        generate_dynamic_alarm(rng)
        for _ in range(count)
    ]


if __name__ == "__main__":
    import json

    print(json.dumps(make_batch(5), indent=2))
