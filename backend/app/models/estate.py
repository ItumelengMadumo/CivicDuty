"""
Estates, how they are laid out, and who belongs to them.
"""
import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import utcnow
from app.db.base import Base
from app.models.user import User


class MemberRole(str, enum.Enum):
    """What a person does in one estate."""
    MEMBER = "member"  # Tenant, owner or resident
    GUARD = "guard"
    CONTRACTOR = "contractor"
    MANAGER = "manager"
    DIRECTOR = "director"  # Director or trustee: sees everything, changes nothing


class ReportType(str, enum.Enum):
    """Tip-offs are not here: they are kept apart, in app.models.tip_off."""
    MAINTENANCE = "maintenance"
    INCIDENT = "incident"


class Estate(Base):
    """A customer. Everything reported belongs to exactly one estate."""
    __tablename__ = "estates"
    
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(150))
    # What this customer calls its governing body, e.g. "Property owners' association"
    body_name: Mapped[str] = mapped_column(String(100))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # In the public tip-off link, and replaceable if the link is abused
    tip_off_code: Mapped[str] = mapped_column(String(32), unique=True)
    last_report_number: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Zone(Base):
    """An area of the estate, such as a gate, a phase or a street."""
    __tablename__ = "zones"
    __table_args__ = (UniqueConstraint("estate_id", "name"),)
    
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    estate_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("estates.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Unit(Base):
    """A stand, building, warehouse or office that someone occupies."""
    __tablename__ = "units"
    __table_args__ = (UniqueConstraint("estate_id", "name"),)
    
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    estate_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("estates.id"), index=True)
    zone_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("zones.id"))
    name: Mapped[str] = mapped_column(String(100))
    occupant: Mapped[Optional[str]] = mapped_column(String(150))  # Usually the tenant business
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Category(Base):
    """A kind of maintenance fault or incident, chosen by each estate."""
    __tablename__ = "categories"
    __table_args__ = (UniqueConstraint("estate_id", "report_type", "name"),)
    
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    estate_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("estates.id"), index=True)
    report_type: Mapped[ReportType] = mapped_column(Enum(ReportType))
    name: Mapped[str] = mapped_column(String(60))
    icon: Mapped[str] = mapped_column(String(16), default="📌")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Membership(Base):
    """One person's place in one estate. A managing agent has one per estate."""
    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("estate_id", "user_id"),)
    
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    estate_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("estates.id"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    role: Mapped[MemberRole] = mapped_column(Enum(MemberRole))
    unit_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("units.id"))
    handles_tip_offs: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    
    user: Mapped[User] = relationship(lazy="joined")
    estate: Mapped[Estate] = relationship(lazy="joined")
    unit: Mapped[Optional[Unit]] = relationship(lazy="joined")


class Invitation(Base):
    """A single-use link that gives one person a role in an estate."""
    __tablename__ = "invitations"
    
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    estate_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("estates.id"), index=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    role: Mapped[MemberRole] = mapped_column(Enum(MemberRole))
    unit_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("units.id"))
    label: Mapped[Optional[str]] = mapped_column(String(150))  # Who it is for
    created_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    
    estate: Mapped[Estate] = relationship(lazy="joined")
    unit: Mapped[Optional[Unit]] = relationship(lazy="joined")
