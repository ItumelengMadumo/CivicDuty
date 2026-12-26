"""
One estate: its layout, its people and its audit log.
"""
import uuid
from typing import List

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import exists, false, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_membership, new_link_code, require_manager, require_oversight
from app.core.time import utcnow
from app.db.session import get_db
from app.models.audit import AuditEntry
from app.models.estate import Category, Invitation, Membership, MemberRole, Unit, Zone
from app.models.tip_off import TipOffExclusion
from app.models.user import User
from app.schemas.estate import (
    AuditResponse,
    CategoryCreate,
    CategoryResponse,
    CategoryUpdate,
    EstateSetup,
    EstateSummary,
    EstateUpdate,
    InvitationCreate,
    InvitationResponse,
    MemberResponse,
    MemberUpdate,
    PersonResponse,
    TipOffCodeResponse,
    UnitCreate,
    UnitResponse,
    UnitUpdate,
    ZoneCreate,
    ZoneResponse,
    ZoneUpdate,
)
from app.services.estate_service import (
    TIP_OFF_ROLES,
    audit,
    bad_request,
    commit_unique,
    conflict,
    create_invitation,
    get_owned,
    lock_estate,
    someone_else,
)

router = APIRouter(prefix="/estates/{estate_id}", tags=["Estates"])


def _apply(row, changes: dict) -> None:
    for field, value in changes.items():
        setattr(row, field, value)


# --- The estate and its layout ---

@router.get("", response_model=EstateSetup)
async def get_estate(me: Membership = Depends(get_membership), db: AsyncSession = Depends(get_db)):
    async def rows(model, *order):
        return (await db.execute(
            select(model).where(model.estate_id == me.estate_id).order_by(*order)
        )).scalars().all()
    
    zones = await rows(Zone, Zone.name)
    units = await rows(Unit, Unit.name)
    categories = await rows(Category, Category.report_type, Category.name)
    takes_tip_offs = (await db.execute(select(exists().where(
        Membership.estate_id == me.estate_id, Membership.is_active, Membership.handles_tip_offs
    )))).scalar()
    return EstateSetup(
        estate=EstateSummary.model_validate(me.estate),
        zones=[ZoneResponse.model_validate(z) for z in zones],
        units=[UnitResponse.model_validate(u) for u in units],
        categories=[CategoryResponse.model_validate(c) for c in categories],
        takes_tip_offs=takes_tip_offs,
        tip_off_code=me.estate.tip_off_code if takes_tip_offs or me.role == MemberRole.MANAGER else None
    )


@router.patch("", response_model=EstateSummary)
async def update_estate(
    request: EstateUpdate,
    me: Membership = Depends(require_manager),
    db: AsyncSession = Depends(get_db)
):
    changes = request.changes()
    _apply(me.estate, changes)
    audit(db, me.estate_id, me.user_id, "estate_updated", me.estate_id, **changes)
    await db.commit()
    return me.estate


@router.post("/tip-off-code", response_model=TipOffCodeResponse)
async def replace_tip_off_code(me: Membership = Depends(require_manager), db: AsyncSession = Depends(get_db)):
    """Make a new tip-off link. The old link and posters stop working, existing cases do not."""
    me.estate.tip_off_code = new_link_code()
    audit(db, me.estate_id, me.user_id, "tip_off_link_replaced")
    await db.commit()
    return TipOffCodeResponse(tip_off_code=me.estate.tip_off_code)


@router.post("/zones", response_model=ZoneResponse, status_code=status.HTTP_201_CREATED)
async def add_zone(
    request: ZoneCreate,
    me: Membership = Depends(require_manager),
    db: AsyncSession = Depends(get_db)
):
    zone = Zone(estate_id=me.estate_id, **request.model_dump())
    db.add(zone)
    await commit_unique(db, "There is already a zone with this name")
    return zone


@router.patch("/zones/{zone_id}", response_model=ZoneResponse)
async def update_zone(
    zone_id: uuid.UUID,
    request: ZoneUpdate,
    me: Membership = Depends(require_manager),
    db: AsyncSession = Depends(get_db)
):
    zone = await get_owned(db, Zone, zone_id, me.estate_id, "Zone")
    _apply(zone, request.changes())
    await commit_unique(db, "There is already a zone with this name")
    return zone


@router.post("/units", response_model=UnitResponse, status_code=status.HTTP_201_CREATED)
async def add_unit(
    request: UnitCreate,
    me: Membership = Depends(require_manager),
    db: AsyncSession = Depends(get_db)
):
    if request.zone_id:
        await get_owned(db, Zone, request.zone_id, me.estate_id, "Zone")
    unit = Unit(estate_id=me.estate_id, **request.model_dump())
    db.add(unit)
    await commit_unique(db, "There is already a unit with this name")
    return unit


@router.patch("/units/{unit_id}", response_model=UnitResponse)
async def update_unit(
    unit_id: uuid.UUID,
    request: UnitUpdate,
    me: Membership = Depends(require_manager),
    db: AsyncSession = Depends(get_db)
):
    unit = await get_owned(db, Unit, unit_id, me.estate_id, "Unit")
    if request.zone_id:
        await get_owned(db, Zone, request.zone_id, me.estate_id, "Zone")
    _apply(unit, request.changes())
    await commit_unique(db, "There is already a unit with this name")
    return unit


