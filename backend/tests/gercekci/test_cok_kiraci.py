from __future__ import annotations

import csv
import io
import json
import re
import uuid
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import openpyxl
import pytest_asyncio
from httpx import AsyncClient, Response

from tests.gercekci.degismezler import assert_tutarli
from tests.gercekci.surucu import Senaryo
from tests.gercekci.veri import ELEKTRIK_KATALOG, MARKET_KATALOG
from tests.test_musavir import _connect, _h, _tenant_token, musavir_giris, verify_musavir_email

TOHUM = 20261013
BUGUN = date.today()
PAROLA = "supersecret1"
YOL_GELEN_XML = Path(__file__).resolve().parents[1] / "fixtures" / "gelen" / "tedarikci_temel.xml"
ORNEK_EKSTRE = b"Tarih;Aciklama;Tutar\n01.01.2026;ornek;1,00\n"

OTO_KATALOG: tuple[dict, ...] = (
    {"kod": "FRN-BSK-01", "ad": "Ön Fren Balatası Takımı", "birim": "takım", "kdv_orani": 20, "alis_fiyati": "612.40", "satis_fiyati": "799.00"},
    {"kod": "YAG-5W30-4L", "ad": "Motor Yağı 5W-30 4 lt", "birim": "adet", "kdv_orani": 20, "alis_fiyati": "780.00", "satis_fiyati": "989.90"},
    {"kod": "FLT-HAV-01", "ad": "Hava Filtresi", "birim": "adet", "kdv_orani": 20, "alis_fiyati": "144.30", "satis_fiyati": "189.50"},
    {"kod": "AKU-60AH", "ad": "Akü 60 Ah", "birim": "adet", "kdv_orani": 20, "alis_fiyati": "2310.75", "satis_fiyati": "2899.00"},
    {"kod": "SIL-SUP-2", "ad": "Silecek Süpürgesi 2'li", "birim": "takım", "kdv_orani": 20, "alis_fiyati": "96.60", "satis_fiyati": "129.90"},
    {"kod": "LMP-H7-2", "ad": "Far Ampulü H7 2'li", "birim": "takım", "kdv_orani": 20, "alis_fiyati": "58.45", "satis_fiyati": "79.90"},
)

FIRMA_BILGI: dict[str, dict[str, Any]] = {
    "A": {"ad": "Güneş Market Ltd. Şti.", "banka": "Akbank", "sahip": "Ömer Çelik", "katalog": MARKET_KATALOG, "katalog_tip": "market"},
    "B": {"ad": "Kuzey Elektrik Tesisat Ltd. Şti.", "banka": "Garanti BBVA", "sahip": "Hakan Doğan", "katalog": ELEKTRIK_KATALOG, "katalog_tip": "elektrik"},
    "C": {"ad": "Ege Oto Yedek Parça Sanayi ve Ticaret A.Ş.", "banka": "Yapı Kredi", "sahip": "Ayşe Ünal", "katalog": OTO_KATALOG, "katalog_tip": "oto"},
}

TIP_LISTE: dict[str, str] = {
    "cari": "/api/cari",
    "fatura": "/api/fatura",
    "kasa_hesap": "/api/kasa/hesaplar",
    "banka_satir": "/api/banka/satirlar",
    "cek": "/api/cek",
    "talep": "/api/destek/talepler",
    "kur": "/api/doviz/firma-kurlari",
    "gelen": "/api/gelen-fatura",
    "irsaliye": "/api/irsaliye",
    "kullanici": "/api/kullanicilar",
    "perakende_fis": "/api/perakende/fis",
    "muhasebe_fis": "/api/muhasebe/fisler",
    "urun": "/api/stok",
    "depo": "/api/stok/depolar",
    "baglanti": "/api/pazaryeri/baglantilar",
    "esleme": "/api/pazaryeri/eslemeler",
    "siparis": "/api/pazaryeri/siparisler",
    "davet": "/api/musavir-davet",
    "teklif": "/api/teklif",
}

YOL_TIPI: tuple[tuple[str, str | None], ...] = (
    (r"^/api/banka/ekstre/", "kasa_hesap"),
    (r"^/api/banka/satirlar/", "banka_satir"),
    (r"^/api/kasa/hesaplar/", "kasa_hesap"),
    (r"^/api/cari/", "cari"),
    (r"^/api/cari-hareket/bakiye/", "cari"),
    (r"^/api/kvkk/cari/", "cari"),
    (r"^/api/hatirlatma/tahsilat/", "cari"),
    (r"^/api/rapor/cari-ekstre/", "cari"),
    (r"^/api/cek/", "cek"),
    (r"^/api/destek/talepler/", "talep"),
    (r"^/api/doviz/firma-kurlari/", "kur"),
    (r"^/api/efatura/fatura/", "fatura"),
    (r"^/api/efatura/gonderim/", "gonderim"),
    (r"^/api/fatura/", "fatura"),
    (r"^/api/muhasebe/fatura/", "fatura"),
    (r"^/api/gelen-fatura/", "gelen"),
    (r"^/api/goc/", None),
    (r"^/api/irsaliye/", "irsaliye"),
    (r"^/api/kullanicilar/", "kullanici"),
    (r"^/api/muhasebe/defter-kebir/", "hesap_kod"),
    (r"^/api/muhasebe/hesaplar/", "hesap_kod"),
    (r"^/api/muhasebe/fisler/", "muhasebe_fis"),
    (r"^/api/musavir-davet/", "davet"),
    (r"^/api/musavir/firmalar/", "tenant"),
    (r"^/api/pazaryeri/baglantilar/", "baglanti"),
    (r"^/api/pazaryeri/eslemeler/", "esleme"),
    (r"^/api/pazaryeri/siparisler/", "siparis"),
    (r"^/api/pazaryeri/siparis/", "siparis"),
    (r"^/api/pazaryeri/\{", "baglanti"),
    (r"^/api/perakende/fis/", "perakende_fis"),
    (r"^/api/stok/barkod/", "barkod"),
    (r"^/api/stok/depolar/", "depo"),
    (r"^/api/stok/", "urun"),
    (r"^/api/teklif/", "teklif"),
    (r"^/api/hatirlatmalar/tercih/", "anahtar"),
)

ALAN_TIPI: dict[str, str] = {
    "cari": "cari",
    "fatura": "fatura",
    "hesap": "kasa_hesap",
    "kart_hesap": "kasa_hesap",
    "depo": "depo",
    "kaynak_depo": "depo",
    "hedef_depo": "depo",
    "urun": "urun",
    "satir": "banka_satir",
    "siparis": "siparis",
    "teklif": "teklif",
    "cek": "cek",
    "irsaliye": "irsaliye",
    "user": "kullanici",
    "baglanti": "baglanti",
    "esleme": "esleme",
    "gelen": "gelen",
    "gonderim": "gonderim",
    "kur": "kur",
    "talep": "talep",
    "link": "davet",
    "tenant": "tenant",
    "fis": "perakende_fis",
    "kullanici": "kullanici",
}

