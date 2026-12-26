"""
Confidential tip-offs.

The routes under /tip-offs are for the sender. They take no sign-in and must
never be given one: nothing about the sender is stored or logged, and the case
code is the only way back in. The routes under /estates are for handlers.
"""
import uuid
from typing import List

from fastapi import APIRouter, Depends, status
from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_case_code, new_case_code, require_tip_off_handler
from app.core.time import utcnow
from app.db.session import get_db
from app.models.estate import Estate, Membership
from app.models.tip_off import TipOff, TipOffExclusion, TipOffMessage, TipOffStatus
from app.schemas.tip_off import (
    CaseMessage,
    CaseRequest,
    CaseResponse,
    MessageCreate,
    MessageResponse,
    StaffMember,
    TipOffCreate,
    TipOffDetail,
    TipOffForm,
    TipOffReceipt,
    TipOffSummary,
    TipOffUpdate,
)
from app.services.estate_service import TIP_OFF_ROLES, audit, bad_request, conflict, not_found

router = APIRouter(tags=["Tip-offs"])


# --- For the sender ---

async def _estate_by_code(db: AsyncSession, code: str) -> Estate:
    estate = (await db.execute(
        select(Estate).where(Estate.tip_off_code == code, Estate.is_active)
    )).scalar_one_or_none()
    if not estate:
        raise not_found("Tip-off page")
    return estate


async def _staff(db: AsyncSession, estate_id: uuid.UUID) -> List[Membership]:
    """Everyone who reads tip-offs, or whom a manager could choose to."""
    return (await db.execute(select(Membership).where(
        Membership.estate_id == estate_id, Membership.is_active, Membership.role.in_(TIP_OFF_ROLES)
    ))).scalars().all()


@router.get("/tip-offs/estates/{code}", response_model=TipOffForm)
async def get_form(code: str, db: AsyncSession = Depends(get_db)):
    """The estate's name, and the people a sender can keep a tip-off from."""
    estate = await _estate_by_code(db, code)
    staff = sorted(await _staff(db, estate.id), key=lambda m: m.user.display_name.lower())
    return TipOffForm(
        estate_name=estate.name,
        is_open=any(m.handles_tip_offs for m in staff),
        staff=[StaffMember(
            id=m.user_id, display_name=m.user.display_name, role=m.role.value, reads_tip_offs=m.handles_tip_offs
        ) for m in staff]
    )


@router.post("/tip-offs/estates/{code}", response_model=TipOffReceipt, status_code=status.HTTP_201_CREATED)
async def send_tip_off(code: str, request: TipOffCreate, db: AsyncSession = Depends(get_db)):
    estate = await _estate_by_code(db, code)
    staff = {m.user_id: m for m in await _staff(db, estate.id)}
    excluded = set(request.exclude_user_ids)
    if not excluded <= staff.keys():
        raise bad_request("Someone you chose to keep this from has left. Reload the page and choose again")
    if not any(m.handles_tip_offs for user_id, m in staff.items() if user_id not in excluded):
        raise conflict("Nobody would be able to read this. Leave at least one reader, or contact an outside body")
    
    case_code = new_case_code()
    tip_off = TipOff(id=uuid.uuid4(), estate_id=estate.id, case_code_hash=hash_case_code(case_code), subject=request.subject)
    db.add(tip_off)
    await db.flush()
    db.add(TipOffMessage(tip_off_id=tip_off.id, body=request.body))
    db.add_all(TipOffExclusion(tip_off_id=tip_off.id, user_id=user_id) for user_id in excluded)
    await db.commit()
    return TipOffReceipt(case_code=case_code)


async def _case_by_code(db: AsyncSession, code: str) -> TipOff:
    tip_off = (await db.execute(
        select(TipOff).join(Estate, Estate.id == TipOff.estate_id)
        .where(TipOff.case_code_hash == hash_case_code(code), Estate.is_active)
        .execution_options(populate_existing=True)
    )).scalar_one_or_none()
    if not tip_off:
        raise not_found("Case")
    return tip_off


def _messages(tip_off: TipOff) -> List[MessageResponse]:
    return [
        MessageResponse(
            from_reporter=m.handler_id is None, handler_name=m.handler.display_name if m.handler else None,
            body=m.body, sent_on=m.created_at.date()
        ) for m in tip_off.messages
    ]


async def _case_response(db: AsyncSession, tip_off: TipOff) -> CaseResponse:
    excluded = {e.user_id for e in tip_off.exclusions}
    estate = await db.get(Estate, tip_off.estate_id)
    return CaseResponse(
        estate_name=estate.name, subject=tip_off.subject, status=tip_off.status, outcome=tip_off.outcome,
        has_reader=any(m.handles_tip_offs and m.user_id not in excluded for m in await _staff(db, estate.id)),
        messages=_messages(tip_off)
    )


