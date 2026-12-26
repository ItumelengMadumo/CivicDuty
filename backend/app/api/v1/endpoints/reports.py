"""
Maintenance and incident reports of one estate.
"""
import uuid
from datetime import timedelta
from enum import Enum
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import get_membership, require_manager, require_oversight
from app.core.time import UtcDatetime, utcnow
from app.db.session import get_db
from app.models.estate import Category, Membership, MemberRole, ReportType, Unit, Zone
from app.models.report import (
    CLOSED_STATUSES,
    Priority,
    Report,
    ReportAffected,
    ReportEvent,
    ReportMedia,
    ReportStatus,
)
from app.models.user import User
from app.schemas.estate import PersonResponse
from app.schemas.report import (
    ReportCreate,
    ReportDetail,
    ReportPage,
    ReportStats,
    ReportSummary,
    ReportUpdate,
    UploadRequest,
    UploadResponse,
)
from app.services import export_service, report_service as rules
from app.services.estate_service import audit, bad_request, conflict, get_owned, lock_estate, not_found
from app.services.media_service import media_service

router = APIRouter(prefix="/estates/{estate_id}/reports", tags=["Reports"])

MAX_MAP_REPORTS = 1000


class Scope(str, Enum):
    ALL = "all"
    MINE = "mine"
    ASSIGNED = "assigned"


class ExportFormat(str, Enum):
    CSV = "csv"
    PDF = "pdf"