MUAF_ONEKLER = ("/api/auth/", "/api/dev/", "/api/musavir/auth/")
YAZMA_METODLARI = ("POST", "PUT", "PATCH", "DELETE")
BEKLENEN_OKUMA = {403, 404, 422}
BEKLENEN_FIRMA_YAZMA = {403}
MAKS_KIMLIK = 4
UUID_DISI_TIPLER = {"hesap_kod", "anahtar", "barkod"}
REDDEDILME = {400, 401, 403, 404, 405, 409, 422}
UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


@dataclass
class Firma:
    harf: str
    t: dict
    s: Senaryo
    tohum: int
    typed: dict[str, list[str]] = field(default_factory=dict)
    urun_map: dict[str, dict] = field(default_factory=dict)
    banka: dict = field(default_factory=dict)
    kasa: dict = field(default_factory=dict)
    doviz: dict = field(default_factory=dict)
    depo: dict = field(default_factory=dict)
    musteriler: list[dict] = field(default_factory=list)
    tedarikciler: list[dict] = field(default_factory=list)
    faturalar: dict[str, dict] = field(default_factory=dict)
    ekstra: set[str] = field(default_factory=set)
    hesap_kod: str = ""
    anahtar: str = ""
    izler: set[str] = field(default_factory=set)

    @property
    def ad(self) -> str:
        return FIRMA_BILGI[self.harf]["ad"]

    @property
    def slug(self) -> str:
        return self.t["slug"]

    @property
    def email(self) -> str:
        return self.t["email"]

    @property
    def headers(self) -> dict:
        return self.t["headers"]

    @property
    def tid(self) -> str:
        return str(self.s.tenant_id)


def _mesaj(f: Firma, baslik: str, bulgu: list[str]) -> str:
    return f"[tohum={f.tohum} firma={f.harf}] {baslik}: {len(bulgu)} bulgu\n" + "\n".join(bulgu[:40])


def _iban(r) -> str:
    banka = r.randint(10000, 99999)
    hesap = r.randint(10**15, 10**16 - 1)
    bban = f"{banka}0{hesap}"
    denetim = 98 - (int(bban + "292700") % 97)
    return f"TR{denetim:02d}{bban}"


def _tr(x: Decimal) -> str:
    return f"{x:,.2f}".replace(",", "§").replace(".", ",").replace("§", ".")


async def _firma_ac(client: AsyncClient, harf: str, tohum: int) -> dict:
    slug = f"cok-{harf.lower()}-{uuid.uuid4().hex[:8]}"
    email = f"yonetici@{slug}.example.com"
    r = await client.post(
        "/api/auth/register",
        json={"tenant_name": FIRMA_BILGI[harf]["ad"], "tenant_slug": slug, "email": email, "password": PAROLA},
    )
    assert r.status_code == 201, f"[tohum={tohum}] kayıt {harf}: {r.text}"
    dogrula = await client.post("/api/dev/eposta-dogrula", json={"email": email})
    assert dogrula.status_code == 204, dogrula.text
    giris = await client.post("/api/auth/login", json={"tenant_slug": slug, "email": email, "password": PAROLA})
    assert giris.status_code == 200, giris.text
    client.cookies.clear()
    access = giris.json()["access_token"]
    return {
        "slug": slug,
        "email": email,
        "password": PAROLA,
        "headers": {"Authorization": f"Bearer {access}"},
        "tokens": {"access_token": access},
    }


async def _musavir_ac(client: AsyncClient) -> dict:
    email = f"sukriye.aydin.{uuid.uuid4().hex[:8]}@example.com"
    r = await client.post(
        "/api/musavir/auth/register",
        json={"email": email, "password": PAROLA, "ad": "Şükriye Aydın"},
    )
    assert r.status_code == 201, r.text
    await verify_musavir_email(email)
    giris = await musavir_giris(client, email)
    return {"email": email, "headers": _h(giris["access_token"])}


async def _cari(s: Senaryo, ctx: dict, tip: str, kimlik: str) -> dict:
    while True:
        govde = s.u.cari_bilgisi(tip, kimlik)
        if govde["unvan"] not in ctx["unvanlar"] and govde["vergi_no"] not in ctx["vkn"]:
            break
    ctx["unvanlar"].add(govde["unvan"])
    ctx["vkn"].add(govde["vergi_no"])
    cari = (await s.istek("POST", "/api/cari", beklenen=(201,), json=govde)).json()
    s.cariler.append(cari)
    return cari


def _kalem(f: Firma, kod: str, miktar: str, **ek: Any) -> dict:
    return {"urun": f.urun_map[kod], "miktar": miktar, **ek}


async def _taslak(f: Firma, cari: dict, kalemler: list[dict], tip: str = "satis") -> dict:
    s = f.s
    govde = {
        "tip": tip,
        "cari_id": cari["id"],
        "tarih": BUGUN.isoformat(),
        "vade_tarihi": (BUGUN + timedelta(days=30)).isoformat(),
        "satirlar": [s._satir(k, tip, None) for k in kalemler],
    }
    return (await s.istek("POST", "/api/fatura", beklenen=(201,), json=govde)).json()


async def _perakende(f: Firma, satirlar: list[tuple[str, str]], nakit: str) -> dict:
    govde = {
        "istemci_id": str(uuid.uuid4()),
        "depo_id": f.depo["id"],
        "satirlar": [{"urun_id": f.urun_map[k]["id"], "miktar": m} for k, m in satirlar],
        "odeme": {"nakit": nakit, "kart": "0"},
    }
    return (await f.s.istek("POST", "/api/perakende/fis", beklenen=(201,), json=govde)).json()


