"""
Schemas for confidential tip-offs.
"""
import uuid
from datetime import date
from typing import List, Optional

from pydantic import BaseModel

from app.models.tip_off import TipOffStatus
from app.schemas.base import Patch, Response, Text


class StaffMember(BaseModel):
    """Someone who reads tip-offs now, or could be chosen to later."""
    id: uuid.UUID
    display_name: str
    role: str
    reads_tip_offs: bool


class TipOffForm(BaseModel):
    estate_name: str
    is_open: bool
    staff: List[StaffMember]


class TipOffCreate(BaseModel):
    subject: Text(150, 3)
    body: Text(10000, 10)
    exclude_user_ids: List[uuid.UUID] = []


class TipOffReceipt(BaseModel):
    case_code: str


class CaseRequest(BaseModel):
    """The code travels in the body, because addresses end up in logs and history."""
    case_code: str


class CaseMessage(CaseRequest):
    body: Text(10000)


class MessageCreate(BaseModel):
    body: Text(10000)


class TipOffUpdate(Patch):
    status: TipOffStatus
    outcome: Optional[Text(5000)] = None


class MessageResponse(BaseModel):
    from_reporter: bool
    handler_name: Optional[str]
    body: str
    sent_on: date


class CaseResponse(BaseModel):
    """What the sender sees."""
    estate_name: str
    subject: str
    status: TipOffStatus
    outcome: Optional[str]
    has_reader: bool
    messages: List[MessageResponse]


class TipOffSummary(Response):
    """Dates only: an exact time could help someone work out who sent it."""
    id: uuid.UUID
    subject: str
    status: TipOffStatus
    received_on: date


class TipOffDetail(TipOffSummary):
    outcome: Optional[str]
    messages: List[MessageResponse]
