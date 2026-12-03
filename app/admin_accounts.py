"""Provision or revoke administrator access without a portal user-management screen.

Usage: python -m app.admin_accounts admin@example.edu
       python -m app.admin_accounts --revoke admin@example.edu
"""

import argparse
from getpass import getpass

from app.auth import create_account
from app.main import DATABASE_PATH, create_database


def main():
    parser = argparse.ArgumentParser(description="Provision an Image Forensics administrator account.")
    parser.add_argument("username", help="Account username or email")
    parser.add_argument("--revoke", action="store_true", help="Change this account back to regular user access")
    args = parser.parse_args()
    create_database()
    username = args.username.strip().casefold()
    if args.revoke:
        import sqlite3
        with sqlite3.connect(DATABASE_PATH) as database:
            changed = database.execute("UPDATE accounts SET role='user' WHERE username=? AND role='admin'", (username,)).rowcount
        print("Administrator access removed." if changed else "No matching administrator account.")
        return
    password = getpass("New administrator password (10+ characters): ")
    confirm = getpass("Confirm password: ")
    if len(password) < 10 or password != confirm:
        raise SystemExit("Passwords must match and contain at least 10 characters.")
    try:
        create_account(DATABASE_PATH, username, password, role="admin")
    except Exception as error:
        raise SystemExit(f"Could not create administrator: {error}") from error
    print(f"Administrator account created for {username}.")


if __name__ == "__main__":
    main()
