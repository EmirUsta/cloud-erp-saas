from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, ForeignKey, LargeBinary, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, TenantMixin

DURUM_ONIZLEME = "onizleme"
DURUM_AKTARILDI = "aktarildi"
DURUM_REDDEDILDI = "reddedildi"


class GelenFatura(TenantMixin, Base):
    __tablename__ = "gelen_faturalar"
    __table_args__ = (
        UniqueConstraint("tenant_id", "ettn", name="uq_gelen_faturalar_tenant_ettn"),
        CheckConstraint(
            "durum IN ('onizleme','aktarildi','reddedildi')", name="ck_gelen_faturalar_durum"
        ),
        CheckConstraint("odenecek_tutar >= 0", name="ck_gelen_faturalar_odenecek_tutar"),
    )

    ettn: Mapped[str] = mapped_column(String(36), nullable=False)
    dosya_adi: Mapped[str] = mapped_column(String(255), nullable=False)
    fatura_no: Mapped[str] = mapped_column(String(64), nullable=False)
    tarih: Mapped[date] = mapped_column(Date, nullable=False)
    profil: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    tip: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    para_birimi: Mapped[str] = mapped_column(String(3), nullable=False)
    satici_vkn: Mapped[str] = mapped_column(String(11), nullable=False)
    satici_unvan: Mapped[str] = mapped_column(String(255), nullable=False)
    odenecek_tutar: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    durum: Mapped[str] = mapped_column(String(16), nullable=False, default=DURUM_ONIZLEME)
    cari_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cariler.id", ondelete="SET NULL"), index=True
    )
    fatura_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("faturalar.id", ondelete="SET NULL"), index=True
    )
    xml_ham: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)


class GelenUrunEslemesi(TenantMixin, Base):
    __tablename__ = "gelen_urun_eslemeleri"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "tedarikci_id", "satici_kodu", name="uq_gelen_urun_eslemeleri_tedarikci_kod"
        ),
    )

    tedarikci_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cariler.id", ondelete="CASCADE"), index=True, nullable=False
    )
    satici_kodu: Mapped[str] = mapped_column(String(64), nullable=False)
    urun_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("urunler.id", ondelete="CASCADE"), index=True, nullable=False
    )
