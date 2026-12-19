from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Numeric, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, TenantMixin


class HatirlatmaTercihi(TenantMixin, Base):
    __tablename__ = "hatirlatma_tercihleri"
    __table_args__ = (
        UniqueConstraint("tenant_id", "user_id", "anahtar", name="uq_hatirlatma_tercihleri_kullanici_anahtar"),
        CheckConstraint("char_length(anahtar) BETWEEN 1 AND 160", name="ck_hatirlatma_tercihleri_anahtar"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    anahtar: Mapped[str] = mapped_column(String(160), nullable=False)
    gizle: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    ertele_bitis: Mapped[date | None] = mapped_column(Date)
    guncelleme_zamani: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class TahsilatHatirlatmasi(TenantMixin, Base):
    __tablename__ = "tahsilat_hatirlatmalari"
    __table_args__ = (
        CheckConstraint("kanal IN ('eposta','whatsapp')", name="ck_tahsilat_hatirlatmalari_kanal"),
        CheckConstraint("tutar > 0", name="ck_tahsilat_hatirlatmalari_tutar"),
        Index("ix_tahsilat_hatirlatmalari_tenant_cari_kanal_zaman", "tenant_id", "cari_id", "kanal", "gonderim_zamani"),
    )

    cari_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cariler.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    kanal: Mapped[str] = mapped_column(String(16), nullable=False)
    tutar: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    gonderim_zamani: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    olusturan_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
