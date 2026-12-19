from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models import Base, TenantMixin


class Fatura(TenantMixin, Base):
    __tablename__ = "faturalar"
    __table_args__ = (
        UniqueConstraint("tenant_id", "no", name="uq_faturalar_tenant_no"),
        CheckConstraint("tip IN ('satis','alis')", name="ck_faturalar_tip"),
        CheckConstraint("durum IN ('taslak','onayli','iptal')", name="ck_faturalar_durum"),
        CheckConstraint(
            "kur_kaynak IS NULL OR kur_kaynak IN ('firma','tcmb','sabit','elle')",
            name="ck_faturalar_kur_kaynak",
        ),
        Index("ix_faturalar_tenant_onay_zamani", "tenant_id", "onay_zamani"),
        Index("ix_faturalar_tenant_durum_tarih", "tenant_id", "durum", "tarih"),
        Index("ix_faturalar_tenant_created_id", "tenant_id", "created_at", "id"),
    )

    tip: Mapped[str] = mapped_column(String(8), nullable=False)
    durum: Mapped[str] = mapped_column(String(8), nullable=False, default="taslak")
    no: Mapped[str | None] = mapped_column(String(32))
    cari_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cariler.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    tarih: Mapped[date] = mapped_column(Date, nullable=False)
    onay_zamani: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    vade_tarihi: Mapped[date | None] = mapped_column(Date)
    para_birimi: Mapped[str] = mapped_column(String(3), nullable=False, default="TRY")
    matrah: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False, default=Decimal("0"))
    kdv_toplam: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False, default=Decimal("0"))
    tevkifat_toplam: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False, default=Decimal("0"))
    genel_toplam: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False, default=Decimal("0"))
    kur: Mapped[Decimal | None] = mapped_column(Numeric(19, 6))
    kur_kaynak: Mapped[str | None] = mapped_column(String(16))
    kur_tarihi: Mapped[date | None] = mapped_column(Date)
    matrah_tl: Mapped[Decimal | None] = mapped_column(Numeric(19, 4))
    kdv_toplam_tl: Mapped[Decimal | None] = mapped_column(Numeric(19, 4))
    tevkifat_toplam_tl: Mapped[Decimal | None] = mapped_column(Numeric(19, 4))
    genel_toplam_tl: Mapped[Decimal | None] = mapped_column(Numeric(19, 4))
    aciklama: Mapped[str | None] = mapped_column(Text)
    stopaj_toplam: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False, default=Decimal("0"))
    stopaj_toplam_tl: Mapped[Decimal | None] = mapped_column(Numeric(19, 4))
    alici_bilgi: Mapped[dict[str, str | None] | None] = mapped_column(JSONB)
    satici_bilgi: Mapped[dict[str, str | None] | None] = mapped_column(JSONB)

    satirlar: Mapped[list[FaturaSatir]] = relationship(
        back_populates="fatura",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="FaturaSatir.sira",
    )


class FaturaSatir(TenantMixin, Base):
    __tablename__ = "fatura_satirlari"
    __table_args__ = (
        CheckConstraint(
            "stopaj_turu IS NULL OR stopaj_turu IN ('serbest_meslek','kira','ciftci_alim_2','ciftci_alim_4')",
            name="ck_fatura_satirlari_stopaj_turu",
        ),
    )

    fatura_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("faturalar.id", ondelete="CASCADE"), index=True, nullable=False
    )
    sira: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    urun_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    depo_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("depolar.id", ondelete="RESTRICT"), index=True
    )
    irsaliye_satir_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("irsaliye_satirlari.id", ondelete="SET NULL"), index=True
    )
    aciklama: Mapped[str | None] = mapped_column(Text)
    miktar: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    birim: Mapped[str] = mapped_column(String(16), nullable=False)
    birim_fiyat: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    iskonto_yuzde: Mapped[Decimal | None] = mapped_column(Numeric(19, 4))
    iskonto_tutar: Mapped[Decimal | None] = mapped_column(Numeric(19, 4))
    kdv_orani: Mapped[int] = mapped_column(Integer, nullable=False)
    tevkifat_pay: Mapped[int | None] = mapped_column(Integer)
    tevkifat_payda: Mapped[int | None] = mapped_column(Integer)
    tevkifat_kodu: Mapped[str | None] = mapped_column(String(3))
    istisna_kodu: Mapped[str | None] = mapped_column(String(3))
    istisna_sebebi: Mapped[str | None] = mapped_column(String(255))
    brut_tutar: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    iskonto_hesap: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    matrah: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    kdv_tutar: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    tevkifat_tutar: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    toplam: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    matrah_tl: Mapped[Decimal | None] = mapped_column(Numeric(19, 4))
    kdv_tl: Mapped[Decimal | None] = mapped_column(Numeric(19, 4))
    tevkifat_tl: Mapped[Decimal | None] = mapped_column(Numeric(19, 4))
    stopaj_turu: Mapped[str | None] = mapped_column(String(32))
    stopaj_orani: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    stopaj_tutar: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False, default=Decimal("0"))
    stopaj_tl: Mapped[Decimal | None] = mapped_column(Numeric(19, 4))

    fatura: Mapped[Fatura] = relationship(back_populates="satirlar")


class FaturaSayac(TenantMixin, Base):
    __tablename__ = "fatura_sayaclari"
    __table_args__ = (UniqueConstraint("tenant_id", "tip", "yil", name="uq_fatura_sayaclari"),)

    tip: Mapped[str] = mapped_column(String(8), nullable=False)
    yil: Mapped[int] = mapped_column(Integer, nullable=False)
    son_no: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