async def _tohumla(client: AsyncClient, f: Firma, ctx: dict) -> None:
    s = f.s
    r = s.u.r
    bilgi = FIRMA_BILGI[f.harf]
    await s.muhasebe_baslat()

    depolar = await s.get("/api/stok/depolar")
    if depolar:
        f.depo = next((d for d in depolar if d.get("varsayilan")), depolar[0])
    else:
        f.depo = (
            await s.istek("POST", "/api/stok/depolar", beklenen=(201,), json={"kod": "ANA", "ad": "Ana Depo", "varsayilan": True})
        ).json()

    f.kasa = await s.kasa_hesap("Ana Kasa", tip="kasa")
    f.banka = await s.kasa_hesap(f"{bilgi['banka']} TL Vadesiz", tip="banka", iban=_iban(r))
    if f.harf == "B":
        f.doviz = await s.kasa_hesap(f"{bilgi['banka']} USD Döviz", tip="banka", para_birimi="USD", iban=_iban(r))
        await s.istek(
            "POST", "/api/doviz/firma-kurlari", beklenen=(201,),
            json={"tarih": BUGUN.isoformat(), "para_birimi": "USD", "kur": "32.4187"},
        )

    for u in bilgi["katalog"]:
        kayit = (
            await s.istek(
                "POST", "/api/stok", beklenen=(201,),
                json={
                    "kod": u["kod"], "ad": u["ad"], "birim": u["birim"], "kdv_orani": int(u["kdv_orani"]),
                    "alis_fiyati": str(u["alis_fiyati"]), "satis_fiyati": str(u["satis_fiyati"]),
                    "barkod": s.u.ean13(), "aktif": True,
                },
            )
        ).json()
        f.urun_map[u["kod"]] = kayit
        await s.stok_giris(kayit, Decimal(r.randint(800, 2000)), depo_id=f.depo["id"], aciklama="Açılış stoku")

    m = [await _cari(s, ctx, "musteri", k) for k in ("vkn", "vkn", "tckn", "vkn")]
    t = [await _cari(s, ctx, "tedarikci", "vkn") for _ in range(2)]
    f.musteriler, f.tedarikciler = m, t

    await s.istek(
        "PUT", "/api/efatura/firma-profili", beklenen=(200,),
        json={
            "unvan": bilgi["ad"], "vkn": s.u.vkn(), "vergi_dairesi": f"{m[0]['il']} Vergi Dairesi",
            "adres": s.u.adres(m[0]["il"], m[0]["ilce"]), "il": m[0]["il"], "ilce": m[0]["ilce"],
            "posta_kodu": s.u.posta_kodu(), "ulke": "Türkiye", "email": f.email, "telefon": s.u.telefon(),
        },
    )

    if f.harf == "A":
        f.faturalar["onayli1"] = await s.satis_faturasi(
            m[0],
            [_kalem(f, "SUT-TAM-1L", "2"), _kalem(f, "EKM-SMN-250", "3"),
             _kalem(f, "DTG-TOZ-3KG", "1", iskonto_yuzde="5"), _kalem(f, "CAY-1KG", "1.5")],
            vade_gun=30, tarih=BUGUN - timedelta(days=12),
        )
        f.faturalar["onayli2"] = await s.satis_faturasi(
            m[1], [_kalem(f, "SUT-TAM-1L", "1.333"), _kalem(f, "DTG-TOZ-3KG", "4")],
            vade_gun=15, tarih=BUGUN - timedelta(days=3),
        )
        f.faturalar["taslak"] = await _taslak(f, m[2], [_kalem(f, "CAY-1KG", "2")])
        f.faturalar["alis"] = await s.alis_faturasi(
            t[0], [_kalem(f, "SUT-TAM-1L", "60"), _kalem(f, "EKM-SMN-250", "100")],
            vade_gun=45, tarih=BUGUN - timedelta(days=20),
        )
        f.faturalar["gecikmis"] = await s.satis_faturasi(
            m[0], [_kalem(f, "EKM-SMN-250", "40")], vade_gun=15, tarih=BUGUN - timedelta(days=60),
        )
        ilk_onayli = "onayli1"
    elif f.harf == "B":
        f.faturalar["tevkifatli"] = await s.satis_faturasi(
            m[0],
            [_kalem(f, "KBL-NYM-3X25", "120.5"), _kalem(f, "ALC-125", "12"), _kalem(f, "BNT-10", "3")],
            tevkifat={"kodu": "603", "pay": 5, "payda": 10}, vade_gun=30, tarih=BUGUN - timedelta(days=25),
        )
        f.faturalar["tevkifat7"] = await s.satis_faturasi(
            m[2], [_kalem(f, "KBL-NYM-3X15", "60"), _kalem(f, "KFR-12", "8")],
            tevkifat={"kodu": "603", "pay": 7, "payda": 10}, vade_gun=30, tarih=BUGUN - timedelta(days=9),
        )
        f.faturalar["doviz"] = await s.satis_faturasi(
            m[1], [_kalem(f, "LED-PNL-60", "10"), _kalem(f, "KNL-40X25", "25.75")],
            doviz={"para_birimi": "USD", "kur": "32.4187"}, vade_gun=30, tarih=BUGUN - timedelta(days=7),
        )
        iptal_adayi = await s.satis_faturasi(
            m[2], [_kalem(f, "SGR-OTM-16", "6")], vade_gun=30, tarih=BUGUN - timedelta(days=5),
        )
        f.faturalar["iptal"] = await s.fatura_iptal(iptal_adayi)
        f.faturalar["gecikmis"] = await s.satis_faturasi(
            m[0], [_kalem(f, "KBL-NYM-3X15", "200")], vade_gun=15, tarih=BUGUN - timedelta(days=60),
        )
        f.faturalar["vadesi_gecmis"] = await s.satis_faturasi(
            m[3], [_kalem(f, "KBL-NYM-3X15", "40")], vade_gun=15, tarih=BUGUN - timedelta(days=60),
        )
        f.faturalar["taslak"] = await _taslak(f, m[1], [_kalem(f, "PRZ-TPR-BYZ", "10")])
        f.faturalar["alis"] = await s.alis_faturasi(
            t[0], [_kalem(f, "KBL-NYM-3X25", "500")], vade_gun=60, tarih=BUGUN - timedelta(days=15),
        )
        ilk_onayli = "tevkifatli"
    else:
        f.faturalar["onayli1"] = await s.satis_faturasi(
            m[0], [_kalem(f, "FRN-BSK-01", "2"), _kalem(f, "YAG-5W30-4L", "3"), _kalem(f, "LMP-H7-2", "4")],
            vade_gun=30, tarih=BUGUN - timedelta(days=10),
        )
        f.faturalar["onayli2"] = await s.satis_faturasi(
            m[1], [_kalem(f, "AKU-60AH", "1")], vade_gun=30, tarih=BUGUN - timedelta(days=4),
        )
        f.faturalar["taslak"] = await _taslak(f, m[2], [_kalem(f, "SIL-SUP-2", "2")])
        f.faturalar["alis"] = await s.alis_faturasi(
            t[1], [_kalem(f, "FLT-HAV-01", "20"), _kalem(f, "FRN-BSK-01", "10")],
            vade_gun=30, tarih=BUGUN - timedelta(days=18),
        )
        ilk_onayli = "onayli1"

    if f.harf == "A":
        await s.tahsilat(m[0], "150.00", f.banka, aciklama="EFT ile kısmi tahsilat")
    elif f.harf == "B":
        await s.tahsilat(m[0], "1000.00", f.banka, aciklama="Havale çoklu fatura dağıtımı")
        await s.tahsilat(m[1], "1500.00", f.banka, aciklama="Dövizli faturaya TL tahsilat")
        await s.tahsilat(m[1], "120.00", f.doviz, aciklama="Dövizli hesaba USD tahsilat", kur="32.4187")
    else:
        await s.tahsilat(m[0], "500.00", f.kasa, aciklama="Nakit tahsilat")
    await s.odeme(t[0], "300.00", f.banka, aciklama="Tedarikçi ödemesi")

    vade = BUGUN + timedelta(days=45)
    if f.harf == "A":
        await s.cek_al(m[0], "320.50", BUGUN + timedelta(days=30), "CK-A-0001", banka_adi="İş Bankası", tarih=BUGUN)
        f.ekstra.add("CK-A-0001")
    elif f.harf == "B":
        await s.cek_al(m[0], "2500.00", vade, "CK-B-0001", banka_adi="Ziraat", tarih=BUGUN)
        await s.cek_al(m[0], "800.00", BUGUN + timedelta(days=75), "CK-B-0002", banka_adi="Halkbank", tarih=BUGUN)
        f.ekstra.update({"CK-B-0001", "CK-B-0002"})
    else:
        await s.cek_al(m[0], "1200.00", BUGUN + timedelta(days=20), "CK-C-0001", banka_adi="Halkbank", tarih=BUGUN)
        f.ekstra.add("CK-C-0001")

    satirlar_ekstre = [
        (12, f"EFT GELEN {m[0]['unvan']}", None, Decimal("150.00"), Decimal("12450.00"), f"EFT{f.harf}1001"),
        (5, "POS TAHSİLAT", None, Decimal("845.20"), Decimal("13295.20"), f"POS{f.harf}77"),
        (2, f"KART KOMİSYON {m[1]['unvan']}", Decimal("12.37"), None, Decimal("13282.83"), f"KMS{f.harf}9"),
    ]
    csv_metin = "Tarih;Açıklama;Borç;Alacak;Bakiye;Dekont No\n" + "".join(
        f"{(BUGUN - timedelta(days=g)):%d.%m.%Y};{a};{_tr(b) if b else ''};{_tr(c) if c else ''};{_tr(d)};{e}\n"
        for g, a, b, c, d, e in satirlar_ekstre
    )
    await s.banka_ekstresi_yukle(f.banka, csv_metin)

    if f.harf == "A":
        fis1 = await _perakende(f, [("SUT-TAM-1L", "2"), ("EKM-SMN-250", "3")], "100.00")
        await _perakende(f, [("SUT-TAM-1L", "1")], "200.00")
        await s.istek("POST", f"/api/perakende/fis/{fis1['id']}/iade", beklenen=(200, 201), json={})
    elif f.harf == "C":
        await _perakende(f, [("YAG-5W30-4L", "1"), ("FLT-HAV-01", "1")], "1500.00")
    if f.harf == "B":
        fis_b = await _perakende(f, [("BNT-10", "2")], "200.00")
        await f.s.istek("POST", f"/api/perakende/fis/{fis_b['id']}/iade", beklenen=(200, 201), json={})

    teklif_govde = {
        "A": ("Toptan süt siparişi", "100", "adet", "30.00", 1),
        "B": ("Tesisat montaj işçiliği", "12", "saat", "450.00", 20),
        "C": ("Motor yağı toplu alım", "24", "adet", "850.00", 20),
    }[f.harf]
    await s.istek(
        "POST", "/api/teklif", beklenen=(201,),
        json={
            "cari_id": m[1]["id"], "tarih": BUGUN.isoformat(),
            "gecerlilik_tarihi": (BUGUN + timedelta(days=15)).isoformat(), "para_birimi": "TRY",
            "notlar": "Fiyatlara KDV dahil değildir",
            "satirlar": [{"aciklama": teklif_govde[0], "miktar": teklif_govde[1], "birim": teklif_govde[2],
                          "birim_fiyat": teklif_govde[3], "kdv_orani": teklif_govde[4]}],
        },
    )

    await s.istek(
        "POST", "/api/destek/talepler", beklenen=(201,),
        json={
            "konu": {"A": "Fiş yazıcısı kağıt hatası", "B": "E-fatura XML önizlemesi açılmıyor", "C": "Stok raporu eksik kalem"}[f.harf],
            "kategori": {"A": "diger", "B": "e_belge", "C": "muhasebe"}[f.harf],
            "oncelik": "normal",
            "metin": "Üç gündür aynı hata tekrarlanıyor, lütfen yardımcı olun.",
            "sayfa_yolu": "/faturalar",
        },
    )

    await s.istek(
        "POST", "/api/abonelik/odeme-bildirimi", beklenen=(200, 201),
        json={
            "plan_kodu": "baslangic", "donem": "aylik", "tutar": "1490.00",
            "odeme_tarihi": BUGUN.isoformat(), "gonderen_ad": bilgi["sahip"],
            "dekont_no": f"DKT-{f.harf}-2026-1013", "aciklama": "Aylık abonelik ödemesi",
        },
    )
    f.ekstra.add(f"DKT-{f.harf}-2026-1013")

    await s.istek("PUT", "/api/efatura/entegrator", beklenen=(200,), json={"saglayici": "mock", "ortam": "test", "aktif": True})
    await s.istek("POST", f"/api/efatura/fatura/{f.faturalar[ilk_onayli]['id']}/gonder", beklenen=(200, 201))

    await s.istek(
        "POST", "/api/irsaliye", beklenen=(201,),
        json={
            "tip": "satis", "cari_id": m[0]["id"], "depo_id": f.depo["id"], "tarih": BUGUN.isoformat(),
            "satirlar": [{"urun_id": next(iter(f.urun_map.values()))["id"], "miktar": "4"}],
        },
    )

    eposta = f"muhasebe.{f.slug}@example.com"
    await s.istek("POST", "/api/kullanicilar/davet", beklenen=(201,), json={"email": eposta, "rol": "muhasebe"})
    f.ekstra.add(eposta)

    if f.harf == "B":
        await s.istek(
            "POST", "/api/hatirlatma/tahsilat/gonder/" + m[3]["id"], beklenen=(200, 201, 202), json={"kanal": "eposta"},
        )
        bag = (
            await s.istek("POST", "/api/pazaryeri/baglantilar", beklenen=(201,), json={"pazaryeri": "mock", "ad": "Kuzey Mock Pazar"})
        ).json()
        f.ekstra.add("Kuzey Mock Pazar")
        await s.istek(
            "POST", "/api/pazaryeri/eslemeler", beklenen=(201,),
            json={"pazaryeri": "mock", "urun_id": f.urun_map["KBL-NYM-3X25"]["id"], "stok_kodu": "KBL-NYM-3X25"},
        )
        await s.istek("POST", f"/api/pazaryeri/{bag['id']}/senkron", beklenen=(200, 201, 202))
        await s.istek(
            "POST", "/api/gelen-fatura/onizle", beklenen=(200,),
            files={"dosya": ("tedarikci_temel.xml", YOL_GELEN_XML.read_bytes(), "application/xml")},
        )
        await s.istek("POST", "/api/muhasebe/hesaplar", beklenen=(201, 409), json={"kod": "689.77", "ad": "Kuzey Diğer Olağan Gider", "tip": "gider"})
        f.hesap_kod = "689.77"
        await s.istek("POST", "/api/hatirlatmalar/gizle", beklenen=(200,), json={"anahtar": "b-tahsilat-7731"})
        f.anahtar = "b-tahsilat-7731"
        f.ekstra.update({"Kuzey Mock Pazar", "b-tahsilat-7731"})


