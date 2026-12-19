from __future__ import annotations

import uuid

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, TenantMixin


class FaturaGonderim(TenantMixin, Base):
    __tablename__ = "fatura_gonderimleri"
    __table_args__ = (
        CheckConstraint("durum IN ('kuyrukta','gonderildi','hata')", name="ck_fatura_gonderimleri_durum"),
    )

    fatura_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("faturalar.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    kullanici_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    alici: Mapped[str] = mapped_column(String(255), nullable=False)
    konu: Mapped[str] = mapped_column(String(255), nullable=False)
    durum: Mapped[str] = mapped_column(String(16), nullable=False)
    hata: Mapped[str | None] = mapped_column(Text)
    ek_adi: Mapped[str] = mapped_column(String(255), nullable=False)
    ek_boyutu: Mapped[int] = mapped_column(Integer, nullable=False)
    is_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
