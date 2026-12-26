"""
Command line tools.

    python -m app.cli create-admin admin@example.com
"""
import argparse
import asyncio
import getpass
import os

from sqlalchemy import select

from app.core.security import hash_password
from app.db.session import AsyncSessionLocal, engine
from app.models.user import User
from app.schemas.estate import NewAccount


async def create_admin(email: str, password: str) -> str:
    """Create a platform admin, or promote an existing account and reset its password."""
    account = NewAccount(email=email, password=password, display_name="Platform admin")
    async with AsyncSessionLocal() as db:
        user = (await db.execute(select(User).where(User.email == account.email))).scalar_one_or_none()
        created = user is None
        if created:
            user = User(email=account.email, display_name=account.display_name)
            db.add(user)
        user.password_hash = hash_password(account.password)
        user.is_platform_admin = True
        user.is_active = True
        await db.commit()
    await engine.dispose()
    return f"{'Created' if created else 'Updated'} platform admin {account.email}"


def main() -> None:
    parser = argparse.ArgumentParser(prog="app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    admin = commands.add_parser("create-admin", help="create a platform admin account")
    admin.add_argument("email")
    args = parser.parse_args()
    
    password = os.environ.get("ADMIN_PASSWORD") or getpass.getpass("Password: ")
    print(asyncio.run(create_admin(args.email, password)))


if __name__ == "__main__":
    main()
