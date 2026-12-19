from __future__ import annotations

import argparse
import asyncio
import os
import random
import re
import secrets
import string
import sys
import unicodedata
import uuid
from collections.abc import Awaitable
from datetime import date, datetime, timedelta
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from tests.gercekci.degismezler import denetle
from tests.gercekci.surucu import Senaryo
from tests.gercekci.veri import Uretici

BASE_URL = "http://localhost:8002"
FIRMA_UNVAN = "Demo Elektrik ve Market Ltd. Şti."
FIRMA_SLUG = "demo-esnaf"
ADMIN_EMAIL = "demo@esnaf.com.tr"
ADMIN_AD = "Gül Şahin"
TOHUM = 20261013
ISTANBUL = ZoneInfo("Europe/Istanbul")
KURUS = Decimal("0.01")
ZERO = Decimal("0")
IBAN = "TR330006100519786457841326"
UV_LOG = Path(os.environ.get("E2E_EMAIL_LOG", "/tmp/uvicorn.log"))
DEMO_MD = Path(__file__).resolve().parents[2] / "DEMO_HESAP.md"
TEVK_601 = {"kodu": "601", "pay": 4, "payda": 10}
TEVK_603 = {"kodu": "603", "pay": 5, "payda": 10}

CARILER = (
    ("gunes", "musteri", "vkn", "Güneş Tesisat Ltd. Şti.", None, None),
    ("kadikoy", "musteri", "vkn", "Kadıköy Belediye Başkanlığı", None, None),
    ("yildiz", "musteri", "vkn", "Yıldız Yapı Malzemeleri A.Ş.", None, None),
    ("omer", "musteri", "tckn", None, "Ömer", "Çelik"),
    ("sukriye", "musteri", "tckn", None, "Şükriye", "Aydın"),
    ("cinar", "musteri", "vkn", "Çınar Otel İşletmeleri Ltd. Şti.", None, None),
    ("isiklar", "musteri", "vkn", "Işıklar Taahhüt Ltd. Şti.", None, None),
    ("marmara", "tedarikci", "vkn", "Marmara Elektrik Toptan Ltd. Şti.", None, None),
    ("anadolu", "tedarikci", "vkn", "Anadolu Kablo San. ve Tic. A.Ş.", None, None),
    ("dogan", "tedarikci", "vkn", "Doğan Aydınlatma Ltd. Şti.", None, None),
    ("ege", "tedarikci", "vkn", "Ege Gıda Toptan Ltd. Şti.", None, None),
    ("ibrahim", "tedarikci", "tckn", None, "İbrahim", "Kılıç"),
)

ELEKTRIK = (
    ("KBL-NYM-3X25", "NYM 3x2,5 mm² Kablo", "metre", 20, "18.90", "24.50", "450"),
    ("KBL-NYM-3X15", "NYM 3x1,5 mm² Kablo", "metre", 20, "12.40", "16.90", "300"),
    ("SGR-OTM-16", "Sigortalı Otomat 16A", "adet", 20, "42.30", "58.90", "60"),
    ("PRZ-TPR-BYZ", "Topraklı Priz (Beyaz)", "adet", 20, "31.75", "44.90", "80"),
    ("LED-PNL-60", "LED Panel 60x60 40W", "adet", 20, "189.00", "249.90", "30"),
    ("KNL-40X25", "Kablo Kanalı 40x25", "metre", 20, "11.20", "15.75", "120"),
    ("PNK-300X400", "Pano Kapağı Şeffaf 300x400", "adet", 10, "325.00", "412.50", "18"),
    ("BNT-10", "Elektrik Bandı (10'lu kutu)", "kutu", 20, "60.25", "79.99", "50"),
    ("IZO-BNT-5", "İzolasyon Bandı Siyah", "adet", 10, "7.85", "10.45", "100"),
    ("TSR-25A", "Termik Şalter 25A", "adet", 20, "154.20", "199.00", "45"),
    ("KAK-40", "Kaçak Akım Rölesi 40A 30mA", "adet", 20, "689.00", "899.00", "12"),
)

HIZMETLER = (
    ("HZM-ISC", "İşçilik - Elektrik montaj (saat)", "saat", 20, "450.00", "450.00"),
    ("HZM-KSF", "Keşif ve proje hizmeti", "adet", 20, "1500.00", "1500.00"),
    ("HZM-BKM", "Aylık bakım sözleşmesi", "adet", 20, "1250.00", "1250.00"),
)

