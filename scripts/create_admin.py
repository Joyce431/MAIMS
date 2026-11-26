#!/usr/bin/env python3
"""
Create an admin or expert user interactively.
Usage:
    python scripts/create_admin.py
    python scripts/create_admin.py --role expert --username expert1
"""
import argparse
import getpass
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app
from app.extensions import db
from app.models import User


def prompt(msg, default=None, secret=False):
    suffix = f" [{default}]" if default else ""
    while True:
        if secret:
            val = getpass.getpass(msg + suffix + ": ").strip()
        else:
            val = input(msg + suffix + ": ").strip()
        if val:
            return val
        if default:
            return default


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--username", help="Skip prompt")
    parser.add_argument("--role", choices=["admin", "expert"], default=None)
    args = parser.parse_args()

    app = create_app()
    with app.app_context():
        username = args.username or prompt("Username").lower()
        if User.query.filter_by(username=username).first():
            print(f"✗ User '{username}' already exists.")
            sys.exit(1)

        role = args.role or prompt("Role (admin|expert)", default="admin")
        full_name = prompt("Full name")
        phone = prompt("Phone (optional)", default="")
        password = prompt("Password (min 8 chars)", secret=True)

        if len(password) < 8:
            print("✗ Password must be at least 8 characters.")
            sys.exit(1)

        u = User(
            username=username,
            full_name=full_name,
            phone=phone or None,
            role=role,
            is_verified=True,
            language="en",
        )
        u.set_password(password)
        db.session.add(u)
        db.session.commit()

        print(f"\n✓ Created {role}: {username}")
        print(f"  Full name: {full_name}")
        print(f"  Log in at /auth/login")


if __name__ == "__main__":
    main()