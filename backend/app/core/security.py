"""
Security utilities for authentication and authorization.
"""
from datetime import timedelta
from typing import Optional, Union
from jose import JWTError, jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
import hashlib
import secrets
import uuid

import bcrypt

from app.core.config import settings
from app.core.time import utcnow
from app.db.session import get_db
from app.models.user import User, UserStatus

security = HTTPBearer(auto_error=False)


def create_access_token(
    subject: Union[str, int],
    token_type: str = "user",
    expires_delta: Optional[timedelta] = None
) -> str:
    """Create a JWT access token."""
    if expires_delta:
        expire = utcnow() + expires_delta
    else:
        expire = utcnow() + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    
    to_encode = {
        "sub": str(subject),
        "type": token_type,
        "exp": expire,
        "iat": utcnow()
    }
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_anonymous_token(user_id: Union[str, uuid.UUID]) -> str:
    """Create a long-lived token for an anonymous user."""
    expire = utcnow() + timedelta(days=settings.ANONYMOUS_TOKEN_EXPIRE_DAYS)
    
    to_encode = {
        "sub": str(user_id),
        "type": "anonymous",
        "exp": expire,
        "iat": utcnow()
    }
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def verify_token(token: str) -> Optional[dict]:
    """Verify and decode a JWT token."""
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        return payload
    except JWTError:
        return None


def hash_device_fingerprint(fingerprint: str) -> str:
    """Create a secure hash of a device fingerprint."""
    return hashlib.sha256(f"{fingerprint}{settings.SECRET_KEY}".encode()).hexdigest()


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against its hash."""
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except ValueError:
        return False


def get_password_hash(password: str) -> str:
    """Hash a password."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def generate_verification_code() -> str:
    """Generate a 6-digit verification code."""
    return "".join([str(secrets.randbelow(10)) for _ in range(6)])


class TokenData:
    """Token data container."""
    def __init__(self, subject: str, token_type: str, is_anonymous: bool = False):
        self.subject = subject
        self.token_type = token_type
        self.is_anonymous = is_anonymous


async def get_current_token(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)
) -> Optional[TokenData]:
    """Extract and validate the current token."""
    if not credentials:
        return None
    
    payload = verify_token(credentials.credentials)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    return TokenData(
        subject=payload.get("sub"),
        token_type=payload.get("type"),
        is_anonymous=payload.get("type") == "anonymous"
    )


async def require_auth(
    token_data: Optional[TokenData] = Depends(get_current_token),
    db: AsyncSession = Depends(get_db)
) -> TokenData:
    """Require a token (anonymous or identified) belonging to an active account."""
    if not token_data:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # Checked on every request so that a ban takes effect before the token expires
    try:
        user = await db.get(User, uuid.UUID(token_data.subject))
    except ValueError:
        user = None
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account not found",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if user.status != UserStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Account is {user.status.value}"
        )
    return token_data


async def require_identified_user(
    token_data: TokenData = Depends(require_auth)
) -> TokenData:
    """Require an identified (non-anonymous) user."""
    if token_data.is_anonymous:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Identified account required for this action"
        )
    return token_data
