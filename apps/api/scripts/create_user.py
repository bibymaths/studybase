"""
Create a user (AUTH_MODE=jwt), e.g. the first admin.

    python scripts/create_user.py --username ada --role admin
    echo "$PASSWORD" | python scripts/create_user.py --username ada --role curator --password-stdin

The password is asked for (twice), or read from stdin; it is never an
argument, so it does not end up in the shell history or the process list.
The database comes from DATABASE_URL (or infra/.env, apps/api/.env).
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import os
import sys
from pathlib import Path

_API_DIR = Path(__file__).resolve().parent.parent
if str(_API_DIR) not in sys.path:
    sys.path.insert(0, str(_API_DIR))

from sqlalchemy.exc import IntegrityError  # noqa: E402
from sqlalchemy.ext.asyncio import async_sessionmaker  # noqa: E402

import auth  # noqa: E402
import db_migrate  # noqa: E402
from config import get_settings  # noqa: E402
from database import create_engine_for  # noqa: E402


def read_password(from_stdin: bool) -> str:
    if from_stdin:
        password = sys.stdin.readline().rstrip("\n")
    else:
        password = getpass.getpass("Password: ")
        if getpass.getpass("Again: ") != password:
            raise SystemExit("create_user: the passwords differ")
    if len(password) < auth.MIN_PASSWORD_LENGTH:
        raise SystemExit(f"create_user: use at least {auth.MIN_PASSWORD_LENGTH} characters")
    return password


async def create(url: str, username: str, password: str, role: str) -> None:
    engine = create_engine_for(url)
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            await auth.create_user(session, username, password, role)
            await session.commit()
    except IntegrityError:
        raise SystemExit(f"create_user: user {username!r} exists") from None
    finally:
        await engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description="Create a user (AUTH_MODE=jwt).")
    parser.add_argument("--username", required=True)
    parser.add_argument("--role", choices=auth.ROLES, default="viewer")
    parser.add_argument(
        "--password-stdin", action="store_true", help="Read the password from stdin"
    )
    args = parser.parse_args()
    url = os.environ.get("DATABASE_URL") or get_settings().database_url
    password = read_password(args.password_stdin)
    db_migrate.upgrade_head(url)
    asyncio.run(create(url, args.username, password, args.role))
    print(f"created {args.role} {args.username!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
