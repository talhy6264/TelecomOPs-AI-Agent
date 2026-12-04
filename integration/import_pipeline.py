
# integration/import_pipeline.py

from integration.file_ingestion import (
    load_report,
    validate_report,
)

from integration.nms_api import normalize_nms_response


def prepare_file(file_path, file_format):
    """Load and validate a JSON or CSV alarm report."""

    records = load_report(file_path, file_format)

    alarms = validate_report(records)

    return alarms


def prepare_api_response(payload, source="api_lab"):
    """Normalize and validate an NMS API response."""

    return normalize_nms_response(
        payload,
        source=source
    )


def process_alarms(alarms, database):
    """
    Submit validated alarms to our existing incident processor.

    database must be an existing TelecomDatabase instance.
    """

    results = []

    for alarm in alarms:

        result = database.process_alarm(alarm)

        results.append({
            "source": alarm["source"],
            "alarm_id": alarm["alarm_id"],
            "tower_id": alarm["tower_id"],
            "result": result,
        })

    return results
