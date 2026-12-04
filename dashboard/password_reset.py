
# dashboard/password_reset.py

import hashlib
import os
import secrets
import smtplib
import sqlite3
import ssl
import time

from contextlib import closing
from email.message import EmailMessage
from functools import wraps
from pathlib import Path

from flask import (
    Blueprint, current_app, redirect,
    render_template, request, session, url_for
)
from werkzeug.security import generate_password_hash


reset_bp = Blueprint("password_reset", __name__)

ACCOUNTS_DB = Path(__file__).resolve().parent / "accounts.db"
TOKEN_LIFETIME = 15 * 60
_attempts = {}


def connect_db():
    return sqlite3.connect(ACCOUNTS_DB, timeout=10)


def initialize_password_reset():
    """Create password reset storage without deleting users."""

    with closing(connect_db()) as db:
        with db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS password_resets (
                    token_hash TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    expires_at INTEGER NOT NULL,
                    used_at INTEGER,
                    FOREIGN KEY(user_id) REFERENCES local_users(id)
                )
            """)

            # Invalidate existing sessions after password changes.
            columns = {
                row[1]
                for row in db.execute(
                    "PRAGMA table_info(local_users)"
                )
            }

            if "auth_version" not in columns:
                db.execute("""
                    ALTER TABLE local_users
                    ADD COLUMN auth_version INTEGER NOT NULL DEFAULT 0
                """)


def csrf_helpers():
    # Imported lazily because web_app registers this blueprint.
    from dashboard.web_app import csrf_token, check_csrf
    return csrf_token, check_csrf


def email_ready():
    return all([
        os.getenv("TELECOM_SMTP_EMAIL"),
        os.getenv("TELECOM_SMTP_APP_PASSWORD"),
    ])


def send_reset_email(recipient, reset_url):
    message = EmailMessage()

    sender = os.environ["TELECOM_SMTP_EMAIL"]
    password = os.environ["TELECOM_SMTP_APP_PASSWORD"]

    message["From"] = sender
    message["To"] = recipient
    message["Subject"] = "TelecomOps — Reset Your Password"

    message.set_content(
        "A password reset was requested for your TelecomOps account.\n\n"
        f"Reset your password:\n{reset_url}\n\n"
        "This link expires in 15 minutes and works only once.\n"
        "If you did not request it, ignore this email."
    )

    with smtplib.SMTP_SSL(
        "smtp.gmail.com",
        465,
        context=ssl.create_default_context(),
        timeout=15
    ) as smtp:
        smtp.login(sender, password)
        smtp.send_message(message)


def allow_request(email):
    """Simple per-account cooldown for local testing."""

    now = time.monotonic()
    key = (request.remote_addr or "unknown", email)

    previous = _attempts.get(key, 0)

    if now - previous < 60:
        return False

    _attempts[key] = now
    return True


@reset_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    csrf_token, check_csrf = csrf_helpers()

    message = None
    error = None

    if request.method == "POST":
        check_csrf()

        if not email_ready():
            error = "Password recovery email is not configured yet."
        else:
            email = request.form.get(
                "email", ""
            ).strip().lower()

            # Generic response prevents account enumeration.
            message = (
                "If an account exists for this email, "
                "a password reset link will be sent."
            )

            if email and len(email) <= 254 and allow_request(email):
                try:
                    with closing(connect_db()) as db:
                        db.row_factory = sqlite3.Row
                        user = db.execute(
                            "SELECT id FROM local_users WHERE email = ?",
                            (email,)
                        ).fetchone()

                    if user:
                        token = secrets.token_urlsafe(32)
                        token_hash = hashlib.sha256(
                            token.encode("utf-8")
                        ).hexdigest()

                        expires = int(time.time()) + TOKEN_LIFETIME

                        with closing(connect_db()) as db:
                            with db:
                                db.execute("""
                                    INSERT INTO password_resets (
                                        token_hash, user_id, expires_at
                                    )
                                    VALUES (?, ?, ?)
                                """, (token_hash, user["id"], expires))

                        link = url_for(
                            "password_reset.reset_password",
                            token=token,
                            _external=True
                        )

                        send_reset_email(email, link)

                except Exception:
                    current_app.logger.exception(
                        "Password reset email could not be sent"
                    )

    return render_template(
        "password_recovery.html",
        mode="request",
        csrf=csrf_token(),
        message=message,
        error=error
    )


@reset_bp.route(
    "/reset-password/<token>",
    methods=["GET", "POST"]
)
def reset_password(token):
    csrf_token, check_csrf = csrf_helpers()

    if len(token) > 200:
        return "Invalid password reset link.", 400

    token_hash = hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()

    with closing(connect_db()) as db:
        record = db.execute("""
            SELECT user_id, expires_at, used_at
            FROM password_resets
            WHERE token_hash = ?
        """, (token_hash,)).fetchone()

    if (
        not record
        or record[2] is not None
        or record[1] <= int(time.time())
    ):
        return "This password reset link is invalid or expired.", 400

    error = None

    if request.method == "POST":
        check_csrf()

        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")

        if not 12 <= len(password) <= 256:
            error = "Password must contain 12 to 256 characters."

        elif password != confirm:
            error = "Passwords do not match."

        else:
            new_hash = generate_password_hash(
                password, method="scrypt"
            )

            with closing(connect_db()) as db:
                try:
                    db.execute("BEGIN IMMEDIATE")

                    now = int(time.time())

                    updated = db.execute("""
                        UPDATE password_resets
                        SET used_at = ?
                        WHERE token_hash = ?
                          AND used_at IS NULL
                          AND expires_at > ?
                    """, (now, token_hash, now))

                    if updated.rowcount != 1:
                        db.rollback()
                        return "Reset link already used or expired.", 400

                    db.execute("""
                        UPDATE local_users
                        SET password_hash = ?,
                            auth_version = auth_version + 1
                        WHERE id = ?
                    """, (new_hash, record[0]))

                    # Revoke other outstanding reset links.
                    db.execute("""
                        UPDATE password_resets
                        SET used_at = ?
                        WHERE user_id = ? AND used_at IS NULL
                    """, (now, record[0]))

                    db.commit()

                except Exception:
                    db.rollback()
                    raise

            session.clear()

            return redirect(url_for("login_page"))

    return render_template(
        "password_recovery.html",
        mode="reset",
        csrf=csrf_token(),
        error=error,
        token=token
    )
