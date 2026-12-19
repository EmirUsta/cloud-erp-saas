from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, TenantMixin


class CariHareket(TenantMixin, Base):
    __tablename__ = "cari_hareketler"
    __table_args__ = (
        CheckConstraint("tip IN ('borc','alacak')", name="ck_cari_hareketler_tip"),
        CheckConstraint("tutar > 0", name="ck_cari_hareketler_tutar"),
        CheckConstraint("para_birimi ~ '^[A-Z]{3}$'", name="ck_cari_hareketler_para_birimi"),
        CheckConstraint("doviz_tutar IS NULL OR doviz_tutar > 0", name="ck_cari_hareketler_doviz_tutar"),
        CheckConstraint("kur IS NULL OR kur > 0", name="ck_cari_hareketler_kur"),
        Index("ix_cari_hareketler_tenant_cari_tarih", "tenant_id", "cari_id", "tarih", "created_at", "id"),
    )

    cari_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cariler.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    tip: Mapped[str] = mapped_column(String(8), nullable=False)
    tutar: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    tarih: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    kaynak_tip: Mapped[str | None] = mapped_column(String(32))
    kaynak_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    aciklama: Mapped[str | None] = mapped_column(Text)
    para_birimi: Mapped[str] = mapped_column(String(3), nullable=False, server_default="TRY")
    doviz_tutar: Mapped[Decimal | None] = mapped_column(Numeric(19, 4))
    kur: Mapped[Decimal | None] = mapped_column(Numeric(19, 6))
