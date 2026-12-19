from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class UrunOneri(BaseModel):
    urun_id: uuid.UUID
    kod: str
    ad: str
    kaynak: Literal["hafiza", "kod", "ad"]


class OnizlemeSatir(BaseModel):
    sira: int
    ad: str
    satici_kodu: str | None
    miktar: Decimal
    birim_kodu: str
    birim_fiyat: Decimal
    iskonto_tutar: Decimal | None
    kdv_orani: int
    tevkifat_kodu: str | None
    tevkifat_pay: int | None
    tevkifat_payda: int | None
    istisna_kodu: str | None
    istisna_sebebi: str | None
    oneri: UrunOneri | None


class SaticiOzet(BaseModel):
    vkn: str
    unvan: str
    vergi_dairesi: str | None
    adres: str | None
    ilce: str | None
    il: str | None


class TedarikciOzet(BaseModel):
    id: uuid.UUID | None
    unvan: str
    vergi_no: str
    yeni: bool


class ToplamOzet(BaseModel):
    matrah: Decimal
    kdv: Decimal
    tevkifat: Decimal
    odenecek: Decimal


class Mutabakat(BaseModel):
    odenecek_tutar: Decimal
    taslak_genel_toplam: Decimal
    fark: Decimal
    uyari: bool
    mesaj: str | None


class OnizlemeIcerik(BaseModel):
    gelen_fatura_id: uuid.UUID
    durum: str
    fatura_id: uuid.UUID | None
    ettn: str
    fatura_no: str
    tarih: date
    profil: str
    tip: str
    para_birimi: str
    kur: Decimal | None
    satici: SaticiOzet
    tedarikci: TedarikciOzet
    satirlar: list[OnizlemeSatir]
    toplam: ToplamOzet
    mutabakat: Mutabakat
    uyarilar: list[str]


class OnizlemeSonuc(BaseModel):
    dosya: str
    durum: Literal["onizleme", "mukerrer", "hata"]
    gelen_fatura_id: uuid.UUID | None = None
    hata: str | None = None
    onizleme: OnizlemeIcerik | None = None


class OnizlemeYanit(BaseModel):
    sonuclar: list[OnizlemeSonuc]


class SatirEslesme(BaseModel):
    sira: int
    urun_id: uuid.UUID | None = None


class AktarIstek(BaseModel):
    yeni_tedarikci_onay: bool = False
    satirlar: list[SatirEslesme] | None = Field(default=None)


class AktarYanit(BaseModel):
    gelen_fatura_id: uuid.UUID
    fatura_id: uuid.UUID
    cari_id: uuid.UUID
    yeni_tedarikci: bool
    taslak_genel_toplam: Decimal
    mutabakat: Mutabakat
    uyarilar: list[str]


class GelenFaturaOzet(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    ettn: str
    dosya_adi: str
    fatura_no: str
    tarih: date
    satici_vkn: str
    satici_unvan: str
    para_birimi: str
    odenecek_tutar: Decimal
    durum: str
    cari_id: uuid.UUID | None
    fatura_id: uuid.UUID | None
    created_at: datetime