@router.post("/tip-offs/case", response_model=CaseResponse)
async def open_case(request: CaseRequest, db: AsyncSession = Depends(get_db)):
    """Follow up on a tip-off with its case code."""
    return await _case_response(db, await _case_by_code(db, request.case_code))


@router.post("/tip-offs/case/messages", response_model=CaseResponse)
async def add_to_case(request: CaseMessage, db: AsyncSession = Depends(get_db)):
    tip_off = await _case_by_code(db, request.case_code)
    if tip_off.status == TipOffStatus.CLOSED:
        raise conflict("This case is closed. Send a new tip-off if there is more to say")
    db.add(TipOffMessage(tip_off_id=tip_off.id, body=request.body))
    await db.commit()
    return await _case_response(db, await _case_by_code(db, request.case_code))


# --- For handlers ---

def readable_by(me: Membership):
    """The condition that limits a query to the tip-offs this handler may read."""
    return (TipOff.estate_id == me.estate_id) & ~exists().where(
        TipOffExclusion.tip_off_id == TipOff.id, TipOffExclusion.user_id == me.user_id
    )


async def _load(db: AsyncSession, me: Membership, tip_off_id: uuid.UUID) -> TipOff:
    tip_off = (await db.execute(
        select(TipOff).where(TipOff.id == tip_off_id, readable_by(me)).execution_options(populate_existing=True)
    )).scalar_one_or_none()
    if not tip_off:
        raise not_found("Tip-off")
    return tip_off


def _summary(tip_off: TipOff) -> dict:
    return dict(
        id=tip_off.id, subject=tip_off.subject, status=tip_off.status, received_on=tip_off.created_at.date()
    )


def _detail(tip_off: TipOff) -> TipOffDetail:
    return TipOffDetail(**_summary(tip_off), outcome=tip_off.outcome, messages=_messages(tip_off))


@router.get("/estates/{estate_id}/tip-offs", response_model=List[TipOffSummary])
async def list_tip_offs(me: Membership = Depends(require_tip_off_handler), db: AsyncSession = Depends(get_db)):
    tip_offs = (await db.execute(
        select(TipOff).where(readable_by(me)).order_by(TipOff.created_at.desc())
    )).scalars().all()
    return [TipOffSummary(**_summary(t)) for t in tip_offs]


@router.get("/estates/{estate_id}/tip-offs/{tip_off_id}", response_model=TipOffDetail)
async def get_tip_off(
    tip_off_id: uuid.UUID,
    me: Membership = Depends(require_tip_off_handler),
    db: AsyncSession = Depends(get_db)
):
    """Read a tip-off. Each reading is recorded."""
    tip_off = await _load(db, me, tip_off_id)
    audit(db, me.estate_id, me.user_id, "tip_off_opened", tip_off.id)
    await db.commit()
    return _detail(tip_off)


@router.post("/estates/{estate_id}/tip-offs/{tip_off_id}/messages", response_model=TipOffDetail)
async def reply(
    tip_off_id: uuid.UUID,
    request: MessageCreate,
    me: Membership = Depends(require_tip_off_handler),
    db: AsyncSession = Depends(get_db)
):
    tip_off = await _load(db, me, tip_off_id)
    db.add(TipOffMessage(tip_off_id=tip_off.id, handler_id=me.user_id, body=request.body))
    audit(db, me.estate_id, me.user_id, "tip_off_replied", tip_off.id)
    await db.commit()
    return _detail(await _load(db, me, tip_off_id))


@router.patch("/estates/{estate_id}/tip-offs/{tip_off_id}", response_model=TipOffDetail)
async def update_tip_off(
    tip_off_id: uuid.UUID,
    request: TipOffUpdate,
    me: Membership = Depends(require_tip_off_handler),
    db: AsyncSession = Depends(get_db)
):
    """Record progress. Closing a case takes an outcome, which the sender can read."""
    tip_off = await _load(db, me, tip_off_id)
    is_closing = request.status == TipOffStatus.CLOSED
    if is_closing and not (request.outcome or tip_off.outcome):
        raise bad_request("Say what the outcome was")
    tip_off.status = request.status
    tip_off.outcome = request.outcome or tip_off.outcome
    tip_off.closed_at = utcnow() if is_closing else None
    audit(db, me.estate_id, me.user_id, "tip_off_updated", tip_off.id, status=request.status.value)
    await db.commit()
    return _detail(await _load(db, me, tip_off_id))
