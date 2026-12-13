from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


MachineStatus = Literal["WORKING", "POS_DOWN", "OUT_OF_ORDER", "UNVERIFIED"]
HoursMode = Literal["H24", "AFTER_HOURS", "UNKNOWN"]
ReportType = Literal["CONFIRM", "POS_DOWN", "OUT_OF_ORDER", "WORKING", "EDIT"]


class MachineCreate(BaseModel):
    osm_id: str | None = Field(default=None, max_length=64)
    name: str = Field(..., min_length=2, max_length=160)
    address: str = Field(..., min_length=3, max_length=240)
    city: str | None = Field(default=None, max_length=100)
    lat: float = Field(..., ge=35.0, le=47.5)
    lng: float = Field(..., ge=6.0, le=19.0)

    status: MachineStatus = "WORKING"
    accepts_card: bool = False
    accepts_contactless: bool = False
    accepts_cash: bool = True
    gives_change: bool | None = None

    hours_mode: HoursMode = "H24"
    reads_health_card: bool = True
    reads_cie: bool = False

    has_cigarettes: bool = True
    has_iqos_terea: bool = False
    has_vape: bool = False
    has_rolling_tobacco: bool = False
    has_services: bool = False

    notes: str | None = Field(default=None, max_length=500)
    phone: str | None = Field(default=None, max_length=64)
    opening_hours: str | None = Field(default=None, max_length=240)
    # Campo honeypot anti-bot: deve restare vuoto
    website: str | None = Field(default=None, max_length=100)

    @field_validator("name", "address", "city", "notes", mode="before")
    @classmethod
    def strip_text(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned if cleaned else None
        return value


class MachineUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    address: str | None = Field(default=None, min_length=3, max_length=240)
    city: str | None = Field(default=None, max_length=100)
    status: MachineStatus | None = None
    accepts_card: bool | None = None
    accepts_contactless: bool | None = None
    accepts_cash: bool | None = None
    gives_change: bool | None = None
    hours_mode: HoursMode | None = None
    reads_health_card: bool | None = None
    reads_cie: bool | None = None
    has_cigarettes: bool | None = None
    has_iqos_terea: bool | None = None
    has_vape: bool | None = None
    has_rolling_tobacco: bool | None = None
    has_services: bool | None = None
    notes: str | None = Field(default=None, max_length=500)
    phone: str | None = Field(default=None, max_length=64)
    opening_hours: str | None = Field(default=None, max_length=240)
    website: str | None = Field(default=None, max_length=100)


class ReportCreate(BaseModel):
    report_type: Literal["CONFIRM", "POS_DOWN", "OUT_OF_ORDER", "WORKING"]
    comment: str | None = Field(default=None, max_length=300)
    website: str | None = Field(default=None, max_length=100)

    @field_validator("comment", mode="before")
    @classmethod
    def strip_comment(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned if cleaned else None
        return value


class StatusReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    report_type: str
    comment: str | None
    created_at: datetime


class MachineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    osm_id: str | None
    name: str
    address: str
    city: str | None
    lat: float
    lng: float
    status: str
    accepts_card: bool
    accepts_contactless: bool
    accepts_cash: bool
    gives_change: bool | None
    hours_mode: str
    reads_health_card: bool
    reads_cie: bool
    has_cigarettes: bool
    has_iqos_terea: bool
    has_vape: bool
    has_rolling_tobacco: bool
    has_services: bool
    notes: str | None
    phone: str | None = None
    opening_hours: str | None = None
    source: str = "COMMUNITY"
    google_rating: float | None = None
    confirmations_count: int
    last_verified_at: datetime
    created_at: datetime
    updated_at: datetime


class MachineDetailOut(MachineOut):
    reports: list[StatusReportOut] = []


class OsmTobacconistOut(BaseModel):
    osm_id: str
    name: str
    address: str
    city: str | None = None
    lat: float
    lng: float
    osm_has_vending: bool = False
    osm_accepts_card: bool | None = None
    osm_accepts_contactless: bool | None = None
    osm_opening_hours: str | None = None
    osm_phone: str | None = None
    osm_ref: str | None = None
