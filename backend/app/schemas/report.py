"""
Schemas for maintenance and incident reports.
"""
import uuid
from datetime import datetime
from typing import Dict, List, Optional

from pydantic import BaseModel, Field, model_validator

from app.core.time import UtcDatetime
from app.models.estate import ReportType
from app.models.report import Priority, ReportStatus
from app.schemas.base import Patch, Response, Text
from app.schemas.estate import CategoryResponse, PersonResponse


class ReportCreate(BaseModel):
    client_id: Optional[str] = Field(None, max_length=64)
    report_type: ReportType
    category_id: uuid.UUID
    title: Text(100, 3)
    description: Optional[Text(5000)] = None
    zone_id: Optional[uuid.UUID] = None
    unit_id: Optional[uuid.UUID] = None
    landmark: Optional[Text(200)] = None
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)
    location_accuracy: Optional[float] = Field(None, ge=0)
    captured_at: UtcDatetime
    
    @model_validator(mode="after")
    def check_location(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude go together")
        if not any((self.zone_id, self.unit_id, self.landmark)) and self.latitude is None:
            raise ValueError("Say where it is: a zone, a unit, a landmark or a point on the map")
        return self


class ReportUpdate(Patch):
    clearable = ("assignee_id", "notes")
    status: Optional[ReportStatus] = None
    priority: Optional[Priority] = None
    assignee_id: Optional[uuid.UUID] = None
    notes: Optional[Text(2000)] = None


class PlaceResponse(Response):
    id: uuid.UUID
    name: str


class MediaResponse(BaseModel):
    id: uuid.UUID
    media_type: str
    url: str
    created_at: datetime


class EventResponse(BaseModel):
    action: str
    detail: Optional[str]
    notes: Optional[str]
    actor_name: Optional[str]  # Empty when it is the reporter and the reader may not know who that is
    created_at: datetime


class ReportSummary(Response):
    """A report in a list or on the map."""
    id: uuid.UUID
    number: int
    report_type: ReportType
    category: CategoryResponse
    title: str
    zone: Optional[PlaceResponse]
    unit: Optional[PlaceResponse]
    landmark: Optional[str]
    latitude: Optional[float]
    longitude: Optional[float]
    status: ReportStatus
    priority: Priority
    captured_at: datetime
    created_at: datetime
    updated_at: datetime
    affected_count: int
    is_mine: bool
    is_assigned_to_me: bool


class ReportDetail(ReportSummary):
    client_id: Optional[str]
    description: Optional[str]
    location_accuracy: Optional[float]
    resolved_at: Optional[datetime]
    reporter: Optional[PersonResponse]  # Only for people who may know who reported it
    assignee: Optional[PersonResponse]
    media: List[MediaResponse]
    events: List[EventResponse]
    affects_me: bool
    # What the reader may do, so that the app does not repeat the rules
    allowed_statuses: List[ReportStatus]
    can_manage: bool
    can_add_media: bool
    can_mark_affected: bool


class ReportPage(BaseModel):
    items: List[ReportSummary]
    total: int
    page: int
    page_size: int


class ReportStats(BaseModel):
    open_by_type: Dict[ReportType, int]
    open_by_priority: Dict[Priority, int]
    unassigned: int
    resolved_last_30_days: int
    average_days_to_resolve: Optional[float]  # Over the same 30 days


class UploadRequest(BaseModel):
    mime_type: str
    file_size: int = Field(gt=0)


class UploadResponse(BaseModel):
    media_id: uuid.UUID
    upload_url: str
