from __future__ import annotations

import random
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal
from typing import Any
from zoneinfo import ZoneInfo

from tests.gercekci.degismezler import Veritabani, assert_tutarli
from tests.gercekci.surucu import Senaryo, SenaryoHatasi

ISTANBUL = ZoneInfo("Europe/Istanbul")
TOHUM = 20261013
SATIS_SAYISI = 300
TUKENEN_INDEKS = 150
TEKRAR_INDEKSLERI = frozenset({12, 47, 98, 176, 233})
IADE_INDEKSLERI = (30, 133, 205)
TUKENEN_KOD = "SGR-KRM-20"
YETERSIZ_KOD = "DEO-SPR-150"
PERAKENDE_TIPLERI = ("perakende", "perakende_iade")
IBAN = "TR330006100519786457841326"
KURUS = Decimal("0.01")
ZERO = Decimal("0")
KG_MIKTARLARI = ("0.150", "0.250", "0.350", "0.425", "0.500", "0.675")

KATALOG: tuple[tuple[str, str, str, int, str, str, bool, str], ...] = (
    ("SUT-TAM-1L", "Tam Yağlı Süt 1 lt", "adet", 1, "32.90", "60", True, "stoklu"),
    ("SUT-YRM-1L", "Yarım Yağlı Süt 1 lt", "adet", 1, "31.50", "45", True, "stoklu"),
    ("EKM-SMN-250", "Somun Ekmek 250 gr", "adet", 1, "8.25", "80", True, "stoklu"),
    ("EKM-KPK-400", "Kepekli Ekmek 400 gr", "adet", 1, "14.75", "30", True, "stoklu"),
    ("PYN-BEY-KG", "Beyaz Peynir (Kg)", "kg", 1, "389.90", "25.000", True, "stoklu"),
    ("YGT-KYM-1KG", "Kaymaklı Yoğurt 1 kg", "adet", 1, "74.50", "25", True, "stoklu"),
    ("TRY-TER-500", "Tereyağı 500 gr", "adet", 1, "268.00", "4", True, "stoklu"),
    ("YMR-30LU", "Tavuk Yumurtası 30'lu", "adet", 1, "139.90", "10", True, "stoklu"),
    ("MKR-SPG-500", "Spagetti Makarna 500 gr", "adet", 1, "24.90", "70", True, "stoklu"),
    ("PRC-BSM-1KG", "Baldo Pirinç 1 kg", "adet", 1, "61.50", "40", True, "stoklu"),
    ("UN-TBG-2KG", "Tam Buğday Unu 2 kg", "adet", 1, "42.75", "35", True, "stoklu"),
    ("AYC-YG-5LT", "Ayçiçek Yağı 5 lt", "adet", 1, "419.00", "3", True, "stoklu"),
    ("MRC-KRM-1KG", "Kırmızı Mercimek 1 kg", "adet", 1, "58.40", "22", True, "stoklu"),
    ("NHT-KRM-1KG", "Nohut 1 kg", "adet", 1, "52.90", "18", True, "stoklu"),
    ("BLG-PLV-1KG", "Pilavlık Bulgur 1 kg", "adet", 1, "36.20", "28", True, "stoklu"),
    ("AYR-1LT", "Ayran 1 lt", "adet", 1, "27.50", "30", True, "stoklu"),
    ("SLT-IOD-1KG", "Sofra Tuzu İyotlu 1 kg", "adet", 1, "9.90", "50", True, "stoklu"),
    ("TAH-HLV-400", "Tahin Helvası 400 gr", "adet", 1, "119.50", "16", True, "stoklu"),
    ("MRG-DRN-250", "Margarin 250 gr", "adet", 1, "58.90", "20", True, "stoklu"),
    ("KSR-PYN-500", "Kaşar Peyniri 500 gr", "adet", 1, "245.00", "11", True, "stoklu"),
    ("SMT-TZE", "Taze Simit", "adet", 1, "15.00", "40", False, "stoklu"),
    ("FDK-ICI-200", "Fındık İçi 200 gr", "adet", 10, "129.00", "6", True, "stoklu"),
    ("KRY-KYS-250", "Kuru Kayısı 250 gr", "adet", 10, "89.90", "14", True, "stoklu"),
    ("ZYT-SIY-PRS", "Açık Siyah Zeytin (Porsiyon)", "adet", 10, "35.00", "15", False, "stoklu"),
    ("MEY-PRT-1LT", "Portakal Suyu 1 lt", "adet", 10, "39.90", "24", True, "stoklu"),
    ("BSK-TBG-400", "Tam Buğdaylı Bisküvi 400 gr", "adet", 10, "34.50", "20", True, "stoklu"),
    ("SAL-DMT-700", "Domates Salçası 700 gr", "adet", 10, "52.90", "18", True, "stoklu"),
    ("BRK-PYN-ACK", "Peynirli Börek (Açık)", "adet", 10, "45.00", "20", False, "stoklu"),
    ("DTG-TOZ-3KG", "Toz Deterjan 3 kg", "adet", 20, "249.95", "14", True, "stoklu"),
    ("DTG-SIV-1L5", "Sıvı Çamaşır Deterjanı 1,5 lt", "adet", 20, "189.90", "12", True, "stoklu"),
    ("BUL-ASR-750", "Bulaşık Deterjanı 750 ml", "adet", 20, "74.90", "4", True, "stoklu"),
    ("YZY-LIM-1LT", "Yüzey Temizleyici Limon 1 lt", "adet", 20, "88.50", "9", True, "stoklu"),
    ("SGR-MVI-20", "Sigara 20'li Paket (Mavi)", "adet", 20, "135.00", "60", True, "stoklu"),
    (TUKENEN_KOD, "Sigara 20'li Paket (Kırmızı)", "adet", 20, "142.50", "3", True, "stoklu"),
    ("CAY-DKM-1KG", "Çay Dökme 1 kg", "adet", 20, "189.90", "25", True, "stoklu"),
    ("KHV-TRK-250", "Türk Kahvesi 250 gr", "adet", 20, "96.50", "17", True, "stoklu"),
    ("KOL-PET-1LT", "Kola 1 lt", "adet", 20, "49.90", "40", True, "stoklu"),
    ("KOL-KTU-330", "Kola 330 ml Kutu", "adet", 20, "24.50", "60", True, "stoklu"),
    ("MDN-SUY-500", "Maden Suyu 500 ml", "adet", 20, "14.00", "80", True, "stoklu"),
    ("DMC-SU-19LT", "Damacana Su 19 lt", "adet", 20, "45.00", "12", True, "stoklu"),
    ("CKL-SUT-80", "Sütlü Çikolata 80 gr", "adet", 20, "42.50", "35", True, "stoklu"),
    ("CIP-TUZ-150", "Tuzlu Cips 150 gr", "adet", 20, "36.90", "40", True, "stoklu"),
    ("KRK-SUZ-200", "Kraker 200 gr", "adet", 20, "28.75", "30", True, "stoklu"),
    ("SMP-SMP-400", "Şampuan 400 ml", "adet", 20, "129.90", "10", True, "stoklu"),
    ("DSH-MCN-100", "Diş Macunu 100 ml", "adet", 20, "72.50", "15", True, "stoklu"),
    ("TVL-KGT-8LI", "Tuvalet Kağıdı 8'li", "adet", 20, "119.00", "16", True, "stoklu"),
    ("KGT-HVL-2LI", "Kağıt Havlu 2'li", "adet", 20, "44.90", "22", True, "stoklu"),
    (YETERSIZ_KOD, "Deodorant Sprey 150 ml", "adet", 20, "98.00", "9", True, "stoklu"),
    ("SAB-KTI-4LU", "Katı Sabun 4'lü", "adet", 20, "59.90", "20", True, "stoklu"),
    ("KBR-10LU", "Kibrit 10'lu", "adet", 20, "9.50", "40", True, "stoklu"),
    ("PIL-AA-4LU", "Alkalin Pil AA 4'lü", "adet", 20, "74.00", "12", True, "stoklu"),
    ("CPT-TRB-20", "Çöp Torbası 20'li", "adet", 20, "54.50", "18", True, "stoklu"),
    ("CLT-KRM-200", "Bitkisel Cilt Kremi 200 ml", "adet", 20, "189.00", "5", True, "stoklu"),
    ("GRN-KHV-200", "Granül Kahve 200 gr", "adet", 20, "169.90", "11", True, "stoklu"),
    ("KTC-500GR", "Ketçap 500 gr", "adet", 20, "39.90", "12", True, "stoklu"),
    ("BSK-SND-120", "Kremalı Sandviç Bisküvi 120 gr", "adet", 20, "22.50", "36", True, "stoklu"),
    ("ENR-ICC-250", "Enerji İçeceği 250 ml", "adet", 20, "44.90", "30", True, "stoklu"),
    ("KDM-MMA-85", "Kedi Maması 85 gr", "adet", 20, "22.90", "50", True, "stoklu"),
    ("MYA-KRU-5LI", "Kuru Maya 5'li", "adet", 20, "14.90", "40", True, "stoklu"),
    ("POS-UCR", "Poşet Ücreti (Büyük)", "adet", 20, "2.50", "0", False, "hizmet"),
)


