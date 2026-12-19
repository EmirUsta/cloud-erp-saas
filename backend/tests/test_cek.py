from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from tests.test_muhasebe_cekirdek import _connect, _tenant_id, _tenant_token, make_musavir


async def _cari(client: AsyncClient, t: dict, tip: str = "musteri", unvan: str = "Acme") -> str:
    r = await client.post("/api/cari", json={"unvan": unvan, "vergi_no": None, "tip": tip}, headers=t["headers"])
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _hesap(client: AsyncClient, t: dict, tip: str = "kasa", ad: str = "Ana Kasa") -> str:
    r = await client.post("/api/kasa/hesaplar", json={"ad": ad, "tip": tip}, headers=t["headers"])
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _cek(
    client: AsyncClient,
    t: dict,
    tur: str,
    cari_id: str,
    no: str,
    tutar: str = "1000",
    banka_adi: str | None = "Akbank",
    vade: str = "2030-12-31",
    expect: int = 201,
) -> dict:
    body = {"tur": tur, "no": no, "banka_adi": banka_adi, "vade": vade, "tutar": tutar, "cari_id": cari_id}
    r = await client.post("/api/cek", json=body, headers=t["headers"])
    assert r.status_code == expect, r.text
    return r.json()


async def _islem(client: AsyncClient, t: dict, cek_id: str, islem: str, body: dict | None = None, expect: int = 200) -> dict:
    r = await client.post(f"/api/cek/{cek_id}/{islem}", json=body or {}, headers=t["headers"])
    assert r.status_code == expect, r.text
    return r.json()


async def _cari_bakiye(client: AsyncClient, t: dict, cari_id: str) -> Decimal:
    r = await client.get(f"/api/cari-hareket/bakiye/{cari_id}", headers=t["headers"])
    assert r.status_code == 200, r.text
    return Decimal(r.json()["bakiye"])


async def _hesap_bakiye(client: AsyncClient, t: dict, hesap_id: str) -> Decimal:
    r = await client.get(f"/api/kasa/hesaplar/{hesap_id}/bakiye", headers=t["headers"])
    assert r.status_code == 200, r.text
    return Decimal(r.json()["bakiye"])


async def _cari_tipler(client: AsyncClient, t: dict, cari_id: str) -> list[tuple[str, str]]:
    r = await client.get("/api/cari-hareket", params={"cari_id": cari_id}, headers=t["headers"])
    assert r.status_code == 200, r.text
    return sorted((x["tip"], x["kaynak_tip"]) for x in r.json())


async def _muhasebe_kur(client: AsyncClient, t: dict) -> None:
    r = await client.post("/api/muhasebe/baslat", headers=t["headers"])
    assert r.status_code == 200, r.text


async def _fisler(client: AsyncClient, t: dict) -> list[dict]:
    r = await client.get("/api/muhasebe/fisler", params={"limit": 500}, headers=t["headers"])
    assert r.status_code == 200, r.text
    return r.json()


def _net(fisler: list[dict], kod: str) -> Decimal:
    total = Decimal("0")
    for fis in fisler:
        for k in fis["kalemler"]:
            if k["hesap_kod"] == kod:
                total += Decimal(k["borc"]) - Decimal(k["alacak"])
    return total


def _dengeli(fisler: list[dict]) -> bool:
    for fis in fisler:
        borc = sum(Decimal(k["borc"]) for k in fis["kalemler"])
        alacak = sum(Decimal(k["alacak"]) for k in fis["kalemler"])
        if borc != alacak:
            return False
    return True


