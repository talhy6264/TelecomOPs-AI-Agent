
# dashboard/bootstrap_owner.py

import getpass
import sqlite3
from contextlib import closing

from dashboard.acess_control import (
    connection,
    initialize_rbac,
)


def main():
    initialize_rbac()

    email = input(
        "Existing Owner account email: "
    ).strip().lower()

    password = getpass.getpass(
        "Confirm existing account password: "
    )

    from werkzeug.security import check_password_hash

    with closing(connection()) as db:
        db.row_factory = sqlite3.Row

        row = db.execute("""
            SELECT id, email, password_hash
            FROM local_users
            WHERE email = ?
        """, (email,)).fetchone()

        if not row or not check_password_hash(
            row["password_hash"], password
        ):
            raise SystemExit(
                "Account or password invalid. "
                "Owner assignment cancelled."
            )

        existing = db.execute("""
            SELECT id FROM local_users
            WHERE role = 'OWNER' AND is_approved = 1
        """).fetchone()

        if existing:
            raise SystemExit(
                "An approved Owner already exists. "
                "Owner reassignment requires a separate recovery process."
            )

        with db:
            db.execute("""
                UPDATE local_users
                SET role = 'OWNER',
                    is_approved = 1,
                    auth_version = auth_version + 1
                WHERE id = ?
            """, (row["id"],))

    print("Owner account activated successfully.")


if __name__ == "__main__":
    main()
