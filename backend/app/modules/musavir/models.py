from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, Boolean, CheckConstraint, DateTime, Integer, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base


class Musavir(Base):
    __tablename__ = "musavirler"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    ad: Mapped[str] = mapped_column(String(255), nullable=False)
    token_version: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    totp_secret_enc: Mapped[str | None] = mapped_column(String(512))
    totp_aktif: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    totp_son_adim: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class MusavirFirma(Base):
    __tablename__ = "musavir_firmalar"
    __table_args__ = (
        UniqueConstraint("musavir_id", "tenant_id", name="uq_musavir_firmalar_musavir_tenant"),
        UniqueConstraint("tenant_id", "email", name="uq_musavir_firmalar_tenant_email"),
        CheckConstraint("durum IN ('davet','aktif','iptal')", name="ck_musavir_firmalar_durum"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    musavir_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("musavirler.id", ondelete="CASCADE"), index=True
    )
    email: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), index=True, nullable=False
    )
    durum: Mapped[str] = mapped_column(String(8), nullable=False, default="davet")
    davet_eden_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    kabul_tarihi: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    kod_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    kod_son_kullanma: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