def _kurus(deger: Decimal) -> Decimal:
    return deger.quantize(KURUS, rounding=ROUND_HALF_UP)


def _bugun() -> date:
    return datetime.now(ISTANBUL).date()


def _d(deger: Any) -> Decimal:
    return Decimal(str(deger if deger is not None else 0))


@dataclass
class Urun:
    id: str
    kod: str
    ad: str
    birim: str
    kdv: int
    fiyat: Decimal
    barkod: str | None
    tip: str


@dataclass
class Gun:
    stok: dict[str, Decimal] = field(default_factory=dict)
    satislar: list[dict[str, Any]] = field(default_factory=list)
    iadeler: list[dict[str, Any]] = field(default_factory=list)


async def _urunleri_kur(s: Senaryo, gun: Gun) -> list[Urun]:
    urunler: list[Urun] = []
    for kod, ad, birim, kdv, fiyat, _stok, barkodlu, tip in KATALOG:
        barkod = s.u.ean13() if barkodlu else None
        govde = {
            "kod": kod,
            "ad": ad,
            "birim": birim,
            "kdv_orani": kdv,
            "alis_fiyati": str(_kurus(Decimal(fiyat) * Decimal("0.72"))),
            "satis_fiyati": fiyat,
            "aktif": True,
            "tip": tip,
            "barkod": barkod,
        }
        kayit = (await s.istek("POST", "/api/stok", beklenen=(201,), json=govde)).json()
        urunler.append(
            Urun(
                id=kayit["id"],
                kod=kod,
                ad=ad,
                birim=birim,
                kdv=kdv,
                fiyat=Decimal(fiyat),
                barkod=barkod,
                tip=tip,
            )
        )
    for kod, _ad, _birim, _kdv, _fiyat, stok, _barkodlu, tip in KATALOG:
        if tip != "stoklu":
            continue
        urun = next(u for u in urunler if u.kod == kod)
        await s.stok_giris({"id": urun.id}, stok, aciklama="Açılış stoku")
        gun.stok[kod] = Decimal(stok)
    return urunler


