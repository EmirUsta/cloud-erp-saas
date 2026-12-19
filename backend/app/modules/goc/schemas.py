from __future__ import annotations

import uuid
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, Field

DOGRULANAMADI = (
    "Doğrulanamadı: gerçek rakip (Paraşüt/Logo/Mikro vb.) dışa aktarım örnekleri olmadığından "
    "bu formatlara özel sütun eşlemesi yapılmadı; yalnızca genel başlık eşleme sözlüğü kullanılır."
)


class Strateji(str, Enum):
    atla = "atla"
    guncelle = "guncelle"
    hata = "hata"


class HataOut(BaseModel):
    satir: int
    alan: str
    mesaj: str


class MukerrerOut(BaseModel):
    satir: int
    anahtar: str
    kaynak: str
    ilk_satir: int | None = None


class SutunOut(BaseModel):
    indeks: int
    baslik: str
    alan: str | None
    onerilen: str | None


class ProfilAdayOut(BaseModel):
    id: str
    ad: str
    puan: int


class ProfilOut(BaseModel):
    id: str
    ad: str
    aciklama: str
    program: bool
    ornek_dogrulandi: bool


class OnizlemeOut(BaseModel):
    tur: str
    toplam_satir: int
    gecerli_sayisi: int
    hatali_sayisi: int
    mukerrer_sayisi: int
    hatalar: list[HataOut]
    mukerrerler: list[MukerrerOut]
    sutun_hatalari: list[str]
    eslesen_sutunlar: dict[str, str]
    eslesmeyen_sutunlar: list[str]
    uyarilar: list[str]
    dogrulanamadi: str = DOGRULANAMADI
    profil: str = "genel"
    profil_otomatik: bool = False
    profil_adaylari: list[ProfilAdayOut] = Field(default_factory=list)
    baslik_satiri: int | None = None
    ustte_atlanan: int = 0
    sutunlar: list[SutunOut] = Field(default_factory=list)
    alan_secenekleri: dict[str, str] = Field(default_factory=dict)
    toplam_borc: Decimal | None = None
    toplam_alacak: Decimal | None = None
    dosya_net: Decimal | None = None
    bakiye_toplami: Decimal | None = None


class CariBakiyeOut(BaseModel):
    cari_id: uuid.UUID
    unvan: str
    vergi_no: str | None
    onceki_bakiye: Decimal
    yazilan_net: Decimal
    sonuc_bakiye: Decimal


class MutabakatOut(BaseModel):
    beklenen_bakiye: Decimal | None
    yazilan_net: Decimal
    uyusuyor: bool
    kaynak: str


class UygulaOut(BaseModel):
    tur: str
    toplam_satir: int
    olusturulan: int
    guncellenen: int
    atlanan_mukerrer: int
    atlanan_hatali: int
    hatalar: list[HataOut]
    uyarilar: list[str]
    toplam_borc: Decimal | None = None
    toplam_alacak: Decimal | None = None
    cariler: list[CariBakiyeOut] = Field(default_factory=list)
    mutabakat: MutabakatOut | None = None
    dogrulanamadi: str = DOGRULANAMADI