MARKET = (
    ("MKT-SUT-1L", "Tam Yağlı Süt 1 lt", "adet", 1, "24.35", "32.90", "60"),
    ("MKT-EKM-250", "Somun Ekmek 250 gr", "adet", 1, "6.10", "8.25", "80"),
    ("MKT-YGT-1KG", "Kaymaklı Yoğurt 1 kg", "adet", 1, "53.00", "74.50", "25"),
    ("MKT-CAY-1KG", "Çay Dökme 1 kg", "adet", 20, "142.00", "189.90", "25"),
    ("MKT-DTG-3KG", "Toz Deterjan 3 kg", "adet", 20, "185.40", "249.95", "14"),
    ("MKT-DMC-19LT", "Damacana Su 19 lt", "adet", 20, "32.00", "45.00", "30"),
    ("MKT-CKL-80", "Sütlü Çikolata 80 gr", "adet", 20, "30.50", "42.50", "35"),
)

ALIS_FATURALARI = (
    ("marmara", 52, ("SGR-OTM-16", "PRZ-TPR-BYZ", "TSR-25A", "KAK-40", "BNT-10", "PNK-300X400")),
    ("anadolu", 38, ("KBL-NYM-3X25", "KBL-NYM-3X15", "KNL-40X25", "IZO-BNT-5")),
    ("dogan", 45, ("LED-PNL-60",)),
    ("ege", 47, tuple(satir[0] for satir in MARKET)),
)

SATISLAR = (
    (44, "gunes", 30, None, (("KBL-NYM-3X25", "60", None), ("SGR-OTM-16", "6", None), ("PRZ-TPR-BYZ", "8", None), ("BNT-10", "4", None))),
    (40, "omer", 15, None, (("PRZ-TPR-BYZ", "2", None), ("IZO-BNT-5", "3", None), ("KNL-40X25", "12.5", None))),
    (37, "kadikoy", 45, TEVK_601, (("LED-PNL-60", "5", None), ("TSR-25A", "2", None), ("HZM-ISC", "6", None))),
    (33, "yildiz", 30, None, (("KBL-NYM-3X15", "150", None), ("KAK-40", "1", None), ("HZM-KSF", "1", None), ("KNL-40X25", "20", "5"))),
    (30, "cinar", 15, None, (("MKT-SUT-1L", "24", None), ("MKT-EKM-250", "30", None), ("MKT-CAY-1KG", "2", None), ("MKT-DTG-3KG", "3", None), ("MKT-DMC-19LT", "6", None))),
    (27, "sukriye", 30, None, (("PRZ-TPR-BYZ", "3", None), ("BNT-10", "2", None), ("SGR-OTM-16", "2", None))),
    (24, "isiklar", 30, TEVK_603, (("KBL-NYM-3X25", "120", None), ("KNL-40X25", "30", None), ("HZM-ISC", "16", None), ("HZM-BKM", "1", None))),
    (20, "gunes", 30, None, (("LED-PNL-60", "2", None), ("SGR-OTM-16", "4", None), ("PRZ-TPR-BYZ", "10", None), ("KAK-40", "1", None))),
    (16, "omer", 0, None, (("MKT-SUT-1L", "2", None), ("MKT-EKM-250", "4", None), ("MKT-YGT-1KG", "1", None), ("MKT-CKL-80", "3", None))),
    (12, "yildiz", 30, None, (("KBL-NYM-3X25", "200", None), ("BNT-10", "10", None), ("TSR-25A", "3", None), ("HZM-KSF", "1", None), ("KAK-40", "2", None))),
    (8, "cinar", 15, None, (("MKT-CAY-1KG", "3", None), ("MKT-DTG-3KG", "2", None), ("MKT-DMC-19LT", "10", None), ("MKT-CKL-80", "12", None))),
    (5, "sukriye", 15, None, (("LED-PNL-60", "1", None), ("PRZ-TPR-BYZ", "2", None), ("IZO-BNT-5", "5", None))),
)

TAHSILATLAR = (
    (1, None, "kasa", 38, "Nakit tahsilat"),
    (5, None, "banka", 25, "Havale ile tam tahsilat"),
    (2, "1000.00", "banka", 15, "Kadıköy Belediye kısmi havale"),
    (4, "500.00", "banka", 14, "Çınar Otel kısmi tahsilat"),
    (7, "1000.00", "kasa", 10, "Güneş Tesisat kısmi nakit"),
    (8, None, "kasa", 16, "Market satış nakit tahsilat"),
)

