from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, TenantMixin


class FirmaProfili(TenantMixin, Base):
    __tablename__ = "firma_profili"
    __table_args__ = (UniqueConstraint("tenant_id", name="uq_firma_profili_tenant"),)

    unvan: Mapped[str] = mapped_column(String(255), nullable=False)
    vkn: Mapped[str] = mapped_column(String(11), nullable=False)
    vergi_dairesi: Mapped[str | None] = mapped_column(String(128))
    adres: Mapped[str | None] = mapped_column(Text)
    il: Mapped[str | None] = mapped_column(String(64))
    ilce: Mapped[str | None] = mapped_column(String(64))
    posta_kodu: Mapped[str | None] = mapped_column(String(5))
    ulke: Mapped[str] = mapped_column(String(64), nullable=False, default="Türkiye")
    email: Mapped[str | None] = mapped_column(String(255))
    telefon: Mapped[str | None] = mapped_column(String(32))
    ad: Mapped[str | None] = mapped_column(String(64))
    soyad: Mapped[str | None] = mapped_column(String(64))
    negatif_stok_izni: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )


class EfaturaGonderim(TenantMixin, Base):
    __tablename__ = "efatura_gonderimleri"

    fatura_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("faturalar.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    ettn: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    xml: Mapped[str] = mapped_column(Text, nullable=False)
    durum: Mapped[str] = mapped_column(String(16), nullable=False)
    saglayici: Mapped[str] = mapped_column(String(32), nullable=False)
    saglayici_ref: Mapped[str | None] = mapped_column(String(128))
    mesaj: Mapped[str | None] = mapped_column(Text)
    saklama_bitis: Mapped[date] = mapped_column(Date, nullable=False)


class EfaturaEntegratorAyari(TenantMixin, Base):
    __tablename__ = "efatura_entegrator_ayarlari"
    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_efatura_entegrator_ayarlari_tenant"),
        CheckConstraint("saglayici IN ('mock','nilvera')", name="ck_efatura_entegrator_ayarlari_saglayici"),
        CheckConstraint("ortam IN ('test','canli')", name="ck_efatura_entegrator_ayarlari_ortam"),
    )

    saglayici: Mapped[str] = mapped_column(String(16), nullable=False)
    ortam: Mapped[str] = mapped_column(String(8), nullable=False)
    api_anahtar_sifreli: Mapped[str | None] = mapped_column(Text)
    api_anahtar_son4: Mapped[str | None] = mapped_column(String(4))
    etiket: Mapped[str | None] = mapped_column(String(64))
    aktif: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    guncelleme: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