def _satir(urun: Urun, miktar: Decimal, birim_fiyat: Decimal) -> dict[str, Any]:
    tutar = _kurus(miktar * birim_fiyat)
    matrah = _kurus(tutar / (Decimal(1) + Decimal(urun.kdv) / Decimal(100)))
    return {
        "urun": urun,
        "miktar": miktar,
        "birim_fiyat": birim_fiyat,
        "tutar": tutar,
        "matrah": matrah,
        "kdv": tutar - matrah,
    }


def _sepet(
    rng: random.Random, urunler: list[Urun], stok: dict[str, Decimal]
) -> list[tuple[Urun, Decimal, Decimal | None]]:
    adet = rng.choices((1, 2, 3, 4, 5, 6), weights=(35, 25, 18, 10, 7, 5))[0]
    adaylar = [u for u in urunler if u.tip == "stoklu" and u.kod != TUKENEN_KOD and stok[u.kod] > 0]
    secilen: list[tuple[Urun, Decimal, Decimal | None]] = []
    kullanilan: set[str] = set()
    deneme = 0
    while len(secilen) < adet and deneme < 60:
        deneme += 1
        urun = rng.choice(adaylar)
        if urun.kod in kullanilan:
            continue
        bakiye = stok[urun.kod]
        if urun.birim == "kg":
            miktar = min(Decimal(rng.choice(KG_MIKTARLARI)), bakiye)
            if miktar < Decimal("0.150"):
                continue
        else:
            miktar = min(Decimal(rng.choice((1, 1, 1, 2, 2, 3, 4))), bakiye.to_integral_value())
            if miktar < 1:
                continue
        kullanilan.add(urun.kod)
        ovrd = _kurus(urun.fiyat * Decimal("0.90")) if rng.random() < 0.05 else None
        secilen.append((urun, miktar, ovrd))
    if rng.random() < 0.25:
        hizmet = next(u for u in urunler if u.tip == "hizmet")
        secilen.append((hizmet, Decimal(rng.choice((1, 1, 2))), None))
    if not secilen:
        return _sepet(rng, urunler, stok)
    return secilen


def _odeme(rng: random.Random, toplam: Decimal) -> dict[str, Decimal | str]:
    tur = rng.choices(("nakit", "kart", "karma"), weights=(45, 30, 25))[0]
    if tur == "kart":
        return {"tur": tur, "nakit_verilen": ZERO, "kart": toplam, "para_ustu": ZERO, "nakit_net": ZERO}
    if tur == "nakit":
        if rng.random() < 0.3:
            verilen = toplam
        else:
            adim = Decimal(rng.choice((5, 10, 20, 50, 100)))
            verilen = (toplam / adim).to_integral_value(rounding=ROUND_CEILING) * adim
        return {
            "tur": tur,
            "nakit_verilen": verilen,
            "kart": ZERO,
            "para_ustu": verilen - toplam,
            "nakit_net": toplam,
        }
    kart = _kurus(toplam * Decimal(rng.choice(("0.30", "0.50", "0.60"))))
    if kart >= toplam:
        kart = toplam - KURUS
    ekstra = Decimal(rng.choice((0, 0, 10, 20)))
    return {
        "tur": tur,
        "nakit_verilen": toplam - kart + ekstra,
        "kart": kart,
        "para_ustu": ekstra,
        "nakit_net": toplam - kart,
    }


