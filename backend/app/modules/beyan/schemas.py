from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from pydantic import BaseModel


class OranSatiri(BaseModel):
    kdv_orani: int
    matrah: Decimal
    kdv: Decimal


class TevkifatSatiri(BaseModel):
    tevkifat_kodu: str | None
    pay: int
    payda: int
    satir_adedi: int
    matrah: Decimal
    hesaplanan_kdv: Decimal
    tevkif_edilen_kdv: Decimal
    beyan_edilecek_kdv: Decimal


class IstisnaSatiri(BaseModel):
    istisna_kodu: str | None
    satir_adedi: int
    matrah: Decimal


class AlisTevkifatSatiri(BaseModel):
    tevkifat_kodu: str | None
    pay: int
    payda: int
    satir_adedi: int
    matrah: Decimal
    kdv: Decimal
    tevkif_edilen_kdv: Decimal
    indirilecek_kdv: Decimal


class SatisBolumu(BaseModel):
    oranlar: list[OranSatiri]
    tevkifatlar: list[TevkifatSatiri]
    istisnalar: list[IstisnaSatiri]


class AlisBolumu(BaseModel):
    oranlar: list[OranSatiri]
    tevkifatlar: list[AlisTevkifatSatiri]


class KdvOzet(BaseModel):
    satis_kdv_toplam: Decimal
    satis_tevkif_toplam: Decimal
    perakende_satis_kdv: Decimal
    hesaplanan_kdv: Decimal
    indirilecek_kdv: Decimal
    fark: Decimal
    onceki_devreden_kdv: Decimal
    odenecek_kdv: Decimal
    sonraki_doneme_devreden_kdv: Decimal
    sorumlu_tevkif_kdv2_bilgi: Decimal


class Uyari(BaseModel):
    kod: str
    mesaj: str
    adet: int


class KdvBeyanOzeti(BaseModel):
    yil: int
    ay: int
    donem_baslangic: date
    donem_bitis: date
    satis: SatisBolumu
    alis: AlisBolumu
    ozet: KdvOzet
    uyarilar: list[Uyari]
    bilgi: str


class StopajOzetSatiri(BaseModel):
    stopaj_turu: str
    etiket: str
    dayanak: str
    oran: Decimal
    satir_adedi: int
    matrah: Decimal
    kesilen_vergi: Decimal


class StopajBelgeSatiri(BaseModel):
    fatura_id: uuid.UUID
    fatura_no: str | None
    tarih: date
    cari_unvan: str
    vergi_no: str | None
    stopaj_turu: str
    oran: Decimal
    matrah: Decimal
    kesilen_vergi: Decimal


class MuhtasarOzeti(BaseModel):
    yil: int
    ay: int
    donem_baslangic: date
    donem_bitis: date
    ozet: list[StopajOzetSatiri]
    belgeler: list[StopajBelgeSatiri]
    toplam_matrah: Decimal
    toplam_kesilen_vergi: Decimal
    uyarilar: list[Uyari]
    bilgi: str
