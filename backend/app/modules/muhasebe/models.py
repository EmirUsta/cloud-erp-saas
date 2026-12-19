from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models import Base, TenantMixin

HESAP_TIPLERI = ("varlik", "borc", "ozkaynak", "gelir", "gider", "maliyet", "nazim")
KAYNAK_TIPLERI = ("fatura", "tahsilat", "odeme", "manuel", "acilis", "iptal", "cek", "kur_farki", "perakende", "perakende_iade")
KOD_REGEX = r"^([0-9]{2}|[0-9]{3}|[0-9]{3}\.[0-9]{2})$"


class MuhasebeHesap(TenantMixin, Base):
    __tablename__ = "muhasebe_hesaplar"
    __table_args__ = (
        UniqueConstraint("tenant_id", "kod", name="uq_muhasebe_hesaplar_tenant_kod"),
        CheckConstraint(
            "tip IN ('varlik','borc','ozkaynak','gelir','gider','maliyet','nazim')",
            name="ck_muhasebe_hesaplar_tip",
        ),
        CheckConstraint(
            "kod ~ '^([0-9]{2}|[0-9]{3}|[0-9]{3}\\.[0-9]{2})$'", name="ck_muhasebe_hesaplar_kod"
        ),
    )

    kod: Mapped[str] = mapped_column(String(10), nullable=False)
    ad: Mapped[str] = mapped_column(String(255), nullable=False)
    tip: Mapped[str] = mapped_column(String(8), nullable=False)
    ust_kod: Mapped[str | None] = mapped_column(String(10))
    aktif: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    sistem: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")


class YevmiyeFis(TenantMixin, Base):
    __tablename__ = "yevmiye_fisleri"
    __table_args__ = (
        UniqueConstraint("tenant_id", "yil", "fis_no", name="uq_yevmiye_fisleri_no"),
        CheckConstraint(
            "kaynak_tip IN ('fatura','tahsilat','odeme','manuel','acilis','iptal','cek','kur_farki','perakende','perakende_iade')",
            name="ck_yevmiye_fisleri_kaynak_tip",
        ),
        CheckConstraint("durum IN ('kesin')", name="ck_yevmiye_fisleri_durum"),
        Index(
            "uq_yevmiye_fisleri_ters",
            "ters_fis_id",
            unique=True,
            postgresql_where=text("ters_fis_id IS NOT NULL"),
        ),
        Index("ix_yevmiye_fisleri_tenant_tarih", "tenant_id", "tarih"),
    )

    yil: Mapped[int] = mapped_column(Integer, nullable=False)
    fis_no: Mapped[int] = mapped_column(Integer, nullable=False)
    tarih: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    aciklama: Mapped[str | None] = mapped_column(Text)
    kaynak_tip: Mapped[str] = mapped_column(String(16), nullable=False)
    kaynak_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    ters_fis_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("yevmiye_fisleri.id", ondelete="RESTRICT")
    )
    durum: Mapped[str] = mapped_column(String(8), nullable=False, default="kesin", server_default="kesin")

    kalemler: Mapped[list[YevmiyeKalem]] = relationship(
        back_populates="fis", lazy="selectin", order_by="YevmiyeKalem.sira"
    )


class YevmiyeKalem(TenantMixin, Base):
    __tablename__ = "yevmiye_kalemleri"
    __table_args__ = (
        CheckConstraint(
            "borc >= 0 AND alacak >= 0 AND ((borc > 0 AND alacak = 0) OR (borc = 0 AND alacak > 0))",
            name="ck_yevmiye_kalemleri_tutar",
        ),
    )

    fis_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("yevmiye_fisleri.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    sira: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    hesap_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("muhasebe_hesaplar.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    borc: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False, default=Decimal("0"))
    alacak: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False, default=Decimal("0"))
    aciklama: Mapped[str | None] = mapped_column(Text)

    fis: Mapped[YevmiyeFis] = relationship(back_populates="kalemler")
    hesap: Mapped[MuhasebeHesap] = relationship(lazy="joined")


