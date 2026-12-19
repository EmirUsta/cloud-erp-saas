from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient

YOL = {"tahsilat": "/api/kasa/tahsilat", "odeme": "/api/kasa/odeme"}


@asynccontextmanager
async def _istemciler(client: AsyncClient, adet: int) -> AsyncIterator[list[AsyncClient]]:
    uygulama = client._transport.app
    liste = [AsyncClient(transport=ASGITransport(app=uygulama), base_url="http://test") for _ in range(adet)]
    try:
        yield liste
    finally:
        for istemci in liste:
            await istemci.aclose()


async def _kurulum(client: AsyncClient, t: dict) -> tuple[str, str]:
    cari = await client.post(
        "/api/cari", json={"unvan": "Acme", "vergi_no": None, "tip": "musteri"}, headers=t["headers"]
    )
    hesap = await client.post("/api/kasa/hesaplar", json={"ad": "Ana Kasa", "tip": "kasa"}, headers=t["headers"])
    assert cari.status_code == 201 and hesap.status_code == 201
    return cari.json()["id"], hesap.json()["id"]


def _govde(cari_id: str, hesap_id: str, tutar: str, istemci_id: str | None) -> dict:
    govde: dict = {"hesap_id": hesap_id, "cari_id": cari_id, "tutar": tutar}
    if istemci_id is not None:
        govde["istemci_id"] = istemci_id
    return govde


async def _hareket_sayisi(client: AsyncClient, t: dict, hesap_id: str) -> int:
    r = await client.get("/api/kasa/hareketler", params={"hesap_id": hesap_id}, headers=t["headers"])
    assert r.status_code == 200, r.text
    return len(r.json())


async def _cari_bakiye(client: AsyncClient, t: dict, cari_id: str) -> Decimal:
    r = await client.get(f"/api/cari-hareket/bakiye/{cari_id}", headers=t["headers"])
    return Decimal(r.json()["bakiye"])


@pytest.mark.parametrize("uc", ["tahsilat", "odeme"])
async def test_ayni_istemci_id_ikinci_cagri_mevcut_kaydi_200_ile_doner(client: AsyncClient, make_tenant, uc: str) -> None:
    t = await make_tenant()
    cari_id, hesap_id = await _kurulum(client, t)
    istemci_id = str(uuid.uuid4())
    govde = _govde(cari_id, hesap_id, "100.00", istemci_id)

    ilk = await client.post(YOL[uc], json=govde, headers=t["headers"])
    ikinci = await client.post(YOL[uc], json=govde, headers=t["headers"])

    assert ilk.status_code == 201, ilk.text
    assert ikinci.status_code == 200, ikinci.text
    assert ikinci.json()["id"] == ilk.json()["id"]
    assert await _hareket_sayisi(client, t, hesap_id) == 1
    beklenen = Decimal("-100.00") if uc == "tahsilat" else Decimal("100.00")
    assert await _cari_bakiye(client, t, cari_id) == beklenen


async def test_eszamanli_ayni_istemci_id_tek_hareket_olusur(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari_id, hesap_id = await _kurulum(client, t)
    govde = _govde(cari_id, hesap_id, "250.00", str(uuid.uuid4()))

    async with _istemciler(client, 2) as (c1, c2):
        sonuc = await asyncio.gather(
            c1.post(YOL["tahsilat"], json=govde, headers=t["headers"]),
            c2.post(YOL["tahsilat"], json=govde, headers=t["headers"]),
        )

    kodlar = sorted(r.status_code for r in sonuc)
    assert kodlar == [200, 201], [r.text for r in sonuc]
    assert sonuc[0].json()["id"] == sonuc[1].json()["id"]
    assert await _hareket_sayisi(client, t, hesap_id) == 1
    assert await _cari_bakiye(client, t, cari_id) == Decimal("-250.00")


async def test_istemci_idsiz_istekler_eski_gibi_her_seferinde_kayit_olusturur(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari_id, hesap_id = await _kurulum(client, t)
    govde = _govde(cari_id, hesap_id, "40.00", None)

    ilk = await client.post(YOL["odeme"], json=govde, headers=t["headers"])
    ikinci = await client.post(YOL["odeme"], json=govde, headers=t["headers"])

    assert ilk.status_code == 201 and ikinci.status_code == 201
    assert ilk.json()["id"] != ikinci.json()["id"]
    assert await _hareket_sayisi(client, t, hesap_id) == 2


async def test_farkli_tenant_ayni_istemci_id_kullanabilir(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("idem-a")
    b = await make_tenant("idem-b")
    istemci_id = str(uuid.uuid4())
    cari_a, hesap_a = await _kurulum(client, a)
    cari_b, hesap_b = await _kurulum(client, b)

    ra = await client.post(YOL["tahsilat"], json=_govde(cari_a, hesap_a, "10.00", istemci_id), headers=a["headers"])
    rb = await client.post(YOL["tahsilat"], json=_govde(cari_b, hesap_b, "20.00", istemci_id), headers=b["headers"])

    assert ra.status_code == 201, ra.text
    assert rb.status_code == 201, rb.text
    assert ra.json()["id"] != rb.json()["id"]
    assert await _hareket_sayisi(client, b, hesap_b) == 1


async def test_ayni_istemci_id_farkli_govdeyle_409_ve_tek_kayit(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari_id, hesap_id = await _kurulum(client, t)
    istemci_id = str(uuid.uuid4())

    ilk = await client.post(YOL["tahsilat"], json=_govde(cari_id, hesap_id, "100.00", istemci_id), headers=t["headers"])
    ikinci = await client.post(YOL["tahsilat"], json=_govde(cari_id, hesap_id, "999.00", istemci_id), headers=t["headers"])

    assert ilk.status_code == 201
    assert ikinci.status_code == 409, ikinci.text
    assert ikinci.json()["detail"] == "Aynı işlem kimliği farklı içerikle kullanıldı"
    assert await _hareket_sayisi(client, t, hesap_id) == 1
    assert await _cari_bakiye(client, t, cari_id) == Decimal("-100.00")
