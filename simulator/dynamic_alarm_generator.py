
# simulator/dynamic_alarm_generator.py

import random
import uuid

from datetime import datetime, timezone


RNG = random.SystemRandom()

CITIES = {
    "Lahore": "LHR",
    "Karachi": "KHI",
    "Islamabad": "ISB",
    "Rawalpindi": "RWP",
    "Faisalabad": "FSD",
    "Multan": "MUX",
    "Peshawar": "PEW",
    "Quetta": "UET",
    "Hyderabad": "HDD",
    "Sialkot": "SKT",
    "Gujranwala": "GUJ",
    "Bahawalpur": "BHV",
}

ALARMS = [
    ("POWER_FAILURE", "OUTAGE"),
    ("FIBER_CUT", "OUTAGE"),
    ("BACKHAUL_LINK_DOWN", "OUTAGE"),
    ("HIGH_CPU_USAGE", "DEGRADED"),
    ("PACKET_LOSS", "DEGRADED"),
    ("HIGH_LATENCY", "DEGRADED"),
    ("BATTERY_LOW", "DEGRADED"),
    ("RECTIFIER_FAULT", "DEGRADED"),
    ("TRANSMISSION_FAILURE", "OUTAGE"),
    ("CELL_UNAVAILABLE", "OUTAGE"),
    ("HIGH_TEMPERATURE", "DEGRADED"),
    ("INTERMITTENT_LINK", "DEGRADED"),
]


def calculate_severity(service_state, duration, subscribers):
    """
    Lab-only severity policy.

    Replace or align this with the project's existing
    severity_engine.py to maintain one authoritative
    severity classification implementation.
    """

    if (
        service_state == "OUTAGE"
        and (duration >= 90 or subscribers >= 5000)
    ):
        return "CRITICAL"

    if (
        service_state == "OUTAGE"
        and (duration >= 30 or subscribers >= 1000)
    ):
        return "MAJOR"

    if (
        service_state == "DEGRADED"
        and duration >= 90
        and subscribers >= 2000
    ):
        return "MAJOR"

    return "MINOR"


def generate_dynamic_alarm():
    city, city_code = RNG.choice(list(CITIES.items()))
    alarm_type, service_state = RNG.choice(ALARMS)

    tower_number = RNG.randint(100, 999)
    tower_id = f"PK-{city_code}-{tower_number}"

    duration = RNG.randint(1, 180)

    if service_state == "OUTAGE":
        subscribers = RNG.randint(50, 10000)
    else:
        subscribers = RNG.randint(0, 4500)

    severity = calculate_severity(
        service_state,
        duration,
        subscribers
    )

    return {
        "schema_version": "1.0",
        "source": "simulator",
        "alarm_id": "SIM-" + uuid.uuid4().hex[:16].upper(),
        "tower_id": tower_id,
        "city": city,
        "timestamp": datetime.now(
            timezone.utc
        ).isoformat(),
        "alarm_type": alarm_type,
        "alarm_status": "ACTIVE",
        "service_state": service_state,
        "duration_minutes": duration,
        "impacted_subscribers": subscribers,
        "priority": severity,
    }


def make_dynamic_batch(count=5):
    if not 1 <= count <= 50:
        raise ValueError("Batch size must be between 1 and 50.")

    return [
        generate_dynamic_alarm()
        for _ in range(count)
    ]


if __name__ == "__main__":
    import json

    print(json.dumps(
        make_dynamic_batch(),
        indent=2
    ))