@router.post("/categories", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED)
async def add_category(
    request: CategoryCreate,
    me: Membership = Depends(require_manager),
    db: AsyncSession = Depends(get_db)
):
    category = Category(estate_id=me.estate_id, **request.model_dump())
    db.add(category)
    await commit_unique(db, "There is already a category with this name")
    return category


@router.patch("/categories/{category_id}", response_model=CategoryResponse)
async def update_category(
    category_id: uuid.UUID,
    request: CategoryUpdate,
    me: Membership = Depends(require_manager),
    db: AsyncSession = Depends(get_db)
):
    category = await get_owned(db, Category, category_id, me.estate_id, "Category")
    _apply(category, request.changes())
    await commit_unique(db, "There is already a category with this name")
    return category


# --- People ---

@router.get("/members", response_model=List[MemberResponse])
async def list_members(me: Membership = Depends(require_oversight), db: AsyncSession = Depends(get_db)):
    return (await db.execute(
        select(Membership).join(Membership.user)
        .where(Membership.estate_id == me.estate_id).order_by(User.display_name)
    )).scalars().all()


@router.patch("/members/{member_id}", response_model=MemberResponse)
async def update_member(
    member_id: uuid.UUID,
    request: MemberUpdate,
    me: Membership = Depends(require_manager),
    db: AsyncSession = Depends(get_db)
):
    """Change someone's role, unit or tip-off duty, or end their access."""
    await lock_estate(db, me.estate_id)
    member = await get_owned(db, Membership, member_id, me.estate_id, "Member")
    await db.refresh(member)
    was_manager = member.is_active and member.role == MemberRole.MANAGER
    was_handler = member.is_active and member.handles_tip_offs
    
    changes = request.changes()
    if changes.get("unit_id"):
        member.unit = await get_owned(db, Unit, changes["unit_id"], me.estate_id, "Unit")
    elif "unit_id" in changes:
        member.unit = None
    _apply(member, {k: v for k, v in changes.items() if k != "unit_id"})
    
    if member.role not in TIP_OFF_ROLES or not member.is_active:
        if changes.get("handles_tip_offs"):
            raise bad_request("Only an active manager or director can read tip-offs")
        member.handles_tip_offs = False
    
    is_manager = member.is_active and member.role == MemberRole.MANAGER
    if was_manager and not is_manager and not await someone_else(db, member, Membership.role == MemberRole.MANAGER):
        raise conflict("The estate needs at least one manager. Add another one first")
    if was_handler and not member.handles_tip_offs and not await someone_else(db, member, Membership.handles_tip_offs):
        raise conflict("Someone must be able to read tip-offs. Choose another person first")
    
    audit(db, me.estate_id, me.user_id, "member_updated", member.id, **request.model_dump(mode="json", exclude_unset=True))
    await db.commit()
    return member


@router.get("/invitations", response_model=List[InvitationResponse])
async def list_invitations(me: Membership = Depends(require_manager), db: AsyncSession = Depends(get_db)):
    """Invitations that can still be used."""
    return (await db.execute(
        select(Invitation).where(
            Invitation.estate_id == me.estate_id,
            Invitation.accepted_at.is_(None),
            Invitation.expires_at > utcnow()
        ).order_by(Invitation.created_at.desc())
    )).scalars().all()


@router.post("/invitations", response_model=InvitationResponse, status_code=status.HTTP_201_CREATED)
async def invite(
    request: InvitationCreate,
    me: Membership = Depends(require_manager),
    db: AsyncSession = Depends(get_db)
):
    return await create_invitation(db, me.estate_id, me.user_id, request.role, request.unit_id, request.label)


@router.delete("/invitations/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_invitation(
    invitation_id: uuid.UUID,
    me: Membership = Depends(require_manager),
    db: AsyncSession = Depends(get_db)
):
    invitation = await get_owned(db, Invitation, invitation_id, me.estate_id, "Invitation")
    if invitation.accepted_at:
        raise conflict("This invitation has already been used")
    await db.delete(invitation)
    audit(db, me.estate_id, me.user_id, "invitation_cancelled", invitation_id)
    await db.commit()


# --- Audit log ---

@router.get("/audit", response_model=List[AuditResponse])
async def list_audit(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    me: Membership = Depends(require_oversight),
    db: AsyncSession = Depends(get_db)
):
    """
    Administrative actions, newest first.
    
    Entries about a tip-off are left out for anyone who may not read it, because
    even the fact that it exists could warn the person it is about.
    """
    about_tip_off = AuditEntry.action.in_(("tip_off_opened", "tip_off_updated", "tip_off_replied"))
    may_know = ~exists().where(
        TipOffExclusion.tip_off_id == AuditEntry.target_id, TipOffExclusion.user_id == me.user_id
    ) if me.handles_tip_offs else false()
    rows = (await db.execute(
        select(AuditEntry, User).join(User, User.id == AuditEntry.actor_id)
        .where(AuditEntry.estate_id == me.estate_id, or_(~about_tip_off, may_know))
        .order_by(AuditEntry.created_at.desc())
        .offset((page - 1) * page_size).limit(page_size)
    )).all()
    return [
        AuditResponse(
            id=entry.id, actor=PersonResponse.model_validate(actor), action=entry.action,
            target_id=entry.target_id, detail=entry.detail, created_at=entry.created_at
        ) for entry, actor in rows
    ]