def _esit(hatalar: list[str], etiket: str, beklenen: Any, gelen: Any) -> None:
    if _d(beklenen) != _d(gelen):
        hatalar.append(f"{etiket}: beklenen {beklenen}, gelen {gelen}")


def _fis_govdesi(
    istemci: uuid.UUID,
    depo_id: str,
    kalemler: list[tuple[Urun, Decimal, Decimal | None]],
    odeme: dict[str, Any],
    kart_hesap_id: str | None,
) -> dict[str, Any]:
    satirlar: list[dict[str, Any]] = []
    for urun, miktar, ovrd in kalemler:
        satir: dict[str, Any] = {"urun_id": urun.id, "miktar": str(miktar)}
        if ovrd is not None:
            satir["birim_fiyat_kdv_dahil"] = str(ovrd)
        satirlar.append(satir)
    govde: dict[str, Any] = {
        "istemci_id": str(istemci),
        "depo_id": depo_id,
        "satirlar": satirlar,
        "odeme": {"nakit": str(odeme["nakit_verilen"]), "kart": str(odeme["kart"])},
    }
    if kart_hesap_id is not None and _d(odeme["kart"]) > 0:
        govde["kart_hesap_id"] = kart_hesap_id
    return govde


def _istemci(rng: random.Random) -> uuid.UUID:
    return uuid.UUID(int=rng.getrandbits(128), version=4)


def _fis_kaydi(
    no: str,
    fis_id: str,
    kalemler: list[dict[str, Any]],
    odeme: dict[str, Any],
    govde: dict[str, Any],
) -> dict[str, Any]:
    toplam = sum((k["tutar"] for k in kalemler), ZERO)
    matrah = sum((k["matrah"] for k in kalemler), ZERO)
    kdv = sum((k["kdv"] for k in kalemler), ZERO)
    return {
        "no": no,
        "id": fis_id,
        "satirlar": kalemler,
        "toplam": toplam,
        "matrah": matrah,
        "kdv": kdv,
        "nakit": _d(odeme["nakit_net"]),
        "kart": _d(odeme["kart"]),
        "para_ustu": _d(odeme["para_ustu"]),
        "govde": govde,
    }


def _fis_yanit_kontrol(hatalar: list[str], etiket: str, fis: dict[str, Any], yanit: dict[str, Any]) -> None:
    _esit(hatalar, f"{etiket} toplam_kdv_dahil", fis["toplam"], yanit["toplam_kdv_dahil"])
    _esit(hatalar, f"{etiket} matrah_toplam", fis["matrah"], yanit["matrah_toplam"])
    _esit(hatalar, f"{etiket} kdv_toplam", fis["kdv"], yanit["kdv_toplam"])
    _esit(hatalar, f"{etiket} nakit", fis["nakit"], yanit["nakit"])
    _esit(hatalar, f"{etiket} kart", fis["kart"], yanit["kart"])
    _esit(hatalar, f"{etiket} para_ustu", fis["para_ustu"], yanit["para_ustu"])
    if yanit["durum"] != "tamam":
        hatalar.append(f"{etiket} durum: beklenen tamam, gelen {yanit['durum']}")
    if len(yanit["satirlar"]) != len(fis["satirlar"]):
        hatalar.append(f"{etiket} satır adedi: beklenen {len(fis['satirlar'])}, gelen {len(yanit['satirlar'])}")
        return
    for i, (beklenen, gelen) in enumerate(zip(fis["satirlar"], yanit["satirlar"])):
        ek = f"{etiket} satır {i + 1} ({beklenen['urun'].kod})"
        _esit(hatalar, f"{ek} miktar", beklenen["miktar"], gelen["miktar"])
        _esit(hatalar, f"{ek} birim_fiyat", beklenen["birim_fiyat"], gelen["birim_fiyat_kdv_dahil"])
        _esit(hatalar, f"{ek} tutar", beklenen["tutar"], gelen["tutar_kdv_dahil"])
        _esit(hatalar, f"{ek} matrah", beklenen["matrah"], gelen["matrah"])
        _esit(hatalar, f"{ek} kdv", beklenen["kdv"], gelen["kdv"])
        _esit(hatalar, f"{ek} kdv_orani", beklenen["urun"].kdv, gelen["kdv_orani"])
        if gelen["urun_id"] != beklenen["urun"].id:
            hatalar.append(f"{ek} urun_id uyuşmuyor")
        if (gelen["barkod"] or None) != (beklenen["urun"].barkod or None):
            hatalar.append(f"{ek} barkod: beklenen {beklenen['urun'].barkod}, gelen {gelen['barkod']}")


