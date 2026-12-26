"""
Confidential tip-offs.

These are deliberately separate from reports, so that no report query can ever
return one. Nothing here identifies the person who sent it: they hold a case
code, and only its hash is stored.
"""
import enum
import uuid
from datetime import datetime
from typing import List, Optional

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import utcnow
from app.db.base import Base
from app.models.user import User


class TipOffStatus(str, enum.Enum):
    RECEIVED = "received"
    ACKNOWLEDGED = "acknowledged"
    INVESTIGATING = "investigating"
    CLOSED = "closed"


class TipOff(Base):
    __tablename__ = "tip_offs"
    
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    estate_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("estates.id"), index=True)
    case_code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    subject: Mapped[str] = mapped_column(String(150))
    status: Mapped[TipOffStatus] = mapped_column(Enum(TipOffStatus), default=TipOffStatus.RECEIVED)
    outcome: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    
    messages: Mapped[List["TipOffMessage"]] = relationship(lazy="selectin", order_by="TipOffMessage.created_at")
    exclusions: Mapped[List["TipOffExclusion"]] = relationship(lazy="selectin")


class TipOffMessage(Base):
    __tablename__ = "tip_off_messages"
    
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tip_off_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tip_offs.id"), index=True)
    # Empty when the message came from the person who sent the tip-off
    handler_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    
    handler: Mapped[Optional[User]] = relationship(lazy="joined")


class TipOffExclusion(Base):
    """A person who must never see this tip-off, usually because it is about them."""
    __tablename__ = "tip_off_exclusions"
    
    tip_off_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tip_offs.id"), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
