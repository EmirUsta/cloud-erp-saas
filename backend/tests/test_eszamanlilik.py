from __future__ import annotations

import asyncio
import base64
import itertools
import json
import uuid
from decimal import Decimal

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError

from app.core.db import get_sessionmaker, set_tenant
from app.modules.fatura import service as fatura_service
from app.modules.stok import service as stok_service
from app.modules.stok.models import Urun
from tests.test_muhasebe_oto import _cari, _fatura_onayli, _kur, _satir

PARALEL = 16
BASLANGIC_STOK = Decimal("1000")
ALIS_FIYATI = Decimal("10")


async def _urun(client: AsyncClient, t: dict, kod: str) -> str:
    r = await client.post(
        "/api/stok",
        json={
            "kod": kod,
            "ad": f"Urun {kod}",
            "birim": "adet",
            "kdv_orani": 20,
            "alis_fiyati": str(ALIS_FIYATI),
            "satis_fiyati": "20",
        },
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _bakiye(client: AsyncClient, t: dict, urun: str) -> Decimal:
    r = await client.get(f"/api/stok/{urun}/bakiye", headers=t["headers"])
    assert r.status_code == 200, r.text
    return Decimal(r.json()["bakiye"])


async def _maliyet_satirlari(client: AsyncClient, t: dict) -> dict[str, dict]:
    r = await client.get("/api/muhasebe/stok-maliyet", headers=t["headers"])
    assert r.status_code == 200, r.text
    return {row["urun_id"]: row for row in r.json()}


def _tenant_id(t: dict) -> uuid.UUID:
    payload = t["tokens"]["access_token"].split(".")[1]
    payload += "=" * (-len(payload) % 4)
    return uuid.UUID(json.loads(base64.urlsafe_b64decode(payload))["tenant_id"])


def _satir_listesi(urunler: list[str], sira: int) -> list[dict]:
    perm = list(itertools.permutations(urunler))[sira % 6]
    return [
        {"urun_id": urun, "miktar": str(k + 1), "birim": "adet", "birim_fiyat": "100", "kdv_orani": 20}
        for k, urun in enumerate(perm)
    ]


def _miktar_toplami(bodies: list[list[dict]]) -> dict[str, Decimal]:
    toplam: dict[str, Decimal] = {}
    for satirlar in bodies:
        for satir in satirlar:
            toplam[satir["urun_id"]] = toplam.get(satir["urun_id"], Decimal(0)) + Decimal(satir["miktar"])
    return toplam


async def _olustur_onayla(client: AsyncClient, t: dict, cari: str, satirlar: list[dict]) -> tuple[int, object]:
    r = await client.post(
        "/api/fatura",
        json={"tip": "satis", "cari_id": cari, "satirlar": satirlar},
        headers=t["headers"],
    )
    if r.status_code != 201:
        return r.status_code, r.text
    fatura_id = r.json()["id"]
    r = await client.post(f"/api/fatura/{fatura_id}/onayla", headers=t["headers"])
    return r.status_code, r.json() if r.status_code == 200 else r.text


async def _iptal(client: AsyncClient, t: dict, fatura_id: str) -> tuple[int, object]:
    r = await client.post(f"/api/fatura/{fatura_id}/iptal", headers=t["headers"])
    return r.status_code, r.json() if r.status_code == 200 else r.text


def _sayi(no: str) -> int:
    return int(no[-9:])


async def _stoklu_tenant(client: AsyncClient, make_tenant, prefix: str) -> tuple[dict, str, list[str]]:
    t = await _kur(client, make_tenant, prefix)
    cari = await _cari(client, t)
    urunler = [await _urun(client, t, f"E-{i}") for i in range(3)]
    await _fatura_onayli(
        client,
        t,
        cari,
        [_satir(urun_id=u, miktar=str(BASLANGIC_STOK), birim_fiyat=str(ALIS_FIYATI), kdv_orani=20) for u in urunler],
        tip="alis",
    )
    return t, cari, urunler


async def test_paralel_fatura_onayi_500_vermez_ve_numara_ardisik(client: AsyncClient, make_tenant) -> None:
    t, cari, urunler = await _stoklu_tenant(client, make_tenant, "esz-fatura")
    bodies = [_satir_listesi(urunler, i) for i in range(PARALEL)]

    sonuclar = await asyncio.gather(*(_olustur_onayla(client, t, cari, s) for s in bodies))

    assert [durum for durum, _ in sonuclar] == [200] * PARALEL, sonuclar
    nolar = [veri["no"] for _, veri in sonuclar]
    assert all(no.startswith("SAT") for no in nolar)
    assert sorted(_sayi(no) for no in nolar) == list(range(1, PARALEL + 1))

    toplam = _miktar_toplami(bodies)
    maliyet = await _maliyet_satirlari(client, t)
    for urun in urunler:
        beklenen = BASLANGIC_STOK - toplam[urun]
        assert await _bakiye(client, t, urun) == beklenen
        satir = maliyet[urun]
        assert Decimal(satir["miktar"]) == beklenen
        assert Decimal(satir["ortalama_maliyet"]) == ALIS_FIYATI
        assert Decimal(satir["stok_degeri"]) == beklenen * ALIS_FIYATI


async def test_paralel_fatura_iptali_stok_ve_maliyeti_geri_alir(client: AsyncClient, make_tenant) -> None:
    t, cari, urunler = await _stoklu_tenant(client, make_tenant, "esz-iptal")
    bodies = [_satir_listesi(urunler, i) for i in range(PARALEL)]
    onaylar = await asyncio.gather(*(_olustur_onayla(client, t, cari, s) for s in bodies))
    assert [durum for durum, _ in onaylar] == [200] * PARALEL, onaylar

    iptaller = await asyncio.gather(*(_iptal(client, t, veri["id"]) for _, veri in onaylar))

    assert [durum for durum, _ in iptaller] == [200] * PARALEL, iptaller
    maliyet = await _maliyet_satirlari(client, t)
    for urun in urunler:
        assert await _bakiye(client, t, urun) == BASLANGIC_STOK
        assert Decimal(maliyet[urun]["miktar"]) == BASLANGIC_STOK
        assert Decimal(maliyet[urun]["stok_degeri"]) == BASLANGIC_STOK * ALIS_FIYATI


async def test_paralel_irsaliye_onayi_500_vermez_ve_numara_ardisik(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant, "esz-irs")
    cari = await _cari(client, t)
    urunler = [await _urun(client, t, f"I-{i}") for i in range(3)]
    for urun in urunler:
        r = await client.post(
            "/api/stok/duzeltme", json={"urun_id": urun, "miktar": str(BASLANGIC_STOK)}, headers=t["headers"]
        )
        assert r.status_code == 201, r.text
    bodies = [
        [
            {"urun_id": satir["urun_id"], "miktar": satir["miktar"], "birim": "adet", "birim_fiyat": "100"}
            for satir in _satir_listesi(urunler, i)
        ]
        for i in range(PARALEL)
    ]

    async def _irsaliye_onayla(satirlar: list[dict]) -> tuple[int, object]:
        r = await client.post(
            "/api/irsaliye",
            json={"tip": "satis", "cari_id": cari, "satirlar": satirlar},
            headers=t["headers"],
        )
        if r.status_code != 201:
            return r.status_code, r.text
        r = await client.post(f"/api/irsaliye/{r.json()['id']}/onayla", headers=t["headers"])
        return r.status_code, r.json() if r.status_code == 200 else r.text

    sonuclar = await asyncio.gather(*(_irsaliye_onayla(s) for s in bodies))

    assert [durum for durum, _ in sonuclar] == [200] * PARALEL, sonuclar
    nolar = [veri["no"] for _, veri in sonuclar]
    assert all(no.startswith("IRS") for no in nolar)
    assert sorted(_sayi(no) for no in nolar) == list(range(1, PARALEL + 1))

    toplam = _miktar_toplami(bodies)
    for urun in urunler:
        assert await _bakiye(client, t, urun) == BASLANGIC_STOK - toplam[urun]


async def test_sayac_rollback_numarayi_tuketmez(make_tenant) -> None:
    t = await make_tenant("esz-sayac")
    tid = _tenant_id(t)
    sessionmaker = get_sessionmaker()
    gorulen: list[int] = []

    class _Geri(Exception):
        pass

    async def _no_al(commit: bool) -> None:
        async with sessionmaker() as session:
            try:
                async with session.begin():
                    await set_tenant(session, tid)
                    no = await fatura_service.next_no(session, tid, "satis", 2099)
                    gorulen.append(int(no[-9:]))
                    if not commit:
                        raise _Geri()
            except _Geri:
                pass

    await _no_al(commit=False)
    await _no_al(commit=True)
    await _no_al(commit=False)
    await _no_al(commit=True)

    assert gorulen == [1, 1, 2, 2]


async def test_gercek_deadlock_kilit_cakismasi_olarak_siniflanir(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant, "esz-dl")
    tid = _tenant_id(t)
    a = await _urun(client, t, "D-A")
    b = await _urun(client, t, "D-B")
    sessionmaker = get_sessionmaker()

    async def _kilitle(ilk: str, ikinci: str, hazir: asyncio.Event, diger: asyncio.Event) -> None:
        async with sessionmaker() as session:
            async with session.begin():
                await set_tenant(session, tid)
                await session.execute(select(Urun.id).where(Urun.id == ilk).with_for_update())
                hazir.set()
                await diger.wait()
                await session.execute(select(Urun.id).where(Urun.id == ikinci).with_for_update())

    h1, h2 = asyncio.Event(), asyncio.Event()
    sonuclar = await asyncio.gather(_kilitle(a, b, h1, h2), _kilitle(b, a, h2, h1), return_exceptions=True)

    hatalar = [x for x in sonuclar if isinstance(x, DBAPIError)]
    assert len(hatalar) == 1, sonuclar
    assert stok_service.kilit_cakismasi_mi(hatalar[0])
