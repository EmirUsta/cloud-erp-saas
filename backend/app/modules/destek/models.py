from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models import Base, TenantMixin


class DestekTalebi(TenantMixin, Base):
    __tablename__ = "destek_talepleri"
    __table_args__ = (
        CheckConstraint(
            "kategori IN ('fatura','e_belge','muhasebe','hesap','diger')",
            name="ck_destek_talepleri_kategori",
        ),
        CheckConstraint("oncelik IN ('normal','acil')", name="ck_destek_talepleri_oncelik"),
        CheckConstraint("durum IN ('acik','yanitlandi','kapali')", name="ck_destek_talepleri_durum"),
    )

    olusturan_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    konu: Mapped[str] = mapped_column(String(150), nullable=False)
    kategori: Mapped[str] = mapped_column(String(16), nullable=False)
    oncelik: Mapped[str] = mapped_column(String(8), nullable=False, default="normal")
    durum: Mapped[str] = mapped_column(String(12), nullable=False, default="acik")
    sayfa_yolu: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    tarayici: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    guncelleme_zamani: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    mesajlar: Mapped[list[DestekMesaji]] = relationship(
        back_populates="talep",
        cascade="all, delete-orphan",
        lazy="raise",
        order_by="DestekMesaji.zaman",
    )


class DestekMesaji(Base):
    __tablename__ = "destek_mesajlari"
    __table_args__ = (
        CheckConstraint("gonderen_tur IN ('kullanici','destek')", name="ck_destek_mesajlari_gonderen"),
        CheckConstraint("char_length(metin) BETWEEN 1 AND 4000", name="ck_destek_mesajlari_metin"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), index=True, nullable=False
    )
    talep_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("destek_talepleri.id", ondelete="CASCADE"), index=True, nullable=False
    )
    gonderen_tur: Mapped[str] = mapped_column(String(10), nullable=False)
    gonderen_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    metin: Mapped[str] = mapped_column(Text, nullable=False)
    zaman: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    talep: Mapped[DestekTalebi] = relationship(back_populates="mesajlar", lazy="raise")
