from __future__ import annotations

import uuid
from decimal import Decimal

from httpx import AsyncClient
from sqlalchemy import event

from app.core.db import get_engine


def _urun(kod: str) -> dict:
    return {
        "kod": kod,
        "ad": f"Urun {kod}",
        "birim": "adet",
        "kdv_orani": 20,
        "alis_fiyati": "10.0000",
        "satis_fiyati": "15.0000",
    }


async def _depo(client: AsyncClient, headers: dict, kod: str) -> str:
    r = await client.post("/api/stok/depolar", json={"kod": kod, "ad": f"Depo {kod}"}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _hareket(client: AsyncClient, headers: dict, urun_id: str, depo_id: str | None, miktar: str) -> None:
    body: dict = {"urun_id": urun_id, "miktar": miktar}
    if depo_id is not None:
        body["depo_id"] = depo_id
    r = await client.post("/api/stok/duzeltme", json=body, headers=headers)
    assert r.status_code == 201, r.text


async def _toplu(client: AsyncClient, headers: dict, params: list[tuple[str, str]] | None = None) -> dict[str, str]:
    r = await client.get("/api/stok/bakiyeler", params=params or [], headers=headers)
    assert r.status_code == 200, r.text
    return {item["urun_id"]: item["bakiye"] for item in r.json()}


async def test_toplu_bakiye_tekil_uc_ile_tutarli(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("toplu")
    h = t["headers"]
    d1 = await _depo(client, h, "D1")
    d2 = await _depo(client, h, "D2")
    u1 = (await client.post("/api/stok", json=_urun("U1"), headers=h)).json()["id"]
    u2 = (await client.post("/api/stok", json=_urun("U2"), headers=h)).json()["id"]
    u3 = (await client.post("/api/stok", json=_urun("U3"), headers=h)).json()["id"]
    await _hareket(client, h, u1, d1, "10.5")
    await _hareket(client, h, u1, d2, "4.25")
    await _hareket(client, h, u1, d2, "-1.25")
    await _hareket(client, h, u2, d2, "7")

    toplu = await _toplu(client, h)
    assert set(toplu) == {u1, u2, u3}
    assert Decimal(toplu[u3]) == 0
    for uid in (u1, u2, u3):
        tekil = await client.get(f"/api/stok/{uid}/bakiye", headers=h)
        assert Decimal(toplu[uid]) == Decimal(tekil.json()["bakiye"])
    assert Decimal(toplu[u1]) == Decimal("13.5")
    assert Decimal(toplu[u2]) == Decimal("7")


async def test_toplu_bakiye_depo_filtresi(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("depo")
    h = t["headers"]
    d1 = await _depo(client, h, "A1")
    d2 = await _depo(client, h, "A2")
    u1 = (await client.post("/api/stok", json=_urun("F1"), headers=h)).json()["id"]
    u2 = (await client.post("/api/stok", json=_urun("F2"), headers=h)).json()["id"]
    await _hareket(client, h, u1, d1, "10")
    await _hareket(client, h, u1, d2, "3")
    await _hareket(client, h, u2, d2, "5")

    birinci = await _toplu(client, h, [("depo_id", d1)])
    assert Decimal(birinci[u1]) == Decimal("10")
    assert Decimal(birinci[u2]) == 0
    ikinci = await _toplu(client, h, [("depo_id", d2)])
    assert Decimal(ikinci[u1]) == Decimal("3")
    assert Decimal(ikinci[u2]) == Decimal("5")
    for uid, depo in ((u1, d1), (u2, d2)):
        tekil = await client.get(f"/api/stok/{uid}/bakiye", params={"depo_id": depo}, headers=h)
        expected = Decimal(tekil.json()["bakiye"])
        got = Decimal((ikinci if depo == d2 else birinci)[uid])
        assert got == expected


async def test_toplu_bakiye_depo_bulunamadi_404(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dyok")
    r = await client.get("/api/stok/bakiyeler", params={"depo_id": str(uuid.uuid4())}, headers=t["headers"])
    assert r.status_code == 404


async def test_toplu_bakiye_urun_id_ve_sayfalama(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("sayfa")
    h = t["headers"]
    d = await _depo(client, h, "S1")
    ids = []
    for i in range(3):
        uid = (await client.post("/api/stok", json=_urun(f"S{i}"), headers=h)).json()["id"]
        await _hareket(client, h, uid, d, str(i + 1))
        ids.append(uid)

    secili = await _toplu(client, h, [("urun_id", ids[0]), ("urun_id", ids[2])])
    assert set(secili) == {ids[0], ids[2]}
    assert Decimal(secili[ids[2]]) == Decimal("3")

    listesi = (await client.get("/api/stok", params={"limit": 2, "offset": 1}, headers=h)).json()
    sayfa = await client.get("/api/stok/bakiyeler", params={"limit": 2, "offset": 1}, headers=h)
    assert [item["urun_id"] for item in sayfa.json()] == [u["id"] for u in listesi]


async def test_toplu_bakiye_tenant_izolasyonu(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("ra")
    b = await make_tenant("rb")
    a_depo = await _depo(client, a["headers"], "RA")
    a_urun = (await client.post("/api/stok", json=_urun("RA1"), headers=a["headers"])).json()["id"]
    await _hareket(client, a["headers"], a_urun, a_depo, "2")
    b_urun = (await client.post("/api/stok", json=_urun("RB1"), headers=b["headers"])).json()["id"]
    await _hareket(client, b["headers"], b_urun, None, "9")

    gorunen = await _toplu(client, a["headers"])
    assert set(gorunen) == {a_urun}
    assert await _toplu(client, a["headers"], [("urun_id", b_urun)]) == {}


async def test_toplu_bakiye_sorgu_sayisi_urun_sayisindan_bagimsiz(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("sorgu")
    h = t["headers"]
    depo = await _depo(client, h, "Q1")
    engine = get_engine().sync_engine
    sorgular: list[str] = []

    def _say(conn, cursor, statement, parameters, context, executemany) -> None:  # noqa: ANN001
        sorgular.append(statement)

    async def _sorgu_sayisi() -> int:
        sorgular.clear()
        event.listen(engine, "before_cursor_execute", _say)
        try:
            r = await client.get("/api/stok/bakiyeler", headers=h)
            assert r.status_code == 200, r.text
        finally:
            event.remove(engine, "before_cursor_execute", _say)
        return len(sorgular)

    for i in range(2):
        uid = (await client.post("/api/stok", json=_urun(f"Q{i}"), headers=h)).json()["id"]
        await _hareket(client, h, uid, depo, "1")
    az = await _sorgu_sayisi()

    for i in range(2, 12):
        uid = (await client.post("/api/stok", json=_urun(f"Q{i}"), headers=h)).json()["id"]
        await _hareket(client, h, uid, depo, "1")
    cok = await _sorgu_sayisi()

    assert az == cok
