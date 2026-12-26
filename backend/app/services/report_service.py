"""
Who may see and do what with a report, and how reports are shown.
"""
from typing import List

from sqlalchemy import and_, or_

from app.models.estate import Membership, MemberRole, ReportType
from app.models.report import CLOSED_STATUSES, Report, ReportStatus
from app.schemas.report import EventResponse, MediaResponse, ReportDetail, ReportSummary
from app.services.media_service import media_service

ASSIGNABLE_ROLES = (MemberRole.GUARD, MemberRole.CONTRACTOR, MemberRole.MANAGER)
WORKER_STATUSES = (ReportStatus.ACKNOWLEDGED, ReportStatus.IN_PROGRESS, ReportStatus.RESOLVED)


def visible_to(me: Membership):
    """
    The condition that limits a query to the reports this member may see.
    
    Every query for reports must include it. It always limits to one estate.
    """
    in_estate = Report.estate_id == me.estate_id
    if me.role in (MemberRole.MANAGER, MemberRole.DIRECTOR, MemberRole.GUARD):
        return in_estate
    own = or_(Report.reporter_id == me.user_id, Report.assignee_id == me.user_id)
    if me.role == MemberRole.MEMBER:
        return and_(in_estate, or_(own, Report.report_type == ReportType.MAINTENANCE))
    return and_(in_estate, own)  # Contractors only see their own work


def is_open(report: Report) -> bool:
    return report.status not in CLOSED_STATUSES


def is_working_on(me: Membership, report: Report) -> bool:
    """Whether this member handles the report without managing the estate."""
    if me.role == MemberRole.GUARD and report.report_type == ReportType.INCIDENT:
        return True
    return me.role in ASSIGNABLE_ROLES and report.assignee_id == me.user_id


def allowed_statuses(me: Membership, report: Report) -> List[ReportStatus]:
    if me.role == MemberRole.MANAGER:
        options = tuple(ReportStatus)
    elif is_working_on(me, report) and is_open(report):
        options = WORKER_STATUSES
    else:
        options = ()
    return [s for s in options if s != report.status]


def can_add_media(me: Membership, report: Report) -> bool:
    if me.role == MemberRole.MANAGER:
        return True
    return is_open(report) and (report.reporter_id == me.user_id or is_working_on(me, report))


def can_mark_affected(me: Membership, report: Report) -> bool:
    return (
        report.report_type == ReportType.MAINTENANCE
        and is_open(report)
        and report.reporter_id != me.user_id
    )


def knows_reporter(me: Membership, report: Report) -> bool:
    """Neighbours do not learn who reported something. Whoever deals with it does."""
    return (
        me.role in (MemberRole.MANAGER, MemberRole.DIRECTOR, MemberRole.GUARD)
        or me.user_id in (report.reporter_id, report.assignee_id)
    )


def _summary_fields(me: Membership, report: Report) -> dict:
    fields = {
        name: getattr(report, name) for name in ReportSummary.model_fields
        if name not in ("affected_count", "is_mine", "is_assigned_to_me")
    }
    return dict(
        fields,
        affected_count=len(report.affected),
        is_mine=report.reporter_id == me.user_id,
        is_assigned_to_me=report.assignee_id == me.user_id
    )


def to_summary(me: Membership, report: Report) -> ReportSummary:
    return ReportSummary.model_validate(_summary_fields(me, report))


def to_detail(me: Membership, report: Report) -> ReportDetail:
    show_reporter = knows_reporter(me, report)
    return ReportDetail.model_validate(dict(
        _summary_fields(me, report),
        client_id=report.client_id if report.reporter_id == me.user_id else None,
        description=report.description,
        location_accuracy=report.location_accuracy,
        resolved_at=report.resolved_at,
        reporter=report.reporter if show_reporter else None,
        assignee=report.assignee,
        media=[
            MediaResponse(
                id=m.id, media_type=m.media_type, created_at=m.created_at,
                url=media_service.generate_download_url(m.storage_key)
            ) for m in report.media if m.uploaded_at
        ],
        events=[
            EventResponse(
                action=e.action, detail=e.detail, notes=e.notes, created_at=e.created_at,
                actor_name=e.actor.display_name if show_reporter or e.actor_id != report.reporter_id else None
            ) for e in report.events
        ],
        affects_me=any(a.user_id == me.user_id for a in report.affected),
        allowed_statuses=allowed_statuses(me, report),
        can_manage=me.role == MemberRole.MANAGER,
        can_add_media=can_add_media(me, report),
        can_mark_affected=can_mark_affected(me, report)
    ))