ODEMELER = (
    ("marmara", "3000.00", "banka", 40, "Fatura ödemesi kısmi"),
    ("ege", "1500.00", "kasa", 35, "Nakit ödeme"),
)

PAROLA_OZEL = "!#%&*+-=?@"


class Kayit:
    def __init__(self) -> None:
        self.uyarilar: list[str] = []
        self.sayim: dict[str, int] = {}

    def say(self, anahtar: str, adet: int = 1) -> None:
        self.sayim[anahtar] = self.sayim.get(anahtar, 0) + adet


async def dene(kayit: Kayit, etiket: str, islem: Awaitable[Any]) -> Any:
    try:
        return await islem
    except Exception as hata:
        kayit.uyarilar.append(f"{etiket}: {hata}")
        return None


def parola_uret() -> str:
    tum = string.ascii_letters + string.digits + PAROLA_OZEL
    while True:
        aday = "".join(secrets.choice(tum) for _ in range(24))
        if (
            any(c.islower() for c in aday)
            and any(c.isupper() for c in aday)
            and any(c.isdigit() for c in aday)
            and any(c in PAROLA_OZEL for c in aday)
        ):
            return aday


def firma_profili_govde() -> dict[str, Any]:
    return {
        "unvan": FIRMA_UNVAN,
        "vkn": Uretici(TOHUM + 1).vkn(),
        "vergi_dairesi": "Kadıköy",
        "adres": "Caferağa Mah. Moda Cad. No: 12",
        "il": "İstanbul",
        "ilce": "Kadıköy",
        "posta_kodu": "34710",
        "ulke": "Türkiye",
        "telefon": "0216 555 12 34",
        "email": ADMIN_EMAIL,
    }


def parola_dosyadan() -> str:
    for satir in DEMO_MD.read_text(encoding="utf-8").splitlines():
        if satir.startswith("- Parola: "):
            return satir.removeprefix("- Parola: ")
    raise SystemExit("HATA: DEMO_HESAP.md içinde parola satırı bulunamadı")


def eposta_adresi(unvan: str) -> str:
    cevrim = unvan.translate(str.maketrans("ığüşöçİĞÜŞÖÇ", "igusocIGUSOC"))
    ascii_metin = unicodedata.normalize("NFKD", cevrim).encode("ascii", "ignore").decode("ascii")
    return "".join(c for c in ascii_metin.lower() if c.isalnum()) + "@example.com"


def urun_tanimi(satir: tuple) -> dict[str, Any]:
    kod, ad, birim, kdv, alis, satis = satir[:6]
    return {"kod": kod, "ad": ad, "birim": birim, "kdv_orani": kdv, "alis_fiyati": alis, "satis_fiyati": satis}


def tk(aciklama: str, miktar: str, birim: str, fiyat: str, kdv: int, iskonto: str | None = None) -> dict[str, Any]:
    satir: dict[str, Any] = {"aciklama": aciklama, "miktar": miktar, "birim": birim, "birim_fiyat": fiyat, "kdv_orani": kdv}
    if iskonto is not None:
        satir["iskonto_orani"] = iskonto
    return satir


def log_boyutu() -> int:
    return UV_LOG.stat().st_size if UV_LOG.exists() else 0


def log_dogrulama_jetonu(baslangic: int) -> str | None:
    if not UV_LOG.exists():
        return None
    with UV_LOG.open("rb") as dosya:
        dosya.seek(baslangic)
        metin = dosya.read().decode("utf-8", "replace")
    bulunanlar = re.findall(r"verify-email\?token=([A-Za-z0-9_\-]+)", metin)
    return bulunanlar[-1] if bulunanlar else None


async def firma_var_mi() -> bool:
    motor = create_async_engine(get_settings().database_url, poolclass=NullPool)
    try:
        async with motor.connect() as baglanti:
            sonuc = await baglanti.execute(
                text(
                    "SELECT (EXISTS (SELECT 1 FROM users WHERE lower(email) = :e)) "
                    "OR (EXISTS (SELECT 1 FROM tenants WHERE slug = :s))"
                ),
                {"e": ADMIN_EMAIL, "s": FIRMA_SLUG},
            )
            return bool(sonuc.scalar())
    finally:
        await motor.dispose()


