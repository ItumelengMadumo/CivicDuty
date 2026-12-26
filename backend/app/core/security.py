"""
Passwords, tokens and access checks.
"""
import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Optional

import bcrypt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.time import utcnow
from app.db.session import get_db
from app.models.estate import Estate, Membership, MemberRole
from app.models.user import User

bearer = HTTPBearer(auto_error=False)

# No 0, O, 1, I or L, because people copy case codes by hand
CASE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(user_id: uuid.UUID) -> str:
    expire = utcnow() + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    return jwt.encode({"sub": str(user_id), "exp": expire}, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def new_link_code() -> str:
    """An unguessable code for invitation and tip-off links."""
    return secrets.token_urlsafe(18)


def new_case_code() -> str:
    """A code the sender of a tip-off keeps, such as K7QP-2MXA-9RTE-4HWB (79 bits)."""
    return "-".join("".join(secrets.choice(CASE_ALPHABET) for _ in range(4)) for _ in range(4))


def hash_case_code(code: str) -> str:
    normalized = "".join(c for c in code.upper() if c.isalnum())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer),
    db: AsyncSession = Depends(get_db)
) -> User:
    """The signed-in user. Checked on every request, so deactivating someone is immediate."""
    user = None
    if credentials:
        try:
            payload = jwt.decode(credentials.credentials, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
            user = await db.get(User, uuid.UUID(payload["sub"]))
        except (JWTError, KeyError, ValueError):
            pass
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Please sign in",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


async def require_platform_admin(user: User = Depends(get_current_user)) -> User:
    if not user.is_platform_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Platform admin access required")
    return user


async def get_membership(
    estate_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> Membership:
    """
    The user's active membership of the estate in the URL.
    
    Every estate route depends on this. Outsiders get the same answer whether or
    not the estate exists.
    """
    membership = (await db.execute(
        select(Membership).join(Membership.estate).where(
            Membership.estate_id == estate_id,
            Membership.user_id == user.id,
            Membership.is_active,
            Estate.is_active
        )
    )).scalar_one_or_none()
    if not membership:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Estate not found")
    return membership


@dataclass(frozen=True)
class RequireRole:
    """Dependency that only lets the given roles through."""
    roles: tuple
    
    async def __call__(self, membership: Membership = Depends(get_membership)) -> Membership:
        if membership.role not in self.roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Your role does not allow this")
        return membership


require_manager = RequireRole((MemberRole.MANAGER,))
require_oversight = RequireRole((MemberRole.MANAGER, MemberRole.DIRECTOR))


async def require_tip_off_handler(membership: Membership = Depends(get_membership)) -> Membership:
    if not membership.handles_tip_offs:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only tip-off handlers can do this")
    return membership