async def _tipli_idler(client: AsyncClient, f: Firma) -> dict[str, list[str]]:
    h = f.headers
    sonuc: dict[str, list[str]] = {}
    for tip, yol in TIP_LISTE.items():
        r = await client.get(yol, headers=h)
        veri: Any = r.json() if r.status_code == 200 else []
        if isinstance(veri, dict):
            veri = veri.get("items") or veri.get("kayitlar") or []
        sonuc[tip] = [str(x["id"]) for x in veri if isinstance(x, dict) and "id" in x]
    gonderim: list[str] = []
    for fid in sonuc.get("fatura", []):
        r = await client.get(f"/api/efatura/fatura/{fid}/gonderimler", headers=h)
        if r.status_code == 200:
            gonderim += [str(x["id"]) for x in r.json() if isinstance(x, dict) and "id" in x]
    sonuc["gonderim"] = gonderim
    sonuc["tenant"] = [f.tid]
    stok = (await client.get("/api/stok", headers=h)).json()
    sonuc["barkod"] = [x["barkod"] for x in stok if isinstance(x, dict) and x.get("barkod")]
    sonuc["hesap_kod"] = [f.hesap_kod] if f.hesap_kod else []
    sonuc["anahtar"] = [f.anahtar] if f.anahtar else []
    f.typed = sonuc
    return sonuc


