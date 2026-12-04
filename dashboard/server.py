
# dashboard/server.py

import argparse
import inspect
import json
import secrets
import sqlite3
import threading

from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from storage.database import TelecomDatabase
from automation.dynamic_incidents import make_batch


STATIC_DIR = Path(__file__).resolve().parent / "static"
CONTENT_TYPES = {
    "/": ("index.html", "text/html"),
    "/style.css": ("style.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
}

# Prevent two button clicks from starting overlapping batches.
generation_lock = threading.Lock()
csrf_token = secrets.token_urlsafe(32)


def verify_db(path):
    path = Path(path).resolve()

    if not path.is_file():
        raise FileNotFoundError(
            f"Existing database not found: {path}"
        )

    uri = path.as_uri() + "?mode=ro"

    with closing(sqlite3.connect(uri, uri=True)) as db:
        tables = {
            row[0]
            for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }

        required = {
            "incidents",
            "alarms",
            "ai_analysis_queue",
            "ai_analysis_results",
        }

        if not required.issubset(tables):
            raise RuntimeError(
                f"Missing tables: {required - tables}"
            )

    return path


def read_incidents(path):
    """Read the most recent 300 incidents without modifying SQLite."""

    uri = path.as_uri() + "?mode=ro"

    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.row_factory = sqlite3.Row

        summary = db.execute(
            """
            SELECT COUNT(*) AS total,
                   SUM(CASE WHEN priority = 'CRITICAL'
                       THEN 1 ELSE 0 END) AS critical
            FROM incidents
            """
        ).fetchone()

        queue_counts = {
            row["status"]: row["count"]
            for row in db.execute(
                """
                SELECT status, COUNT(*) AS count
                FROM ai_analysis_queue
                GROUP BY status
                """
            )
        }

        rows = db.execute(
            """
            SELECT
                i.id,
                i.tower_id,
                i.priority,
                i.status,
                i.created_at,
                a.alarm_type,
                a.alarm_id,
                a.source,
                q.status AS ai_status,
                q.attempts,
                q.last_error,
                r.suggestion_json
            FROM incidents AS i
            LEFT JOIN alarms AS a
              ON a.id = i.alarm_row_id
            LEFT JOIN ai_analysis_queue AS q
              ON q.incident_id = printf('INC-%06d', i.id)
            LEFT JOIN ai_analysis_results AS r
              ON r.incident_id = printf('INC-%06d', i.id)
            ORDER BY i.id DESC
            LIMIT 300
            """
        ).fetchall()

    incidents = []

    for row in rows:
        item = dict(row)
        item["incident_id"] = f"INC-{item['id']:06d}"

        raw = item.pop("suggestion_json")

        try:
            item["analysis"] = json.loads(raw) if raw else None
        except (TypeError, json.JSONDecodeError):
            item["analysis"] = None

        incidents.append(item)

    return {
        "summary": {
            "total": summary["total"],
            "critical": summary["critical"] or 0,
            "pending": queue_counts.get("PENDING", 0),
            "running": queue_counts.get("RUNNING", 0),
            "completed": queue_counts.get("COMPLETED", 0),
            "failed": queue_counts.get("FAILED", 0),
        },
        "incidents": incidents,
    }


def incident_exists_for_alarm(db_path, alarm):
    """Check whether this particular alarm has a saved incident."""

    import sqlite3
    from pathlib import Path

    path = Path(db_path).resolve()

    with sqlite3.connect(
        path.as_uri() + "?mode=ro",
        uri=True
    ) as db:
        row = db.execute("""
            SELECT i.id
            FROM incidents AS i
            JOIN alarms AS a
              ON a.id = i.alarm_row_id
            WHERE a.source = ?
              AND a.alarm_id = ?
            LIMIT 1
        """, (
            alarm["source"],
            alarm["alarm_id"]
        )).fetchone()

    return row is not None

def generate_incidents(path):
    """Generate five simulated alarms using our existing processor."""

    if "db_path" not in inspect.signature(TelecomDatabase).parameters:
        raise RuntimeError(
            "TelecomDatabase requires a verified db_path adapter."
        )

    # Never silently write into an unspecified database.
    database = TelecomDatabase(db_path=path)

    actual_path = getattr(database, "db_path", None)

    if actual_path is None:
        raise RuntimeError(
            "Database object does not expose db_path. "
            "Verify its actual connection before enabling writes."
        )

    if Path(actual_path).resolve() != path:
        raise RuntimeError("Database path mismatch.")

    # Confirm automatic enqueueing is installed.
    with closing(
        sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    ) as db:
        trigger = db.execute(
            """
            SELECT 1 FROM sqlite_master
            WHERE type='trigger'
              AND name='trg_incident_ai_enqueue'
            """
        ).fetchone()

    if trigger is None:
        raise RuntimeError("Automatic queue trigger is missing.")

    alarms = make_batch()

    if len(alarms) != 5:
        raise RuntimeError("Simulator must return five alarms.")

    processed = 0
    outcomes = []

    for alarm in alarms:
        existed_before = incident_exists_for_alarm(path, alarm)
        result = database.process_alarm(alarm)
        exists_after = incident_exists_for_alarm(path, alarm)

        if not existed_before and exists_after:
            processed += 1

        print(
            "[GENERATOR]",
            alarm["alarm_id"],
            "created:", not existed_before and exists_after,
            "processor_result:", repr(result),
            flush=True
        )

        status = (
            result.get("status", "UNKNOWN")
            if isinstance(result, dict)
            else "UNKNOWN"
        )

        outcomes.append({
            "alarm_id": alarm["alarm_id"],
            "status": status,
        })

    return {
        "requested": 5,
        "processed": processed,
        "outcomes": outcomes,
        "message": (
            f"{processed} of 5 simulated alarms processed. "
            "AI suggestions will appear as the worker completes jobs."
        ),
    }


class Handler(BaseHTTPRequestHandler):
    database_path = None
    server_port = 8088

    def send_json(self, payload, status=200):
        body = json.dumps(payload).encode("utf-8")

        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def valid_host(self):
        host = self.headers.get("Host", "")
        return host in {
            f"127.0.0.1:{self.server_port}",
            f"localhost:{self.server_port}",
        }

    def do_GET(self):
        if not self.valid_host():
            return self.send_json({"error": "Invalid host"}, 403)

        path = urlsplit(self.path).path

        if path == "/api/incidents":
            try:
                return self.send_json(
                    read_incidents(self.database_path)
                )
            except Exception as error:
                print("Read error:", error)
                return self.send_json(
                    {"error": "Database read failed"}, 500
                )

        if path not in CONTENT_TYPES:
            self.send_error(404)
            return

        filename, content_type = CONTENT_TYPES[path]
        file_path = STATIC_DIR / filename

        if not file_path.is_file():
            self.send_error(404, "Static file missing")
            return

        body = file_path.read_bytes()

        if filename == "index.html":
            body = body.replace(
                b"__CSRF_TOKEN__",
                csrf_token.encode("ascii")
            )

        self.send_response(200)
        self.send_header(
            "Content-Type",
            content_type + "; charset=utf-8"
        )
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if not self.valid_host():
            return self.send_json({"error": "Invalid host"}, 403)

        if urlsplit(self.path).path != "/api/generate":
            return self.send_json({"error": "Unknown endpoint"}, 404)

        origin = self.headers.get("Origin", "")
        allowed_origins = {
            f"http://127.0.0.1:{self.server_port}",
            f"http://localhost:{self.server_port}",
        }

        if origin not in allowed_origins:
            return self.send_json({"error": "Invalid origin"}, 403)

        if not secrets.compare_digest(
            self.headers.get("X-CSRF-Token", ""),
            csrf_token
        ):
            return self.send_json({"error": "Invalid request token"}, 403)

        if not generation_lock.acquire(blocking=False):
            return self.send_json(
                {"error": "An incident batch is already running"},
                409
            )

        try:
            result = generate_incidents(self.database_path)
            return self.send_json(result)

        except Exception as error:
            print("Generation error:", error)
            return self.send_json(
                {
                    "error": str(error),
                    "note": "Check database before retrying. "
                            "Some incidents may already be saved."
                },
                500
            )

        finally:
            generation_lock.release()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    parser.add_argument("--port", type=int, default=8088)
    args = parser.parse_args()

    path = verify_db(args.db)
    Handler.database_path = path
    Handler.server_port = args.port

    server = ThreadingHTTPServer(
        ("127.0.0.1", args.port),
        Handler
    )

    print(f"NOC Dashboard: http://127.0.0.1:{args.port}")
    print("Database:", path)
    print("Press Ctrl+C to stop.")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nDashboard stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
