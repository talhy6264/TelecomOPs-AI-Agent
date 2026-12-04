
# integration/nms_api.py

import argparse
import json
import os
import urllib.request

from pathlib import Path
from urllib.parse import urlsplit

from integration.file_ingestion import normalize_alarm


MAX_RESPONSE_BYTES = 2_000_000


def fetch_alarms(url, token):
    """Read a JSON response from an approved HTTPS endpoint."""

    parts = urlsplit(url)

    if parts.scheme != "https" or not parts.hostname:
        raise ValueError("Approved NMS URL must use HTTPS.")

    if parts.username or parts.password or parts.fragment:
        raise ValueError("Invalid NMS URL.")

    if not token:
        raise ValueError("Approved NMS token is required.")

    request = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json"
        },
        method="GET"
    )

    # Do not forward our authorization token through redirects.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None

    opener = urllib.request.build_opener(NoRedirect)

    with opener.open(request, timeout=15) as response:
        body = response.read(MAX_RESPONSE_BYTES + 1)

        if len(body) > MAX_RESPONSE_BYTES:
            raise ValueError("NMS response exceeds size limit.")

    return json.loads(body)


def normalize_nms_response(payload, source):
    """Convert external NMS fields into our internal alarm schema."""

    if not isinstance(payload, dict):
        raise ValueError("NMS response must be a JSON object.")

    records = payload.get("alarms")

    if not isinstance(records, list):
        raise ValueError("Missing alarms array.")

    if not 1 <= len(records) <= 1000:
        raise ValueError("Expected 1 to 1000 alarms.")

    if source not in ("api_lab", "approved_nms"):
        raise ValueError("Unknown NMS source.")

    normalized = []
    seen = set()

    for index, item in enumerate(records, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"Alarm {index} is not an object.")

        try:
            status_map = {
                "ACTIVE": "RAISED",
                "RESOLVED": "CLEARED"
            }

            standard = {
                "schema_version": "1.0",
                "alarm_id": item["event_id"],
                "source": source,
                "tower_id": item["site_code"],
                "timestamp": item["occurred_at"],
                "alarm_type": item["fault_code"],
                "alarm_status": status_map[item["event_status"]],
                "service_state": item["network_state"],
                "duration_minutes": item["duration_minutes"],
                "impacted_subscribers": item["affected_users"]
            }

        except (KeyError, TypeError) as error:
            raise ValueError(
                f"Alarm {index}: missing or unsupported NMS field"
            ) from error

        alarm = normalize_alarm(
            standard,
            allowed_sources={source}
        )

        identity = (alarm["source"], alarm["alarm_id"])

        if identity in seen:
            raise ValueError(f"Duplicate alarm: {identity}")

        seen.add(identity)
        normalized.append(alarm)

    return normalized


def main():
    parser = argparse.ArgumentParser()

    mode = parser.add_mutually_exclusive_group(required=True)

    mode.add_argument(
        "--fixture",
        help="Read a local sample API response"
    )

    mode.add_argument(
        "--api",
        action="store_true",
        help="Read from an authorized NMS endpoint"
    )

    args = parser.parse_args()

    if args.fixture:
        with Path(args.fixture).open(
            "r", encoding="utf-8"
        ) as file:
            payload = json.load(file)

        source = "api_lab"

    else:
        url = os.getenv("TELECOM_NMS_API_URL", "")
        token = os.getenv("TELECOM_NMS_API_TOKEN", "")

        if not url:
            raise SystemExit("TELECOM_NMS_API_URL is missing.")

        if not token:
            raise SystemExit("TELECOM_NMS_API_TOKEN is missing.")

        payload = fetch_alarms(url, token)
        source = "approved_nms"

    alarms = normalize_nms_response(payload, source)

    print("NMS VALIDATION PASSED")
    print("Valid alarms:", len(alarms))

    for alarm in alarms:
        print(json.dumps(alarm, indent=2))

    print("Preview complete. SQLite was not modified.")


if __name__ == "__main__":
    main()