def _izler(f: Firma, ortak: set[str]) -> set[str]:
    izler = {f.ad, f.slug, f.email, FIRMA_BILGI[f.harf]["sahip"], *f.ekstra}
    izler |= {c["unvan"] for c in f.s.cariler}
    izler |= {c["vergi_no"] for c in f.s.cariler if c.get("vergi_no")}
    izler |= {h["iban"] for h in (f.banka, f.kasa, f.doviz) if h and h.get("iban")}
    izler |= {x for tip, xs in f.typed.items() if tip not in UUID_DISI_TIPLER for x in xs} - ortak
    return {i for i in izler if i}


def _yol_tipi(yol: str) -> str | None:
    for kalip, tip in YOL_TIPI:
        if re.match(kalip, yol):
            return tip
    return None


def _alan_tipi(ad: str | None) -> str | None:
    if not ad:
        return None
    for son in ("_ids", "_id"):
        if ad.endswith(son):
            return ALAN_TIPI.get(ad[: -len(son)])
    return None


def _sema_coz(spec: dict, sema: Any) -> Any:
    while isinstance(sema, dict) and "$ref" in sema:
        sema = spec["components"]["schemas"][sema["$ref"].split("/")[-1]]
    return sema


def _uret(spec: dict, sema: Any, hedef: Firma, ad: str | None, enjekte: set[str]) -> Any:
    sema = _sema_coz(spec, sema)
    if not isinstance(sema, dict):
        return None
    for anahtar in ("anyOf", "oneOf"):
        if anahtar in sema:
            secenekler = [x for x in sema[anahtar] if x.get("type") != "null"] or sema[anahtar]
            return _uret(spec, secenekler[0], hedef, ad, enjekte)
    if "enum" in sema:
        return sema["enum"][0]
    tip = sema.get("type")
    if tip == "object" or "properties" in sema:
        gerekli = set(sema.get("required", []))
        cikti: dict[str, Any] = {}
        for k, v in sema.get("properties", {}).items():
            ilgili = _alan_tipi(k)
            if k in gerekli or (ilgili is not None and hedef.typed.get(ilgili)):
                cikti[k] = _uret(spec, v, hedef, k, enjekte)
        return cikti
    if tip == "array":
        if sema.get("maxItems") == 0:
            return []
        oge = _uret(spec, sema.get("items", {}), hedef, ad, enjekte)
        return [oge] * max(1, min(sema.get("minItems", 1), 2))
    if tip == "string" or (tip is None and "format" in sema):
        ilgili = _alan_tipi(ad)
        if ilgili is not None and hedef.typed.get(ilgili):
            kimlik = hedef.typed[ilgili][0]
            enjekte.add(kimlik)
            return kimlik
        fmt = sema.get("format")
        if fmt == "uuid":
            return str(uuid.uuid4())
        if fmt == "date":
            return BUGUN.isoformat()
        if fmt == "date-time":
            return datetime.now(timezone.utc).isoformat()
        if fmt == "email":
            return "ornek@example.com"
        return "x" * max(1, sema.get("minLength", 1))
    if tip in ("integer", "number"):
        return 1
    if tip == "boolean":
        return False
    return None


def _govde(spec: dict, op: dict, hedef: Firma) -> tuple[Any, set[str]]:
    rb = op.get("requestBody")
    if not rb:
        return None, set()
    icerik = rb.get("content", {})
    if "application/json" not in icerik:
        return None, set()
    enjekte: set[str] = set()
    govde = _uret(spec, icerik["application/json"].get("schema", {}), hedef, None, enjekte)
    return govde, enjekte


def _multipart(op: dict) -> bool:
    return "multipart/form-data" in op.get("requestBody", {}).get("content", {})


async def _istek_at(client: AsyncClient, metod: str, url: str, headers: dict, op: dict, govde: Any) -> Response:
    if _multipart(op):
        return await client.request(metod, url, headers=headers, files={"dosya": ("ekstre.csv", ORNEK_EKSTRE, "text/csv")})
    if govde is None:
        return await client.request(metod, url, headers=headers)
    return await client.request(metod, url, headers=headers, json=govde)


def _zip_metni(veri: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(veri)) as zf:
            parcalar = []
            for ad in zf.namelist():
                ham = zf.read(ad)
                parcalar.append(_zip_metni(ham) if ham[:2] == b"PK" else ham.decode("utf-8", "ignore"))
            return "\n".join(parcalar)
    except zipfile.BadZipFile:
        return veri.decode("utf-8", "ignore")


def _denetim_sizan(sizan: set[str], muaf: frozenset[str]) -> set[str]:
    return {x for x in sizan if not UUID_RE.fullmatch(x) and x not in muaf}


def _uye_metinleri(ad: str, ham: bytes) -> dict[str, str]:
    if ham[:2] != b"PK":
        return {ad: ham.decode("utf-8", "ignore")}
    if ad.endswith(".xlsx"):
        kitap = openpyxl.load_workbook(io.BytesIO(ham), read_only=True, data_only=True)
        cikti = {}
        for sayfa in kitap.worksheets:
            satirlar = [" ".join("" if h is None else str(h) for h in satir) for satir in sayfa.iter_rows(values_only=True)]
            cikti[f"{ad}!{sayfa.title}"] = "\n".join(satirlar)
        kitap.close()
        return cikti
    return {ad: _zip_metni(ham)}


