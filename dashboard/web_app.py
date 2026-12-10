
# dashboard/web_app.py
from dashboard.runtime import (
    get_session_secret,
    start_ai_worker,
    get_worker_status,
)

from dashboard.notifications import (
    notification_api,
    initialize_notifications,
)

from automation.queue_operations import AnalysisQueue
from dashboard.runtime import start_ai_worker

from dashboard.password_reset import (
    reset_bp,
    initialize_password_reset,
)

from dashboard.acess_control import (
    initialize_rbac,
    current_account,
    get_account,
    permission_allowed,
    effective_role,
)

from dashboard.n8n_events import notify_n8n_async

from automation.incident_scheduler import make_batch

import os
import re
import secrets
import sqlite3
import threading
import time

from contextlib import closing
from datetime import timedelta
from functools import wraps
from html import escape
from pathlib import Path

from flask import (
    Flask,
    abort,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)

from werkzeug.security import (
    check_password_hash,
    generate_password_hash,
)

from dashboard.server import (
    generate_incidents,
    read_incidents,
    verify_db,
)


BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
ACCOUNTS_DB = BASE_DIR / "accounts.db"

DATABASE_PATH = Path(
    os.getenv(
        "TELECOM_DB",
        "backups/ai_worker_lab.db"
    )
).resolve()

OWNER_NAME = os.getenv(
    "TELECOM_OWNER_NAME",
    "Muhammad Talha Samar"
)

PORT = 8088
generation_lock = threading.Lock()

# Basic rate limiting for local login attempts.
login_attempts = {}
attempt_lock = threading.Lock()

app = Flask(
    __name__,
    static_folder=None,
    template_folder=str(BASE_DIR / "templates")
)

app.register_blueprint(reset_bp)
app.register_blueprint(notification_api)


@app.before_request
def enforce_noc_permissions():
    path = request.path

    if path.startswith("/api/automation/"):
        return None

    permission = None

    if path == "/operations":
        permission = "view_noc"
    elif path == "/api/incidents":
        permission = "view_noc"
    elif path == "/api/worker/status":
        permission = "view_noc"
    elif path == "/api/generate":
        permission = "generate"
    elif path == "/api/analysis/process-pending":
        permission = "analyze"
    elif path == "/api/me":
        permission = "view_noc"
    elif path == "/api/role-preview":
        user = current_account()

        if user is None:
            return jsonify({
                "error": "Authentication required"
            }), 401

        if user["role"] not in ("OWNER", "ADMIN"):
            return jsonify({
                "error": "Permission denied"
            }), 403

        return None
    elif path.startswith("/api/"):
        return jsonify({
            "error": "API route not authorized"
        }), 403

    if permission is None:
        return None

    user = current_account()

    if user is None:
        if path.startswith("/api/"):
            return jsonify({
                "error": "Authentication required"
            }), 401

        return redirect(url_for("login_page"))

    if not permission_allowed(user, permission):
        if path.startswith("/api/"):
            return jsonify({
                "error": "Permission denied"
            }), 403

        abort(403)

app.secret_key = get_session_secret()

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=False,  # Local HTTP only
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    MAX_CONTENT_LENGTH=16 * 1024,
          
TRUSTED_HOSTS=[
    "localhost",
    "127.0.0.1",
    "host.docker.internal",
],

)


# ---------------- DATABASE ----------------

def connect_accounts():
    return sqlite3.connect(
        ACCOUNTS_DB,
        timeout=10
    )


