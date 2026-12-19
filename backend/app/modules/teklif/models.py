from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models import Base, TenantMixin


class Teklif(TenantMixin, Base):
    __tablename__ = "teklifler"
    __table_args__ = (
        UniqueConstraint("tenant_id", "no", name="uq_teklifler_tenant_no"),
        CheckConstraint(
            "durum IN ('taslak','gonderildi','kabul','ret','faturalandi','iptal')",
            name="ck_teklifler_durum",
        ),
        Index("ix_teklifler_tenant_durum_tarih", "tenant_id", "durum", "tarih"),
        Index("ix_teklifler_tenant_created_id", "tenant_id", "created_at", "id"),
    )

    no: Mapped[str] = mapped_column(String(32), nullable=False)
    cari_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cariler.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    tarih: Mapped[date] = mapped_column(Date, nullable=False)
    gecerlilik_tarihi: Mapped[date | None] = mapped_column(Date)
    durum: Mapped[str] = mapped_column(String(16), nullable=False, default="taslak")
    para_birimi: Mapped[str] = mapped_column(String(3), nullable=False, default="TRY")
    notlar: Mapped[str | None] = mapped_column(Text)
    ara_toplam: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False, default=Decimal("0"))
    iskonto_toplam: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False, default=Decimal("0"))
    kdv_toplam: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False, default=Decimal("0"))
    genel_toplam: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False, default=Decimal("0"))
    fatura_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("faturalar.id", ondelete="RESTRICT"), index=True
    )
    olusturan_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    alici_bilgi: Mapped[dict[str, str | None] | None] = mapped_column(JSONB)
    satici_bilgi: Mapped[dict[str, str | None] | None] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    satirlar: Mapped[list[TeklifSatir]] = relationship(
        back_populates="teklif",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="TeklifSatir.sira",
    )


class TeklifSatir(TenantMixin, Base):
    __tablename__ = "teklif_satirlari"

    teklif_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("teklifler.id", ondelete="CASCADE"), index=True, nullable=False
    )
    sira: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    urun_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    aciklama: Mapped[str | None] = mapped_column(Text)
    miktar: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    birim: Mapped[str] = mapped_column(String(16), nullable=False)
    birim_fiyat: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    iskonto_orani: Mapped[Decimal | None] = mapped_column(Numeric(19, 4))
    kdv_orani: Mapped[int] = mapped_column(Integer, nullable=False)
    brut_tutar: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    iskonto_tutar: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    matrah: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    kdv_tutar: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    toplam: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)

    teklif: Mapped[Teklif] = relationship(back_populates="satirlar")


class TeklifSayac(TenantMixin, Base):
    __tablename__ = "teklif_sayaclari"
    __table_args__ = (UniqueConstraint("tenant_id", "yil", name="uq_teklif_sayaclari"),)

    yil: Mapped[int] = mapped_column(Integer, nullable=False)
    son_no: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
