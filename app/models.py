from datetime import datetime, timezone
import uuid

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def generate_id() -> str:
    return uuid.uuid4().hex[:16]


class TobacconistMachine(Base):
    __tablename__ = "tobacconist_machines"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=generate_id)
    osm_id: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    address: Mapped[str] = mapped_column(String(240), nullable=False)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    lat: Mapped[float] = mapped_column(Float, nullable=False, index=True)
    lng: Mapped[float] = mapped_column(Float, nullable=False, index=True)

    # Stato in tempo reale: WORKING | POS_DOWN | OUT_OF_ORDER | UNVERIFIED
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="WORKING", index=True)

    # Pagamenti e resto
    accepts_card: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    accepts_contactless: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    accepts_cash: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    gives_change: Mapped[bool | None] = mapped_column(Boolean, nullable=True, default=None)

    # Orari e documenti: H24 | AFTER_HOURS | UNKNOWN
    hours_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="H24")
    reads_health_card: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    reads_cie: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # Prodotti disponibili
    has_cigarettes: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    has_iqos_terea: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    has_vape: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    has_rolling_tobacco: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    has_services: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    phone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    opening_hours: Mapped[str | None] = mapped_column(String(240), nullable=True)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="COMMUNITY")
    google_rating: Mapped[float | None] = mapped_column(Float, nullable=True)
    google_place_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    confirmations_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    last_verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    reports: Mapped[list["StatusReport"]] = relationship(
        "StatusReport",
        back_populates="machine",
        cascade="all, delete-orphan",
        order_by="desc(StatusReport.created_at)",
    )


class StatusReport(Base):
    __tablename__ = "status_reports"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=generate_id)
    machine_id: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("tobacconist_machines.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # CONFIRM | POS_DOWN | OUT_OF_ORDER | WORKING | EDIT
    report_type: Mapped[str] = mapped_column(String(24), nullable=False)
    comment: Mapped[str | None] = mapped_column(String(300), nullable=True)
    reporter_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    machine: Mapped[TobacconistMachine] = relationship("TobacconistMachine", back_populates="reports")
