from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, TenantMixin


class CekSenet(TenantMixin, Base):
    __tablename__ = "cek_senetler"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "tur",
            "no",
            "banka_adi",
            name="uq_cek_senetler_tenant_tur_no_banka",
            postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint(
            "tur IN ('alinan_cek','verilen_cek','alacak_senedi','borc_senedi')",
            name="ck_cek_senetler_tur",
        ),
        CheckConstraint(
            "durum IN ('portfoy','tahsilde','tahsil_edildi','ciro_edildi','karsiliksiz','odendi','iptal')",
            name="ck_cek_senetler_durum",
        ),
        CheckConstraint("tutar > 0", name="ck_cek_senetler_tutar"),
        CheckConstraint("para_birimi = 'TRY'", name="ck_cek_senetler_para_birimi"),
        Index("ix_cek_senetler_tenant_durum_vade", "tenant_id", "durum", "vade"),
    )

    tur: Mapped[str] = mapped_column(String(16), nullable=False)
    no: Mapped[str] = mapped_column(String(64), nullable=False)
    banka_adi: Mapped[str | None] = mapped_column(String(255))
    sube: Mapped[str | None] = mapped_column(String(255))
    hesap_no: Mapped[str | None] = mapped_column(String(64))
    kesideci: Mapped[str | None] = mapped_column(String(255))
    duzenleyen: Mapped[str | None] = mapped_column(String(255))
    vade: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    tutar: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    para_birimi: Mapped[str] = mapped_column(String(3), nullable=False, server_default="TRY")
    cari_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cariler.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    durum: Mapped[str] = mapped_column(String(16), nullable=False, server_default="portfoy")


class CekHareket(TenantMixin, Base):
    __tablename__ = "cek_hareketleri"

    cek_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cek_senetler.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    eski_durum: Mapped[str | None] = mapped_column(String(16))
    yeni_durum: Mapped[str] = mapped_column(String(16), nullable=False)
    tarih: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    aciklama: Mapped[str] = mapped_column(Text, nullable=False)
    ilgili_cari_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cariler.id", ondelete="RESTRICT"), index=True
    )
    kasa_hareket_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("kasa_hareketler.id", ondelete="RESTRICT"), index=True
    )