async def eposta_dogrula(client: httpx.AsyncClient, baslangic: int) -> str:
    jeton = None
    for _ in range(20):
        jeton = log_dogrulama_jetonu(baslangic)
        if jeton:
            break
        await asyncio.sleep(0.5)
    if jeton:
        r = await client.post("/api/auth/verify-email/confirm", json={"token": jeton})
        if r.status_code == 204:
            return "uv.log doğrulama linki"
    r = await client.post("/api/dev/eposta-dogrula", json={"email": ADMIN_EMAIL})
    if r.status_code == 204:
        return "geliştirme uç noktası /api/dev/eposta-dogrula"
    motor = create_async_engine(get_settings().database_url, poolclass=NullPool)
    try:
        async with motor.begin() as baglanti:
            await baglanti.execute(
                text("UPDATE users SET email_verified_at = now() WHERE email = :e"), {"e": ADMIN_EMAIL}
            )
    finally:
        await motor.dispose()
    return "veritabanı işaretleme"


async def giris_token(client: httpx.AsyncClient, parola: str) -> str | None:
    r = await client.post(
        "/api/auth/login",
        json={"tenant_slug": FIRMA_SLUG, "email": ADMIN_EMAIL, "password": parola},
    )
    if r.status_code != 200:
        return None
    return r.json()["access_token"]


async def firma_profili_yaz(s: Senaryo, kayit: Kayit) -> None:
    if await dene(kayit, "firma profili", s.istek("PUT", "/api/efatura/firma-profili", json=firma_profili_govde())) is not None:
        kayit.say("firma_profili")


async def cariler_olustur(s: Senaryo, kayit: Kayit) -> dict[str, dict]:
    sonuc: dict[str, dict] = {}
    for anahtar, tip, kimlik, unvan, ad, soyad in CARILER:
        if kimlik == "tckn":
            ek: dict[str, Any] = {"ad": ad, "soyad": soyad, "unvan": f"{ad} {soyad}"}
        else:
            ek = {"unvan": unvan}
        ek["email"] = eposta_adresi(ek["unvan"])
        cari = await dene(kayit, f"cari {anahtar}", s.cari_ekle(tip, kimlik, **ek))
        if cari is not None:
            sonuc[anahtar] = cari
            kayit.say("cari")
    return sonuc


async def urunler_olustur(s: Senaryo, kayit: Kayit) -> dict[str, dict]:
    sonuc: dict[str, dict] = {}
    for satir in ELEKTRIK:
        u = await dene(kayit, f"ürün {satir[0]}", s.urun_ekle(urun_tanimi(satir), tip="stoklu"))
        if u is not None:
            sonuc[satir[0]] = u
            kayit.say("urun_elektrik")
    for satir in HIZMETLER:
        u = await dene(kayit, f"hizmet {satir[0]}", s.urun_ekle(urun_tanimi(satir), tip="hizmet"))
        if u is not None:
            sonuc[satir[0]] = u
            kayit.say("urun_hizmet")
    for satir in MARKET:
        u = await dene(kayit, f"market {satir[0]}", s.urun_ekle(urun_tanimi(satir), tip="stoklu", barkod=s.u.ean13()))
        if u is not None:
            sonuc[satir[0]] = u
            kayit.say("urun_market")
    return sonuc


def stok_miktari(kod: str) -> str:
    for satir in (*ELEKTRIK, *MARKET):
        if satir[0] == kod:
            return satir[6]
    raise KeyError(kod)


async def alis_faturalari_olustur(s: Senaryo, kayit: Kayit, C: dict, U: dict, bugun: date) -> None:
    for anahtar, gun_farki, kodlar in ALIS_FATURALARI:
        async def fatura(anahtar: str = anahtar, gun_farki: int = gun_farki, kodlar: tuple = kodlar) -> dict:
            satirlar = [{"urun": U[kod], "miktar": stok_miktari(kod)} for kod in kodlar]
            return await s.alis_faturasi(C[anahtar], satirlar, vade_gun=30, tarih=bugun - timedelta(days=gun_farki))

        if await dene(kayit, f"alış faturası {anahtar}", fatura()) is not None:
            kayit.say("alis_fatura")


