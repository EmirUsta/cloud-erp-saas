from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Numeric, String, Text, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, TenantMixin


class Hesap(TenantMixin, Base):
    __tablename__ = "kasa_hesaplar"
    __table_args__ = (CheckConstraint("tip IN ('kasa','banka')", name="ck_kasa_hesaplar_tip"),)

    ad: Mapped[str] = mapped_column(String(255), nullable=False)
    tip: Mapped[str] = mapped_column(String(8), nullable=False)
    para_birimi: Mapped[str] = mapped_column(String(3), nullable=False, server_default="TRY")
    iban: Mapped[str | None] = mapped_column(String(34))


class HesapHareket(TenantMixin, Base):
    __tablename__ = "kasa_hareketler"
    __table_args__ = (
        CheckConstraint("tip IN ('giris','cikis')", name="ck_kasa_hareketler_tip"),
        CheckConstraint("tutar > 0", name="ck_kasa_hareketler_tutar"),
        CheckConstraint("kur IS NULL OR kur > 0", name="ck_kasa_hareketler_kur"),
        CheckConstraint("tutar_tl IS NULL OR tutar_tl > 0", name="ck_kasa_hareketler_tutar_tl"),
        Index("ix_kasa_hareketler_hesap_tarih", "hesap_id", "tarih"),
        Index(
            "uq_kasa_hareketler_tenant_istemci",
            "tenant_id",
            "istemci_id",
            unique=True,
            postgresql_where=text("istemci_id IS NOT NULL"),
        ),
    )

    hesap_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("kasa_hesaplar.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    tip: Mapped[str] = mapped_column(String(8), nullable=False)
    tutar: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    tarih: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    cari_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cariler.id", ondelete="RESTRICT"), index=True
    )
    aciklama: Mapped[str | None] = mapped_column(Text)
    kur: Mapped[Decimal | None] = mapped_column(Numeric(19, 6))
    tutar_tl: Mapped[Decimal | None] = mapped_column(Numeric(19, 4))
    istemci_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