def initialize_accounts():
    initialize_rbac()
    initialize_notifications()

    """Create the local account table if it does not exist."""

    with closing(connect_accounts()) as db:
        with db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS local_users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    full_name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL
                        DEFAULT CURRENT_TIMESTAMP
                )
            """)


def find_user(email):
    with closing(connect_accounts()) as db:
        db.row_factory = sqlite3.Row

        row = db.execute(
            """
            SELECT *
            FROM local_users
            WHERE email = ?
            """,
            (email,)
        ).fetchone()

    return dict(row) if row else None


def current_user():
    user_id = session.get("user_id")

    if not isinstance(user_id, int):
        return None

    with closing(connect_accounts()) as db:
        db.row_factory = sqlite3.Row

        row = db.execute(
            """
            SELECT id, full_name, email, auth_version
            FROM local_users
            WHERE id = ?
            """,
            (user_id,)
        ).fetchone()

    if row is None:
        return None

    if session.get("auth_version") != row["auth_version"]:
        session.clear()
        return None

    return dict(row)


# ---------------- SECURITY ----------------

def login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if current_user() is None:
            if request.path.startswith("/api/"):
                return jsonify({
                    "error": "Login required"
                }), 401

            return redirect(url_for("login_page"))

        return function(*args, **kwargs)

    return wrapper


def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)

    return session["csrf"]


def check_csrf():
    expected = session.get("csrf", "")

    received = (
        request.headers.get("X-CSRF-Token", "")
        or request.form.get("csrf", "")
    )

    if (
        not expected
        or not secrets.compare_digest(expected, received)
    ):
        abort(403)



def establish_session(user_id):
    """Create a login session and start the AI worker."""

    account = get_account(user_id)

    if account is None or not account["is_approved"]:
        raise PermissionError("Account is not approved.")

    session.clear()
    session.permanent = True
    session["user_id"] = user_id
    session["auth_version"] = account["auth_version"]
    session["csrf"] = secrets.token_urlsafe(32)

    # Start the existing AI worker automatically.
    try:
        worker = start_ai_worker(DATABASE_PATH)

        app.logger.info(
            "AI worker after login: %s",
            worker
        )

    except Exception:
        # Authentication must still work if Ollama is unavailable.
        app.logger.exception(
            "Automatic AI worker startup failed"
        )



def login_is_blocked(key):
    now = time.monotonic()

    with attempt_lock:
        recent = [
            t for t in login_attempts.get(key, [])
            if now - t < 900
        ]

        login_attempts[key] = recent
        return len(recent) >= 5


def record_failed_login(key):
    now = time.monotonic()

    with attempt_lock:
        recent = [
            t for t in login_attempts.get(key, [])
            if now - t < 900
        ]

        recent.append(now)
        login_attempts[key] = recent


@app.after_request
def security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    return response


# ---------------- PUBLIC PAGES ----------------

@app.get("/")
def homepage():
    return render_template(
        "home.html",
        owner_name=OWNER_NAME,
        signed_in=current_user() is not None,
    )


@app.get("/home.css")
def home_css():
    return send_from_directory(
        STATIC_DIR,
        "home.css"
    )


@app.route("/signup", methods=["GET", "POST"])
def signup_page():
    if current_user():
        return redirect(url_for("operations"))

    error = None

    if request.method == "POST":
        check_csrf()

        name = request.form.get(
            "full_name", ""
        ).strip()

        email = request.form.get(
            "email", ""
        ).strip().lower()

        password = request.form.get(
            "password", ""
        )

        confirm = request.form.get(
            "confirm_password", ""
        )

        if not 2 <= len(name) <= 100:
            error = "Name must contain 2 to 100 characters."

        elif (
            len(email) > 254
            or not re.fullmatch(
                r"[^@\s]+@[^@\s]+\.[^@\s]+",
                email
            )
        ):
            error = "Enter a valid email address."

        elif not 12 <= len(password) <= 256:
            error = "Password must contain 12 to 256 characters."

        elif password != confirm:
            error = "Passwords do not match."

        elif find_user(email):
            error = "An account with this email already exists."

        else:
            password_hash = generate_password_hash(
                password,
                method="scrypt"
            )

            try:
                with closing(connect_accounts()) as db:
                    with db:
                        db.execute(
                            """
                            INSERT INTO local_users (
                                full_name,
                                email,
                                password_hash,
                                role,
                                is_approved
                            )
                            VALUES (?, ?, ?, 'VIEWER', 1)
                            """,
                            (name, email, password_hash)
                        )

                return redirect(
                    url_for("login_page", registered="active")
                )

            except sqlite3.IntegrityError:
                error = "An account with this email already exists."

    return render_template(
        "auth.html",
        mode="signup",
        error=error,
        csrf=csrf_token()
    )

@app.post("/api/analysis/process-pending")
@login_required
def process_pending_analysis():
    """Queue missing incidents and start the existing AI worker."""

    allowed_origins = {
        "http://localhost:8088",
        "http://127.0.0.1:8088",
    }

    if request.headers.get("Origin", "") not in allowed_origins:
        return jsonify({"error": "Invalid origin"}), 403

    check_csrf()

    path = DATABASE_PATH

    try:
        # Find incidents without an existing AI queue entry.
        uri = path.as_uri() + "?mode=ro"

        with closing(sqlite3.connect(uri, uri=True)) as db:
            missing = db.execute("""
                SELECT printf('INC-%06d', i.id)
                FROM incidents AS i
                WHERE NOT EXISTS (
                    SELECT 1
                    FROM ai_analysis_queue AS q
                    WHERE q.incident_id =
                          printf('INC-%06d', i.id)
                )
                ORDER BY i.id
                LIMIT 50
            """).fetchall()

        queue = AnalysisQueue(db_path=path)

        added = 0

        for (incident_id,) in missing:
            if queue.enqueue(incident_id):
                added += 1

        # Start the existing background Ollama worker.
        worker = start_ai_worker(path)

        with closing(sqlite3.connect(uri, uri=True)) as db:
            pending = db.execute("""
                SELECT COUNT(*)
                FROM ai_analysis_queue
                WHERE status = 'PENDING'
            """).fetchone()[0]

        return jsonify({
            "newly_queued": added,
            "pending_jobs": pending,
            "worker": worker,
            "message": (
                f"{added} new analysis jobs queued. "
                f"{pending} jobs currently pending."
            ),
        })

    except Exception:
        app.logger.exception("Analyze Pending request failed")

        return jsonify({
            "error": "Unable to start pending analysis."
        }), 500


@app.route("/login", methods=["GET", "POST"])
def login_page():
    if current_user():
        return redirect(url_for("operations"))

    error = None

    if request.method == "POST":
        check_csrf()

        email = request.form.get(
            "email", ""
        ).strip().lower()

        password = request.form.get(
            "password", ""
        )

        # Use the loopback client and submitted email for
        # basic local-development throttling.
        key = (
            request.remote_addr or "unknown",
            email
        )

        if login_is_blocked(key):
            error = "Too many attempts. Try again later."

        else:
            user = find_user(email)

            if user and check_password_hash(
                user["password_hash"],
                password
            ):
                with attempt_lock:
                    login_attempts.pop(key, None)

                user_id = user["id"]
                account = get_account(user_id)

                if account is None:
                    return redirect(url_for("login_page"))

                if not account["is_approved"]:
                    return redirect(
                        url_for("login_page", status="pending")
                    )

                establish_session(user_id)
                return redirect(url_for("operations"))

            record_failed_login(key)
            error = "Invalid email or password."

    return render_template(
        "auth.html",
        mode="login",
        error=error,
        csrf=csrf_token()
    )


# ---------------- PROTECTED DASHBOARD ----------------

@app.get("/operations")
@login_required
def operations():
    try:
        start_ai_worker(DATABASE_PATH)
    except Exception:
        app.logger.exception("AI worker recovery failed")

    
    page = (
        STATIC_DIR / "index.html"
    ).read_text(encoding="utf-8")

    page = page.replace(
        "__CSRF_TOKEN__",
        escape(csrf_token(), quote=True)
    )

    return app.response_class(
        page,
        mimetype="text/html"
    )


@app.get("/style.css")
@login_required
def operations_css():
    return send_from_directory(
        STATIC_DIR,
        "style.css"
    )


@app.get("/app.js")
@login_required
def operations_js():
    return send_from_directory(
        STATIC_DIR,
        "app.js"
    )

@app.get("/telecomops-mark.webp")
def telecomops_mark():
    return send_from_directory(
        STATIC_DIR,
        "telecomops-mark.webp"
    )


@app.get("/telecomops-logo.webp")
def telecomops_logo():
    return send_from_directory(
        STATIC_DIR,
        "telecomops-logo.webp"
    )


@app.get("/api/incidents")
@login_required
def incidents_api():
    try:
        return jsonify(
            read_incidents(DATABASE_PATH)
        )

    except Exception:
        app.logger.exception(
            "Incident database read failed"
        )

        return jsonify({
            "error": "Database read failed."
        }), 500


@app.get("/api/worker/status")
@login_required
def worker_status_api():
    """Return AI worker information to the dashboard."""

    try:
        status = get_worker_status()

        if status["status"] in ("STOPPED", "NOT_STARTED"):
            status = start_ai_worker(DATABASE_PATH)

        return jsonify(status)

    except Exception:
        app.logger.exception("Worker status error")

        return jsonify({
            "status": "ERROR",
            "message": "Check server logs."
        }), 500


@app.post("/api/generate")
@login_required
def generate_api():
    allowed_origins = {
        "http://localhost:8088",
        "http://127.0.0.1:8088"
    }

    origin = request.headers.get("Origin", "")

    if origin not in allowed_origins:
        return jsonify({
            "error": "Invalid request origin."
        }), 403

    check_csrf()

    if not generation_lock.acquire(blocking=False):
        return jsonify({
            "error": "Generation already in progress."
        }), 409

    try:
        result = generate_incidents(DATABASE_PATH)
        worker = start_ai_worker(DATABASE_PATH) 
        result["worker"] = worker
        accepted = int(result.get("processed", 0))
        notify_n8n_async(
            event="INCIDENTS_GENERATED",
            count=accepted,
        )
        processed = result.get("processed", 0)

        if processed > 0:
            result["message"] = (
                f"{processed} simulated incidents saved successfully. "
                "Eligible AI jobs will be processed automatically."
            )
        else:
            result["message"] = (
                "No new incidents were saved. "
                "Check the incident-processing results and server logs."
            )
        return jsonify(result)

    except Exception:
        app.logger.exception(
            "Incident generation failed"
        )

        return jsonify({
            "error": "Generation failed. Check server logs "
                     "and verify database before retrying."
        }), 500

    finally:
        generation_lock.release()


@app.post("/logout")
@login_required
def logout():
    check_csrf()
    session.clear()

    return redirect(url_for("homepage"))


@app.get("/api/me")
@login_required
def my_account_api():
    user = current_account()

    if user is None:
        return jsonify({
            "error": "Authentication required"
        }), 401

    return jsonify({
        "actual_role": user["role"],
        "role": effective_role(user),
        "approved": bool(user["is_approved"]),
        "can_generate": (
            effective_role(user) in ("OWNER", "ADMIN", "OPERATOR")
        ),
        "can_analyze": (
            effective_role(user) in ("OWNER", "ADMIN", "OPERATOR")
        ),
    })


@app.route(
    "/api/role-preview",
    methods=["GET", "POST"]
)
@login_required
def role_preview_api():

    user = current_account()

    if user is None:
        return jsonify({
            "error": "Authentication required"
        }), 401

    # Only real Owner/Admin accounts may switch preview roles.
    if user["role"] not in ("OWNER", "ADMIN"):
        return jsonify({
            "error": "Permission denied"
        }), 403

    if request.method == "POST":
        check_csrf()

        data = request.get_json(silent=True) or {}
        selected = data.get("role")

        # Empty value restores original permissions.
        if selected in (None, ""):
            session.pop("role_preview", None)

        elif selected in ("OPERATOR", "VIEWER"):
            session["role_preview"] = selected

        else:
            return jsonify({
                "error": "Invalid preview role"
            }), 400

    return jsonify({
        "actual_role": user["role"],
        "effective_role": effective_role(user),
        "preview_active": (
            effective_role(user) != user["role"]
        ),
    })

# ---------------- START APPLICATION ----------------


def main():
    verify_db(DATABASE_PATH)
    initialize_accounts()
    initialize_password_reset()

    print("TelecomOps Custom Authentication")
    print("Home: http://localhost:8088/")
    print("Sign Up: http://localhost:8088/signup")
    print("Login: http://localhost:8088/login")
    print("Dashboard: http://localhost:8088/operations")

    app.run(
        host="127.0.0.1",
        port=PORT,
        debug=False,
        use_reloader=False,
        threaded=True
    )


if __name__ == "__main__":
    main()
