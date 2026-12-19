from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, TenantMixin
from app.modules.pazaryeri.providers import PAZARYERLERI

_PAZARYERI_SQL = ", ".join(f"'{p}'" for p in PAZARYERLERI)


class PazaryeriBaglanti(TenantMixin, Base):
    __tablename__ = "pazaryeri_baglantilari"
    __table_args__ = (
        CheckConstraint(f"pazaryeri IN ({_PAZARYERI_SQL})", name="ck_pazaryeri_baglantilari_pazaryeri"),
    )

    pazaryeri: Mapped[str] = mapped_column(String(16), nullable=False)
    ad: Mapped[str] = mapped_column(String(120), nullable=False)
    api_anahtar_son4: Mapped[str | None] = mapped_column(String(4))
    api_bilgileri_sifreli: Mapped[str] = mapped_column(Text, nullable=False)
    aktif: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())
    son_senkron: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PazaryeriSiparis(TenantMixin, Base):
    __tablename__ = "pazaryeri_siparisleri"
    __table_args__ = (
        UniqueConstraint("tenant_id", "pazaryeri", "siparis_no", name="uq_pazaryeri_siparisleri_siparis"),
        CheckConstraint("durum IN ('yeni','faturalandi','iptal','hata')", name="ck_pazaryeri_siparisleri_durum"),
        CheckConstraint(f"pazaryeri IN ({_PAZARYERI_SQL})", name="ck_pazaryeri_siparisleri_pazaryeri"),
    )

    baglanti_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("pazaryeri_baglantilari.id", ondelete="SET NULL"), index=True
    )
    pazaryeri: Mapped[str] = mapped_column(String(16), nullable=False)
    siparis_no: Mapped[str] = mapped_column(String(64), nullable=False)
    siparis_tarihi: Mapped[date] = mapped_column(Date, nullable=False)
    pazaryeri_durumu: Mapped[str | None] = mapped_column(String(64))
    durum: Mapped[str] = mapped_column(String(16), nullable=False, default="yeni")
    hata_mesaji: Mapped[str | None] = mapped_column(Text)
    musteri_ad: Mapped[str] = mapped_column(String(255), nullable=False)
    musteri_tckn_vkn: Mapped[str | None] = mapped_column(String(11))
    musteri_adres: Mapped[str | None] = mapped_column(Text)
    toplam_kdv_dahil: Mapped[Decimal] = mapped_column(Numeric(19, 2), nullable=False, default=Decimal("0"))
    komisyon_tutari: Mapped[Decimal] = mapped_column(Numeric(19, 2), nullable=False, default=Decimal("0"))
    kargo_tutari: Mapped[Decimal] = mapped_column(Numeric(19, 2), nullable=False, default=Decimal("0"))
    satirlar: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    ham: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    cari_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cariler.id", ondelete="SET NULL"), index=True
    )
    fatura_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("faturalar.id", ondelete="SET NULL"), index=True
    )
    iptal_uyari: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    guncelleme_zamani: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class UrunEsleme(TenantMixin, Base):
    __tablename__ = "pazaryeri_urun_eslemeleri"
    __table_args__ = (
        UniqueConstraint("tenant_id", "pazaryeri", "barkod", name="uq_pazaryeri_urun_eslemeleri_barkod"),
        UniqueConstraint("tenant_id", "pazaryeri", "stok_kodu", name="uq_pazaryeri_urun_eslemeleri_stok_kodu"),
        CheckConstraint(
            "barkod IS NOT NULL OR stok_kodu IS NOT NULL", name="ck_pazaryeri_urun_eslemeleri_anahtar"
        ),
        CheckConstraint(f"pazaryeri IN ({_PAZARYERI_SQL})", name="ck_pazaryeri_urun_eslemeleri_pazaryeri"),
    )

    pazaryeri: Mapped[str] = mapped_column(String(16), nullable=False)
    barkod: Mapped[str | None] = mapped_column(String(64))
    stok_kodu: Mapped[str | None] = mapped_column(String(64))
    urun_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("urunler.id", ondelete="CASCADE"), index=True, nullable=False
    )
