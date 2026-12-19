from __future__ import annotations

from uuid import uuid4
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import Enum

from app.domain.money import ZERO, round_amount
from app.domain.tax import (
    HUNDRED,
    DiscountType,
    DocumentTotals,
    LineInput,
    LineTotals,
    compute_document,
    compute_line,
)


class FaturaTipi(str, Enum):
    SATIS = "SATIS"
    ALIS = "ALIS"


class Senaryo(str, Enum):
    TEMELFATURA = "TEMELFATURA"
    TICARIFATURA = "TICARIFATURA"


class Profil(str, Enum):
    E_FATURA = "e-Fatura"
    E_ARSIV = "e-Arsiv"


@dataclass(frozen=True)
class Taraf:
    unvan: str
    vergi_no: str
    vergi_dairesi: str = ""
    adres: str = ""
    sehir: str = ""
    ilce: str = ""
    ulke: str = "Türkiye"
    email: str = ""
    telefon: str = ""
    ad: str = ""
    soyad: str = ""

    def __post_init__(self) -> None:
        if not self.vergi_no.isdigit() or len(self.vergi_no) not in (10, 11):
            raise ValueError("vergi_no must be 10 (VKN) or 11 (TCKN) digits")

    def kisi_adi(self) -> tuple[str, str]:
        if self.ad and self.soyad:
            return self.ad, self.soyad
        parts = self.unvan.strip().rsplit(" ", 1)
        if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
            raise ValueError("TCKN taraf icin ad ve soyad gerekli")
        return parts[0].strip(), parts[1].strip()

    @property
    def scheme_id(self) -> str:
        return "VKN" if len(self.vergi_no) == 10 else "TCKN"


@dataclass(frozen=True)
class TlTutarlari:
    matrah: Decimal
    kdv: Decimal
    tevkifat: Decimal


def tl_tutarlari(
    matrah: Decimal,
    kdv_orani: Decimal,
    tevkifat: tuple[int, int] | None,
    kur: Decimal,
) -> TlTutarlari:
    matrah_tl = round_amount(matrah * kur)
    kdv_tl = round_amount(matrah_tl * kdv_orani / HUNDRED)
    tevkifat_tl = ZERO
    if tevkifat is not None:
        num, den = tevkifat
        tevkifat_tl = round_amount(kdv_tl * Decimal(num) / Decimal(den))
    return TlTutarlari(matrah=matrah_tl, kdv=kdv_tl, tevkifat=tevkifat_tl)


@dataclass(frozen=True)
class Satir:
    ad: str
    miktar: Decimal
    birim_fiyat: Decimal
    kdv_orani: Decimal = Decimal("20")
    birim_kodu: str = "C62"
    iskonto_tipi: DiscountType = DiscountType.NONE
    iskonto: Decimal = ZERO
    tevkifat: tuple[int, int] | None = None
    tevkifat_kodu: str = ""
    urun_kodu: str = ""
    istisna_kodu: str = ""
    istisna_sebebi: str = ""

    def hesapla(self) -> LineTotals:
        return compute_line(
            LineInput(
                quantity=self.miktar,
                unit_price=self.birim_fiyat,
                kdv_rate=self.kdv_orani,
                discount_type=self.iskonto_tipi,
                discount_value=self.iskonto,
                withholding=self.tevkifat,
            )
        )


@dataclass
class Fatura:
    no: str
    tarih: date
    satici: Taraf
    alici: Taraf
    satirlar: list[Satir]
    tip: FaturaTipi = FaturaTipi.SATIS
    senaryo: Senaryo = Senaryo.TEMELFATURA
    profil: Profil = Profil.E_FATURA
    para_birimi: str = "TRY"
    kur: Decimal | None = None
    uuid: str = field(default_factory=lambda: str(uuid4()))
    vade_tarihi: date | None = None
    notlar: list[str] = field(default_factory=list)

    def satir_toplamlari(self) -> list[LineTotals]:
        return [s.hesapla() for s in self.satirlar]

    def toplamlar(self) -> DocumentTotals:
        return compute_document(self.satir_toplamlari())
