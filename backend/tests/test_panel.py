from __future__ import annotations

from tests.test_musavir import make_musavir

import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import jwt
from httpx import AsyncClient
from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import get_sessionmaker, set_tenant
from app.modules.panel import service

ISTANBUL = ZoneInfo("Europe/Istanbul")
PANEL_URL = "/api/panel/ozet"


def _h(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _tenant_id(t: dict) -> str:
    return jwt.decode(t["tokens"]["access_token"], get_settings().jwt_secret, algorithms=["HS256"])["tenant_id"]


async def _cari(client: AsyncClient, t: dict, unvan: str, tip: str = "musteri") -> str:
    r = await client.post("/api/cari", json={"unvan": unvan, "tip": tip}, headers=t["headers"])
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _hesap(client: AsyncClient, t: dict, ad: str = "Ana Kasa", tip: str = "kasa") -> str:
    r = await client.post("/api/kasa/hesaplar", json={"ad": ad, "tip": tip}, headers=t["headers"])
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _urun(client: AsyncClient, t: dict, kod: str = "P1") -> str:
    r = await client.post(
        "/api/stok",
        json={"kod": kod, "ad": "Ürün", "birim": "adet", "kdv_orani": 20, "alis_fiyati": "5", "satis_fiyati": "10"},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _fatura(
    client: AsyncClient,
    t: dict,
    cari: str,
    tip: str = "satis",
    miktar: str = "3",
    tarih: date | None = None,
    onayla: bool = True,
) -> dict:
    body = {
        "tip": tip,
        "cari_id": cari,
        "satirlar": [{"miktar": miktar, "birim_fiyat": "100", "kdv_orani": 20}],
    }
    if tarih is not None:
        body["tarih"] = tarih.isoformat()
    r = await client.post("/api/fatura", json=body, headers=t["headers"])
    assert r.status_code == 201, r.text
    fid = r.json()["id"]
    if onayla:
        r = await client.post(f"/api/fatura/{fid}/onayla", headers=t["headers"])
        assert r.status_code == 200, r.text
    return r.json()


async def _cek(client: AsyncClient, t: dict, cari: str, tur: str, no: str, tutar: str, vade: date) -> None:
    body = {"tur": tur, "no": no, "banka_adi": "Akbank", "vade": vade.isoformat(), "tutar": tutar, "cari_id": cari}
    r = await client.post("/api/cek", json=body, headers=t["headers"])
    assert r.status_code == 201, r.text


async def _svc(tenant_id: str, bugun: date | None = None):
    async with get_sessionmaker()() as session:
        async with session.begin():
            await set_tenant(session, uuid.UUID(tenant_id))
            return await service.ozet(session, bugun)


async def test_bos_firma_hepsi_sifir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await client.get(PANEL_URL, headers=t["headers"])
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["cari"]["alacaklar"] == {"toplam": "0", "adet": 0, "en_buyuk": []}
    assert d["cari"]["borclar"] == {"toplam": "0", "adet": 0, "en_buyuk": []}
    assert d["kasa"]["hesaplar"] == []
    assert d["kasa"]["toplamlar"] == []
    assert Decimal(d["faturalar"]["bu_ay"]["satis_toplam_tl"]) == 0
    assert d["faturalar"]["bu_ay"]["satis_adet"] == 0
    assert d["faturalar"]["gecen_ay"]["alis_adet"] == 0
    assert d["taslak_fatura_adet"] == 0
    assert d["cekler"]["adet"] == 0 and d["cekler"]["turler"] == []
    assert d["stok"] == {"negatif_adet": 0, "negatifler": []}
    assert d["muhasebe"] == {"aktif": False, "bekleyen_fatura_adet": 0}
    assert d["son_hareketler"] == []


async def test_dolu_senaryo_beklenen_toplamlar(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    bugun = datetime.now(ISTANBUL).date()
    a = await _cari(client, t, "Alici A")
    b = await _cari(client, t, "Tedarikci B", tip="tedarikci")
    hesap = await _hesap(client, t)
    urun = await _urun(client, t)

    await _fatura(client, t, a, "satis", tarih=bugun)
    await _fatura(client, t, b, "alis", tarih=bugun)
    await _fatura(client, t, a, "satis", onayla=False)

    r = await client.post(
        "/api/kasa/tahsilat", json={"hesap_id": hesap, "cari_id": a, "tutar": "100"}, headers=t["headers"]
    )
    assert r.status_code == 201, r.text
    await _cek(client, t, a, "alinan_cek", "CK-1", "200", bugun + timedelta(days=10))

    r = await client.post(
        "/api/stok/duzeltme", json={"urun_id": urun, "miktar": "-2", "aciklama": "sayim"}, headers=t["headers"]
    )
    assert r.status_code == 201, r.text

    r = await client.post("/api/muhasebe/baslat", headers=t["headers"])
    assert r.status_code == 200, r.text

    d = (await client.get(PANEL_URL, headers=t["headers"])).json()

    assert Decimal(d["cari"]["alacaklar"]["toplam"]) == Decimal("60")
    assert d["cari"]["alacaklar"]["adet"] == 1
    assert d["cari"]["alacaklar"]["en_buyuk"][0]["unvan"] == "Alici A"
    assert Decimal(d["cari"]["alacaklar"]["en_buyuk"][0]["bakiye"]) == Decimal("60")
    assert Decimal(d["cari"]["borclar"]["toplam"]) == Decimal("360")
    assert d["cari"]["borclar"]["adet"] == 1
    assert d["cari"]["borclar"]["en_buyuk"][0]["unvan"] == "Tedarikci B"

    assert d["kasa"]["toplamlar"][0]["para_birimi"] == "TRY"
    assert Decimal(d["kasa"]["toplamlar"][0]["toplam"]) == Decimal("100")
    assert Decimal(d["kasa"]["hesaplar"][0]["bakiye"]) == Decimal("100")

    assert Decimal(d["faturalar"]["bu_ay"]["satis_toplam_tl"]) == Decimal("360")
    assert d["faturalar"]["bu_ay"]["satis_adet"] == 1
    assert Decimal(d["faturalar"]["bu_ay"]["alis_toplam_tl"]) == Decimal("360")
    assert d["faturalar"]["bu_ay"]["alis_adet"] == 1

    assert d["taslak_fatura_adet"] == 1

    assert d["cekler"]["adet"] == 1
    assert Decimal(d["cekler"]["toplam"]) == Decimal("200")
    assert [(c["tur"], c["adet"]) for c in d["cekler"]["turler"]] == [("alinan_cek", 1)]
    assert Decimal(d["cekler"]["turler"][0]["toplam"]) == Decimal("200")

    assert d["stok"]["negatif_adet"] == 1
    assert d["stok"]["negatifler"][0]["kod"] == "P1"
    assert Decimal(d["stok"]["negatifler"][0]["bakiye"]) == Decimal("-2")

    assert d["muhasebe"] == {"aktif": True, "bekleyen_fatura_adet": 2}

    assert sorted(h["tur"] for h in d["son_hareketler"]) == sorted(
        ["fatura_satis", "fatura_alis", "tahsilat", "cek_giris"]
    )
    tahsilat = next(h for h in d["son_hareketler"] if h["tur"] == "tahsilat")
    assert Decimal(tahsilat["tutar"]) == Decimal("100")
    assert tahsilat["cari_unvan"] == "Alici A"


async def test_ay_siniri_ve_vade_siniri(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    bugun = date(2026, 10, 15)
    a = await _cari(client, t, "Sinir A")
    await _fatura(client, t, a, "satis", miktar="3", tarih=date(2026, 10, 1))
    await _fatura(client, t, a, "satis", miktar="1", tarih=date(2026, 9, 30))
    await _fatura(client, t, a, "satis", miktar="2", tarih=date(2026, 8, 31))
    await _fatura(client, t, a, "satis", miktar="5", tarih=date(2026, 11, 1))
    await _cek(client, t, a, "verilen_cek", "V-1", "100", date(2026, 11, 14))
    await _cek(client, t, a, "verilen_cek", "V-2", "200", date(2026, 11, 15))
    await _cek(client, t, a, "verilen_cek", "V-3", "400", date(2026, 9, 1))

    d = await _svc(_tenant_id(t), bugun)
    assert d.faturalar.bu_ay.satis_adet == 1
    assert d.faturalar.bu_ay.satis_toplam_tl == Decimal("360")
    assert d.faturalar.gecen_ay.satis_adet == 1
    assert d.faturalar.gecen_ay.satis_toplam_tl == Decimal("120")
    assert d.faturalar.gecen_ay.baslangic == date(2026, 9, 1)
    assert d.faturalar.gecen_ay.bitis == date(2026, 10, 1)
    assert d.cekler.adet == 2
    assert d.cekler.toplam == Decimal("500")


async def test_tenant_izolasyonu(client: AsyncClient, make_tenant) -> None:
    t1 = await make_tenant()
    t2 = await make_tenant()
    a = await _cari(client, t1, "Yalniz T1")
    await _fatura(client, t1, a, "satis", onayla=False)
    d2 = (await client.get(PANEL_URL, headers=t2["headers"])).json()
    assert d2["taslak_fatura_adet"] == 0
    assert d2["cari"]["alacaklar"]["adet"] == 0
    assert d2["son_hareketler"] == []
    d1 = (await client.get(PANEL_URL, headers=t1["headers"])).json()
    assert d1["taslak_fatura_adet"] == 1


async def test_musavir_token_200(client: AsyncClient, make_tenant, make_musavir) -> None:
    t = await make_tenant()
    m = await make_musavir()
    a = await _cari(client, t, "Musavir Gorur")
    await _fatura(client, t, a, "satis", onayla=False)
    r = await client.post(f"/api/musavir-davet", json={"email": m["email"]}, headers=t["headers"])
    assert r.status_code == 201, r.text
    kod = r.json()["kod"]
    r = await client.post("/api/musavir/davetler/kabul", json={"kod": kod}, headers=m["headers"])
    assert r.status_code == 204, r.text
    r = await client.post(f"/api/musavir/firmalar/{_tenant_id(t)}/token", headers=m["headers"])
    assert r.status_code == 200, r.text
    r = await client.get(PANEL_URL, headers=_h(r.json()["access_token"]))
    assert r.status_code == 200, r.text
    assert r.json()["taslak_fatura_adet"] == 1