def _forbidden(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


async def _load(db: AsyncSession, me: Membership, report_id: uuid.UUID, lock: bool = False) -> Report:
    """Load a report this member may see, always as it is in the database now."""
    query = select(Report).where(Report.id == report_id, rules.visible_to(me)).execution_options(populate_existing=True)
    if lock:
        query = query.with_for_update(of=Report)
    report = (await db.execute(query)).scalar_one_or_none()
    if not report:
        raise not_found("Report")
    return report


@router.post("", response_model=ReportDetail, status_code=status.HTTP_201_CREATED)
async def create_report(
    request: ReportCreate,
    me: Membership = Depends(get_membership),
    db: AsyncSession = Depends(get_db)
):
    """Send a report. Repeating a client_id returns the first report, so phones can safely retry."""
    # Also keeps numbers in order, and makes a retry wait for the first attempt
    estate = await lock_estate(db, me.estate_id)
    if request.client_id:
        existing = (await db.execute(select(Report).where(
            Report.reporter_id == me.user_id, Report.client_id == request.client_id
        ))).scalar_one_or_none()
        if existing:
            if existing.estate_id != me.estate_id:
                raise conflict("This report was already sent to another estate")
            return rules.to_detail(me, existing)
    
    category = await get_owned(db, Category, request.category_id, me.estate_id, "Category")
    if category.report_type != request.report_type:
        raise bad_request("This category is for another type of report")
    if request.zone_id:
        await get_owned(db, Zone, request.zone_id, me.estate_id, "Zone")
    unit = await get_owned(db, Unit, request.unit_id, me.estate_id, "Unit") if request.unit_id else None
    
    estate.last_report_number += 1
    report = Report(
        id=uuid.uuid4(), estate_id=me.estate_id, reporter_id=me.user_id, number=estate.last_report_number,
        **request.model_dump()
    )
    if unit and not report.zone_id:
        report.zone_id = unit.zone_id
    db.add(report)
    await db.flush()
    db.add(ReportEvent(report_id=report.id, actor_id=me.user_id, action="submitted"))
    await db.commit()
    return rules.to_detail(me, await _load(db, me, report.id))


@router.get("", response_model=ReportPage)
async def list_reports(
    scope: Scope = Scope.ALL,
    report_type: Optional[ReportType] = None,
    is_open: Optional[bool] = None,
    status: Optional[ReportStatus] = None,
    category_id: Optional[uuid.UUID] = None,
    zone_id: Optional[uuid.UUID] = None,
    unassigned: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    me: Membership = Depends(get_membership),
    db: AsyncSession = Depends(get_db)
):
    where = [rules.visible_to(me)]
    if scope == Scope.MINE:
        where.append(Report.reporter_id == me.user_id)
    elif scope == Scope.ASSIGNED:
        where.append(Report.assignee_id == me.user_id)
    if is_open is not None:
        where.append(Report.status.not_in(CLOSED_STATUSES) if is_open else Report.status.in_(CLOSED_STATUSES))
    if unassigned:
        where.append(Report.assignee_id.is_(None))
    for column, value in (
        (Report.report_type, report_type), (Report.status, status),
        (Report.category_id, category_id), (Report.zone_id, zone_id)
    ):
        if value is not None:
            where.append(column == value)
    
    total = (await db.execute(select(func.count(Report.id)).where(*where))).scalar()
    reports = (await db.execute(
        select(Report).where(*where).order_by(Report.created_at.desc(), Report.id)
        .offset((page - 1) * page_size).limit(page_size)
    )).scalars().all()
    return ReportPage(items=[rules.to_summary(me, r) for r in reports], total=total, page=page, page_size=page_size)


@router.get("/map", response_model=List[ReportSummary])
async def map_reports(me: Membership = Depends(get_membership), db: AsyncSession = Depends(get_db)):
    """Open reports that have a point on the map."""
    reports = (await db.execute(
        select(Report).where(
            rules.visible_to(me), Report.latitude.is_not(None), Report.status.not_in(CLOSED_STATUSES)
        ).order_by(Report.created_at.desc()).limit(MAX_MAP_REPORTS)
    )).scalars().all()
    return [rules.to_summary(me, r) for r in reports]


@router.get("/stats", response_model=ReportStats)
async def get_stats(me: Membership = Depends(require_oversight), db: AsyncSession = Depends(get_db)):
    in_estate = rules.visible_to(me)
    is_open = Report.status.not_in(CLOSED_STATUSES)
    
    async def open_by(column, kind):
        counts = dict((await db.execute(
            select(column, func.count(Report.id)).where(in_estate, is_open).group_by(column)
        )).all())
        return {key: counts.get(key, 0) for key in kind}
    
    unassigned = (await db.execute(
        select(func.count(Report.id)).where(in_estate, is_open, Report.assignee_id.is_(None))
    )).scalar()
    resolved, seconds = (await db.execute(
        select(func.count(Report.id), func.avg(func.extract("epoch", Report.resolved_at - Report.created_at)))
        .where(in_estate, Report.resolved_at >= utcnow() - timedelta(days=30))
    )).one()
    return ReportStats(
        open_by_type=await open_by(Report.report_type, ReportType),
        open_by_priority=await open_by(Report.priority, Priority),
        unassigned=unassigned,
        resolved_last_30_days=resolved,
        average_days_to_resolve=round(float(seconds) / 86400, 1) if seconds is not None else None
    )


@router.get("/export")
async def export_reports(
    format: ExportFormat,
    report_type: Optional[ReportType] = None,
    date_from: Optional[UtcDatetime] = None,
    date_to: Optional[UtcDatetime] = None,
    me: Membership = Depends(require_oversight),
    db: AsyncSession = Depends(get_db)
):
    where = [rules.visible_to(me)]
    if report_type:
        where.append(Report.report_type == report_type)
    if date_from:
        where.append(Report.created_at >= date_from)
    if date_to:
        where.append(Report.created_at < date_to)
    reports = (await db.execute(select(Report).where(*where).order_by(Report.number))).scalars().all()
    if format == ExportFormat.CSV:
        content, media_type = await run_in_threadpool(export_service.to_csv, reports), "text/csv"
    else:
        content = await run_in_threadpool(export_service.to_pdf, me.estate.name, reports)
        media_type = "application/pdf"
    audit(db, me.estate_id, me.user_id, "reports_exported", format=format.value, count=len(reports))
    await db.commit()
    return Response(content, media_type=media_type, headers={
        "Content-Disposition": f'attachment; filename="reports.{format.value}"'
    })


@router.get("/assignees", response_model=List[PersonResponse])
async def list_assignees(me: Membership = Depends(require_manager), db: AsyncSession = Depends(get_db)):
    return (await db.execute(
        select(User).join(Membership, Membership.user_id == User.id).where(
            Membership.estate_id == me.estate_id, Membership.is_active, Membership.role.in_(rules.ASSIGNABLE_ROLES)
        ).order_by(User.display_name)
    )).scalars().all()


@router.get("/{report_id}", response_model=ReportDetail)
async def get_report(
    report_id: uuid.UUID,
    me: Membership = Depends(get_membership),
    db: AsyncSession = Depends(get_db)
):
    return rules.to_detail(me, await _load(db, me, report_id))


@router.patch("/{report_id}", response_model=ReportDetail)
async def update_report(
    report_id: uuid.UUID,
    request: ReportUpdate,
    me: Membership = Depends(get_membership),
    db: AsyncSession = Depends(get_db)
):
    """Move a report along. Each change becomes an entry in its history."""
    report = await _load(db, me, report_id, lock=True)
    changes = request.changes()
    notes = changes.pop("notes", None)
    manages = me.role == MemberRole.MANAGER
    events = []
    
    if not manages and not rules.is_working_on(me, report):
        raise _forbidden("You cannot change this report")
    if "status" in changes and changes["status"] != report.status:
        if changes["status"] not in rules.allowed_statuses(me, report):
            raise _forbidden("You cannot give the report this status")
        report.status = changes["status"]
        report.resolved_at = utcnow() if report.status == ReportStatus.RESOLVED else None
        events.append(("status", report.status.value))
    if "priority" in changes and changes["priority"] != report.priority:
        if not manages:
            raise _forbidden("Only a manager can set the priority")
        report.priority = changes["priority"]
        events.append(("priority", report.priority.value))
    if "assignee_id" in changes and changes["assignee_id"] != report.assignee_id:
        if not manages:
            raise _forbidden("Only a manager can assign a report")
        name = None
        if changes["assignee_id"]:
            assignee = (await db.execute(select(Membership).where(
                Membership.estate_id == me.estate_id, Membership.user_id == changes["assignee_id"],
                Membership.is_active, Membership.role.in_(rules.ASSIGNABLE_ROLES)
            ))).scalar_one_or_none()
            if not assignee:
                raise bad_request("Assign it to a guard, contractor or manager of this estate")
            name = assignee.user.display_name
        report.assignee_id = changes["assignee_id"]
        events.append(("assigned", name))
    
    if notes and not events:
        events.append(("note", None))
    for i, (action, detail) in enumerate(events):
        db.add(ReportEvent(
            report_id=report.id, actor_id=me.user_id, action=action, detail=detail, notes=notes if i == 0 else None
        ))
    await db.commit()
    return rules.to_detail(me, await _load(db, me, report_id))


@router.put("/{report_id}/affected", response_model=ReportDetail)
async def mark_affected(
    report_id: uuid.UUID,
    me: Membership = Depends(get_membership),
    db: AsyncSession = Depends(get_db)
):
    """Say "this affects me too"."""
    if not rules.can_mark_affected(me, await _load(db, me, report_id)):
        raise bad_request("This is only for other people's open maintenance reports")
    await db.execute(
        insert(ReportAffected).values(report_id=report_id, user_id=me.user_id, created_at=utcnow())
        .on_conflict_do_nothing()
    )
    await db.commit()
    return rules.to_detail(me, await _load(db, me, report_id))


@router.delete("/{report_id}/affected", response_model=ReportDetail)
async def unmark_affected(
    report_id: uuid.UUID,
    me: Membership = Depends(get_membership),
    db: AsyncSession = Depends(get_db)
):
    report = await _load(db, me, report_id)
    for mark in report.affected:
        if mark.user_id == me.user_id:
            await db.delete(mark)
    await db.commit()
    return rules.to_detail(me, await _load(db, me, report_id))


@router.post("/{report_id}/media", response_model=UploadResponse, status_code=status.HTTP_201_CREATED)
async def start_upload(
    report_id: uuid.UUID,
    request: UploadRequest,
    me: Membership = Depends(get_membership),
    db: AsyncSession = Depends(get_db)
):
    """Get an address to upload a photo or video to. It shows once the upload is confirmed."""
    report = await _load(db, me, report_id)
    if not rules.can_add_media(me, report):
        raise _forbidden("You cannot add photos to this report")
    media_type = "video" if request.mime_type.startswith("video/") else "photo"
    if not media_service.validate_file_type(request.mime_type, media_type):
        raise bad_request("This type of file is not supported")
    if not media_service.validate_file_size(request.file_size, media_type):
        raise bad_request("This file is too large")
    if sum(1 for m in report.media if m.uploaded_at) >= settings.MAX_MEDIA_PER_REPORT:
        raise bad_request(f"A report can have {settings.MAX_MEDIA_PER_REPORT} photos and videos at most")
    
    media_id = uuid.uuid4()
    upload_url, key = media_service.generate_upload_url(media_id, request.mime_type)
    db.add(ReportMedia(
        id=media_id, report_id=report.id, uploaded_by_id=me.user_id, storage_key=key,
        media_type=media_type, mime_type=request.mime_type, file_size=request.file_size
    ))
    await db.commit()
    return UploadResponse(media_id=media_id, upload_url=upload_url)


@router.post("/{report_id}/media/{media_id}/confirm", status_code=status.HTTP_204_NO_CONTENT)
async def confirm_upload(
    report_id: uuid.UUID,
    media_id: uuid.UUID,
    me: Membership = Depends(get_membership),
    db: AsyncSession = Depends(get_db)
):
    report = await _load(db, me, report_id)
    media = next((m for m in report.media if m.id == media_id and m.uploaded_by_id == me.user_id), None)
    if not media:
        raise not_found("Upload")
    # Trust storage, not the client, about whether the file arrived and how big it is
    size = await media_service.get_uploaded_size(media.storage_key)
    if size is None:
        raise conflict("The file has not been uploaded")
    if not media_service.validate_file_size(size, media.media_type):
        await media_service.delete_media(media.storage_key)
        raise bad_request("This file is too large")
    media.file_size = size
    media.uploaded_at = utcnow()
    await db.commit()
