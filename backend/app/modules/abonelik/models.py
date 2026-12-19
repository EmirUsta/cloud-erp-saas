from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, TenantMixin

PLAN_SQL = "'ucretsiz','baslangic','profesyonel','musavir_paketi'"


class Abonelik(TenantMixin, Base):
    __tablename__ = "abonelikler"
    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_abonelikler_tenant"),
        CheckConstraint(f"plan IN ({PLAN_SQL})", name="ck_abonelikler_plan"),
        CheckConstraint(
            f"bekleyen_plan IS NULL OR bekleyen_plan IN ({PLAN_SQL})",
            name="ck_abonelikler_bekleyen_plan",
        ),
        CheckConstraint(
            "durum IN ('deneme','aktif','odeme_bekliyor','iptal')", name="ck_abonelikler_durum"
        ),
    )

    plan: Mapped[str] = mapped_column(String(16), nullable=False)
    durum: Mapped[str] = mapped_column(String(16), nullable=False)
    deneme_bitis: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    donem_bitis: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    odeme_gecikme_baslangic: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    bekleyen_plan: Mapped[str | None] = mapped_column(String(16))
    saglayici_ref: Mapped[str | None] = mapped_column(String(64))
    guncelleme_zamani: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AbonelikOdemesi(TenantMixin, Base):
    __tablename__ = "abonelik_odemeleri"
    __table_args__ = (
        CheckConstraint(f"plan IN ({PLAN_SQL})", name="ck_abonelik_odemeleri_plan"),
        CheckConstraint("durum IN ('basarili','basarisiz')", name="ck_abonelik_odemeleri_durum"),
        CheckConstraint("tutar >= 0", name="ck_abonelik_odemeleri_tutar"),
    )

    plan: Mapped[str] = mapped_column(String(16), nullable=False)
    tutar: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    para_birimi: Mapped[str] = mapped_column(String(3), nullable=False)
    durum: Mapped[str] = mapped_column(String(16), nullable=False)
    saglayici_ref: Mapped[str] = mapped_column(String(64), nullable=False)
    aciklama: Mapped[str | None] = mapped_column(String(255))


class OdemeBildirimi(Base):
    __tablename__ = "odeme_bildirimleri"
    __table_args__ = (
        CheckConstraint("plan_kodu IN ('baslangic','profesyonel')", name="ck_odeme_bildirimleri_plan"),
        CheckConstraint("donem IN ('aylik','yillik')", name="ck_odeme_bildirimleri_donem"),
        CheckConstraint(
            "durum IN ('bekliyor','onaylandi','reddedildi')", name="ck_odeme_bildirimleri_durum"
        ),
        CheckConstraint("tutar > 0", name="ck_odeme_bildirimleri_tutar"),
        CheckConstraint(
            "durum <> 'reddedildi' OR karar_notu IS NOT NULL", name="ck_odeme_bildirimleri_red_notu"
        ),
        Index(
            "uq_odeme_bildirimleri_bekleyen",
            "tenant_id",
            "plan_kodu",
            unique=True,
            postgresql_where=text("durum = 'bekliyor'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), index=True, nullable=False
    )
    olusturma: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    plan_kodu: Mapped[str] = mapped_column(String(16), nullable=False)
    donem: Mapped[str] = mapped_column(String(8), nullable=False)
    tutar: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    odeme_tarihi: Mapped[date] = mapped_column(Date, nullable=False)
    gonderen_ad: Mapped[str] = mapped_column(String(120), nullable=False)
    dekont_no: Mapped[str | None] = mapped_column(String(64))
    aciklama: Mapped[str | None] = mapped_column(String(255))
    durum: Mapped[str] = mapped_column(String(16), nullable=False)
    karar_notu: Mapped[str | None] = mapped_column(String(255))
    karar_zamani: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