def _kdv_kirilimi_beklenen(gun: Gun) -> dict[int, dict[str, Decimal]]:
    sonuc: dict[int, dict[str, Decimal]] = {}

    def ekle(kayitlar: list[dict[str, Any]], isaret: int) -> None:
        for kayit in kayitlar:
            for satir in kayit["satirlar"]:
                oran = satir["urun"].kdv
                hedef = sonuc.setdefault(oran, {"matrah": ZERO, "kdv": ZERO, "tutar": ZERO})
                hedef["matrah"] += isaret * satir["matrah"]
                hedef["kdv"] += isaret * satir["kdv"]
                hedef["tutar"] += isaret * satir["tutar"]

    ekle(gun.satislar, 1)
    ekle(gun.iadeler, -1)
    return sonuc


def _gun_ozeti_beklenen(gun: Gun) -> dict[str, Decimal]:
    satis = sum((k["toplam"] for k in gun.satislar), ZERO)
    iade = sum((k["toplam"] for k in gun.iadeler), ZERO)
    return {
        "satis_toplam": satis,
        "iade_toplam": iade,
        "net_toplam": satis - iade,
        "nakit": sum((k["nakit"] for k in gun.satislar), ZERO) - sum((k["nakit"] for k in gun.iadeler), ZERO),
        "kart": sum((k["kart"] for k in gun.satislar), ZERO) - sum((k["kart"] for k in gun.iadeler), ZERO),
        "para_ustu": sum((k["para_ustu"] for k in gun.satislar), ZERO),
        "kdv_net": sum((k["kdv"] for k in gun.satislar), ZERO) - sum((k["kdv"] for k in gun.iadeler), ZERO),
    }


