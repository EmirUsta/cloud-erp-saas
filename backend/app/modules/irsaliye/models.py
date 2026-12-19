from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models import Base, TenantMixin


class Irsaliye(TenantMixin, Base):
    __tablename__ = "irsaliyeler"
    __table_args__ = (
        UniqueConstraint("tenant_id", "tip", "cari_id", "no", name="uq_irsaliyeler_tenant_tip_cari_no"),
        CheckConstraint("tip IN ('satis','alis')", name="ck_irsaliyeler_tip"),
        CheckConstraint("durum IN ('taslak','onayli','iptal','faturalandi')", name="ck_irsaliyeler_durum"),
    )

    tip: Mapped[str] = mapped_column(String(8), nullable=False)
    durum: Mapped[str] = mapped_column(String(12), nullable=False, default="taslak")
    no: Mapped[str | None] = mapped_column(String(32))
    cari_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cariler.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    depo_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("depolar.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    tarih: Mapped[date] = mapped_column(Date, nullable=False)
    sevk_tarihi: Mapped[date | None] = mapped_column(Date)
    teslim_alan: Mapped[str | None] = mapped_column(String(255))
    arac_plaka: Mapped[str | None] = mapped_column(String(16))
    sofor_adi: Mapped[str | None] = mapped_column(String(255))
    sofor_tckn: Mapped[str | None] = mapped_column(String(11))
    teslimat_adres: Mapped[str | None] = mapped_column(Text)
    teslimat_il: Mapped[str | None] = mapped_column(String(64))
    teslimat_ilce: Mapped[str | None] = mapped_column(String(64))
    teslimat_posta_kodu: Mapped[str | None] = mapped_column(String(5))
    aciklama: Mapped[str | None] = mapped_column(Text)
    fatura_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("faturalar.id", ondelete="SET NULL"), index=True
    )
    alici_bilgi: Mapped[dict[str, str | None] | None] = mapped_column(JSONB)
    satici_bilgi: Mapped[dict[str, str | None] | None] = mapped_column(JSONB)

    satirlar: Mapped[list[IrsaliyeSatir]] = relationship(
        back_populates="irsaliye",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="IrsaliyeSatir.sira",
    )


class IrsaliyeSatir(TenantMixin, Base):
    __tablename__ = "irsaliye_satirlari"

    irsaliye_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("irsaliyeler.id", ondelete="CASCADE"), index=True, nullable=False
    )
    sira: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    urun_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("urunler.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    miktar: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    birim: Mapped[str] = mapped_column(String(16), nullable=False)
    birim_fiyat: Mapped[Decimal | None] = mapped_column(Numeric(19, 4))
    aciklama: Mapped[str | None] = mapped_column(Text)

    irsaliye: Mapped[Irsaliye] = relationship(back_populates="satirlar")


class IrsaliyeSayac(TenantMixin, Base):
    __tablename__ = "irsaliye_sayaclari"
    __table_args__ = (UniqueConstraint("tenant_id", "yil", name="uq_irsaliye_sayaclari"),)

    yil: Mapped[int] = mapped_column(Integer, nullable=False)
    son_no: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