async def test_alinan_cek_girisi_cari_bakiyesini_dusurur(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("cek")
    cari = await _cari(client, t)
    assert await _cari_bakiye(client, t, cari) == Decimal("0")
    c = await _cek(client, t, "alinan_cek", cari, "A-1")
    assert c["durum"] == "portfoy"
    assert [h["yeni_durum"] for h in c["hareketler"]] == ["portfoy"]
    assert c["hareketler"][0]["eski_durum"] is None
    assert await _cari_bakiye(client, t, cari) == Decimal("-1000")
    assert await _cari_tipler(client, t, cari) == [("alacak", "cek_giris")]


async def test_tahsil_kasa_bakiyesini_artirir_cari_degistirmez(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("cek")
    cari = await _cari(client, t)
    hesap = await _hesap(client, t)
    c = await _cek(client, t, "alinan_cek", cari, "A-2")
    cari_once = await _cari_bakiye(client, t, cari)
    tipler_once = await _cari_tipler(client, t, cari)
    r = await _islem(client, t, c["id"], "tahsil", {"hesap_id": hesap, "tarih": "2026-06-01"})
    assert r["durum"] == "tahsil_edildi"
    assert [h["yeni_durum"] for h in r["hareketler"]] == ["portfoy", "tahsil_edildi"]
    assert r["hareketler"][1]["kasa_hareket_id"] is not None
    assert await _hesap_bakiye(client, t, hesap) == Decimal("1000")
    assert await _cari_bakiye(client, t, cari) == cari_once
    assert await _cari_tipler(client, t, cari) == tipler_once
    await _islem(client, t, c["id"], "tahsil", {"hesap_id": hesap}, expect=409)


async def test_ciro_tedarikci_bakiyesini_odeme_ile_ayni_yonde_degistirir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("cek")
    tedarikci = await _cari(client, t, tip="tedarikci", unvan="Tedarikci A")
    musteri = await _cari(client, t, unvan="Musteri M")
    hesap = await _hesap(client, t)
    before = await _cari_bakiye(client, t, tedarikci)
    r = await client.post(
        "/api/kasa/odeme",
        json={"hesap_id": hesap, "cari_id": tedarikci, "tutar": "300"},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    after_odeme = await _cari_bakiye(client, t, tedarikci)
    odeme_etkisi = after_odeme - before
    assert odeme_etkisi == Decimal("300")
    c = await _cek(client, t, "alinan_cek", musteri, "C-1", tutar="300")
    r = await _islem(client, t, c["id"], "ciro", {"cari_id": tedarikci})
    assert r["durum"] == "ciro_edildi"
    assert r["hareketler"][-1]["ilgili_cari_id"] == tedarikci
    after_ciro = await _cari_bakiye(client, t, tedarikci)
    assert after_ciro - after_odeme == odeme_etkisi
    assert await _cari_tipler(client, t, tedarikci) == [("borc", "cek_ciro"), ("borc", "odeme")]
    assert await _cari_bakiye(client, t, musteri) == Decimal("-300")
    await _islem(client, t, c["id"], "karsiliksiz", expect=409)
    await _islem(client, t, c["id"], "iptal", expect=409)


async def test_karsiliksiz_alacagi_geri_acar(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("cek")
    cari = await _cari(client, t)
    c = await _cek(client, t, "alinan_cek", cari, "K-1")
    assert await _cari_bakiye(client, t, cari) == Decimal("-1000")
    r = await _islem(client, t, c["id"], "karsiliksiz", {})
    assert r["durum"] == "karsiliksiz"
    assert await _cari_bakiye(client, t, cari) == Decimal("0")
    assert await _cari_tipler(client, t, cari) == [("alacak", "cek_giris"), ("borc", "cek_karsiliksiz")]
    await _islem(client, t, c["id"], "tahsil", {"hesap_id": await _hesap(client, t)}, expect=409)


async def test_karsiliksiz_tahsilde_durumundan_da_yapilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("cek")
    cari = await _cari(client, t)
    c = await _cek(client, t, "alacak_senedi", cari, "S-9")
    r = await _islem(client, t, c["id"], "karsiliksiz", {"tarih": "2026-07-01"})
    assert r["durum"] == "karsiliksiz"


async def test_verilen_cek_ve_odeme_akisi(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("cek")
    tedarikci = await _cari(client, t, tip="tedarikci", unvan="Tedarikci V")
    hesap = await _hesap(client, t, tip="banka", ad="Ana Banka")
    c = await _cek(client, t, "verilen_cek", tedarikci, "V-1", tutar="500")
    assert c["durum"] == "portfoy"
    assert await _cari_bakiye(client, t, tedarikci) == Decimal("500")
    assert await _cari_tipler(client, t, tedarikci) == [("borc", "cek_giris")]
    r = await _islem(client, t, c["id"], "ode", {"hesap_id": hesap, "tarih": "2026-08-15"})
    assert r["durum"] == "odendi"
    assert await _hesap_bakiye(client, t, hesap) == Decimal("-500")
    assert await _cari_bakiye(client, t, tedarikci) == Decimal("500")
    await _islem(client, t, c["id"], "ode", {"hesap_id": hesap}, expect=409)
    await _islem(client, t, c["id"], "karsiliksiz", {}, expect=409)


async def test_borc_senedi_ciro_ve_karsiliksiz_yasak(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("cek")
    tedarikci = await _cari(client, t, tip="tedarikci", unvan="Tedarikci B")
    hesap = await _hesap(client, t)
    c = await _cek(client, t, "borc_senedi", tedarikci, "BS-1", tutar="250")
    await _islem(client, t, c["id"], "ciro", {"cari_id": tedarikci}, expect=409)
    await _islem(client, t, c["id"], "tahsil", {"hesap_id": hesap}, expect=409)
    r = await _islem(client, t, c["id"], "ode", {"hesap_id": hesap})
    assert r["durum"] == "odendi"
    assert await _hesap_bakiye(client, t, hesap) == Decimal("-250")


async def test_iptal_girisin_ters_cari_hareketini_yazar(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("cek")
    musteri = await _cari(client, t)
    tedarikci = await _cari(client, t, tip="tedarikci", unvan="Tedarikci I")
    c = await _cek(client, t, "alinan_cek", musteri, "I-1")
    r = await _islem(client, t, c["id"], "iptal", {})
    assert r["durum"] == "iptal"
    assert await _cari_bakiye(client, t, musteri) == Decimal("0")
    assert await _cari_tipler(client, t, musteri) == [("alacak", "cek_giris"), ("borc", "cek_iptal")]
    await _islem(client, t, c["id"], "iptal", {}, expect=409)
    v = await _cek(client, t, "verilen_cek", tedarikci, "I-2", tutar="700")
    await _islem(client, t, v["id"], "iptal", {})
    assert await _cari_bakiye(client, t, tedarikci) == Decimal("0")
    assert await _cari_tipler(client, t, tedarikci) == [("alacak", "cek_iptal"), ("borc", "cek_giris")]


async def test_iptal_tahsil_sonrasi_409(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("cek")
    musteri = await _cari(client, t)
    hesap = await _hesap(client, t)
    c = await _cek(client, t, "alinan_cek", musteri, "I-3")
    await _islem(client, t, c["id"], "tahsil", {"hesap_id": hesap})
    await _islem(client, t, c["id"], "iptal", {}, expect=409)


async def test_gecersiz_gecisler_409(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("cek")
    musteri = await _cari(client, t)
    tedarikci = await _cari(client, t, tip="tedarikci", unvan="Tedarikci G")
    hesap = await _hesap(client, t)
    c = await _cek(client, t, "alinan_cek", musteri, "G-1")
    await _islem(client, t, c["id"], "tahsil", {"hesap_id": hesap})
    await _islem(client, t, c["id"], "ciro", {"cari_id": tedarikci}, expect=409)
    await _islem(client, t, c["id"], "karsiliksiz", {}, expect=409)
    await _islem(client, t, c["id"], "ode", {"hesap_id": hesap}, expect=409)
    v = await _cek(client, t, "verilen_cek", tedarikci, "G-2")
    await _islem(client, t, v["id"], "tahsil", {"hesap_id": hesap}, expect=409)
    await _islem(client, t, v["id"], "ciro", {"cari_id": tedarikci}, expect=409)


async def test_bilinmeyen_cek_ve_cari_404(client: AsyncClient, make_tenant) -> None:
    import uuid

    t = await make_tenant("cek")
    musteri = await _cari(client, t)
    await _islem(client, t, str(uuid.uuid4()), "karsiliksiz", {}, expect=404)
    await _cek(client, t, "alinan_cek", str(uuid.uuid4()), "N-1", expect=404)
    c = await _cek(client, t, "alinan_cek", musteri, "N-2")
    await _islem(client, t, c["id"], "ciro", {"cari_id": str(uuid.uuid4())}, expect=404)


async def test_ayni_cek_no_409(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("cek")
    cari = await _cari(client, t)
    await _cek(client, t, "alinan_cek", cari, "D-1", banka_adi="Ziraat")
    await _cek(client, t, "alinan_cek", cari, "D-1", banka_adi="Ziraat", expect=409)
    await _cek(client, t, "alinan_cek", cari, "D-2", banka_adi=None)
    await _cek(client, t, "alinan_cek", cari, "D-2", banka_adi=None, expect=409)
    await _cek(client, t, "alinan_cek", cari, "D-1", banka_adi="Yapi Kredi")
    await _cek(client, t, "verilen_cek", cari, "D-1", banka_adi="Ziraat")


async def test_gecersiz_tutar_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("cek")
    cari = await _cari(client, t)
    await _cek(client, t, "alinan_cek", cari, "T-1", tutar="0", expect=422)
    await _cek(client, t, "alinan_cek", cari, "T-2", tutar="-5", expect=422)
    await _cek(client, t, "alinan_cek", cari, "T-3", tutar="1.12345", expect=422)


async def test_liste_ve_filtreler(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("cek")
    cari = await _cari(client, t)
    hesap = await _hesap(client, t)
    a = await _cek(client, t, "alinan_cek", cari, "L-1", vade="2030-01-10")
    await _cek(client, t, "alinan_cek", cari, "L-2", vade="2030-03-10")
    await _cek(client, t, "verilen_cek", cari, "L-3", vade="2030-02-10")
    await _islem(client, t, a["id"], "tahsil", {"hesap_id": hesap})
    r = await client.get("/api/cek", params={"tur": "alinan_cek"}, headers=t["headers"])
    assert [x["no"] for x in r.json()] == ["L-1", "L-2"]
    r = await client.get("/api/cek", params={"durum": "portfoy"}, headers=t["headers"])
    assert sorted(x["no"] for x in r.json()) == ["L-2", "L-3"]
    r = await client.get(
        "/api/cek", params={"vade_bas": "2030-02-01", "vade_bit": "2030-03-31"}, headers=t["headers"]
    )
    assert sorted(x["no"] for x in r.json()) == ["L-2", "L-3"]
    r = await client.get("/api/cek", params={"cari_id": cari}, headers=t["headers"])
    assert len(r.json()) == 3


async def test_vade_raporu(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("cek")
    cari = await _cari(client, t)
    tedarikci = await _cari(client, t, tip="tedarikci", unvan="Tedarikci R")
    bugun = date.today()
    await _cek(client, t, "alinan_cek", cari, "R-1", tutar="1000", vade=(bugun + timedelta(days=5)).isoformat())
    await _cek(client, t, "alinan_cek", cari, "R-2", tutar="200", vade=(bugun - timedelta(days=2)).isoformat())
    await _cek(client, t, "verilen_cek", tedarikci, "R-3", tutar="500", vade=(bugun + timedelta(days=10)).isoformat())
    await _cek(client, t, "alinan_cek", cari, "R-4", tutar="300", vade=(bugun + timedelta(days=100)).isoformat())
    r = await client.get("/api/cek/vade-raporu", params={"gun": 30}, headers=t["headers"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["gun"] == 30 and body["bit"] == (bugun + timedelta(days=30)).isoformat()
    assert sorted(k["no"] for k in body["kalemler"]) == ["R-1", "R-2", "R-3"]
    gecikmis = {k["no"]: k["gecikmis"] for k in body["kalemler"]}
    assert gecikmis == {"R-1": False, "R-2": True, "R-3": False}
    toplamlar = {x["tur"]: (x["adet"], Decimal(x["toplam"])) for x in body["toplamlar"]}
    assert toplamlar == {"alinan_cek": (2, Decimal("1200")), "verilen_cek": (1, Decimal("500"))}
    r = await client.get("/api/cek/vade-raporu", headers=t["headers"])
    assert r.json()["gun"] == 30


async def test_detay_hareket_gecmisi_ve_404(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("cek")
    cari = await _cari(client, t)
    hesap = await _hesap(client, t)
    c = await _cek(client, t, "alinan_cek", cari, "H-1")
    await _islem(client, t, c["id"], "tahsil", {"hesap_id": hesap})
    r = await client.get(f"/api/cek/{c['id']}", headers=t["headers"])
    assert r.status_code == 200
    assert [(h["eski_durum"], h["yeni_durum"]) for h in r.json()["hareketler"]] == [
        (None, "portfoy"),
        ("portfoy", "tahsil_edildi"),
    ]
    r = await client.get("/api/cek/00000000-0000-0000-0000-000000000000", headers=t["headers"])
    assert r.status_code == 404


async def test_tenant_izolasyonu(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("cek")
    b = await make_tenant("cek")
    cari_a = await _cari(client, a)
    c = await _cek(client, a, "alinan_cek", cari_a, "Z-1")
    r = await client.get(f"/api/cek/{c['id']}", headers=b["headers"])
    assert r.status_code == 404
    r = await client.get("/api/cek", headers=b["headers"])
    assert r.json() == []
    await _cek(client, b, "alinan_cek", cari_a, "Z-2", expect=404)
    await _islem(client, b, c["id"], "karsiliksiz", {}, expect=404)


async def test_muhasebe_baslatilmamis_tenantta_fis_yok(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("cek")
    musteri = await _cari(client, t)
    tedarikci = await _cari(client, t, tip="tedarikci", unvan="Tedarikci N")
    hesap = await _hesap(client, t)
    c = await _cek(client, t, "alinan_cek", musteri, "N-1")
    await _islem(client, t, c["id"], "tahsil", {"hesap_id": hesap})
    v = await _cek(client, t, "verilen_cek", tedarikci, "N-2")
    await _islem(client, t, v["id"], "ode", {"hesap_id": hesap})
    assert await _fisler(client, t) == []


async def test_muhasebe_alinan_cek_fisleri(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("cek")
    await _muhasebe_kur(client, t)
    musteri = await _cari(client, t)
    hesap = await _hesap(client, t)
    c = await _cek(client, t, "alinan_cek", musteri, "M-1")
    await _islem(client, t, c["id"], "tahsil", {"hesap_id": hesap, "tarih": "2030-01-05"})
    fisler = await _fisler(client, t)
    assert len(fisler) == 2
    assert _dengeli(fisler)
    assert sorted(f["kaynak_tip"] for f in fisler) == ["cek", "tahsilat"]
    assert _net(fisler, "101") == Decimal("0")
    assert _net(fisler, "120") == Decimal("-1000")
    assert _net(fisler, "100") == Decimal("1000")


async def test_muhasebe_alacak_senedi_ciro_karsiliksiz_fisleri(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("cek")
    await _muhasebe_kur(client, t)
    musteri = await _cari(client, t)
    tedarikci = await _cari(client, t, tip="tedarikci", unvan="Tedarikci F")
    s = await _cek(client, t, "alacak_senedi", musteri, "F-1", tutar="300")
    await _islem(client, t, s["id"], "ciro", {"cari_id": tedarikci})
    k = await _cek(client, t, "alinan_cek", musteri, "F-2", tutar="200")
    await _islem(client, t, k["id"], "karsiliksiz", {})
    fisler = await _fisler(client, t)
    assert len(fisler) == 4
    assert _dengeli(fisler)
    assert _net(fisler, "121") == Decimal("0")
    assert _net(fisler, "320") == Decimal("300")
    assert _net(fisler, "101") == Decimal("0")
    assert _net(fisler, "120") == Decimal("-300")


async def test_muhasebe_verilen_cek_ve_odeme_fisleri(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("cek")
    await _muhasebe_kur(client, t)
    tedarikci = await _cari(client, t, tip="tedarikci", unvan="Tedarikci M")
    hesap = await _hesap(client, t, tip="banka", ad="Ana Banka")
    v = await _cek(client, t, "verilen_cek", tedarikci, "MV-1", tutar="500")
    await _islem(client, t, v["id"], "ode", {"hesap_id": hesap})
    b = await _cek(client, t, "borc_senedi", tedarikci, "MV-2", tutar="250")
    await _islem(client, t, b["id"], "ode", {"hesap_id": hesap})
    fisler = await _fisler(client, t)
    assert _dengeli(fisler)
    assert _net(fisler, "320") == Decimal("750")
    assert _net(fisler, "103") == Decimal("0")
    assert _net(fisler, "321") == Decimal("0")
    assert _net(fisler, "102") == Decimal("-750")


async def test_muhasebe_iptal_ters_fis(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("cek")
    await _muhasebe_kur(client, t)
    musteri = await _cari(client, t)
    c = await _cek(client, t, "alinan_cek", musteri, "IP-1")
    await _islem(client, t, c["id"], "iptal", {})
    fisler = await _fisler(client, t)
    assert len(fisler) == 2
    assert sorted(f["kaynak_tip"] for f in fisler) == ["cek", "iptal"]
    assert _dengeli(fisler)
    assert _net(fisler, "101") == Decimal("0")
    assert _net(fisler, "120") == Decimal("0")


async def test_donem_kilidi_cek_girisini_atomik_reddeder(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("cek")
    await _muhasebe_kur(client, t)
    tedarikci = await _cari(client, t, tip="tedarikci", unvan="Tedarikci E")
    r = await client.put("/api/muhasebe/kilit", json={"tarih": "2026-12-31"}, headers=t["headers"])
    assert r.status_code == 200, r.text
    r = await client.post(
        "/api/cek",
        json={
            "tur": "verilen_cek",
            "no": "E-1",
            "vade": "2030-01-01",
            "tutar": "100",
            "cari_id": tedarikci,
            "tarih": "2026-03-10",
        },
        headers=t["headers"],
    )
    assert r.status_code == 409, r.text
    r = await client.get("/api/cek", headers=t["headers"])
    assert r.json() == []
    assert await _cari_bakiye(client, t, tedarikci) == Decimal("0")
    assert await _fisler(client, t) == []
    r = await client.put("/api/muhasebe/kilit", json={"tarih": None}, headers=t["headers"])
    assert r.status_code == 200, r.text
    await _cek(client, t, "verilen_cek", tedarikci, "E-1", tutar="100")
    fisler = await _fisler(client, t)
    assert len(fisler) == 1 and fisler[0]["kaynak_tip"] == "cek"


async def test_append_only_ve_app_rw_yetkisi(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("cek")
    cari = await _cari(client, t)
    c = await _cek(client, t, "alinan_cek", cari, "AO-1")
    engine = create_async_engine(get_settings().database_url_app, poolclass=NullPool)
    try:
        for sql in (
            "UPDATE cek_hareketleri SET aciklama = 'degisti' WHERE cek_id = :id",
            "DELETE FROM cek_hareketleri WHERE cek_id = :id",
            "DELETE FROM cek_senetler WHERE id = :id",
        ):
            async with engine.connect() as conn:
                async with conn.begin():
                    await conn.execute(
                        text("SELECT set_config('app.tenant_id', :tid, true)"),
                        {"tid": await _tenant_id(t)},
                    )
                    with pytest.raises(DBAPIError) as exc:
                        await conn.execute(text(sql), {"id": c["id"]})
                    assert "permission denied" in str(exc.value)
    finally:
        await engine.dispose()


async def test_musavir_salt_okunur(client: AsyncClient, make_tenant, make_musavir) -> None:
    t = await make_tenant("cek")
    cari = await _cari(client, t)
    hesap = await _hesap(client, t)
    c = await _cek(client, t, "alinan_cek", cari, "MU-1")
    m = await make_musavir()
    await _connect(client, t, m)
    headers = await _tenant_token(client, m, t)
    r = await client.get(f"/api/cek/{c['id']}", headers=headers)
    assert r.status_code == 200, r.text
    r = await client.get("/api/cek", headers=headers)
    assert r.status_code == 200
    r = await client.get("/api/cek/vade-raporu", headers=headers)
    assert r.status_code == 200
    r = await client.post("/api/cek", json={"tur": "alinan_cek", "no": "MU-2", "vade": "2030-01-01", "tutar": "1", "cari_id": cari}, headers=headers)
    assert r.status_code == 403
    r = await client.post(f"/api/cek/{c['id']}/tahsil", json={"hesap_id": hesap}, headers=headers)
    assert r.status_code == 403