async def _gun_calistir(yeni_senaryo) -> None:
    s = await yeni_senaryo("gulmarket", tohum=TOHUM)
    rng = random.Random(TOHUM)
    bugun = _bugun()
    hatalar: list[str] = []
    gun = Gun()

    urunler = await _urunleri_kur(s, gun)
    if len(urunler) != 60:
        hatalar.append(f"Katalog adedi 60 olmalı, {len(urunler)} oluştu")
    if sum(1 for u in urunler if u.barkod is None) != 4:
        hatalar.append("Barkodsuz/hizmet adedi 4 olmalı (3 barkodsuz + 1 hizmet)")

    depo_id = next(d["id"] for d in await s.get("/api/stok/depolar") if d["varsayilan"])
    await s.kasa_hesap("Döviz Kasa USD", para_birimi="USD")
    kasa = await s.kasa_hesap("Ana Kasa")
    pos = await s.kasa_hesap("Garanti POS", tip="banka", iban=IBAN)
    urun_kod = {u.kod: u for u in urunler}
    tukenen = urun_kod[TUKENEN_KOD]

    for i in range(SATIS_SAYISI):
        if i == TUKENEN_INDEKS:
            kalan = gun.stok[TUKENEN_KOD]
            if kalan <= 0:
                raise SenaryoHatasi(f"Tükenen ürün {TUKENEN_KOD} için kalan stok 0 olamaz")
            kalemler = [(tukenen, kalan, None)]
        else:
            kalemler = _sepet(rng, urunler, gun.stok)
        istemci = _istemci(rng)
        kalem_hesaplari = [
            _satir(urun, miktar, ovrd if ovrd is not None else urun.fiyat) for urun, miktar, ovrd in kalemler
        ]
        toplam = sum((k["tutar"] for k in kalem_hesaplari), ZERO)
        odeme = _odeme(rng, toplam)
        kart_hesap = pos["id"] if _d(odeme["kart"]) > 0 and i % 2 == 0 else None
        govde = _fis_govdesi(istemci, depo_id, kalemler, odeme, kart_hesap)
        yanit = (await s.istek("POST", "/api/perakende/fis", beklenen=(201,), json=govde)).json()
        fis = _fis_kaydi(yanit["no"], yanit["id"], kalem_hesaplari, odeme, govde)
        _fis_yanit_kontrol(hatalar, f"Fiş #{i + 1}", fis, yanit)
        for urun, miktar, _ovrd in kalemler:
            if urun.tip == "stoklu":
                gun.stok[urun.kod] -= miktar
        gun.satislar.append(fis)
        if i in TEKRAR_INDEKSLERI:
            tekrar = await s.istek("POST", "/api/perakende/fis", beklenen=(200,), json=govde)
            tekrar_yanit = tekrar.json()
            if tekrar_yanit["id"] != yanit["id"]:
                hatalar.append(f"Fiş #{i + 1} tekrar gönderimi farklı fiş döndürdü")
            _esit(hatalar, f"Fiş #{i + 1} tekrar toplam", fis["toplam"], tekrar_yanit["toplam_kdv_dahil"])

    for idx in IADE_INDEKSLERI:
        orijinal = gun.satislar[idx]
        iade = (
            await s.istek("POST", f"/api/perakende/fis/{orijinal['id']}/iade", beklenen=(201,))
        ).json()
        if iade["durum"] != "iade":
            hatalar.append(f"İade fişi durumu iade olmalı, gelen {iade['durum']}")
        if iade["iade_edilen_fis_id"] != orijinal["id"]:
            hatalar.append(f"İade fişi {orijinal['no']} orijinaline bağlanmadı")
        _esit(hatalar, f"İade {orijinal['no']} toplam", orijinal["toplam"], iade["toplam_kdv_dahil"])
        _esit(hatalar, f"İade {orijinal['no']} nakit", orijinal["nakit"], iade["nakit"])
        _esit(hatalar, f"İade {orijinal['no']} kart", orijinal["kart"], iade["kart"])
        for satir in orijinal["satirlar"]:
            if satir["urun"].tip == "stoklu":
                gun.stok[satir["urun"].kod] += satir["miktar"]
        gun.iadeler.append(orijinal)
        await s.istek("POST", f"/api/perakende/fis/{orijinal['id']}/iade", beklenen=(409,))
        detay = await s.get(f"/api/perakende/fis/{orijinal['id']}")
        if detay["iade_fis_id"] != iade["id"]:
            hatalar.append(f"Fiş {orijinal['no']} detayında iade_fis_id bağlantısı yok")

    red_kalemi = urun_kod[TUKENEN_KOD]
    await s.istek(
        "POST",
        "/api/perakende/fis",
        beklenen=(409,),
        json=_fis_govdesi(_istemci(rng), depo_id, [(red_kalemi, Decimal("1"), None)], {"nakit_verilen": Decimal("150"), "kart": ZERO}, None),
    )
    yetersiz = urun_kod[YETERSIZ_KOD]
    await s.istek(
        "POST",
        "/api/perakende/fis",
        beklenen=(409,),
        json=_fis_govdesi(
            _istemci(rng),
            depo_id,
            [(yetersiz, gun.stok[YETERSIZ_KOD] + Decimal("5"), None)],
            {"nakit_verilen": Decimal("999"), "kart": ZERO},
            None,
        ),
    )
    fis_listesi = await s.get(
        "/api/perakende/fis", tarih_bas=bugun.isoformat(), tarih_bit=bugun.isoformat(), limit=500
    )
    if len(fis_listesi) != SATIS_SAYISI + len(IADE_INDEKSLERI):
        hatalar.append(
            f"409 denemeleri fiş oluşturmamalı: beklenen {SATIS_SAYISI + len(IADE_INDEKSLERI)} fiş, "
            f"gelen {len(fis_listesi)}"
        )

    beklenen = _gun_ozeti_beklenen(gun)
    ozet = await s.get("/api/perakende/gun-ozeti", tarih=bugun.isoformat())
    _esit(hatalar, "Gün özeti fis_sayisi", SATIS_SAYISI, ozet["fis_sayisi"])
    _esit(hatalar, "Gün özeti iade_sayisi", len(IADE_INDEKSLERI), ozet["iade_sayisi"])
    _esit(hatalar, "Gün özeti satis_toplam", beklenen["satis_toplam"], ozet["satis_toplam"])
    _esit(hatalar, "Gün özeti iade_toplam", beklenen["iade_toplam"], ozet["iade_toplam"])
    _esit(hatalar, "Gün özeti net_toplam", beklenen["net_toplam"], ozet["net_toplam"])
    _esit(hatalar, "Gün özeti nakit", beklenen["nakit"], ozet["nakit"])
    _esit(hatalar, "Gün özeti kart", beklenen["kart"], ozet["kart"])
    _esit(hatalar, "Gün özeti para_ustu", beklenen["para_ustu"], ozet["para_ustu"])
    kirilim_beklenen = _kdv_kirilimi_beklenen(gun)
    kirilim_gelen = {k["kdv_orani"]: k for k in ozet["kdv_kirilim"]}
    for oran in sorted(set(kirilim_beklenen) | set(kirilim_gelen)):
        b = kirilim_beklenen.get(oran, {"matrah": ZERO, "kdv": ZERO, "tutar": ZERO})
        g = kirilim_gelen.get(oran, {"matrah": 0, "kdv": 0, "tutar_kdv_dahil": 0})
        _esit(hatalar, f"KDV %{oran} matrah", b["matrah"], g["matrah"])
        _esit(hatalar, f"KDV %{oran} kdv", b["kdv"], g["kdv"])
        _esit(hatalar, f"KDV %{oran} tutar", b["tutar"], g["tutar_kdv_dahil"])

    z_toplam = beklenen["net_toplam"] + Decimal("12.50")
    z = (
        await s.istek(
            "POST",
            "/api/perakende/gun-sonu",
            beklenen=(201,),
            json={
                "tarih": bugun.isoformat(),
                "z_no": "Z-000417",
                "z_toplam": str(z_toplam),
                "z_kdv": str(beklenen["kdv_net"]),
                "nakit_sayim": str(beklenen["nakit"]),
                "aciklama": "Kasa 1 Z çıktısı",
            },
        )
    ).json()
    _esit(hatalar, "Gün sonu sistem_toplam", beklenen["net_toplam"], z["sistem_toplam"])
    _esit(hatalar, "Gün sonu fark", Decimal("12.50"), z["fark"])
    await s.istek(
        "POST",
        "/api/perakende/gun-sonu",
        beklenen=(409,),
        json={"tarih": bugun.isoformat(), "z_no": "Z-000418", "z_toplam": str(z_toplam)},
    )

    kasa_bakiye = _d((await s.get(f"/api/kasa/hesaplar/{kasa['id']}/bakiye"))["bakiye"])
    pos_bakiye = _d((await s.get(f"/api/kasa/hesaplar/{pos['id']}/bakiye"))["bakiye"])
    _esit(hatalar, "Kasa (TL) bakiyesi", beklenen["nakit"], kasa_bakiye)
    _esit(hatalar, "POS bakiyesi", beklenen["kart"], pos_bakiye)

    bakiyeler = {b["urun_id"]: _d(b["bakiye"]) for b in await s.get("/api/stok/bakiyeler")}
    for urun in urunler:
        if urun.tip != "stoklu":
            continue
        gelen = bakiyeler.get(urun.id, ZERO)
        _esit(hatalar, f"Stok {urun.kod}", gun.stok[urun.kod], gelen)
        if gelen < 0:
            hatalar.append(f"Stok {urun.kod} negatif: {gelen}")

    async with Veritabani(s.tenant_id) as db:
        kalem_ozet = await db.sorgu(
            "SELECT h.kod AS kod, COALESCE(SUM(k.borc), 0) AS borc, COALESCE(SUM(k.alacak), 0) AS alacak "
            "FROM yevmiye_kalemleri k "
            "JOIN yevmiye_fisleri f ON f.id = k.fis_id AND f.tenant_id = k.tenant_id "
            "JOIN muhasebe_hesaplar h ON h.id = k.hesap_id AND h.tenant_id = k.tenant_id "
            "WHERE k.tenant_id = :t AND f.kaynak_tip IN ('perakende', 'perakende_iade') GROUP BY h.kod"
        )
        dengesiz = await db.sorgu(
            "SELECT f.yil, f.fis_no FROM yevmiye_fisleri f "
            "JOIN yevmiye_kalemleri k ON k.fis_id = f.id AND k.tenant_id = f.tenant_id "
            "WHERE f.tenant_id = :t AND f.kaynak_tip IN ('perakende', 'perakende_iade') "
            "GROUP BY f.id, f.yil, f.fis_no HAVING SUM(k.borc) <> SUM(k.alacak)"
        )
        fis_adedi = await db.sorgu(
            "SELECT f.kaynak_tip AS tip, COUNT(*) AS adet FROM yevmiye_fisleri f "
            "WHERE f.tenant_id = :t AND f.kaynak_tip IN ('perakende', 'perakende_iade') GROUP BY f.kaynak_tip"
        )
    hesap = {r["kod"]: r for r in kalem_ozet}

    def net_alacak(kod: str) -> Decimal:
        r = hesap.get(kod)
        return ZERO if r is None else _d(r["alacak"]) - _d(r["borc"])

    def net_borc(kod: str) -> Decimal:
        return -net_alacak(kod)

    matrah_net = sum((k["matrah"] for k in gun.satislar), ZERO) - sum((k["matrah"] for k in gun.iadeler), ZERO)
    _esit(hatalar, "600 satış hesabı net alacağı", matrah_net, net_alacak("600"))
    _esit(hatalar, "391 hesaplanan KDV net alacağı", beklenen["kdv_net"], net_alacak("391"))
    _esit(hatalar, "100 kasa net borcu", beklenen["nakit"], net_borc("100"))
    _esit(hatalar, "102 banka/POS net borcu", beklenen["kart"], net_borc("102"))
    for r in dengesiz:
        hatalar.append(f"Perakende yevmiye fişi {r['yil']}/{r['fis_no']} borç ≠ alacak")
    sayim = {r["tip"]: r["adet"] for r in fis_adedi}
    _esit(hatalar, "Yevmiye perakende fiş adedi", SATIS_SAYISI, sayim.get("perakende", 0))
    _esit(hatalar, "Yevmiye perakende_iade fiş adedi", len(IADE_INDEKSLERI), sayim.get("perakende_iade", 0))

    try:
        await assert_tutarli(s)
    except AssertionError as exc:
        hatalar.append(str(exc))

    if hatalar:
        raise AssertionError(
            f"Gül Market bir cumartesi (tohum={TOHUM}) {len(hatalar)} uyuşmazlık:\n" + "\n".join(hatalar[:40])
        )


