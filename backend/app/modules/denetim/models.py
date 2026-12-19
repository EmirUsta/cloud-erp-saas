from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base

KIMLIK_TURLERI = ("kullanici", "musavir", "anonim")


class DenetimKaydi(Base):
    __tablename__ = "denetim_kayitlari"
    __table_args__ = (
        CheckConstraint(
            "kimlik_turu IN ('kullanici','musavir','anonim')", name="ck_denetim_kayitlari_kimlik_turu"
        ),
        Index("ix_denetim_kayitlari_tenant_zaman", "tenant_id", "zaman"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), index=True, nullable=False
    )
    zaman: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    kullanici_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    musavir_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    kimlik_turu: Mapped[str] = mapped_column(String(16), nullable=False)
    olay: Mapped[str] = mapped_column(String(32), nullable=False)
    ip: Mapped[str] = mapped_column(String(45), nullable=False)
    user_agent: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    yontem: Mapped[str] = mapped_column(String(8), nullable=False)
    yol: Mapped[str] = mapped_column(String(512), nullable=False)
    durum_kodu: Mapped[int] = mapped_column(Integer, nullable=False)
    sure_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    istek_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)


class MusavirDenetimKaydi(Base):
    __tablename__ = "musavir_denetim_kayitlari"
    __table_args__ = (Index("ix_musavir_denetim_kayitlari_musavir_zaman", "musavir_id", "zaman"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    musavir_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("musavirler.id", ondelete="CASCADE"), index=True, nullable=False
    )
    zaman: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    olay: Mapped[str] = mapped_column(String(32), nullable=False)
    ip: Mapped[str] = mapped_column(String(45), nullable=False)
    user_agent: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    yontem: Mapped[str] = mapped_column(String(8), nullable=False)
    yol: Mapped[str] = mapped_column(String(512), nullable=False)
    durum_kodu: Mapped[int] = mapped_column(Integer, nullable=False)
    istek_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
