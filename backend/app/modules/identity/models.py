from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Index, Integer, Column, DateTime, ForeignKey, String, Table, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models import Base, TenantMixin

user_roles = Table(
    "user_roles",
    Base.metadata,
    Column("user_id", UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("role_id", UUID(as_uuid=True), ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
)


class Tenant(Base):
    __tablename__ = "tenants"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(63), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Role(TenantMixin, Base):
    __tablename__ = "roles"
    __table_args__ = (UniqueConstraint("tenant_id", "name", name="uq_roles_tenant_name"),)

    name: Mapped[str] = mapped_column(String(63), nullable=False)


class User(TenantMixin, Base):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("tenant_id", "email", name="uq_users_tenant_email"),)

    email: Mapped[str] = mapped_column(String(255), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    token_version: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )

    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    totp_secret_enc: Mapped[str | None] = mapped_column(String(512))
    totp_aktif: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    totp_son_adim: Mapped[int | None] = mapped_column(BigInteger)

    roles: Mapped[list[Role]] = relationship(secondary=user_roles, lazy="selectin")


class MfaKurtarmaKodu(Base):
    __tablename__ = "mfa_kurtarma_kodlari"
    __table_args__ = (
        CheckConstraint("subject_kind IN ('user','musavir')", name="ck_mfa_kurtarma_subject_kind"),
        Index("ix_mfa_kurtarma_subject", "subject_kind", "subject_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    subject_kind: Mapped[str] = mapped_column(String(8), nullable=False)
    subject_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class EmailToken(Base):
    __tablename__ = "email_tokenlari"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_email_tokenlari_token_hash"),
        Index("ix_email_tokenlari_subject", "subject_kind", "subject_id", "purpose"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    subject_kind: Mapped[str] = mapped_column(String(8), nullable=False)
    subject_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    purpose: Mapped[str] = mapped_column(String(16), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class KullaniciDavet(TenantMixin, Base):
    __tablename__ = "kullanici_davetleri"
    __table_args__ = (
        CheckConstraint(
            "rol IN ('yonetici','muhasebe','satis','salt_okunur')", name="ck_kullanici_davetleri_rol"
        ),
        Index("ix_kullanici_davetleri_kod_hash", "kod_hash", unique=True),
    )

    email: Mapped[str] = mapped_column(String(255), nullable=False)
    rol: Mapped[str] = mapped_column(String(32), nullable=False)
    kod_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    son_kullanma: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    kullanildi_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    davet_eden_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class Oturum(Base):
    __tablename__ = "oturumlar"
    __table_args__ = (
        CheckConstraint("sahip_tur IN ('kullanici','musavir')", name="ck_oturumlar_sahip_tur"),
        Index("ix_oturumlar_aile", "aile_id"),
        Index("ix_oturumlar_sahip", "sahip_tur", "sahip_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    sahip_tur: Mapped[str] = mapped_column(String(12), nullable=False)
    sahip_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE")
    )
    aile_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    olusturma: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    son_kullanim: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    bitis: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    iptal_zamani: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    iptal_nedeni: Mapped[str | None] = mapped_column(String(24))
    halef_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("oturumlar.id", ondelete="SET NULL")
    )
    ip: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(512))