async def satis_faturalari_olustur(s: Senaryo, kayit: Kayit, C: dict, U: dict, bugun: date) -> list[tuple[dict, dict] | None]:
    sonuclar: list[tuple[dict, dict] | None] = []
    for gun_farki, anahtar, vade, tevk, kalemler in SATISLAR:
        async def fatura(gun_farki=gun_farki, anahtar=anahtar, vade=vade, tevk=tevk, kalemler=kalemler) -> dict:
            satirlar = []
            for kod, miktar, iskonto in kalemler:
                satir: dict[str, Any] = {"urun": U[kod], "miktar": miktar}
                if iskonto is not None:
                    satir["iskonto_yuzde"] = iskonto
                satirlar.append(satir)
            return await s.satis_faturasi(
                C[anahtar], satirlar, vade_gun=vade, tevkifat=tevk, tarih=bugun - timedelta(days=gun_farki)
            )

        f = await dene(kayit, f"satış {anahtar} {gun_farki} gün önce", fatura())
        if f is not None:
            kayit.say("satis_fatura")
            sonuclar.append((f, C[anahtar]))
        else:
            sonuclar.append(None)
    return sonuclar


async def taslak_fatura_olustur(s: Senaryo, kayit: Kayit, C: dict, U: dict, bugun: date) -> None:
    async def taslak() -> dict:
        satirlar = [s._satir({"urun": U["KBL-NYM-3X15"], "miktar": "50"}, "satis", None)]
        govde = {
            "tip": "satis",
            "cari_id": C["gunes"]["id"],
            "tarih": (bugun - timedelta(days=1)).isoformat(),
            "vade_tarihi": (bugun + timedelta(days=29)).isoformat(),
            "satirlar": satirlar,
        }
        return (await s.istek("POST", "/api/fatura", beklenen=(201,), json=govde)).json()

    if await dene(kayit, "taslak fatura", taslak()) is not None:
        kayit.say("taslak_fatura")


async def tahsilatlari_yap(s: Senaryo, kayit: Kayit, satislar: list, C: dict, H: dict, bugun: date) -> None:
    for idx, tutar, hesap_anahtar, gun_farki, aciklama in TAHSILATLAR:
        kayitli = satislar[idx] if idx < len(satislar) else None
        if kayitli is None:
            kayit.uyarilar.append(f"tahsilat {aciklama}: ilgili satış faturası yok")
            continue
        fatura, cari = kayitli
        miktar = Decimal(str(fatura["genel_toplam"])) if tutar is None else Decimal(tutar)
        hesap = H.get(hesap_anahtar)
        if await dene(
            kayit,
            f"tahsilat {aciklama}",
            s.tahsilat(cari, miktar, hesap, tarih=bugun - timedelta(days=gun_farki), aciklama=aciklama),
        ) is not None:
            kayit.say("tahsilat")
    for anahtar, tutar, hesap_anahtar, gun_farki, aciklama in ODEMELER:
        if await dene(
            kayit,
            f"ödeme {aciklama}",
            s.odeme(C[anahtar], tutar, H.get(hesap_anahtar), tarih=bugun - timedelta(days=gun_farki), aciklama=aciklama),
        ) is not None:
            kayit.say("odeme")


async def teklifleri_olustur(s: Senaryo, kayit: Kayit, C: dict, bugun: date) -> None:
    async def taslak() -> dict:
        return await s.teklif_olustur(
            C["yildiz"],
            [
                tk("Pano montajı işçiliği", "8", "saat", "450.00", 20),
                tk("NYM 3x2,5 kablo çekimi", "60", "metre", "24.50", 20),
                tk("Priz montajı", "12", "adet", "44.90", 20, "5"),
            ],
            bugun - timedelta(days=3),
            bugun + timedelta(days=27),
        )

    async def gonderilen() -> dict:
        t = await s.teklif_olustur(
            C["gunes"],
            [
                tk("Ofis aydınlatma yenileme (LED panel 60x60)", "12", "adet", "249.90", 20),
                tk("Elektrik işçiliği", "16", "saat", "450.00", 20),
            ],
            bugun - timedelta(days=2),
            bugun + timedelta(days=28),
        )
        await s.teklif_islem(t, "gonder")
        return t

    async def faturaya_donusen() -> dict:
        t = await s.teklif_olustur(
            C["isiklar"],
            [
                tk("Topraklama tesisi", "1", "adet", "2875.50", 20),
                tk("Sigorta kutusu montajı", "2", "adet", "312.40", 20),
                tk("Aydınlatma armatürü montajı", "14", "adet", "61.35", 20),
                tk("Alçıpan kesim ve tavan işçiliği", "3.5", "metre", "12.345", 10),
            ],
            bugun - timedelta(days=10),
            bugun + timedelta(days=20),
        )
        await s.teklif_islem(t, "gonder")
        await s.teklif_islem(t, "kabul")
        return await s.teklif_faturala(t)

    for ad, islem in (("taslak teklif", taslak), ("gönderilen teklif", gonderilen), ("faturaya dönüşen teklif", faturaya_donusen)):
        if await dene(kayit, ad, islem()) is not None:
            kayit.say("teklif")


