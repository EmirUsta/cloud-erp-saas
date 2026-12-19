from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import text

from app.core.authz import _kilit_muaf
from app.core.db import get_sessionmaker, set_tenant
from app.core.security import decode_token
from app.modules.abonelik import planlar
from app.modules.abonelik.service import KILIT_MESAJI, _getir_veya_olustur

GECIKMELI_DURUM = {"durum": "odeme_bekliyor", "plan": planlar.BASLANGIC}
YENI_CARI = {"unvan": "Kilit Kapsam Cari", "tip": "musteri"}
RASTGELE = str(uuid.uuid4())


def _simdi() -> datetime:
    return datetime.now(timezone.utc)


def _tenant_id(t: dict) -> uuid.UUID:
    return uuid.UUID(decode_token(t["tokens"]["access_token"], "access")["tenant_id"])


async def _ayarla(tenant_id: uuid.UUID, **alanlar: object) -> None:
    kolonlar = ", ".join(f"{anahtar} = :{anahtar}" for anahtar in alanlar)
    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, tenant_id)
            await _getir_veya_olustur(s, tenant_id, _simdi())
            await s.execute(
                text(f"UPDATE abonelikler SET {kolonlar} WHERE tenant_id = :tid"),
                {**alanlar, "tid": tenant_id},
            )


async def _kilitle(tenant_id: uuid.UUID) -> None:
    await _ayarla(
        tenant_id,
        durum="odeme_bekliyor",
        plan=planlar.BASLANGIC,
        odeme_gecikme_baslangic=_simdi() - timedelta(days=20),
        donem_bitis=None,
    )


async def _kilit_ac(tenant_id: uuid.UUID) -> None:
    await _ayarla(
        tenant_id,
        durum="aktif",
        plan=planlar.BASLANGIC,
        odeme_gecikme_baslangic=None,
        donem_bitis=_simdi() + timedelta(days=30),
    )


KILITLI_YAZMA_UCLARI = [
    ("POST", "/api/cari", {"unvan": "Yeni Cari", "tip": "musteri"}),
    ("PATCH", f"/api/cari/{RASTGELE}", {"unvan": "Güncel"}),
    ("DELETE", f"/api/cari/{RASTGELE}", None),
    ("POST", "/api/stok", {}),
    ("POST", "/api/stok/depolar", {}),
    ("POST", "/api/fatura", {}),
    ("POST", "/api/teklif", {}),
    ("POST", "/api/perakende/fis", {}),
    ("POST", "/api/cek", {}),
]


@pytest.mark.parametrize(("metot", "yol", "govde"), KILITLI_YAZMA_UCLARI)
async def test_kilitliyken_yazma_402(
    client: AsyncClient, make_tenant, metot: str, yol: str, govde: dict | None
) -> None:
    t = await make_tenant("kilityazma")
    await _kilitle(_tenant_id(t))
    r = await client.request(metot, yol, json=govde, headers=t["headers"])
    assert r.status_code == 402, f"{metot} {yol} kilitliyken {r.status_code}: {r.text}"
    assert KILIT_MESAJI in r.text


MUAF_UCLAR = [
    ("POST", "/api/kasa/tahsilat", {}),
    ("POST", "/api/kasa/odeme", {}),
    ("POST", f"/api/banka/satirlar/{RASTGELE}/onayla", {}),
    ("POST", "/api/abonelik/odeme-bildirimi", {}),
    ("POST", "/api/destek/talepler", {}),
    ("POST", "/api/auth/change-password", {}),
]


@pytest.mark.parametrize(("metot", "yol", "govde"), MUAF_UCLAR)
async def test_kilitliyken_muaf_yazma_402_donmez(
    client: AsyncClient, make_tenant, metot: str, yol: str, govde: dict
) -> None:
    t = await make_tenant("kilimuaf")
    await _kilitle(_tenant_id(t))
    r = await client.request(metot, yol, json=govde, headers=t["headers"])
    assert r.status_code != 402, f"{metot} {yol} kilit muafı olmalıyken 402: {r.text}"