def _govde_metni(r: Response) -> str:
    if r.content[:2] == b"PK":
        return _zip_metni(r.content)
    return r.text


def _sizinti(metin: str, izler: set[str], temiz: set[str]) -> set[str]:
    for t in temiz:
        if t:
            metin = metin.replace(t, "")
    bulunan = set()
    for iz in izler:
        if not iz:
            continue
        if iz in metin or json.dumps(iz, ensure_ascii=False)[1:-1] in metin or json.dumps(iz)[1:-1] in metin:
            bulunan.add(iz)
    return bulunan


def _toplu_etkisiz(r: Response) -> bool:
    try:
        veri = r.json()
    except ValueError:
        return False
    if isinstance(veri, list):
        return all(isinstance(x, dict) and x.get("basarili") is False for x in veri)
    if isinstance(veri, dict):
        return veri.get("onaylanan") == 0 and not veri.get("sonuclar")
    return False


def _kabul(metod: str, yol: str, r: Response, beklenen: set[int]) -> bool:
    kod = r.status_code
    if kod in beklenen:
        return True
    if kod == 401 and yol.startswith("/api/musavir/"):
        return True
    if metod == "DELETE" and kod == 204 and yol.startswith("/api/hatirlatmalar/tercih/"):
        return True
    if "/toplu" in yol and 200 <= kod < 300:
        return _toplu_etkisiz(r)
    return False


def _param_ops(spec: dict):
    for yol, ops in spec["paths"].items():
        if not yol.startswith("/api/") or yol.startswith(MUAF_ONEKLER):
            continue
        for m, op in ops.items():
            metod = m.upper()
            if metod in ("GET", *YAZMA_METODLARI):
                yield yol, metod, op


async def _param_sweep(
    client: AsyncClient, spec: dict, hedef: Firma, headers: dict, beklenen: set[int], izler: set[str],
) -> tuple[list[str], list[str], dict[str, int], int]:
    bulgu: list[str] = []
    esle: list[str] = []
    durum: dict[str, int] = {}
    sayi = 0
    for yol, metod, op in _param_ops(spec):
        if "{" not in yol:
            continue
        ad = re.findall(r"\{([^}]+)\}", yol)
        tip = _yol_tipi(yol)
        if tip is None:
            esle.append(f"{metod} {yol} -> tür/enum parametresi, kayıt id'si değil")
            continue
        kimlikler = hedef.typed.get(tip, [])[:MAKS_KIMLIK]
        if not kimlikler:
            esle.append(f"{metod} {yol} -> {hedef.harf} firmasında '{tip}' kaydı yok")
            continue
        for kid in kimlikler:
            url = yol.replace("{" + ad[0] + "}", kid)
            govde, enjekte = _govde(spec, op, hedef)
            r = await _istek_at(client, metod, url, headers, op, govde)
            sayi += 1
            durum[str(r.status_code)] = durum.get(str(r.status_code), 0) + 1
            sizan = _sizinti(_govde_metni(r), izler, enjekte | {kid})
            if not _kabul(metod, yol, r, beklenen) or sizan:
                bulgu.append(
                    f"{metod} {yol} [{kid}] -> {r.status_code}"
                    + (f" sızan={sorted(sizan)[:3]}" if sizan else "")
                    + f" gövde={r.text[:160]!r}"
                )
    return bulgu, esle, durum, sayi


async def _yazma_enjeksiyon(
    client: AsyncClient, spec: dict, hedef: Firma, headers: dict, izler: set[str],
) -> tuple[list[str], dict[str, int], int]:
    bulgu: list[str] = []
    durum: dict[str, int] = {}
    sayi = 0
    for yol, ops in spec["paths"].items():
        if "{" in yol or not yol.startswith("/api/") or yol.startswith(MUAF_ONEKLER):
            continue
        for m, op in ops.items():
            metod = m.upper()
            if metod not in ("POST", "PUT", "PATCH"):
                continue
            govde, enjekte = _govde(spec, op, hedef)
            if not enjekte:
                continue
            r = await _istek_at(client, metod, yol, headers, op, govde)
            sayi += 1
            durum[str(r.status_code)] = durum.get(str(r.status_code), 0) + 1
            sizan = _sizinti(_govde_metni(r), izler, enjekte)
            if not _kabul(metod, yol, r, REDDEDILME) or sizan:
                bulgu.append(
                    f"{metod} {yol} gövdede B id'leri={sorted(enjekte)[:3]} -> {r.status_code}"
                    + (f" sızan={sorted(sizan)[:3]}" if sizan else "")
                    + f" gövde={r.text[:160]!r}"
                )
    return bulgu, durum, sayi


async def _liste_tara(
    client: AsyncClient, spec: dict, headers: dict, izler: set[str], muaf: frozenset[str] = frozenset(),
) -> tuple[list[str], dict[str, int], int]:
    bulgu: list[str] = []
    durum: dict[str, int] = {}
    sayi = 0
    for yol, ops in spec["paths"].items():
        if "{" in yol or not yol.startswith("/api/") or yol.startswith(MUAF_ONEKLER + ("/api/disa-aktar/",)):
            continue
        if "get" not in ops:
            continue
        r = await client.get(yol, headers=headers)
        sayi += 1
        durum[str(r.status_code)] = durum.get(str(r.status_code), 0) + 1
        sizan = _sizinti(_govde_metni(r), izler, set())
        if "denetim" in yol:
            sizan = _denetim_sizan(sizan, muaf)
        havale_yapilandirilmamis = yol == "/api/abonelik/odeme-bilgisi" and r.status_code == 503
        if (r.status_code >= 500 and not havale_yapilandirilmamis) or sizan:
            bulgu.append(f"GET {yol} -> {r.status_code}" + (f" sızan={sorted(sizan)[:3]}" if sizan else ""))
    return bulgu, durum, sayi


async def _anlik(client: AsyncClient, f: Firma) -> dict[str, list[str]]:
    return {k: sorted(v) for k, v in (await _tipli_idler(client, f)).items()}


@pytest_asyncio.fixture(scope="module")
async def ortam(client: AsyncClient) -> dict:
    m = await _musavir_ac(client)
    firmalar: dict[str, Firma] = {}
    for i, harf in enumerate("ABC"):
        t = await _firma_ac(client, harf, TOHUM + i)
        firmalar[harf] = Firma(harf=harf, t=t, s=Senaryo(client, t, TOHUM + i), tohum=TOHUM + i)
    ctx: dict[str, Any] = {"unvanlar": set(), "vkn": set()}
    for f in firmalar.values():
        await _tohumla(client, f, ctx)
    await _connect(client, firmalar["A"].t, m)
    await _connect(client, firmalar["B"].t, m)
    for f in firmalar.values():
        await _tipli_idler(client, f)
    ortak_bc = set(x for xs in firmalar["B"].typed.values() for x in xs) & set(
        x for xs in firmalar["C"].typed.values() for x in xs
    )
    for f in firmalar.values():
        f.izler = _izler(f, ortak_bc)
    spec = (await client.get("/openapi.json")).json()
    return {"M": m, "F": firmalar, "spec": spec}