async def cek_al_ve_yaz(s: Senaryo, kayit: Kayit, C: dict, bugun: date) -> None:
    if await dene(
        kayit,
        "alınan çek",
        s.cek_al(C["isiklar"], "3500.00", bugun + timedelta(days=60), "CK-2026-0931", "Akbank", tarih=bugun - timedelta(days=9)),
    ) is not None:
        kayit.say("cek")


async def perakende_satislari(s: Senaryo, kayit: Kayit, U: dict, banka: dict | None, depo_id: str, bugun: date) -> None:
    rng = random.Random(TOHUM)
    market = [U[satir[0]] for satir in MARKET if satir[0] in U]
    bakiye = {str(b["urun_id"]): Decimal(str(b["bakiye"])) for b in await s.get("/api/stok/bakiyeler")}
    fisler: list[dict] = []
    for i in range(17):
        try:
            adaylar = [u for u in market if bakiye.get(str(u["id"]), ZERO) >= 1]
            secim = rng.sample(adaylar, min(len(adaylar), rng.choice((1, 2, 2, 3, 3, 4))))
            satirlar: list[dict[str, str]] = []
            toplam = ZERO
            for u in secim:
                uid = str(u["id"])
                miktar = min(Decimal(rng.choice((1, 1, 1, 2, 2, 3))), bakiye[uid])
                satirlar.append({"urun_id": uid, "miktar": str(miktar)})
                toplam += miktar * Decimal(str(u["satis_fiyati"]))
                bakiye[uid] -= miktar
            toplam = toplam.quantize(KURUS, rounding=ROUND_HALF_UP)
            tur = rng.choices(("nakit", "kart", "karma"), weights=(45, 30, 25))[0]
            kart_hesap_id = None
            if tur == "nakit":
                verilen = (toplam / Decimal(5)).to_integral_value(rounding=ROUND_CEILING) * Decimal(5)
                odeme = {"nakit": str(verilen), "kart": "0"}
            elif tur == "kart":
                odeme = {"nakit": "0", "kart": str(toplam)}
                kart_hesap_id = banka["id"] if banka else None
            else:
                kart = (toplam * Decimal("0.50")).quantize(KURUS, rounding=ROUND_HALF_UP)
                odeme = {"nakit": str(toplam - kart), "kart": str(kart)}
                kart_hesap_id = banka["id"] if banka else None
            govde: dict[str, Any] = {
                "istemci_id": str(uuid.UUID(int=rng.getrandbits(128), version=4)),
                "depo_id": depo_id,
                "satirlar": satirlar,
                "odeme": odeme,
            }
            if kart_hesap_id is not None and Decimal(odeme["kart"]) > 0:
                govde["kart_hesap_id"] = kart_hesap_id
            fis = (await s.istek("POST", "/api/perakende/fis", beklenen=(201,), json=govde)).json()
            fisler.append(fis)
            kayit.say("perakende_fis")
        except Exception as hata:
            kayit.uyarilar.append(f"perakende fiş {i + 1}: {hata}")
    if len(fisler) >= 4:
        try:
            iade = (await s.istek("POST", f"/api/perakende/fis/{fisler[3]['id']}/iade", beklenen=(201,))).json()
            if iade.get("durum") == "iade":
                kayit.say("perakende_iade")
        except Exception as hata:
            kayit.uyarilar.append(f"perakende iade: {hata}")