async def test_kilitliyken_disa_aktarma_ve_abonelik_okuma_acik(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("kilidisa")
    await _kilitle(_tenant_id(t))
    for yol in ("/api/abonelik", "/api/disa-aktar/cariler"):
        r = await client.get(yol, headers=t["headers"])
        assert r.status_code != 402, f"GET {yol} kilitliyken 402: {r.text}"
    for yol in ("/api/cari", "/api/fatura", "/api/stok", "/api/abonelik"):
        r = await client.get(yol, headers=t["headers"])
        assert r.status_code == 200, f"GET {yol} kilitliyken {r.status_code}: {r.text}"


async def test_kilit_kalkinca_yazma_acilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("kilitac")
    tid = _tenant_id(t)
    await _kilitle(tid)
    kilitli = await client.post("/api/cari", json=YENI_CARI, headers=t["headers"])
    assert kilitli.status_code == 402, kilitli.text
    await _kilit_ac(tid)
    acik = await client.post("/api/cari", json=YENI_CARI, headers=t["headers"])
    assert acik.status_code == 201, acik.text


def test_kilit_muaf_yol_listesi() -> None:
    muaf = [
        (None, "/api/kasa/odeme"),
        (None, "/api/banka/satirlar/x/onayla"),
        (None, "/api/banka/satirlar/toplu-onayla"),
        (None, "/api/abonelik/odeme-bildirimi"),
        (None, "/api/hesap/iptal"),
        (None, "/api/kvkk/aydinlatma"),
        (None, "/api/destek/talepler"),
        (None, "/api/auth/logout"),
        (None, "/api/musavir/auth/login"),
        (None, "/api/musavir/davetler/kabul"),
        (None, f"/api/musavir/firmalar/{RASTGELE}/token"),
        ("kasa_tahsilat", "/api/kasa/tahsilat"),
    ]
    kilitli = [
        (None, "/api/cari"),
        (None, "/api/kasa/hesaplar"),
        (None, "/api/kasa/tahsilatlar"),
        (None, "/api/banka/ekstre/x"),
        (None, "/api/banka/satirlar/x/yoksay"),
        (None, "/api/musavir-davet"),
        (None, "/api/kullanicilar/davet"),
        (None, "/api/cek/x/tahsil"),
        (None, "/api/abonelikler"),
        ("kasa", "/api/kasa/hesaplar"),
    ]
    for modul, yol in muaf:
        assert _kilit_muaf(modul, yol), f"muaf olmalı: {modul} {yol}"
    for modul, yol in kilitli:
        assert not _kilit_muaf(modul, yol), f"kilitli olmalı: {modul} {yol}"


async def test_kilitliyken_banka_cikis_ve_giris_onayi_acik(client: AsyncClient, make_tenant) -> None:
    from decimal import Decimal

    from tests.test_banka import _cari, _hesap, _satirlar, _yukle

    t = await make_tenant("kilitbanka")
    hesap = await _hesap(client, t)
    cari = await _cari(client, t, "Kilit Banka Cari")
    await _yukle(client, t, hesap, b"Tarih;Aciklama;Tutar\n01.10.2026;tahsilat;250,00\n01.10.2026;odeme;-300,00\n")
    satirlar = {Decimal(s["tutar"]) > 0: s for s in await _satirlar(client, t, hesap)}
    await _kilitle(_tenant_id(t))

    cikis = await client.post(
        f"/api/banka/satirlar/{satirlar[False]['id']}/onayla", json={"cari_id": cari}, headers=t["headers"]
    )
    assert cikis.status_code == 200, cikis.text
    assert cikis.json()["durum"] == "eslesti"

    giris = await client.post(
        f"/api/banka/satirlar/{satirlar[True]['id']}/onayla", json={"cari_id": cari}, headers=t["headers"]
    )
    assert giris.status_code == 200, giris.text
    assert giris.json()["durum"] == "eslesti"


async def test_kilitliyken_toplu_onay_giris_ve_cikis_satirlarini_onaylar(client: AsyncClient, make_tenant) -> None:
    from tests.test_banka import _cari, _hesap, _satirlar, _yukle

    t = await make_tenant("kilittoplu")
    hesap = await _hesap(client, t)
    await _cari(client, t, "Kilit Toplu Cari", "1234567890")
    await _yukle(
        client,
        t,
        hesap,
        b"Tarih;Aciklama;Tutar\n01.10.2026;vergi no 1234567890 tahsilat;100,00\n"
        b"02.10.2026;vergi no 1234567890 odeme;-50,00\n",
    )
    await _kilitle(_tenant_id(t))

    r = await client.post("/api/banka/satirlar/toplu-onayla", json={"esik": "0"}, headers=t["headers"])
    assert r.status_code == 200, r.text
    sonuc = r.json()
    assert sonuc["onaylanan"] == 2
    assert sonuc["basarisiz"] == 0
    assert await _satirlar(client, t, hesap, "bekliyor") == []
