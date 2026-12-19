from __future__ import annotations

import uuid
from decimal import Decimal

from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.db import get_sessionmaker, set_tenant
from tests.test_muhasebe_oto import (
    _cari,
    _fatura_olustur,
    _fatura_onayli,
    _fisler,
    _kalemler_by_kod,
    _kur,
    _onayla,
    _satir,
)


async def _urun(client: AsyncClient, t: dict, kod: str) -> str:
    r = await client.post(
        "/api/stok",
        json={
            "kod": kod,
            "ad": f"Urun {kod}",
            "birim": "adet",
            "kdv_orani": 20,
            "alis_fiyati": "0",
            "satis_fiyati": "0",
        },
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _rapor(client: AsyncClient, t: dict) -> dict[str, dict]:
    r = await client.get("/api/muhasebe/stok-maliyet", headers=t["headers"])
    assert r.status_code == 200, r.text
    return {row["kod"]: row for row in r.json()}


def _fis_of(fisler: list[dict], fatura_id: str) -> dict:
    eslesen = [f for f in fisler if f["kaynak_id"] == fatura_id]
    assert len(eslesen) == 1, fisler
    return eslesen[0]


async def test_iki_farkli_fiyatli_alis_agirlikli_ortalama(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant, "mal-ort")
    cari_id = await _cari(client, t)
    urun_id = await _urun(client, t, "A-1")
    await _fatura_onayli(
        client, t, cari_id, [_satir(urun_id=urun_id, miktar="10", birim_fiyat="100", kdv_orani=20)], tip="alis"
    )
    await _fatura_onayli(
        client, t, cari_id, [_satir(urun_id=urun_id, miktar="10", birim_fiyat="200", kdv_orani=0)], tip="alis"
    )
    row = (await _rapor(client, t))["A-1"]
    assert Decimal(row["ortalama_maliyet"]) == Decimal("150")
    assert Decimal(row["miktar"]) == Decimal("20")
    assert Decimal(row["stok_degeri"]) == Decimal("3000")


async def test_satista_621_153_tutari_ve_ortalama_degismez(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant, "mal-smm")
    cari_id = await _cari(client, t)
    urun_id = await _urun(client, t, "B-1")
    await _fatura_onayli(
        client, t, cari_id, [_satir(urun_id=urun_id, miktar="10", birim_fiyat="100", kdv_orani=0)], tip="alis"
    )
    await _fatura_onayli(
        client, t, cari_id, [_satir(urun_id=urun_id, miktar="10", birim_fiyat="200", kdv_orani=0)], tip="alis"
    )
    satis = await _fatura_onayli(
        client, t, cari_id, [_satir(urun_id=urun_id, miktar="5", birim_fiyat="300", kdv_orani=0)]
    )
    kalem = _kalemler_by_kod(_fis_of(await _fisler(client, t), satis["id"]))
    assert kalem["621"] == (Decimal("750"), Decimal("0"))
    assert kalem["153"] == (Decimal("0"), Decimal("750"))
    assert kalem["120"] == (Decimal("1500"), Decimal("0"))
    assert kalem["600"] == (Decimal("0"), Decimal("1500"))
    assert sum(b for b, _ in kalem.values()) == sum(a for _, a in kalem.values())

    row = (await _rapor(client, t))["B-1"]
    assert Decimal(row["ortalama_maliyet"]) == Decimal("150")
    assert Decimal(row["miktar"]) == Decimal("15")
    assert Decimal(row["stok_degeri"]) == Decimal("2250")


async def test_satis_iptali_ters_kayit_ve_stok_maliyeti_geri_gelir(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant, "mal-iptal")
    cari_id = await _cari(client, t)
    urun_id = await _urun(client, t, "C-1")
    await _fatura_onayli(
        client, t, cari_id, [_satir(urun_id=urun_id, miktar="10", birim_fiyat="100", kdv_orani=0)], tip="alis"
    )
    await _fatura_onayli(
        client, t, cari_id, [_satir(urun_id=urun_id, miktar="10", birim_fiyat="200", kdv_orani=0)], tip="alis"
    )
    satis = await _fatura_onayli(
        client, t, cari_id, [_satir(urun_id=urun_id, miktar="5", birim_fiyat="300", kdv_orani=0)]
    )
    r = await client.post(f"/api/fatura/{satis['id']}/iptal", headers=t["headers"])
    assert r.status_code == 200, r.text

    fisler = await _fisler(client, t)
    ters = [f for f in fisler if f["kaynak_tip"] == "iptal"]
    assert len(ters) == 1
    assert _kalemler_by_kod(ters[0])["621"] == (Decimal("0"), Decimal("750"))
    assert _kalemler_by_kod(ters[0])["153"] == (Decimal("750"), Decimal("0"))

    row = (await _rapor(client, t))["C-1"]
    assert Decimal(row["miktar"]) == Decimal("20")
    assert Decimal(row["ortalama_maliyet"]) == Decimal("150")
    assert Decimal(row["stok_degeri"]) == Decimal("3000")


async def test_alis_iptali_maliyeti_geri_alir(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant, "mal-aliptal")
    cari_id = await _cari(client, t)
    urun_id = await _urun(client, t, "D-1")
    alis = await _fatura_onayli(
        client, t, cari_id, [_satir(urun_id=urun_id, miktar="4", birim_fiyat="25", kdv_orani=0)], tip="alis"
    )
    r = await client.post(f"/api/fatura/{alis['id']}/iptal", headers=t["headers"])
    assert r.status_code == 200, r.text
    row = (await _rapor(client, t))["D-1"]
    assert Decimal(row["miktar"]) == 0
    assert row["ortalama_maliyet"] is None
    assert Decimal(row["stok_degeri"]) == 0


async def test_dovizli_alista_tl_matrah_maliyet_olur(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant, "mal-doviz")
    cari_id = await _cari(client, t)
    urun_id = await _urun(client, t, "E-1")
    f = await _fatura_olustur(
        client,
        t,
        cari_id,
        [_satir(urun_id=urun_id, miktar="2", birim_fiyat="10", kdv_orani=0)],
        tip="alis",
        para_birimi="USD",
        kur="50",
    )
    await _onayla(client, t, f["id"])
    row = (await _rapor(client, t))["E-1"]
    assert Decimal(row["ortalama_maliyet"]) == Decimal("500")
    assert Decimal(row["stok_degeri"]) == Decimal("1000")


async def test_maliyetsiz_cikis_fis_uretmez_ve_listelenir(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant, "mal-yok")
    r = await client.put(
        "/api/efatura/firma-profili",
        json={"unvan": "Maliyet Test Ltd", "vkn": "1234567890", "negatif_stok_izni": True},
        headers=t["headers"],
    )
    assert r.status_code == 200, r.text
    cari_id = await _cari(client, t)
    yok_id = await _urun(client, t, "F-1")
    kismi_id = await _urun(client, t, "F-2")
    await _fatura_onayli(
        client, t, cari_id, [_satir(urun_id=kismi_id, miktar="2", birim_fiyat="100", kdv_orani=0)], tip="alis"
    )
    satis_yok = await _fatura_onayli(
        client, t, cari_id, [_satir(urun_id=yok_id, miktar="3", birim_fiyat="50", kdv_orani=0)]
    )
    satis_kismi = await _fatura_onayli(
        client, t, cari_id, [_satir(urun_id=kismi_id, miktar="5", birim_fiyat="50", kdv_orani=0)]
    )

    fisler = await _fisler(client, t)
    assert "621" not in _kalemler_by_kod(_fis_of(fisler, satis_yok["id"]))
    assert _kalemler_by_kod(_fis_of(fisler, satis_kismi["id"]))["621"] == (Decimal("200"), Decimal("0"))

    r = await client.get("/api/muhasebe/maliyetsiz-cikis", headers=t["headers"])
    assert r.status_code == 200, r.text
    liste = {row["fatura_id"]: row for row in r.json()}
    assert set(liste) == {satis_yok["id"], satis_kismi["id"]}
    assert Decimal(liste[satis_yok["id"]]["maliyetsiz_miktar"]) == Decimal("3")
    assert Decimal(liste[satis_kismi["id"]]["maliyetsiz_miktar"]) == Decimal("3")
    assert "maliyet 0" in liste[satis_yok["id"]]["neden"]


async def test_maliyet_raporu_rls_ve_tenant_izolasyonu(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("mal-a")
    b = await make_tenant("mal-b")
    cari_a = await _cari(client, a)
    urun_a = await _urun(client, a, "G-1")
    await _fatura_onayli(
        client, a, cari_a, [_satir(urun_id=urun_a, miktar="3", birim_fiyat="10", kdv_orani=0)], tip="alis"
    )
    assert "G-1" in await _rapor(client, a)
    assert await _rapor(client, b) == {}

    tid_a = uuid.UUID((await client.get("/api/auth/me", headers=a["headers"])).json()["tenant_id"])
    tid_b = uuid.UUID((await client.get("/api/auth/me", headers=b["headers"])).json()["tenant_id"])
    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, tid_b)
            assert (
                await s.execute(text("SELECT count(*) FROM stok_maliyet_hareketleri"))
            ).scalar_one() == 0
        async with s.begin():
            await set_tenant(s, tid_a)
            assert (
                await s.execute(text("SELECT count(*) FROM stok_maliyet_hareketleri"))
            ).scalar_one() == 1

    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, tid_a)
            satir = (
                await s.execute(
                    text(
                        "SELECT urun_id, satir_id, tip, kaynak_tip, kaynak_id, miktar, tutar, "
                        "maliyetsiz_miktar, miktar_sonra, deger_sonra FROM stok_maliyet_hareketleri LIMIT 1"
                    )
                )
            ).one()

    raised = False
    try:
        async with get_sessionmaker()() as s:
            async with s.begin():
                await set_tenant(s, tid_a)
                await s.execute(
                    text(
                        "INSERT INTO stok_maliyet_hareketleri "
                        "(id, tenant_id, urun_id, satir_id, tip, kaynak_tip, kaynak_id, miktar, tutar, "
                        "maliyetsiz_miktar, miktar_sonra, deger_sonra) "
                        "VALUES (:i, :t, :u, :s, :tip, :kt, :kid, :m, :tu, :mm, :ms, :ds)"
                    ),
                    {
                        "i": uuid.uuid4(),
                        "t": tid_b,
                        "u": satir.urun_id,
                        "s": satir.satir_id,
                        "tip": satir.tip,
                        "kt": satir.kaynak_tip,
                        "kid": satir.kaynak_id,
                        "m": satir.miktar,
                        "tu": satir.tutar,
                        "mm": satir.maliyetsiz_miktar,
                        "ms": satir.miktar_sonra,
                        "ds": satir.deger_sonra,
                    },
                )
    except DBAPIError:
        raised = True
    assert raised, "RLS ile farklı tenant'a yazma engellenmeli"

    raised = False
    try:
        async with get_sessionmaker()() as s:
            async with s.begin():
                await set_tenant(s, tid_a)
                await s.execute(text("UPDATE stok_maliyet_hareketleri SET tutar = tutar"))
    except DBAPIError:
        raised = True
    assert raised, "stok_maliyet_hareketleri append-only olmalı"


async def test_stopajli_alis_maliyet_matrah_uzerinden(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant, "mal-stp")
    cari_id = await _cari(client, t)
    urun_id = await _urun(client, t, "D-1")
    await _fatura_onayli(
        client,
        t,
        cari_id,
        [_satir(urun_id=urun_id, miktar="10", birim_fiyat="100", kdv_orani=20, stopaj_turu="serbest_meslek")],
        tip="alis",
    )
    row = (await _rapor(client, t))["D-1"]
    assert Decimal(row["miktar"]) == Decimal("10")
    assert Decimal(row["ortalama_maliyet"]) == Decimal("100")
    assert Decimal(row["stok_degeri"]) == Decimal("1000")

    satis = await _fatura_onayli(
        client, t, cari_id, [_satir(urun_id=urun_id, miktar="4", birim_fiyat="300", kdv_orani=0)]
    )
    kalem = _kalemler_by_kod(_fis_of(await _fisler(client, t), satis["id"]))
    assert kalem["621"] == (Decimal("400"), Decimal("0"))
    assert kalem["153"] == (Decimal("0"), Decimal("400"))
