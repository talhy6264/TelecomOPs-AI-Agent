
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


def permission_allowed(user, permission):
    if not user:
        return False

    role = user["role"]

    permissions = {
        "view_noc": set(ROLES),
        "generate": {"OWNER", "ADMIN", "OPERATOR"},
        "analyze": {"OWNER", "ADMIN", "OPERATOR"},
        "manage_users": {"OWNER", "ADMIN"},
        "manage_admins": {"OWNER"},
    }

    return role in permissions.get(permission, set())


def update_account(actor, target_id, role, approved):
    """Change a user's permissions transactionally."""

    if role not in ROLES:
        raise ValueError("Invalid role.")

    if not permission_allowed(actor, "manage_users"):
        raise PermissionError("Insufficient permissions.")

    with closing(connection()) as db:
        db.execute("BEGIN IMMEDIATE")

        try:
            target = db.execute("""
                SELECT id, role
                FROM local_users
                WHERE id = ?
            """, (target_id,)).fetchone()

            if not target:
                raise ValueError("Account not found.")

            if target["role"] == "OWNER":
                raise PermissionError(
                    "Owner account cannot be modified here."
                )

            if target_id == actor["id"]:
                raise PermissionError(
                    "You cannot modify your own account here."
                )

            if actor["role"] == "ADMIN":
                if target["role"] == "ADMIN":
                    raise PermissionError(
                        "Admins cannot modify other admins."
                    )

                if role not in ("OPERATOR", "VIEWER"):
                    raise PermissionError(
                        "Only Owner can assign Admin."
                    )

            db.execute("""
                UPDATE local_users
                SET role = ?,
                    is_approved = ?,
                    auth_version = auth_version + 1
                WHERE id = ?
            """, (role, int(bool(approved)), target_id))

            db.commit()

        except Exception:
            db.rollback()
            raise


def list_accounts():
    with closing(connection()) as db:
        return [
            dict(row)
            for row in db.execute("""
                SELECT id, full_name, email,
                       role, is_approved, created_at
                FROM local_users
                ORDER BY is_approved ASC, id DESC
            """)
        ]