async def test_gul_market_bir_cumartesi(yeni_senaryo):
    try:
        await _gun_calistir(yeni_senaryo)
    except SenaryoHatasi as exc:
        raise AssertionError(f"Gül Market bir cumartesi (tohum={TOHUM}) HTTP akışı kırıldı: {exc}") from exc


async def test_perakende_kdv_beyanina_girer(yeni_senaryo):
    s = await yeni_senaryo("perakende-beyan", tohum=TOHUM)
    bugun = _bugun()
    await s.kasa_hesap("Ana Kasa")
    u = (
        await s.istek(
            "POST",
            "/api/stok",
            beklenen=(201,),
            json={"kod": "BEYAN-KDV-20", "ad": "Beyan Testi Ürünü", "birim": "adet", "kdv_orani": 20,
                  "alis_fiyati": "60.00", "satis_fiyati": "120.00", "aktif": True},
        )
    ).json()
    await s.stok_giris({"id": u["id"]}, "10")
    depo_id = next(d["id"] for d in await s.get("/api/stok/depolar") if d["varsayilan"])
    await s.istek(
        "POST",
        "/api/perakende/fis",
        beklenen=(201,),
        json={
            "istemci_id": str(uuid.uuid4()),
            "depo_id": depo_id,
            "satirlar": [{"urun_id": u["id"], "miktar": "1"}],
            "odeme": {"nakit": "120", "kart": "0"},
        },
    )
    beyan = await s.kdv_beyan(bugun.year, bugun.month)
    await assert_tutarli(s)
    assert _d(beyan["ozet"]["satis_kdv_toplam"]) == Decimal("20.00"), (
        f"Perakende satış KDV'si (120,00 TL, %20 → 20,00) KDV beyanına girmedi: "
        f"beyan satış KDV {beyan['ozet']['satis_kdv_toplam']} (tohum={TOHUM})"
    )


