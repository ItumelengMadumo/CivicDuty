"""
Signing in, and joining an estate by invitation.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, get_current_user, hash_password, verify_password
from app.core.time import utcnow
from app.db.session import get_db
from app.models.estate import Estate, Invitation, Membership
from app.models.user import User
from app.schemas.estate import (
    InvitationPreview,
    LoginRequest,
    MembershipResponse,
    NewAccount,
    PasswordChange,
    ProfileResponse,
    TokenResponse,
)
from app.services.estate_service import audit, bad_request, conflict

router = APIRouter(tags=["Accounts"])

# Checked when the email is unknown, so that the reply takes as long either way
UNKNOWN_USER_HASH = hash_password("no such user")


@router.post("/auth/login", response_model=TokenResponse)
async def login(request: LoginRequest, db: AsyncSession = Depends(get_db)):
    user = (await db.execute(select(User).where(User.email == request.email))).scalar_one_or_none()
    matches = await run_in_threadpool(
        verify_password, request.password, user.password_hash if user else UNKNOWN_USER_HASH
    )
    if not user or not matches or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Wrong email or password")
    user.last_active = utcnow()
    await db.commit()
    return TokenResponse(access_token=create_access_token(user.id))


@router.get("/auth/me", response_model=ProfileResponse)
async def get_profile(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """The signed-in person and the estates they belong to."""
    memberships = (await db.execute(
        select(Membership).join(Membership.estate)
        .where(Membership.user_id == user.id, Membership.is_active, Estate.is_active)
        .order_by(Estate.name)
    )).scalars().all()
    return ProfileResponse(
        id=user.id, email=user.email, display_name=user.display_name, phone=user.phone,
        is_platform_admin=user.is_platform_admin,
        memberships=[MembershipResponse.model_validate(m) for m in memberships]
    )


@router.post("/auth/password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    request: PasswordChange,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if not await run_in_threadpool(verify_password, request.current_password, user.password_hash):
        raise bad_request("Your current password is wrong")
    user.password_hash = await run_in_threadpool(hash_password, request.new_password)
    await db.commit()


async def _usable_invitation(db: AsyncSession, code: str, lock: bool = False) -> Invitation:
    query = select(Invitation).join(Invitation.estate).where(
        Invitation.code == code,
        Invitation.accepted_at.is_(None),
        Invitation.expires_at > utcnow(),
        Estate.is_active
    )
    if lock:
        query = query.with_for_update(of=Invitation)
    invitation = (await db.execute(query)).scalar_one_or_none()
    if not invitation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="This invitation has been used or has expired"
        )
    return invitation


async def _join(db: AsyncSession, invitation: Invitation, user: User) -> None:
    """Give the user the invited role, and use up the invitation."""
    member = (await db.execute(select(Membership).where(
        Membership.estate_id == invitation.estate_id, Membership.user_id == user.id
    ))).scalar_one_or_none()
    if member and member.is_active:
        raise conflict("You already belong to this estate")
    if not member:
        member = Membership(estate_id=invitation.estate_id, user_id=user.id)
        db.add(member)
    member.role = invitation.role
    member.unit_id = invitation.unit_id
    member.handles_tip_offs = False
    member.is_active = True
    invitation.accepted_at = utcnow()
    await db.flush()
    audit(db, invitation.estate_id, user.id, "member_joined", member.id, role=member.role.value)


@router.get("/invitations/{code}", response_model=InvitationPreview)
async def preview_invitation(code: str, db: AsyncSession = Depends(get_db)):
    invitation = await _usable_invitation(db, code)
    return InvitationPreview(
        estate_name=invitation.estate.name,
        role=invitation.role,
        unit_name=invitation.unit.name if invitation.unit else None
    )


@router.post("/invitations/{code}/register", response_model=TokenResponse)
async def register(code: str, request: NewAccount, db: AsyncSession = Depends(get_db)):
    """Create an account and join. There is no way to sign up without an invitation."""
    invitation = await _usable_invitation(db, code, lock=True)
    if (await db.execute(select(User.id).where(User.email == request.email))).scalar():
        raise conflict("You already have an account. Sign in to accept the invitation")
    user = User(
        email=request.email, display_name=request.display_name, phone=request.phone,
        password_hash=await run_in_threadpool(hash_password, request.password)
    )
    db.add(user)
    await db.flush()
    await _join(db, invitation, user)
    await db.commit()
    return TokenResponse(access_token=create_access_token(user.id))


@router.post("/invitations/{code}/accept", status_code=status.HTTP_204_NO_CONTENT)
async def accept_invitation(
    code: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Join with the account that is signed in."""
    await _join(db, await _usable_invitation(db, code, lock=True), user)
    await db.commit()
