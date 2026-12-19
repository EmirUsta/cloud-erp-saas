from __future__ import annotations

from sqlalchemy import String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, TenantMixin


class Cari(TenantMixin, Base):
    __tablename__ = "cariler"
    __table_args__ = (UniqueConstraint("tenant_id", "vergi_no", name="uq_cariler_tenant_vergi_no"),)

    unvan: Mapped[str] = mapped_column(String(255), nullable=False)
    ad: Mapped[str | None] = mapped_column(String(64))
    soyad: Mapped[str | None] = mapped_column(String(64))
    vergi_no: Mapped[str | None] = mapped_column(String(11))
    tip: Mapped[str] = mapped_column(String(16), nullable=False)
    telefon: Mapped[str | None] = mapped_column(String(32))
    email: Mapped[str | None] = mapped_column(String(255))
    adres: Mapped[str | None] = mapped_column(Text)
    il: Mapped[str | None] = mapped_column(String(64))
    ilce: Mapped[str | None] = mapped_column(String(64))
    posta_kodu: Mapped[str | None] = mapped_column(String(5))
    vergi_dairesi: Mapped[str | None] = mapped_column(String(128))
    ulke: Mapped[str] = mapped_column(String(64), nullable=False, default="Türkiye", server_default="Türkiye")
