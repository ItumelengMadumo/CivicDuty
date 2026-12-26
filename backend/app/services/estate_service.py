"""
Rules shared by the estate endpoints.
"""
import uuid
from datetime import timedelta
from typing import Optional, Type, TypeVar

from fastapi import HTTPException, status
from sqlalchemy import exists, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import new_link_code
from app.core.time import utcnow
from app.models.audit import AuditEntry
from app.models.estate import Category, Estate, Invitation, Membership, MemberRole, ReportType, Unit

T = TypeVar("T")

# Only these roles can be chosen to read tip-offs, and a sender can exclude any of them
TIP_OFF_ROLES = (MemberRole.MANAGER, MemberRole.DIRECTOR)

DEFAULT_CATEGORIES = {
    ReportType.MAINTENANCE: [
        ("Roads and paving", "🛣️"), ("Lighting", "💡"), ("Water and drainage", "💧"),
        ("Electrical", "⚡"), ("Gates and fencing", "🚧"), ("Landscaping", "🌳"),
        ("Refuse", "🗑️"), ("Other", "🔧"),
    ],
    ReportType.INCIDENT: [
        ("Break-in or theft", "🚨"), ("Suspicious activity", "👁️"), ("Vehicle accident", "🚗"),
        ("Injury", "🩹"), ("Fire", "🔥"), ("Spill or pollution", "☣️"),
        ("Vandalism", "🔨"), ("Other", "⚠️"),
    ],
}


def not_found(what: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{what} not found")


def bad_request(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


def conflict(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


async def get_owned(db: AsyncSession, model: Type[T], id: uuid.UUID, estate_id: uuid.UUID, what: str) -> T:
    """Load a row by id, treating one that belongs to another estate as missing."""
    row = await db.get(model, id)
    if row is None or row.estate_id != estate_id:
        raise not_found(what)
    return row


async def commit_unique(db: AsyncSession, detail: str) -> None:
    """Commit, reporting a clash with an existing row as a conflict."""
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise conflict(detail)


async def lock_estate(db: AsyncSession, estate_id: uuid.UUID) -> Estate:
    """Hold the estate until commit, for changes that must not run side by side."""
    return (await db.execute(
        select(Estate).where(Estate.id == estate_id).with_for_update().execution_options(populate_existing=True)
    )).scalar_one()


def audit(
    db: AsyncSession,
    estate_id: uuid.UUID,
    actor_id: uuid.UUID,
    action: str,
    target_id: Optional[uuid.UUID] = None,
    **detail
) -> None:
    """Record an action. Saved with the caller's next commit."""
    db.add(AuditEntry(
        estate_id=estate_id, actor_id=actor_id, action=action, target_id=target_id, detail=detail or None
    ))


async def create_estate(db: AsyncSession, name: str, body_name: str) -> Estate:
    estate = Estate(name=name, body_name=body_name, tip_off_code=new_link_code())
    db.add(estate)
    await db.flush()
    for report_type, categories in DEFAULT_CATEGORIES.items():
        for category, icon in categories:
            db.add(Category(estate_id=estate.id, report_type=report_type, name=category, icon=icon))
    return estate


async def create_invitation(
    db: AsyncSession,
    estate_id: uuid.UUID,
    created_by_id: uuid.UUID,
    role: MemberRole,
    unit_id: Optional[uuid.UUID] = None,
    label: Optional[str] = None
) -> Invitation:
    unit = await get_owned(db, Unit, unit_id, estate_id, "Unit") if unit_id else None
    invitation = Invitation(
        id=uuid.uuid4(), estate_id=estate_id, code=new_link_code(), role=role, unit=unit, label=label,
        created_by_id=created_by_id, expires_at=utcnow() + timedelta(days=settings.INVITATION_EXPIRE_DAYS)
    )
    db.add(invitation)
    audit(db, estate_id, created_by_id, "invitation_created", invitation.id, role=role.value, label=label)
    await db.commit()
    return invitation


async def someone_else(db: AsyncSession, member: Membership, condition) -> bool:
    """Whether another active member of the same estate meets the condition."""
    return (await db.execute(select(exists().where(
        Membership.estate_id == member.estate_id,
        Membership.id != member.id,
        Membership.is_active,
        condition
    )))).scalar()