async def test_kontrol_tarayici_sizintiyi_ve_kabulu_dogru_ayirir(ortam: dict) -> None:
    B = ortam["F"]["B"]
    assert _sizinti(f"gövde {B.ad} sonu", B.izler, set()) == {B.ad}
    kimlik = B.typed["cari"][0]
    assert kimlik in _sizinti(f'{{"id": "{kimlik}"}}', B.izler, set())
    assert _sizinti(f'{{"id": "{kimlik}"}}', B.izler, {kimlik}) == set()
    assert _kabul("GET", "/api/cari/x", Response(404), BEKLENEN_OKUMA)
    assert not _kabul("GET", "/api/cari/x", Response(200, json=[{"id": "1"}]), BEKLENEN_OKUMA)
    assert not _kabul("DELETE", "/api/cari/x", Response(204), BEKLENEN_OKUMA)
    assert _kabul("DELETE", "/api/hatirlatmalar/tercih/a", Response(204), BEKLENEN_OKUMA)
    assert _kabul("POST", "/api/musavir/firmalar/x/token", Response(401), BEKLENEN_OKUMA)
    assert _kabul("POST", "/api/banka/satirlar/toplu-onayla", Response(200, json={"onaylanan": 0, "sonuclar": []}), BEKLENEN_OKUMA)
    assert not _kabul("POST", "/api/banka/satirlar/toplu-onayla", Response(200, json={"onaylanan": 2, "sonuclar": [{}]}), BEKLENEN_OKUMA)


async def test_kontrol_b_kendi_kayit_idlerine_erisir(ortam: dict, client: AsyncClient) -> None:
    B = ortam["F"]["B"]
    for tip, yol in (
        ("cari", "/api/cari/{}"),
        ("fatura", "/api/fatura/{}"),
        ("kasa_hesap", "/api/kasa/hesaplar/{}"),
        ("cek", "/api/cek/{}"),
        ("urun", "/api/stok/{}"),
        ("depo", "/api/stok/depolar/{}"),
        ("irsaliye", "/api/irsaliye/{}"),
        ("teklif", "/api/teklif/{}"),
        ("perakende_fis", "/api/perakende/fis/{}"),
        ("talep", "/api/destek/talepler/{}"),
    ):
        kimlik = B.typed.get(tip, [])
        assert kimlik, f"[tohum={B.tohum}] B'de '{tip}' kaydı yok, tarama anlamsız"
        r = await client.get(yol.format(kimlik[0]), headers=B.headers)
        assert r.status_code == 200, f"[tohum={B.tohum}] B kendi '{tip}' kaydına erişemedi: {r.status_code} {r.text[:120]}"
    await assert_tutarli(B.s)


async def test_a_kullanicisi_b_kayit_idleriyle_erisemez(ortam: dict, client: AsyncClient) -> None:
    A, B = ortam["F"]["A"], ortam["F"]["B"]
    onceki = await _anlik(client, B)
    bulgu, esle, durum, sayi = await _param_sweep(client, ortam["spec"], B, A.headers, BEKLENEN_OKUMA, B.izler)
    sonra = await _anlik(client, B)
    assert not bulgu, _mesaj(B, "A kullanıcısı B id'siyle erişti", bulgu)
    assert sonra == onceki, f"[tohum={B.tohum}] tarama sonrası B verisi değişti"
    await assert_tutarli(ortam["F"]["B"].s)

async def test_b_kaydi_govdede_referans_verilince_reddedilir(ortam: dict, client: AsyncClient) -> None:
    A, B = ortam["F"]["A"], ortam["F"]["B"]
    bulgu, durum, sayi = await _yazma_enjeksiyon(client, ortam["spec"], B, A.headers, B.izler)
    assert sayi > 0
    assert not bulgu, _mesaj(B, "gövdede B id'si kabul edildi", bulgu)
    await assert_tutarli(ortam["F"]["B"].s)

async def test_a_kullanicisi_liste_uclarinda_b_ve_c_verisi_gormez(ortam: dict, client: AsyncClient) -> None:
    A, B, C = ortam["F"]["A"], ortam["F"]["B"], ortam["F"]["C"]
    bulgu, durum, sayi = await _liste_tara(client, ortam["spec"], A.headers, B.izler | C.izler, frozenset({B.anahtar}))
    assert sayi > 10
    assert not bulgu, _mesaj(A, "A listesinde B/C verisi", bulgu)
    await assert_tutarli(ortam["F"]["A"].s)

async def test_sorgu_parametreleriyle_b_kaydi_sizmaz(ortam: dict, client: AsyncClient) -> None:
    A, B = ortam["F"]["A"], ortam["F"]["B"]
    spec = ortam["spec"]
    degerler = {"tckn": B.musteriler[2]["vergi_no"], "email": B.musteriler[0]["email"], "q": B.musteriler[0]["unvan"]}
    bulgu: list[str] = []
    durum: dict[str, int] = {}
    esle: list[str] = []
    sayi = 0
    for yol, ops in spec["paths"].items():
        if "{" in yol or not yol.startswith("/api/") or yol.startswith(MUAF_ONEKLER):
            continue
        op = ops.get("get")
        if not op:
            continue
        for prm in op.get("parameters", []):
            if prm.get("in") != "query":
                continue
            ad = prm["name"]
            if ad.endswith("_id"):
                tip = _alan_tipi(ad)
                if tip is None:
                    continue
                if not B.typed.get(tip):
                    esle.append(f"GET {yol}?{ad} -> B'de '{tip}' kaydı yok")
                    continue
                deger = B.typed[tip][0]
            elif ad in degerler:
                deger = degerler[ad]
            else:
                continue
            r = await client.get(yol, params={ad: deger}, headers=A.headers)
            sayi += 1
            durum[str(r.status_code)] = durum.get(str(r.status_code), 0) + 1
            sizan = _sizinti(_govde_metni(r), B.izler, {deger})
            if "denetim" in yol:
                sizan = _denetim_sizan(sizan, frozenset({B.anahtar}))
            dolu = False
            try:
                veri = r.json()
                dolu = isinstance(veri, list) and len(veri) > 0
            except ValueError:
                pass
            if sizan or r.status_code >= 500 or dolu:
                bulgu.append(
                    f"GET {yol}?{ad}=<B> -> {r.status_code}"
                    + (f" sızan={sorted(sizan)[:3]}" if sizan else "")
                    + (" liste dolu" if dolu else "")
                )
    assert sayi > 5
    assert not bulgu, _mesaj(B, "sorgu parametresiyle B kaydı döndü", bulgu)
    await assert_tutarli(ortam["F"]["B"].s)

