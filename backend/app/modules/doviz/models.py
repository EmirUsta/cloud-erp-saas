from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, DateTime, Integer, Numeric, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, TenantMixin


class DovizKuru(Base):
    __tablename__ = "doviz_kurlari"
    __table_args__ = (
        UniqueConstraint("tarih", "para_birimi", "kaynak", name="uq_doviz_kurlari_tarih_pb_kaynak"),
        CheckConstraint("birim > 0", name="ck_doviz_kurlari_birim"),
        CheckConstraint("kaynak IN ('tcmb','manuel')", name="ck_doviz_kurlari_kaynak"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tarih: Mapped[date] = mapped_column(Date, nullable=False)
    para_birimi: Mapped[str] = mapped_column(String(3), nullable=False)
    birim: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    doviz_alis: Mapped[Decimal | None] = mapped_column(Numeric(19, 6))
    doviz_satis: Mapped[Decimal | None] = mapped_column(Numeric(19, 6))
    efektif_alis: Mapped[Decimal | None] = mapped_column(Numeric(19, 6))
    efektif_satis: Mapped[Decimal | None] = mapped_column(Numeric(19, 6))
    kaynak: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class FirmaKuru(TenantMixin, Base):
    __tablename__ = "firma_kurlari"
    __table_args__ = (
        UniqueConstraint("tenant_id", "tarih", "para_birimi", name="uq_firma_kurlari_tenant_tarih_pb"),
        CheckConstraint("kur > 0", name="ck_firma_kurlari_kur"),
    )

    tarih: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    para_birimi: Mapped[str] = mapped_column(String(3), nullable=False)
    kur: Mapped[Decimal] = mapped_column(Numeric(19, 6), nullable=False)
    aciklama: Mapped[str | None] = mapped_column(String(255))
