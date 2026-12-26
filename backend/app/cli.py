"""
Command line tools.

    python -m app.cli create-admin admin@example.com
"""
import argparse
import asyncio
import getpass
import os

from app.core.security import get_password_hash
from app.db.session import AsyncSessionLocal, engine
from app.models.user import User, UserRole
from app.schemas.user import UserRegisterRequest
from app.services.user_service import UserService


async def create_admin(email: str, password: str) -> str:
    """Create an admin, or promote an existing account and reset its password."""
    request = UserRegisterRequest(email=email, password=password)
    async with AsyncSessionLocal() as db:
        user = await UserService(db).get_by_email(request.email)
        created = user is None
        if created:
            user = User(email=request.email.lower())
            db.add(user)
        user.password_hash = get_password_hash(request.password)
        user.role = UserRole.ADMIN
        await db.commit()
    await engine.dispose()
    return f"{'Created' if created else 'Updated'} admin {request.email}"


def main() -> None:
    parser = argparse.ArgumentParser(prog="app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    admin = commands.add_parser("create-admin", help="create the first admin account")
    admin.add_argument("email")
    args = parser.parse_args()
    
    password = os.environ.get("ADMIN_PASSWORD") or getpass.getpass("Password: ")
    print(asyncio.run(create_admin(args.email, password)))


if __name__ == "__main__":
    main()
