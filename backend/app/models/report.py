"""
Maintenance and incident reports.
"""
import enum
import uuid
from datetime import datetime
from typing import List, Optional

from sqlalchemy import DateTime, Enum, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import utcnow
from app.db.base import Base
from app.models.estate import Category, ReportType, Unit, Zone
from app.models.user import User


class ReportStatus(str, enum.Enum):
    SUBMITTED = "submitted"
    ACKNOWLEDGED = "acknowledged"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    REJECTED = "rejected"
    DUPLICATE = "duplicate"


CLOSED_STATUSES = (ReportStatus.RESOLVED, ReportStatus.REJECTED, ReportStatus.DUPLICATE)


class Priority(str, enum.Enum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"


class Report(Base):
    __tablename__ = "reports"
    __table_args__ = (
        UniqueConstraint("estate_id", "number"),
        # Set by the device, so that a retried offline upload is not saved twice
        UniqueConstraint("reporter_id", "client_id"),
    )
    
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    estate_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("estates.id"), index=True)
    number: Mapped[int] = mapped_column(Integer)  # Counts up within the estate
    client_id: Mapped[Optional[str]] = mapped_column(String(64))
    
    report_type: Mapped[ReportType] = mapped_column(Enum(ReportType), index=True)
    category_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("categories.id"))
    title: Mapped[str] = mapped_column(String(100))
    description: Mapped[Optional[str]] = mapped_column(Text)
    
    # Where: a zone or unit, a landmark, GPS, or any mix of them
    zone_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("zones.id"))
    unit_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("units.id"))
    landmark: Mapped[Optional[str]] = mapped_column(String(200))
    latitude: Mapped[Optional[float]] = mapped_column(Float)
    longitude: Mapped[Optional[float]] = mapped_column(Float)
    location_accuracy: Mapped[Optional[float]] = mapped_column(Float)  # meters
    
    status: Mapped[ReportStatus] = mapped_column(Enum(ReportStatus), default=ReportStatus.SUBMITTED, index=True)
    priority: Mapped[Priority] = mapped_column(Enum(Priority), default=Priority.NORMAL)
    reporter_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    assignee_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("users.id"), index=True)
    
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))  # When it was seen
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    
    category: Mapped[Category] = relationship(lazy="joined")
    zone: Mapped[Optional[Zone]] = relationship(lazy="joined")
    unit: Mapped[Optional[Unit]] = relationship(lazy="joined")
    reporter: Mapped[User] = relationship(lazy="joined", foreign_keys=[reporter_id])
    assignee: Mapped[Optional[User]] = relationship(lazy="joined", foreign_keys=[assignee_id])
    media: Mapped[List["ReportMedia"]] = relationship(lazy="selectin", order_by="ReportMedia.created_at")
    events: Mapped[List["ReportEvent"]] = relationship(lazy="selectin", order_by="ReportEvent.created_at")
    affected: Mapped[List["ReportAffected"]] = relationship(lazy="selectin")


class ReportMedia(Base):
    """A photo or video. Pending until the upload is confirmed against storage."""
    __tablename__ = "report_media"
    
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    report_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("reports.id"), index=True)
    uploaded_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    storage_key: Mapped[str] = mapped_column(String(500))
    media_type: Mapped[str] = mapped_column(String(20))  # photo, video
    mime_type: Mapped[str] = mapped_column(String(100))
    file_size: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    uploaded_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class ReportEvent(Base):
    """One entry in a report's history. Entries are only ever added."""
    __tablename__ = "report_events"
    
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    report_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("reports.id"), index=True)
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(30))  # submitted, status, assigned, priority, note
    detail: Mapped[Optional[str]] = mapped_column(String(150))  # The new value
    notes: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    
    actor: Mapped[User] = relationship(lazy="joined")


class ReportAffected(Base):
    """Someone who tapped "affects me too"."""
    __tablename__ = "report_affected"
    
    report_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("reports.id"), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