async def test_musavir_firma_tokeni_yalniz_bagli_firmayi_okur(ortam: dict, client: AsyncClient) -> None:
    M, A, B, C = ortam["M"], ortam["F"]["A"], ortam["F"]["B"], ortam["F"]["C"]
    spec = ortam["spec"]
    tA = await _tenant_token(client, M, A.t)
    tB = await _tenant_token(client, M, B.t)
    for tip in ("cari", "fatura", "kasa_hesap", "cek", "urun", "depo"):
        goren_a = {str(x["id"]) for x in (await client.get(TIP_LISTE[tip], headers=tA)).json()}
        goren_b = {str(x["id"]) for x in (await client.get(TIP_LISTE[tip], headers=tB)).json()}
        assert goren_a == set(A.typed[tip]), f"[tohum={A.tohum}] musavir A token '{tip}' kümesi firma listesiyle uyuşmuyor"
        assert goren_b == set(B.typed[tip]), f"[tohum={B.tohum}] musavir B token '{tip}' kümesi firma listesiyle uyuşmuyor"
    firmalar = (await client.get("/api/musavir/firmalar", headers=M["headers"])).json()
    assert sorted(x["slug"] for x in firmalar) == sorted([A.slug, B.slug]), (
        f"[tohum={TOHUM}] müşavir firma listesi beklenen ile uyuşmadı: {firmalar}"
    )
    ozet = await client.get("/api/musavir/ozet", headers=M["headers"])
    assert ozet.status_code == 200, ozet.text
    sizan_ozet = _sizinti(ozet.text, C.izler, set())
    assert not sizan_ozet, f"[tohum={C.tohum}] müşavir özetinde C verisi: {sorted(sizan_ozet)[:3]}"
    for ad, h, yasak in (
        ("A token", tA, B.izler | C.izler),
        ("B token", tB, A.izler | C.izler),
        ("musavir kimligi", M["headers"], C.izler),
    ):
        bulgu, _, _ = await _liste_tara(client, spec, h, yasak, frozenset({B.anahtar}))
        assert not bulgu, _mesaj(C, f"{ad} listesinde yasak veri", bulgu)
    await assert_tutarli(ortam["F"]["A"].s)
    await assert_tutarli(ortam["F"]["B"].s)

async def test_musavir_firma_tokeni_capraz_firma_idleriyle_erisemez(ortam: dict, client: AsyncClient) -> None:
    M, A, B = ortam["M"], ortam["F"]["A"], ortam["F"]["B"]
    tA = await _tenant_token(client, M, A.t)
    bulgu, esle, durum, sayi = await _param_sweep(client, ortam["spec"], B, tA, BEKLENEN_OKUMA, B.izler)
    assert not bulgu, _mesaj(B, "musavir A tokeni B id'siyle erişti", bulgu)
    await assert_tutarli(ortam["F"]["B"].s)

async def test_musavir_c_firmasi_icin_token_alamaz(ortam: dict, client: AsyncClient) -> None:
    M, C = ortam["M"], ortam["F"]["C"]
    r = await client.post(f"/api/musavir/firmalar/{C.tid}/token", headers=M["headers"])
    assert r.status_code == 403, f"[tohum={C.tohum}] bağlı olmayan C için token verildi: {r.status_code} {r.text}"
    await assert_tutarli(ortam["F"]["C"].s)

async def test_firma_tokeni_yazma_uclarini_reddeder(ortam: dict, client: AsyncClient) -> None:
    M, A = ortam["M"], ortam["F"]["A"]
    spec = ortam["spec"]
    tA = await _tenant_token(client, M, A.t)
    bulgu: list[str] = []
    sayi = 0
    for yol, metod, op in _param_ops(spec):
        if metod not in YAZMA_METODLARI:
            continue
        url = yol
        if "{" in yol:
            ad = re.findall(r"\{([^}]+)\}", yol)[0]
            tip = _yol_tipi(yol)
            kimlik = (A.typed.get(tip) or [str(uuid.uuid4())])[0] if tip else str(uuid.uuid4())
            url = yol.replace("{" + ad + "}", kimlik)
        govde, _ = _govde(spec, op, A)
        beklenen = {401, 403} if yol.startswith("/api/musavir/") else BEKLENEN_FIRMA_YAZMA
        r = await _istek_at(client, metod, url, tA, op, govde)
        sayi += 1
        if r.status_code not in beklenen:
            bulgu.append(f"{metod} {yol} -> {r.status_code} gövde={r.text[:120]!r}")
    assert sayi > 30
    assert not bulgu, _mesaj(A, "firma tokeni yazma ucunu kabul etti", bulgu)
    await assert_tutarli(ortam["F"]["A"].s)

async def test_disa_aktar_yalniz_kendi_firmasini_icerir(ortam: dict, client: AsyncClient) -> None:
    A, B, C = ortam["F"]["A"], ortam["F"]["B"], ortam["F"]["C"]
    r = await client.get("/api/disa-aktar/tam", headers=A.headers)
    assert r.status_code == 200, f"[tohum={A.tohum}] dışa aktarma {r.status_code}: {r.text[:200]}"
    assert r.content[:2] == b"PK", f"[tohum={A.tohum}] dışa aktarma ZIP değil"
    bulgu: list[str] = []
    muaf = frozenset({B.anahtar})
    with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
        for ad in zf.namelist():
            for uye, metin_uye in _uye_metinleri(ad, zf.read(ad)).items():
                sizan_uye = _sizinti(metin_uye, B.izler | C.izler, set())
                if "denetim" in uye.lower():
                    sizan_uye = _denetim_sizan(sizan_uye, muaf)
                if sizan_uye:
                    bulgu.append(f"{uye}: {sorted(sizan_uye)[:3]}")
    assert not bulgu, _mesaj(A, "dışa aktarma ZIP'inde B/C verisi (üye bazlı)", bulgu)
    metin = _govde_metni(r)
    a_unvanlar = [c["unvan"] for c in A.s.cariler]
    assert all(u in metin for u in a_unvanlar), f"[tohum={A.tohum}] ZIP içinde A cari unvanları eksik"
    with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
        cari_csv = [n for n in zf.namelist() if n.endswith(".csv") and "cari" in n and "hareket" not in n]
        assert len(cari_csv) == 1, f"[tohum={A.tohum}] cari CSV dosyası bulunamadı: {zf.namelist()}"
        satirlar = list(csv.reader(io.StringIO(zf.read(cari_csv[0]).decode("utf-8-sig"))))
    assert len(satirlar) - 1 == len(A.typed["cari"]), (
        f"[tohum={A.tohum}] ZIP cari satır sayısı {len(satirlar) - 1}, A'nın cari sayısı {len(A.typed['cari'])}"
    )
    await assert_tutarli(ortam["F"]["A"].s)

async def test_her_firma_muhasebe_degismezleri_saglanir(ortam: dict) -> None:
    for harf in "ABC":
        await assert_tutarli(ortam["F"][harf].s)
