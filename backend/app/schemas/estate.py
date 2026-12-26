"""
Schemas for accounts, estates and the people in them.
"""
import uuid
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.models.estate import MemberRole, ReportType
from app.schemas.base import Patch, Response, Text


class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    
    @field_validator("email")
    @classmethod
    def lower_case(cls, value: str) -> str:
        return value.lower()


class NewAccount(LoginRequest):
    # bcrypt reads at most 72 bytes
    password: str = Field(min_length=8, max_length=72)
    display_name: Text(100, 2)
    phone: Optional[Text(20)] = None


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=72)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class EstateSummary(Response):
    id: uuid.UUID
    name: str
    body_name: str
    is_active: bool


class UnitResponse(Response):
    id: uuid.UUID
    zone_id: Optional[uuid.UUID]
    name: str
    occupant: Optional[str]
    is_active: bool


class MembershipResponse(Response):
    id: uuid.UUID
    role: MemberRole
    handles_tip_offs: bool
    estate: EstateSummary
    unit: Optional[UnitResponse]


class ProfileResponse(Response):
    id: uuid.UUID
    email: str
    display_name: str
    phone: Optional[str]
    is_platform_admin: bool
    memberships: List[MembershipResponse] = []


class EstateCreate(BaseModel):
    name: Text(150, 2)
    body_name: Text(100, 2) = "Property owners' association"


class EstateUpdate(Patch):
    name: Optional[Text(150, 2)] = None
    body_name: Optional[Text(100, 2)] = None


class EstateStatusUpdate(BaseModel):
    is_active: bool


class ZoneCreate(BaseModel):
    name: Text(100)


class ZoneUpdate(Patch):
    name: Optional[Text(100)] = None
    is_active: Optional[bool] = None


class ZoneResponse(Response):
    id: uuid.UUID
    name: str
    is_active: bool


class UnitCreate(BaseModel):
    name: Text(100)
    zone_id: Optional[uuid.UUID] = None
    occupant: Optional[Text(150)] = None


class UnitUpdate(Patch):
    clearable = ("zone_id", "occupant")
    name: Optional[Text(100)] = None
    zone_id: Optional[uuid.UUID] = None
    occupant: Optional[Text(150)] = None
    is_active: Optional[bool] = None


class CategoryCreate(BaseModel):
    report_type: ReportType
    name: Text(60)
    icon: Text(16) = "📌"


class CategoryUpdate(Patch):
    name: Optional[Text(60)] = None
    icon: Optional[Text(16)] = None
    is_active: Optional[bool] = None


class CategoryResponse(Response):
    id: uuid.UUID
    report_type: ReportType
    name: str
    icon: str
    is_active: bool


class EstateSetup(BaseModel):
    """What the app needs to show an estate and to fill in a report offline."""
    estate: EstateSummary
    zones: List[ZoneResponse]
    units: List[UnitResponse]
    categories: List[CategoryResponse]
    takes_tip_offs: bool
    tip_off_code: Optional[str]


class TipOffCodeResponse(BaseModel):
    tip_off_code: str


class PersonResponse(Response):
    id: uuid.UUID
    display_name: str


class ContactResponse(PersonResponse):
    email: str
    phone: Optional[str]


class MemberResponse(Response):
    id: uuid.UUID
    user: ContactResponse
    role: MemberRole
    unit: Optional[UnitResponse]
    handles_tip_offs: bool
    is_active: bool
    created_at: datetime


class MemberUpdate(Patch):
    clearable = ("unit_id",)
    role: Optional[MemberRole] = None
    unit_id: Optional[uuid.UUID] = None
    handles_tip_offs: Optional[bool] = None
    is_active: Optional[bool] = None


class InvitationCreate(BaseModel):
    role: MemberRole
    unit_id: Optional[uuid.UUID] = None
    label: Optional[Text(150)] = None


class InvitationResponse(Response):
    id: uuid.UUID
    code: str
    role: MemberRole
    unit: Optional[UnitResponse]
    label: Optional[str]
    created_at: datetime
    expires_at: datetime


class InvitationPreview(BaseModel):
    """What anyone holding the link sees before joining."""
    estate_name: str
    role: MemberRole
    unit_name: Optional[str]


class AuditResponse(BaseModel):
    id: uuid.UUID
    actor: PersonResponse
    action: str
    target_id: Optional[uuid.UUID]
    detail: Optional[dict]
    created_at: datetime
