"""
Running the platform: creating estates and inviting their first manager.
"""
import uuid
from typing import List

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import require_platform_admin
from app.db.session import get_db
from app.models.estate import Estate, MemberRole
from app.models.user import User
from app.schemas.estate import EstateCreate, EstateStatusUpdate, EstateSummary, InvitationResponse
from app.services.estate_service import audit, create_estate, create_invitation, not_found

router = APIRouter(prefix="/platform/estates", tags=["Platform"])


class NewEstateResponse(BaseModel):
    estate: EstateSummary
    manager_invitation: InvitationResponse


async def _get_estate(db: AsyncSession, estate_id: uuid.UUID) -> Estate:
    estate = await db.get(Estate, estate_id)
    if not estate:
        raise not_found("Estate")
    return estate


@router.get("", response_model=List[EstateSummary])
async def list_estates(
    admin: User = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db)
):
    return (await db.execute(select(Estate).order_by(Estate.name))).scalars().all()


@router.post("", response_model=NewEstateResponse, status_code=status.HTTP_201_CREATED)
async def add_estate(
    request: EstateCreate,
    admin: User = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db)
):
    estate = await create_estate(db, request.name, request.body_name)
    audit(db, estate.id, admin.id, "estate_created", estate.id)
    invitation = await create_invitation(db, estate.id, admin.id, MemberRole.MANAGER, label="First manager")
    return NewEstateResponse(
        estate=EstateSummary.model_validate(estate),
        manager_invitation=InvitationResponse.model_validate(invitation)
    )


@router.post("/{estate_id}/manager-invitation", response_model=InvitationResponse, status_code=status.HTTP_201_CREATED)
async def invite_manager(
    estate_id: uuid.UUID,
    admin: User = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db)
):
    """For an estate whose manager lost their invitation or left. The estate sees this in its audit log."""
    estate = await _get_estate(db, estate_id)
    return await create_invitation(db, estate.id, admin.id, MemberRole.MANAGER, label="From platform support")


@router.patch("/{estate_id}", response_model=EstateSummary)
async def set_estate_status(
    estate_id: uuid.UUID,
    request: EstateStatusUpdate,
    admin: User = Depends(require_platform_admin),
    db: AsyncSession = Depends(get_db)
):
    """Suspend or restore an estate. Nobody can open a suspended one, and nothing is deleted."""
    estate = await _get_estate(db, estate_id)
    estate.is_active = request.is_active
    audit(db, estate.id, admin.id, "estate_restored" if request.is_active else "estate_suspended", estate.id)
    await db.commit()
    return estate