async def test_kart_varsayilani_tl_banka_secilmeli(yeni_senaryo):
    s = await yeni_senaryo("perakende-kart", tohum=TOHUM)
    await s.kasa_hesap("Ana Kasa")
    await s.kasa_hesap("Döviz POS", tip="banka", para_birimi="USD")
    tl_pos = await s.kasa_hesap("Garanti POS", tip="banka", iban=IBAN)
    u = (
        await s.istek(
            "POST",
            "/api/stok",
            beklenen=(201,),
            json={"kod": "KART-TL-20", "ad": "Kart Testi Ürünü", "birim": "adet", "kdv_orani": 20,
                  "alis_fiyati": "10.00", "satis_fiyati": "25.00", "aktif": True},
        )
    ).json()
    await s.stok_giris({"id": u["id"]}, "5")
    depo_id = next(d["id"] for d in await s.get("/api/stok/depolar") if d["varsayilan"])
    yanit = await s.istek(
        "POST",
        "/api/perakende/fis",
        beklenen=(201, 422),
        json={
            "istemci_id": str(uuid.uuid4()),
            "depo_id": depo_id,
            "satirlar": [{"urun_id": u["id"], "miktar": "1"}],
            "odeme": {"nakit": "0", "kart": "25"},
        },
    )
    await assert_tutarli(s)
    assert yanit.status_code == 201, (
        f"TL POS varken kart satışı reddedildi: {yanit.status_code} {yanit.text} (tohum={TOHUM})"
    )
    assert yanit.json()["kart_hesap_id"] == tl_pos["id"], (
        f"Kart satışı TL POS hesabına yazılmalıydı, gelen kart_hesap_id={yanit.json()['kart_hesap_id']} (tohum={TOHUM})"
    )