def md_metni(parola: str, ozet: dict[str, int], sayim: dict[str, int], gun: str) -> str:
    return "\n".join(
        [
            "# Demo Hesap",
            "",
            "**Bu hesap yalnız yerel geliştirme içindir.**",
            "",
            "- Giriş adresi: http://localhost:3100/login",
            f"- Firma kodu (slug): {FIRMA_SLUG}",
            f"- Firma: {FIRMA_UNVAN}",
            f"- E-posta: {ADMIN_EMAIL}",
            f"- Parola: {parola}",
            f"- Oluşturulma tarihi: {gun}",
            "",
            "## Firmada neler var",
            "",
            f"- Kurulum: muhasebe hesap planı yüklü; kasa (Ana Kasa, TL) ve banka (Garanti BBVA Ticari) hesapları tanımlı",
            "- Firma bilgileri (VKN, adres, IBAN) dolu",
            f"- Cariler: {ozet['cari']} adet (müşteri ve tedarikçi, VKN/TCKN'li)",
            f"- Ürünler: {sayim.get('urun_elektrik', 0)} elektrik malzemesi (stoklu), {sayim.get('urun_hizmet', 0)} hizmet, {sayim.get('urun_market', 0)} barkodlu market ürünü",
            f"- Alış faturaları: {sayim.get('alis_fatura', 0)} adet (onaylı, stok girişi yapılmış)",
            f"- Satış faturaları: {sayim.get('satis_fatura', 0)} adet onaylı, {sayim.get('taslak_fatura', 0)} adet taslak; vadesi geçmiş ödenmemiş alacaklar mevcut (tahsilat hatırlatma ekranı)",
            f"- Tahsilatlar: {sayim.get('tahsilat', 0)} adet (kısmi ve tam, kasa ve banka); tedarikçi ödemeleri: {sayim.get('odeme', 0)} adet",
            f"- Teklifler: {sayim.get('teklif', 0)} adet (taslak, gönderildi, faturaya dönüştürülmüş)",
            f"- Perakende: {sayim.get('perakende_fis', 0)} fiş bugün (nakit/kart/karma), {sayim.get('perakende_iade', 0)} iade; gün sonu (Z) kapatılmadı",
            f"- Alınan çek: {sayim.get('cek', 0)} adet (CK-2026-0931)",
            "",
        ]
    )


