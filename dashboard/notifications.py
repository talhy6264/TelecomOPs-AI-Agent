
# dashboard/notifications.py

import secrets
import sqlite3

from contextlib import closing
from pathlib import Path

from flask import Blueprint, jsonify, request, current_app


ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / ".local_state"
TOKEN_FILE = STATE / "n8n_api.token"
DELIVERY_DB = STATE / "notifications.db"

notification_api = Blueprint("notification_api", __name__)


def get_api_token():
    """Create or reuse a private token for n8n."""

    STATE.mkdir(parents=True, exist_ok=True)

    if TOKEN_FILE.is_symlink():
        raise RuntimeError("Unsafe notification token path.")

    if not TOKEN_FILE.exists():
        try:
            with TOKEN_FILE.open("x", encoding="utf-8") as file:
                file.write(secrets.token_urlsafe(48))
        except FileExistsError:
            pass

    token = TOKEN_FILE.read_text(
        encoding="utf-8"
    ).strip()

    if len(token) < 48:
        raise RuntimeError("Invalid notification API token.")

    return token


def initialize_notifications():
    """Create notification history separately from incident data."""

    STATE.mkdir(parents=True, exist_ok=True)
    get_api_token()

    with closing(sqlite3.connect(DELIVERY_DB)) as db:
        with db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS sent_alerts (
                    alert_id TEXT PRIMARY KEY,
                    sent_at TEXT NOT NULL
                        DEFAULT CURRENT_TIMESTAMP
                )
            """)


def check_api_key():
    supplied = request.headers.get("X-NOC-Key", "")
    expected = get_api_token()

    return secrets.compare_digest(supplied, expected)


def collect_alerts(db_path):
    """Find Critical, Major, and failed-analysis alerts."""

    path = Path(db_path).resolve()
    uri = path.as_uri() + "?mode=ro"

    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.row_factory = sqlite3.Row

        rows = db.execute("""
            SELECT
                i.id,
                i.tower_id,
                i.priority,
                i.status AS incident_status,
                i.created_at,
                a.alarm_type,
                q.status AS ai_status,
                q.last_error
            FROM incidents AS i
            LEFT JOIN alarms AS a
              ON a.id = i.alarm_row_id
            LEFT JOIN ai_analysis_queue AS q
              ON q.incident_id =
                 printf('INC-%06d', i.id)
            WHERE i.priority IN ('CRITICAL', 'MAJOR')
               OR q.status = 'FAILED'
            ORDER BY i.id DESC
        """).fetchall()

    with closing(sqlite3.connect(DELIVERY_DB)) as db:
        sent = {
            row[0]
            for row in db.execute(
                "SELECT alert_id FROM sent_alerts"
            )
        }

    alerts = []

    for row in rows:
        incident = f"INC-{row['id']:06d}"

        kinds = []

        if row["priority"] in ("CRITICAL", "MAJOR"):
            kinds.append(row["priority"])

        if row["ai_status"] == "FAILED":
            kinds.append("AI_FAILED")

        for kind in kinds:
            alert_id = f"{incident}:{kind}"

            if alert_id in sent:
                continue

            alerts.append({
                "alert_id": alert_id,
                "incident_id": incident,
                "category": kind,
                "tower_id": row["tower_id"],
                "priority": row["priority"],
                "alarm_type": row["alarm_type"],
                "ai_status": row["ai_status"],
                "created_at": row["created_at"],
                "last_error": row["last_error"],
            })

    return alerts


@notification_api.get("/api/automation/alerts")
def get_alerts():
    if not check_api_key():
        return jsonify({"error": "Unauthorized"}), 401

    try:
        from dashboard.web_app import DATABASE_PATH

        alerts = collect_alerts(DATABASE_PATH)[:25]

        return jsonify({
            "count": len(alerts),
            "alerts": alerts,
        })

    except Exception:
        current_app.logger.exception(
            "Notification API read failed"
        )
        return jsonify({"error": "Alert retrieval failed"}), 500


@notification_api.post("/api/automation/ack")
def acknowledge_alerts():
    if not check_api_key():
        return jsonify({"error": "Unauthorized"}), 401

    data = request.get_json(silent=True) or {}
    ids = data.get("alert_ids")

    if (
        not isinstance(ids, list)
        or len(ids) > 25
        or any(not isinstance(x, str) for x in ids)
    ):
        return jsonify({"error": "Invalid alert IDs"}), 400

    from dashboard.web_app import DATABASE_PATH

    eligible = {
        alert["alert_id"]
        for alert in collect_alerts(DATABASE_PATH)
    }

    if not set(ids).issubset(eligible):
        return jsonify({"error": "Unknown alert ID"}), 400

    with closing(sqlite3.connect(DELIVERY_DB)) as db:
        with db:
            db.executemany(
                """
                INSERT OR IGNORE INTO sent_alerts (alert_id)
                VALUES (?)
                """,
                [(alert_id,) for alert_id in set(ids)]
            )

    return jsonify({
        "acknowledged": len(set(ids))
    })
