
# dashboard/access_control.py

import sqlite3
from contextlib import closing
from pathlib import Path

from flask import session


ACCOUNTS_DB = Path(__file__).resolve().parent / "accounts.db"

ROLES = ("OWNER", "ADMIN", "OPERATOR", "VIEWER")


def connection():
    db = sqlite3.connect(ACCOUNTS_DB, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA busy_timeout = 5000")
    return db


def initialize_rbac():
    """Upgrade existing accounts without deleting data."""

    with closing(connection()) as db:
        with db:
            columns = {
                row["name"]
                for row in db.execute(
                    "PRAGMA table_info(local_users)"
                )
            }

            if not columns:
                raise RuntimeError(
                    "local_users table is missing. "
                    "Initialize accounts first."
                )

            if "role" not in columns:
                db.execute("""
                    ALTER TABLE local_users
                    ADD COLUMN role TEXT NOT NULL
                    DEFAULT 'VIEWER'
                """)

            if "is_approved" not in columns:
                db.execute("""
                    ALTER TABLE local_users
                    ADD COLUMN is_approved INTEGER NOT NULL
                    DEFAULT 0
                """)

            if "auth_version" not in columns:
                db.execute("""
                    ALTER TABLE local_users
                    ADD COLUMN auth_version INTEGER NOT NULL
                    DEFAULT 0
                """)


def get_account(user_id):
    with closing(connection()) as db:
        row = db.execute("""
            SELECT id, full_name, email,
                   role, is_approved, auth_version
            FROM local_users
            WHERE id = ?
        """, (user_id,)).fetchone()

    return dict(row) if row else None


def current_account():
    user_id = session.get("user_id")

    if user_id is None:
        return None

    user = get_account(user_id)

    if not user:
        return None

    # Role and approval status are always read
    # from SQLite, not trusted from the browser.
    if not user["is_approved"]:
        return None

    if user["role"] not in ROLES:
        return None

    if session.get("auth_version") != user["auth_version"]:
        return None

    return user


def effective_role(user):
    """
    Return the role currently being tested.
    The actual role stored in SQLite never changes.
    """

    if not user:
        return None

    actual_role = user["role"]

    # Only privileged accounts may preview other roles.
    if actual_role not in ("OWNER", "ADMIN"):
        return actual_role

    preview = session.get("role_preview")

    if preview in ("OPERATOR", "VIEWER"):
        return preview

    return actual_role


def permission_allowed(user, permission):
    if not user:
        return False

    role = effective_role(user)

    permissions = {
        "view_noc": set(ROLES),
        "generate": {"OWNER", "ADMIN", "OPERATOR"},
        "analyze": {"OWNER", "ADMIN", "OPERATOR"},
    }

    return role in permissions.get(permission, set())
