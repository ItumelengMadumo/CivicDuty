"""
Database models. Importing this package registers every table.
"""
from app.models.audit import AuditEntry
from app.models.estate import Category, Estate, Invitation, Membership, MemberRole, ReportType, Unit, Zone
from app.models.report import Priority, Report, ReportAffected, ReportEvent, ReportMedia, ReportStatus
from app.models.tip_off import TipOff, TipOffExclusion, TipOffMessage, TipOffStatus
from app.models.user import User

__all__ = [
    "AuditEntry", "Category", "Estate", "Invitation", "Membership", "MemberRole", "ReportType",
    "Unit", "Zone", "Priority", "Report", "ReportAffected", "ReportEvent", "ReportMedia",
    "ReportStatus", "TipOff", "TipOffExclusion", "TipOffMessage", "TipOffStatus", "User",
]
