from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class PlanOut(BaseModel):
    kod: str
    ad: str
    aciklama: str
    fiyat_aylik: Decimal
    para_birimi: str
    aylik_fatura: int | None
    kullanici: int | None
    depo: int | None
    doviz: bool
    e_belge_sinirsiz: bool = True
    secilebilir: bool


class KullanimOut(BaseModel):
    kullanilan: int
    limit: int | None


class KullanimOzet(BaseModel):
    aylik_fatura: KullanimOut
    kullanici: KullanimOut
    depo: KullanimOut


class AbonelikOut(BaseModel):
    plan: PlanOut
    durum: str
    deneme_bitis: datetime | None
    deneme_kalan_gun: int | None
    donem_bitis: datetime | None
    bekleyen_plan: str | None
    odeme_gecikme_baslangic: datetime | None
    odeme_tolerans_bitis: datetime | None
    kayit_kilitli: bool
    kullanim: KullanimOzet
    uyarilar: list[str]


class DegistirIstek(BaseModel):
    plan: Literal["ucretsiz", "baslangic", "profesyonel", "musavir_paketi"]


class DegistirOut(BaseModel):
    abonelik: AbonelikOut
    uyarilar: list[str]
    odeme_gerekli: bool
    tutar: Decimal | None


class OdemeIstek(BaseModel):
    basarili: bool = True


class OdemeOut(BaseModel):
    basarili: bool
    saglayici_ref: str
    hata: str | None = None
    abonelik: AbonelikOut


class PlanListesiOut(BaseModel):
    planlar: list[PlanOut]
    deneme_plani: str = Field(description="Kayıt sonrası otomatik deneme planı")


class OdemeBilgisiOut(BaseModel):
    iban: str
    alici_unvan: str
    banka: str
    aciklama_kodu: str = Field(description="Havale açıklamasına yazılacak referans kodu")


class OdemeBildirimiIstek(BaseModel):
    plan_kodu: Literal["baslangic", "profesyonel"]
    donem: Literal["aylik", "yillik"]
    tutar: Decimal = Field(gt=0, max_digits=19, decimal_places=4)
    odeme_tarihi: date
    gonderen_ad: str = Field(min_length=2, max_length=120)
    dekont_no: str | None = Field(default=None, max_length=64)
    aciklama: str | None = Field(default=None, max_length=255)


class OdemeBildirimiOut(BaseModel):
    id: uuid.UUID
    plan_kodu: str
    donem: str
    tutar: Decimal
    odeme_tarihi: date
    gonderen_ad: str
    dekont_no: str | None
    aciklama: str | None
    durum: str
    karar_notu: str | None
    karar_zamani: datetime | None
    olusturma: datetime
