"""Admin CLI.

    python -m app.cli create-user <username> [--role owner|staff] [--name "Full Name"]
    python -m app.cli reset-password <username>
    python -m app.cli seed
"""
import argparse
import getpass
import sys

from sqlalchemy import select

from .database import SessionLocal
from .models import User
from .security import hash_password
from .seed import bootstrap


def _password() -> str:
    p1 = getpass.getpass("New password (min 6 chars): ")
    p2 = getpass.getpass("Repeat password: ")
    if p1 != p2 or len(p1) < 6:
        sys.exit("Passwords do not match or too short")
    return p1


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    cu = sub.add_parser("create-user")
    cu.add_argument("username")
    cu.add_argument("--role", default="owner", choices=["owner", "staff"])
    cu.add_argument("--name", default="")
    rp = sub.add_parser("reset-password")
    rp.add_argument("username")
    sub.add_parser("seed")
    a = ap.parse_args()

    with SessionLocal() as db:
        if a.cmd == "seed":
            bootstrap(db)
            print("Seed complete")
        elif a.cmd == "create-user":
            if db.execute(select(User).where(User.username == a.username)).first():
                sys.exit("User already exists")
            db.add(User(username=a.username, full_name=a.name, role=a.role, password_hash=hash_password(_password())))
            db.commit()
            print(f"Created {a.role} '{a.username}'")
        elif a.cmd == "reset-password":
            u = db.execute(select(User).where(User.username == a.username)).scalar_one_or_none()
            if not u:
                sys.exit("No such user")
            u.password_hash = hash_password(_password())
            db.commit()
            print("Password updated")


if __name__ == "__main__":
    main()
