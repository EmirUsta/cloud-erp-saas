from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, TenantMixin

ANONIMLESTIR = "anonimlestir"


class KvkkIslemi(TenantMixin, Base):
    __tablename__ = "kvkk_islemleri"

    kullanici_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    islem: Mapped[str] = mapped_column(String(32), nullable=False)
    cari_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    etiket: Mapped[str] = mapped_column(String(64), nullable=False)
    degisen_alanlar: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    korunan_alanlar: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    siparis_idleri: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)


class KvkkAydinlatmaMetni(TenantMixin, Base):
    __tablename__ = "kvkk_aydinlatma_metinleri"
    __table_args__ = (UniqueConstraint("tenant_id", name="uq_kvkk_aydinlatma_metinleri_tenant"),)

    metin: Mapped[str] = mapped_column(Text, nullable=False)
    guncelleyen_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    guncelleme_zamani: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
