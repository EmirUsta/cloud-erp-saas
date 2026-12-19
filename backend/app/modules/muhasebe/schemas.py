from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.muhasebe.models import KOD_REGEX

HesapTip = Literal["varlik", "borc", "ozkaynak", "gelir", "gider", "maliyet", "nazim"]
KaynakTip = Literal["fatura", "tahsilat", "odeme", "manuel", "acilis", "iptal", "kur_farki"]


class HesapCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kod: str = Field(pattern=KOD_REGEX, max_length=10)
    ad: str = Field(min_length=1, max_length=255)
    tip: HesapTip
    ust_kod: str | None = Field(default=None, pattern=KOD_REGEX, max_length=10)


class HesapUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ad: str | None = Field(default=None, min_length=1, max_length=255)
    aktif: bool | None = None


class HesapOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kod: str
    ad: str
    tip: str
    ust_kod: str | None
    aktif: bool
    sistem: bool


class BaslatOut(BaseModel):
    hesap_sayisi: int
    ayar_olusturuldu: bool


class AyarOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    satis_hesabi: str
    alis_hesabi: str
    alici_hesabi: str
    satici_hesabi: str
    hesaplanan_kdv: str
    indirilecek_kdv: str
    kasa_banka_hesap_esleme: dict[str, str]
    kilit_tarihi: date | None


class AyarUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    satis_hesabi: str | None = Field(default=None, pattern=KOD_REGEX, max_length=10)
    alis_hesabi: str | None = Field(default=None, pattern=KOD_REGEX, max_length=10)
    alici_hesabi: str | None = Field(default=None, pattern=KOD_REGEX, max_length=10)
    satici_hesabi: str | None = Field(default=None, pattern=KOD_REGEX, max_length=10)
    hesaplanan_kdv: str | None = Field(default=None, pattern=KOD_REGEX, max_length=10)
    indirilecek_kdv: str | None = Field(default=None, pattern=KOD_REGEX, max_length=10)
    kasa_banka_hesap_esleme: dict[str, str] | None = None


class KilitIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tarih: date | None


class FisKalemIn(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    hesap_kod: str = Field(pattern=KOD_REGEX, max_length=10)
    borc: Decimal = Field(default=Decimal("0"), ge=0, max_digits=19, decimal_places=4)
    alacak: Decimal = Field(default=Decimal("0"), ge=0, max_digits=19, decimal_places=4)
    aciklama: str | None = Field(default=None, max_length=500)

    @field_validator("borc", "alacak", mode="before")
    @classmethod
    def _no_float(cls, value: object) -> object:
        if isinstance(value, float):
            raise ValueError("float tutar kabul edilmez; tutarı string olarak gönderin")
        return value

    @model_validator(mode="after")
    def _tek_yon(self) -> FisKalemIn:
        if (self.borc > 0) == (self.alacak > 0):
            raise ValueError("kalem ya borç ya alacak tarafında pozitif tutar içermeli")
        return self


class FisCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tarih: date
    aciklama: str | None = Field(default=None, max_length=500)
    kalemler: list[FisKalemIn] = Field(min_length=2)


class TersIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tarih: date | None = None


class FisKalemOut(BaseModel):
    sira: int
    hesap_kod: str
    hesap_ad: str
    borc: Decimal
    alacak: Decimal
    aciklama: str | None


class FisOut(BaseModel):
    id: uuid.UUID
    yil: int
    fis_no: int
    tarih: date
    aciklama: str | None
    kaynak_tip: str
    kaynak_id: uuid.UUID | None
    ters_fis_id: uuid.UUID | None
    durum: str
    created_at: datetime
    kalemler: list[FisKalemOut]


class KurDegerlemeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tarih: date


class KurDegerlemeSatirOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    cari_id: uuid.UUID
    unvan: str
    para_birimi: str
    hesap_kodu: str
    acik_doviz: Decimal
    kur: Decimal | None
    kur_tarihi: date | None
    guncel_tl: Decimal
    tasinan_tl: Decimal
    fark: Decimal


class KurDegerlemeOut(BaseModel):
    tarih: date
    satirlar: list[KurDegerlemeSatirOut]
    eksik_kurlar: list[str]
    eksik_maliyet: list[str]
    toplam_fark: Decimal
    fis: FisOut | None = None


class GerceklesenSatirOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    cari_id: uuid.UUID
    unvan: str
    para_birimi: str
    hesap_kodu: str
    kapanan_doviz: Decimal
    fatura_tl: Decimal
    tahsilat_tl: Decimal
    fark: Decimal


class GerceklesenOut(BaseModel):
    baslangic: date
    bitis: date
    satirlar: list[GerceklesenSatirOut]
    toplam_fark: Decimal
    eksik: list[str]
    notlar: list[str]


class GerceklesenKesimIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bitis: date


class KesimSatirOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    cari_id: uuid.UUID
    unvan: str
    para_birimi: str
    hesap_kodu: str
    tutar: Decimal


class GerceklesenKesimOut(BaseModel):
    bitis: date
    satirlar: list[KesimSatirOut]
    fis: FisOut | None = None
