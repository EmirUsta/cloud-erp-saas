from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from enum import Enum
from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.domain.gib_codes import TAX_EXEMPTION_REASON_CODES, WITHHOLDING_PERCENTS
from app.modules.beyan.stopaj import STOPAJ_TURLERI
from app.modules.doviz.service import normalize_para_birimi


SATIR_MAKS = 500
TURKIYE_SAATI = timezone(timedelta(hours=3))


class FaturaTarihAyar(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FATURA_TARIH_", extra="ignore")

    geri_gun: int = Field(default=365, ge=0)
    ileri_gun: int = Field(default=30, ge=0)


@lru_cache
def get_tarih_ayar() -> FaturaTarihAyar:
    return FaturaTarihAyar()


def tarih_araligi_kontrol(tarih: date | None) -> date | None:
    if tarih is None:
        return None
    ayar = get_tarih_ayar()
    bugun = datetime.now(TURKIYE_SAATI).date()
    en_erken = bugun - timedelta(days=ayar.geri_gun)
    en_gec = bugun + timedelta(days=ayar.ileri_gun)
    if not en_erken <= tarih <= en_gec:
        raise ValueError(
            f"Fatura tarihi {en_erken.isoformat()} ile {en_gec.isoformat()} aralığında olmalıdır"
        )
    return tarih


class FaturaTip(str, Enum):
    satis = "satis"
    alis = "alis"


class SatirIn(BaseModel):
    urun_id: uuid.UUID | None = None
    depo_id: uuid.UUID | None = None
    aciklama: str | None = None
    miktar: Decimal = Field(gt=0, max_digits=19, decimal_places=4)
    birim: str = Field(default="adet", min_length=1, max_length=16)
    birim_fiyat: Decimal = Field(ge=0, max_digits=19, decimal_places=4)
    iskonto_yuzde: Decimal | None = Field(default=None, ge=0, le=100, max_digits=19, decimal_places=4)
    iskonto_tutar: Decimal | None = Field(default=None, ge=0, max_digits=19, decimal_places=4)
    kdv_orani: Literal[0, 1, 10, 20] | None = None
    tevkifat_pay: int | None = Field(default=None, ge=0)
    tevkifat_payda: int | None = Field(default=None, gt=0)
    tevkifat_kodu: str | None = Field(default=None, min_length=3, max_length=3)
    istisna_kodu: str | None = Field(default=None, min_length=3, max_length=3)
    istisna_sebebi: str | None = Field(default=None, max_length=255)
    stopaj_turu: str | None = Field(default=None, max_length=32)

    @model_validator(mode="after")
    def _check(self) -> SatirIn:
        if self.kdv_orani is None and self.urun_id is None:
            raise ValueError("kdv_orani zorunlu (urun_id verilmediğinde)")
        if self.stopaj_turu is not None and self.stopaj_turu not in STOPAJ_TURLERI:
            raise ValueError(f"unknown stopaj_turu {self.stopaj_turu}")
        if self.iskonto_yuzde is not None and self.iskonto_tutar is not None:
            raise ValueError("iskonto_yuzde and iskonto_tutar are mutually exclusive")
        if (self.tevkifat_pay is None) != (self.tevkifat_payda is None):
            raise ValueError("tevkifat_pay and tevkifat_payda must be given together")
        if self.tevkifat_pay is not None and self.tevkifat_pay > self.tevkifat_payda:
            raise ValueError("tevkifat_pay exceeds tevkifat_payda")
        if self.tevkifat_kodu is not None:
            allowed = WITHHOLDING_PERCENTS.get(self.tevkifat_kodu)
            if allowed is None:
                raise ValueError(f"unknown tevkifat_kodu {self.tevkifat_kodu}")
            if self.tevkifat_pay is None or self.tevkifat_payda is None:
                raise ValueError("tevkifat_kodu requires tevkifat_pay and tevkifat_payda")
            percent = Decimal(self.tevkifat_pay) * 100 / Decimal(self.tevkifat_payda)
            if percent not in {Decimal(p) for p in allowed}:
                raise ValueError(
                    f"tevkifat {self.tevkifat_pay}/{self.tevkifat_payda} is not valid for code {self.tevkifat_kodu}"
                )
        if self.istisna_kodu is not None:
            if self.istisna_kodu not in TAX_EXEMPTION_REASON_CODES:
                raise ValueError(f"unknown istisna_kodu {self.istisna_kodu}")
            if self.kdv_orani not in (None, 0):
                raise ValueError("istisna_kodu is only valid for kdv_orani 0")
        if self.istisna_sebebi is not None and self.kdv_orani not in (None, 0):
            raise ValueError("istisna_sebebi is only valid for kdv_orani 0")
        return self


class FaturaCreate(BaseModel):
    tip: FaturaTip
    cari_id: uuid.UUID
    tarih: date | None = None
    vade_tarihi: date | None = None
    para_birimi: str = Field(default="TRY", min_length=3, max_length=3)
    kur: Decimal | None = Field(default=None, gt=0, max_digits=19, decimal_places=6)
    aciklama: str | None = None
    depo_id: uuid.UUID | None = None
    satirlar: list[SatirIn] = Field(min_length=1, max_length=SATIR_MAKS)

    @field_validator("para_birimi")
    @classmethod
    def _para_birimi(cls, value: str) -> str:
        return normalize_para_birimi(value)


class FaturaUpdate(BaseModel):
    cari_id: uuid.UUID | None = None
    tarih: date | None = None
    vade_tarihi: date | None = None
    para_birimi: str | None = Field(default=None, min_length=3, max_length=3)
    kur: Decimal | None = Field(default=None, gt=0, max_digits=19, decimal_places=6)
    aciklama: str | None = None
    depo_id: uuid.UUID | None = None
    satirlar: list[SatirIn] | None = Field(default=None, min_length=1, max_length=SATIR_MAKS)

    @field_validator("para_birimi")
    @classmethod
    def _para_birimi(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return normalize_para_birimi(value)


class TarafBilgi(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    unvan: str
    vergi_no: str | None = None
    vergi_dairesi: str | None = None
    adres: str | None = None
    il: str | None = None
    ilce: str | None = None
    posta_kodu: str | None = None
    ulke: str = "Türkiye"
    email: str | None = None
    telefon: str | None = None
    ad: str | None = None
    soyad: str | None = None


class SatirOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    sira: int
    urun_id: uuid.UUID | None
    depo_id: uuid.UUID | None
    irsaliye_satir_id: uuid.UUID | None
    aciklama: str | None
    miktar: Decimal
    birim: str
    birim_fiyat: Decimal
    iskonto_yuzde: Decimal | None
    iskonto_tutar: Decimal | None
    kdv_orani: int
    tevkifat_pay: int | None
    tevkifat_payda: int | None
    tevkifat_kodu: str | None
    istisna_kodu: str | None
    istisna_sebebi: str | None
    brut_tutar: Decimal
    iskonto_hesap: Decimal
    matrah: Decimal
    kdv_tutar: Decimal
    tevkifat_tutar: Decimal
    toplam: Decimal
    matrah_tl: Decimal | None
    kdv_tl: Decimal | None
    tevkifat_tl: Decimal | None
    stopaj_turu: str | None
    stopaj_orani: Decimal | None
    stopaj_tutar: Decimal
    stopaj_tl: Decimal | None


class FaturaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    tip: str
    durum: str
    no: str | None
    cari_id: uuid.UUID
    tarih: date
    vade_tarihi: date | None
    para_birimi: str
    kur: Decimal | None
    kur_kaynak: str | None
    kur_tarihi: date | None
    matrah: Decimal
    kdv_toplam: Decimal
    tevkifat_toplam: Decimal
    genel_toplam: Decimal
    matrah_tl: Decimal | None
    kdv_toplam_tl: Decimal | None
    tevkifat_toplam_tl: Decimal | None
    genel_toplam_tl: Decimal | None
    stopaj_toplam: Decimal
    stopaj_toplam_tl: Decimal | None
    aciklama: str | None
    created_at: datetime
    alici_bilgi: TarafBilgi | None = None
    satici_bilgi: TarafBilgi | None = None
    satirlar: list[SatirOut]