async def calistir() -> int:
    if await firma_var_mi():
        print(f"HATA: {ADMIN_EMAIL} veya {FIRMA_SLUG} zaten kayıtlı; betik çıkıyor.")
        return 1
    parola = parola_uret()
    bugun = datetime.now(ISTANBUL).date()
    kayit = Kayit()
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=60) as client:
        baslangic = log_boyutu()
        r = await client.post(
            "/api/auth/register",
            json={
                "tenant_name": FIRMA_UNVAN,
                "tenant_slug": FIRMA_SLUG,
                "email": ADMIN_EMAIL,
                "password": parola,
                "full_name": ADMIN_AD,
            },
        )
        if r.status_code != 201:
            print(f"HATA: kayıt {r.status_code}: {r.text}")
            return 1
        DEMO_MD.write_text(md_metni(parola, {"cari": 0}, {}, bugun.isoformat()) + "\nNot: kurulum devam ediyor.\n", encoding="utf-8")
        DEMO_MD.chmod(0o600)
        dogrulama = await eposta_dogrula(client, baslangic)
        print(f"E-posta doğrulama yöntemi: {dogrulama}")
        token = await giris_token(client, parola)
        if token is None:
            print("HATA: giriş başarısız; doğrulama durumunu kontrol edin.")
            return 1

        tenant = {
            "slug": FIRMA_SLUG,
            "email": ADMIN_EMAIL,
            "headers": {"Authorization": f"Bearer {token}"},
            "tokens": {"access_token": token},
        }
        s = Senaryo(client, tenant, TOHUM)

        await dene(kayit, "muhasebe başlat", s.muhasebe_baslat())
        kasa = await dene(kayit, "Ana Kasa", s.kasa_hesap("Ana Kasa"))
        banka = await dene(kayit, "Garanti BBVA Ticari", s.kasa_hesap("Garanti BBVA Ticari", tip="banka", iban=IBAN))
        for hesap in (kasa, banka):
            if hesap is not None:
                kayit.say("kasa_hesap")
        H = {"kasa": kasa, "banka": banka}

        await firma_profili_yaz(s, kayit)
        C = await cariler_olustur(s, kayit)
        U = await urunler_olustur(s, kayit)
        await alis_faturalari_olustur(s, kayit, C, U, bugun)
        satislar = await satis_faturalari_olustur(s, kayit, C, U, bugun)
        await taslak_fatura_olustur(s, kayit, C, U, bugun)
        await tahsilatlari_yap(s, kayit, satislar, C, H, bugun)
        await teklifleri_olustur(s, kayit, C, bugun)
        await cek_al_ve_yaz(s, kayit, C, bugun)
        depo_id = await dene(kayit, "varsayılan depo", _varsayilan_depo(s))
        if depo_id is not None:
            await perakende_satislari(s, kayit, U, banka, depo_id, bugun)
        else:
            kayit.uyarilar.append("perakende satışları: varsayılan depo alınamadı, atlandı")

        try:
            denetim_hatalari = await denetle(s)
        except Exception as hata:
            denetim_hatalari = [f"denetleyici çalışmadı: {hata}"]

        ozet = {
            "cari": len(await s.get("/api/cari")),
            "stok": len(await s.get("/api/stok")),
            "fatura": len(await s.get("/api/fatura")),
            "teklif": len(await s.get("/api/teklif")),
            "fis": len(await s.get("/api/perakende/fis")),
        }
        giris_kodu = (
            await client.post(
                "/api/auth/login",
                json={"tenant_slug": FIRMA_SLUG, "email": ADMIN_EMAIL, "password": parola},
            )
        ).status_code

    DEMO_MD.write_text(md_metni(parola, ozet, kayit.sayim, bugun.isoformat()), encoding="utf-8")
    DEMO_MD.chmod(0o600)

    print("ÖZET")
    print(f"  kasa/banka hesapları : {kayit.sayim.get('kasa_hesap', 0)}")
    print(f"  cari                 : {ozet['cari']} (API)")
    print(f"  ürün                 : elektrik {kayit.sayim.get('urun_elektrik', 0)}, hizmet {kayit.sayim.get('urun_hizmet', 0)}, market {kayit.sayim.get('urun_market', 0)} (API stok listesi {ozet['stok']})")
    print(f"  alış faturası        : {kayit.sayim.get('alis_fatura', 0)}")
    print(f"  satış faturası       : {kayit.sayim.get('satis_fatura', 0)} onaylı, {kayit.sayim.get('taslak_fatura', 0)} taslak (API fatura listesi {ozet['fatura']})")
    print(f"  tahsilat / ödeme     : {kayit.sayim.get('tahsilat', 0)} / {kayit.sayim.get('odeme', 0)}")
    print(f"  teklif               : {kayit.sayim.get('teklif', 0)} (API {ozet['teklif']})")
    print(f"  perakende fiş/iade   : {kayit.sayim.get('perakende_fis', 0)} / {kayit.sayim.get('perakende_iade', 0)} (API fiş listesi {ozet['fis']})")
    print(f"  alınan çek           : {kayit.sayim.get('cek', 0)}")
    print(f"  firma profili        : {'tanımlı' if kayit.sayim.get('firma_profili') else 'EKSİK'}")
    print(f"  giriş kontrolü       : POST /api/auth/login -> {giris_kodu}")
    print(f"  denetleyici          : {'temiz' if not denetim_hatalari else f'{len(denetim_hatalari)} uyarı'}")
    for hata in denetim_hatalari[:10]:
        print(f"    - {hata}")
    if kayit.uyarilar:
        print("ATLANAN / HATALI ADIMLAR")
        for uyari in kayit.uyarilar:
            print(f"  - {uyari}")
    return 0 if giris_kodu == 200 else 1


async def yalniz_profil() -> int:
    parola = parola_dosyadan()
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=60) as client:
        token = await giris_token(client, parola)
        if token is None:
            print("HATA: giriş başarısız; firma profili yazılmadı.")
            return 1
        r = await client.put(
            "/api/efatura/firma-profili",
            headers={"Authorization": f"Bearer {token}"},
            json=firma_profili_govde(),
        )
    print(f"firma profili PUT -> {r.status_code}")
    if r.status_code != 200:
        print(r.text)
        return 1
    return 0


async def _varsayilan_depo(s: Senaryo) -> str:
    return next(d["id"] for d in await s.get("/api/stok/depolar") if d["varsayilan"])


if __name__ == "__main__":
    ayrac = argparse.ArgumentParser()
    ayrac.add_argument("--yalniz-profil", action="store_true")
    secenek = ayrac.parse_args()
    sys.exit(asyncio.run(yalniz_profil() if secenek.yalniz_profil else calistir()))
