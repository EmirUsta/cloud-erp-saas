from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models import Base, TenantMixin


class PerakendeFis(TenantMixin, Base):
    __tablename__ = "perakende_fisler"
    __table_args__ = (
        UniqueConstraint("tenant_id", "istemci_id", name="uq_perakende_fisler_tenant_istemci"),
        UniqueConstraint("tenant_id", "no", name="uq_perakende_fisler_tenant_no"),
        CheckConstraint("durum IN ('tamam','iade')", name="ck_perakende_fisler_durum"),
        CheckConstraint(
            "toplam_kdv_dahil >= 0 AND kdv_toplam >= 0 AND matrah_toplam >= 0 "
            "AND nakit >= 0 AND kart >= 0 AND para_ustu >= 0",
            name="ck_perakende_fisler_tutar",
        ),
        Index(
            "uq_perakende_fisler_iade_edilen",
            "iade_edilen_fis_id",
            unique=True,
            postgresql_where=text("iade_edilen_fis_id IS NOT NULL"),
        ),
        Index("ix_perakende_fisler_tenant_tarih", "tenant_id", "tarih"),
    )

    istemci_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    no: Mapped[str] = mapped_column(String(32), nullable=False)
    kasa_oturum_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    depo_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("depolar.id", ondelete="RESTRICT"), nullable=False
    )
    tarih: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    durum: Mapped[str] = mapped_column(String(8), nullable=False)
    toplam_kdv_dahil: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    kdv_toplam: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    matrah_toplam: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    nakit: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    kart: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    para_ustu: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    nakit_hesap_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("kasa_hesaplar.id", ondelete="RESTRICT")
    )
    kart_hesap_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("kasa_hesaplar.id", ondelete="RESTRICT")
    )
    iade_edilen_fis_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("perakende_fisler.id", ondelete="RESTRICT")
    )
    olusturan_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )

    satirlar: Mapped[list[PerakendeSatir]] = relationship(
        back_populates="fis", lazy="selectin", order_by="PerakendeSatir.sira"
    )


class PerakendeSatir(TenantMixin, Base):
    __tablename__ = "perakende_satirlar"
    __table_args__ = (
        CheckConstraint("kdv_orani IN (0,1,10,20)", name="ck_perakende_satirlar_kdv_orani"),
        CheckConstraint("miktar > 0", name="ck_perakende_satirlar_miktar"),
        CheckConstraint(
            "birim_fiyat_kdv_dahil >= 0 AND matrah >= 0 AND kdv >= 0 AND tutar_kdv_dahil >= 0",
            name="ck_perakende_satirlar_tutar",
        ),
    )

    fis_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("perakende_fisler.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    sira: Mapped[int] = mapped_column(Integer, nullable=False)
    urun_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("urunler.id", ondelete="RESTRICT"), nullable=False
    )
    ad: Mapped[str] = mapped_column(String(255), nullable=False)
    barkod: Mapped[str | None] = mapped_column(String(64))
    miktar: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    birim_fiyat_kdv_dahil: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    kdv_orani: Mapped[int] = mapped_column(Integer, nullable=False)
    matrah: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    kdv: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    tutar_kdv_dahil: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)

    fis: Mapped[PerakendeFis] = relationship(back_populates="satirlar")


class GunSonu(TenantMixin, Base):
    __tablename__ = "gun_sonu"
    __table_args__ = (UniqueConstraint("tenant_id", "tarih", name="uq_gun_sonu_tenant_tarih"),)

    tarih: Mapped[date] = mapped_column(Date, nullable=False)
    z_no: Mapped[str] = mapped_column(Text, nullable=False)
    z_toplam: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    z_kdv: Mapped[Decimal | None] = mapped_column(Numeric(19, 4))
    sistem_toplam: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    fark: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    nakit_sayim: Mapped[Decimal | None] = mapped_column(Numeric(19, 4))
    aciklama: Mapped[str | None] = mapped_column(Text)
    olusturan_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )


class PerakendeSayac(TenantMixin, Base):
    __tablename__ = "perakende_sayaclar"
    __table_args__ = (UniqueConstraint("tenant_id", "yil", name="uq_perakende_sayaclar_tenant_yil"),)

    yil: Mapped[int] = mapped_column(Integer, nullable=False)
    son_no: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
