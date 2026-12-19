from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

UCRETSIZ = "ucretsiz"
BASLANGIC = "baslangic"
PROFESYONEL = "profesyonel"
MUSAVIR_PAKETI = "musavir_paketi"
DENEME_PLANI = PROFESYONEL


class AbonelikAyar(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ABONELIK_", extra="ignore")

    ucretsiz_fiyat: Decimal = Decimal("0.00")
    baslangic_fiyat: Decimal = Decimal("500.00")
    profesyonel_fiyat: Decimal = Decimal("1500.00")
    musavir_paketi_fiyat: Decimal = Decimal("1000.00")
    para_birimi: str = "TRY"


@lru_cache
def get_ayar() -> AbonelikAyar:
    return AbonelikAyar()


@dataclass(frozen=True)
class PlanTanim:
    kod: str
    ad: str
    aciklama: str
    aylik_fatura: int | None
    kullanici: int | None
    depo: int | None
    doviz: bool
    secilebilir: bool


PLANLAR: dict[str, PlanTanim] = {
    UCRETSIZ: PlanTanim(
        kod=UCRETSIZ,
        ad="Ücretsiz",
        aciklama="Tek kullanıcı ile küçük işletmeler için başlangıç paketi.",
        aylik_fatura=50,
        kullanici=1,
        depo=1,
        doviz=False,
        secilebilir=True,
    ),
    BASLANGIC: PlanTanim(
        kod=BASLANGIC,
        ad="Başlangıç",
        aciklama="Küçük ekipler için aylık fatura limitli paket.",
        aylik_fatura=300,
        kullanici=3,
        depo=1,
        doviz=False,
        secilebilir=True,
    ),
    PROFESYONEL: PlanTanim(
        kod=PROFESYONEL,
        ad="Profesyonel",
        aciklama="Çok kullanıcı, çoklu depo ve döviz desteği. Fatura sayısı sınırsız.",
        aylik_fatura=None,
        kullanici=10,
        depo=5,
        doviz=True,
        secilebilir=True,
    ),
    MUSAVIR_PAKETI: PlanTanim(
        kod=MUSAVIR_PAKETI,
        ad="Mali Müşavir Paketi",
        aciklama="Mali müşavirler için çok firmalı panel. Bilgi amaçlıdır, bu paket henüz seçilemez.",
        aylik_fatura=None,
        kullanici=None,
        depo=None,
        doviz=False,
        secilebilir=False,
    ),
}

def plan_getir(kod: str) -> PlanTanim:
    return PLANLAR[kod]


def plan_fiyat(kod: str) -> Decimal:
    ayar = get_ayar()
    return {
        UCRETSIZ: ayar.ucretsiz_fiyat,
        BASLANGIC: ayar.baslangic_fiyat,
        PROFESYONEL: ayar.profesyonel_fiyat,
        MUSAVIR_PAKETI: ayar.musavir_paketi_fiyat,
    }[kod]
