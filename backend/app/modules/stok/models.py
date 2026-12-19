from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Numeric, String, Text, UniqueConstraint, text, true
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, TenantMixin


class Urun(TenantMixin, Base):
    __tablename__ = "urunler"
    __table_args__ = (
        UniqueConstraint("tenant_id", "kod", name="uq_urunler_tenant_kod"),
        CheckConstraint("kdv_orani IN (0,1,10,20)", name="ck_urunler_kdv_orani"),
        CheckConstraint("tip IN ('stoklu','hizmet')", name="ck_urunler_tip"),
        Index(
            "uq_urunler_tenant_barkod",
            "tenant_id",
            "barkod",
            unique=True,
            postgresql_where=text("barkod IS NOT NULL"),
        ),
    )

    kod: Mapped[str] = mapped_column(String(64), nullable=False)
    ad: Mapped[str] = mapped_column(String(255), nullable=False)
    birim: Mapped[str] = mapped_column(String(16), nullable=False)
    kdv_orani: Mapped[int] = mapped_column(nullable=False)
    alis_fiyati: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    satis_fiyati: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    aktif: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())
    tip: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'stoklu'"))
    barkod: Mapped[str | None] = mapped_column(Text)


class Depo(TenantMixin, Base):
    __tablename__ = "depolar"
    __table_args__ = (
        UniqueConstraint("tenant_id", "kod", name="uq_depolar_tenant_kod"),
        Index(
            "uq_depolar_tenant_varsayilan",
            "tenant_id",
            unique=True,
            postgresql_where=text("varsayilan"),
        ),
    )

    kod: Mapped[str] = mapped_column(String(32), nullable=False)
    ad: Mapped[str] = mapped_column(String(255), nullable=False)
    adres: Mapped[str | None] = mapped_column(Text)
    varsayilan: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    aktif: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())


class StokHareket(TenantMixin, Base):
    __tablename__ = "stok_hareketleri"
    __table_args__ = (CheckConstraint("tip IN ('giris','cikis','duzeltme')", name="ck_stok_hareketleri_tip"),)

    urun_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("urunler.id", ondelete="CASCADE"), index=True, nullable=False
    )
    depo_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("depolar.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    miktar: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    tip: Mapped[str] = mapped_column(String(16), nullable=False)
    kaynak_tip: Mapped[str | None] = mapped_column(String(32))
    kaynak_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    aciklama: Mapped[str | None] = mapped_column(Text)
