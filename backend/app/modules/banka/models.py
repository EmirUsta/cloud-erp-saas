from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, TenantMixin


class EkstreIcerik(TenantMixin, Base):
    __tablename__ = "banka_ekstre_icerikler"
    __table_args__ = (UniqueConstraint("tenant_id", "hesap_id", "dosya_hash", name="uq_banka_icerik_hash"),)

    hesap_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("kasa_hesaplar.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    dosya_adi: Mapped[str] = mapped_column(String(255), nullable=False)
    dosya_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    satir_sayisi: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class EkstreSatir(TenantMixin, Base):
    __tablename__ = "banka_ekstre_satirlar"
    __table_args__ = (
        UniqueConstraint("tenant_id", "dedupe_key", name="uq_banka_satir_dedupe"),
        CheckConstraint("durum IN ('bekliyor','eslesti','yok_sayildi')", name="ck_banka_satir_durum"),
        Index("ix_banka_ekstre_satirlar_hesap_durum_tarih", "hesap_id", "durum", "tarih"),
    )

    icerik_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("banka_ekstre_icerikler.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    hesap_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("kasa_hesaplar.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    tarih: Mapped[date] = mapped_column(Date, nullable=False)
    aciklama: Mapped[str] = mapped_column(Text, nullable=False, default="")
    tutar: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    bakiye: Mapped[Decimal | None] = mapped_column(Numeric(19, 4))
    referans: Mapped[str | None] = mapped_column(String(128))
    durum: Mapped[str] = mapped_column(String(16), nullable=False, default="bekliyor")
    onerilen_cari_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cariler.id", ondelete="SET NULL")
    )
    onerilen_fatura_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("faturalar.id", ondelete="SET NULL")
    )
    guven: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0"))
    kasa_hareket_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("kasa_hareketler.id", ondelete="RESTRICT")
    )
    dedupe_key: Mapped[str] = mapped_column(String(64), nullable=False)