class FisSayac(TenantMixin, Base):
    __tablename__ = "yevmiye_sayaclari"
    __table_args__ = (UniqueConstraint("tenant_id", "yil", name="uq_yevmiye_sayaclari"),)

    yil: Mapped[int] = mapped_column(Integer, nullable=False)
    son_no: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class MuhasebeAyar(TenantMixin, Base):
    __tablename__ = "muhasebe_ayarlari"
    __table_args__ = (UniqueConstraint("tenant_id", name="uq_muhasebe_ayarlari_tenant"),)

    satis_hesabi: Mapped[str] = mapped_column(String(10), nullable=False, default="600")
    alis_hesabi: Mapped[str] = mapped_column(String(10), nullable=False, default="153")
    alici_hesabi: Mapped[str] = mapped_column(String(10), nullable=False, default="120")
    satici_hesabi: Mapped[str] = mapped_column(String(10), nullable=False, default="320")
    hesaplanan_kdv: Mapped[str] = mapped_column(String(10), nullable=False, default="391")
    indirilecek_kdv: Mapped[str] = mapped_column(String(10), nullable=False, default="191")
    kasa_banka_hesap_esleme: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    kilit_tarihi: Mapped[date | None] = mapped_column(Date)


class KurFarkiKayit(TenantMixin, Base):
    __tablename__ = "kur_farki_kayitlari"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "tur", "tarih", "cari_id", "para_birimi", name="uq_kur_farki_kayitlari"
        ),
        CheckConstraint("tur IN ('degerleme','gerceklesen')", name="ck_kur_farki_kayitlari_tur"),
        CheckConstraint("hesap_kod IN ('120','320')", name="ck_kur_farki_kayitlari_hesap"),
        CheckConstraint("para_birimi ~ '^[A-Z]{3}$'", name="ck_kur_farki_kayitlari_para_birimi"),
    )

    tur: Mapped[str] = mapped_column(String(16), nullable=False)
    tarih: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    cari_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cariler.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    para_birimi: Mapped[str] = mapped_column(String(3), nullable=False)
    hesap_kod: Mapped[str] = mapped_column(String(10), nullable=False)
    tutar: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    fis_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("yevmiye_fisleri.id", ondelete="RESTRICT"), index=True
    )


class MuhasebeBekleyen(TenantMixin, Base):
    __tablename__ = "muhasebe_bekleyenler"
    __table_args__ = (UniqueConstraint("tenant_id", "kaynak_tip", "kaynak_id", name="uq_muhasebe_bekleyen"),)

    kaynak_tip: Mapped[str] = mapped_column(String(8), nullable=False)
    kaynak_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    neden: Mapped[str] = mapped_column(String(255), nullable=False)


class StokMaliyetHareketi(TenantMixin, Base):
    __tablename__ = "stok_maliyet_hareketleri"
    __table_args__ = (
        CheckConstraint("tip IN ('giris','cikis')", name="ck_stok_maliyet_hareketleri_tip"),
        CheckConstraint(
            "kaynak_tip IN ('fatura','fatura_iptal')", name="ck_stok_maliyet_hareketleri_kaynak_tip"
        ),
        CheckConstraint("miktar > 0 AND tutar >= 0", name="ck_stok_maliyet_hareketleri_tutar"),
        CheckConstraint(
            "maliyetsiz_miktar >= 0 AND maliyetsiz_miktar <= miktar",
            name="ck_stok_maliyet_hareketleri_maliyetsiz",
        ),
        CheckConstraint(
            "miktar_sonra >= 0 AND deger_sonra >= 0", name="ck_stok_maliyet_hareketleri_sonra"
        ),
        Index("ix_stok_maliyet_hareketleri_urun_seq", "tenant_id", "urun_id", "seq"),
    )

    seq: Mapped[int] = mapped_column(BigInteger, Identity(), nullable=False, unique=True)
    urun_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("urunler.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    satir_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("fatura_satirlari.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    tip: Mapped[str] = mapped_column(String(8), nullable=False)
    kaynak_tip: Mapped[str] = mapped_column(String(16), nullable=False)
    kaynak_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True, nullable=False)
    miktar: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    tutar: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    maliyetsiz_miktar: Mapped[Decimal] = mapped_column(
        Numeric(19, 4), nullable=False, default=Decimal("0"), server_default="0"
    )
    miktar_sonra: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
    deger_sonra: Mapped[Decimal] = mapped_column(Numeric(19, 4), nullable=False)
