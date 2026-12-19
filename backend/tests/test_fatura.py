from __future__ import annotations

import uuid
from decimal import Decimal

from httpx import AsyncClient

from app.domain.tax import DiscountType, LineInput, compute_document, compute_line


async def _cari(client: AsyncClient, t: dict) -> str:
    r = await client.post(
        "/api/cari", json={"unvan": "Acme", "vergi_no": None, "tip": "musteri"}, headers=t["headers"]
    )
    assert r.status_code == 201
    return r.json()["id"]


async def _urun(client: AsyncClient, t: dict, kod: str = "P1") -> str:
    r = await client.post(
        "/api/stok",
        json={
            "kod": kod,
            "ad": "Urun",
            "birim": "adet",
            "kdv_orani": 20,
            "alis_fiyati": "5",
            "satis_fiyati": "10",
        },
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _satir(urun_id: str | None, **kw) -> dict:
    base = {"urun_id": urun_id, "miktar": "3", "birim_fiyat": "100", "kdv_orani": 20}
    base.update(kw)
    return base


async def _fatura(client, t, cari_id, satirlar, tip="satis", **kw) -> dict:
    r = await client.post(
        "/api/fatura",
        json={"tip": tip, "cari_id": cari_id, "satirlar": satirlar, **kw},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _stok_girisi(client: AsyncClient, t: dict, urun_id: str, miktar: str) -> None:
    r = await client.post("/api/stok/duzeltme", json={"urun_id": urun_id, "miktar": miktar}, headers=t["headers"])
    assert r.status_code == 201, r.text


async def _stok(client, t, urun_id) -> Decimal:
    r = await client.get(f"/api/stok/{urun_id}/bakiye", headers=t["headers"])
    assert r.status_code == 200, r.text
    return Decimal(r.json()["bakiye"])


async def _bakiye(client, t, cari_id) -> Decimal:
    r = await client.get(f"/api/cari-hareket/bakiye/{cari_id}", headers=t["headers"])
    return Decimal(r.json()["bakiye"])


async def test_totals_match_tax_module(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    satirlar = [
        _satir(None, miktar="3", birim_fiyat="33.3333", iskonto_yuzde="10"),
        _satir(None, miktar="2", birim_fiyat="50", kdv_orani=10, iskonto_tutar="7.5"),
        _satir(None, miktar="1", birim_fiyat="200", tevkifat_pay=5, tevkifat_payda=10),
    ]
    f = await _fatura(client, t, cari, satirlar)
    lines = [
        compute_line(
            LineInput(Decimal("3"), Decimal("33.3333"), Decimal(20), DiscountType.PERCENT, Decimal("10"))
        ),
        compute_line(
            LineInput(Decimal("2"), Decimal("50"), Decimal(10), DiscountType.AMOUNT, Decimal("7.5"))
        ),
        compute_line(LineInput(Decimal("1"), Decimal("200"), Decimal(20), withholding=(5, 10))),
    ]
    doc = compute_document(lines)
    assert Decimal(f["matrah"]) == doc.taxable
    assert Decimal(f["kdv_toplam"]) == doc.kdv
    assert Decimal(f["tevkifat_toplam"]) == doc.withholding_kdv
    assert Decimal(f["genel_toplam"]) == doc.grand_total
    assert f["durum"] == "taslak" and f["no"] is None
    assert [Decimal(s["toplam"]) for s in f["satirlar"]] == [x.total for x in lines]


async def test_satis_onay_iptal(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    urun = await _urun(client, t)
    await _stok_girisi(client, t, urun, "3")
    f = await _fatura(client, t, cari, [_satir(urun)])
    total = Decimal(f["genel_toplam"])
    assert total == Decimal("360")
    r = await client.post(f"/api/fatura/{f['id']}/onayla", headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.json()["durum"] == "onayli"
    assert r.json()["no"].startswith("SAT") and len(r.json()["no"]) == 16
    assert await _stok(client, t, urun) == 0
    assert await _bakiye(client, t, cari) == total
    r = await client.post(f"/api/fatura/{f['id']}/iptal", headers=t["headers"])
    assert r.status_code == 200 and r.json()["durum"] == "iptal"
    assert await _stok(client, t, urun) == Decimal("3")
    assert await _bakiye(client, t, cari) == 0
    hl = await client.get("/api/cari-hareket", params={"cari_id": cari}, headers=t["headers"])
    assert len(hl.json()) == 2
    again = await client.post(f"/api/fatura/{f['id']}/iptal", headers=t["headers"])
    assert again.status_code == 409


async def test_alis_onay_iptal(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    urun = await _urun(client, t)
    f = await _fatura(client, t, cari, [_satir(urun)], tip="alis")
    r = await client.post(f"/api/fatura/{f['id']}/onayla", headers=t["headers"])
    assert r.json()["no"].startswith("ALS")
    assert await _stok(client, t, urun) == Decimal("3")
    assert await _bakiye(client, t, cari) == Decimal("-360")
    await client.post(f"/api/fatura/{f['id']}/iptal", headers=t["headers"])
    assert await _stok(client, t, urun) == 0
    assert await _bakiye(client, t, cari) == 0


async def test_taslak_patch_delete_and_onayli_409(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    f = await _fatura(client, t, cari, [_satir(None)])
    p = await client.patch(
        f"/api/fatura/{f['id']}",
        json={"aciklama": "x", "satirlar": [_satir(None, miktar="1", birim_fiyat="10")]},
        headers=t["headers"],
    )
    assert p.status_code == 200, p.text
    assert p.json()["aciklama"] == "x" and Decimal(p.json()["genel_toplam"]) == Decimal("12")
    assert len(p.json()["satirlar"]) == 1
    d = await client.delete(f"/api/fatura/{f['id']}", headers=t["headers"])
    assert d.status_code == 204
    assert (await client.get(f"/api/fatura/{f['id']}", headers=t["headers"])).status_code == 404

    g = await _fatura(client, t, cari, [_satir(None)])
    assert (await client.post(f"/api/fatura/{g['id']}/onayla", headers=t["headers"])).status_code == 200
    assert (await client.patch(f"/api/fatura/{g['id']}", json={"aciklama": "y"}, headers=t["headers"])).status_code == 409
    assert (await client.delete(f"/api/fatura/{g['id']}", headers=t["headers"])).status_code == 409
    assert (await client.post(f"/api/fatura/{g['id']}/onayla", headers=t["headers"])).status_code == 409
    assert (await client.post(f"/api/fatura/{f['id']}/iptal", headers=t["headers"])).status_code == 404


async def test_taslak_iptal_409(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    f = await _fatura(client, t, cari, [_satir(None)])
    assert (await client.post(f"/api/fatura/{f['id']}/iptal", headers=t["headers"])).status_code == 409


async def test_numbering_sequential_per_tenant(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("a")
    b = await make_tenant("b")
    nos: dict[str, list[str]] = {"a": [], "b": []}
    for key, t in (("a", a), ("b", b), ("a", a), ("b", b), ("a", a)):
        cari = await _cari(client, t)
        f = await _fatura(client, t, cari, [_satir(None)])
        r = await client.post(f"/api/fatura/{f['id']}/onayla", headers=t["headers"])
        nos[key].append(r.json()["no"])
    assert [n[-6:] for n in nos["a"]] == ["000001", "000002", "000003"]
    assert [n[-6:] for n in nos["b"]] == ["000001", "000002"]
    cari = await _cari(client, a)
    f = await _fatura(client, a, cari, [_satir(None)], tip="alis")
    r = await client.post(f"/api/fatura/{f['id']}/onayla", headers=a["headers"])
    assert r.json()["no"].endswith("000000001") and r.json()["no"].startswith("ALS")


async def test_onay_failure_rolls_back_everything(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    urun = await _urun(client, t)
    await _stok_girisi(client, t, urun, "10")
    f = await _fatura(client, t, cari, [_satir(urun), _satir(str(uuid.uuid4()))])
    r = await client.post(f"/api/fatura/{f['id']}/onayla", headers=t["headers"])
    assert r.status_code == 422
    assert await _stok(client, t, urun) == Decimal("10")
    assert await _bakiye(client, t, cari) == 0
    got = await client.get(f"/api/fatura/{f['id']}", headers=t["headers"])
    assert got.json()["durum"] == "taslak" and got.json()["no"] is None
    hl = await client.get("/api/cari-hareket", params={"cari_id": cari}, headers=t["headers"])
    assert hl.json() == []
    ok = await _fatura(client, t, cari, [_satir(urun)])
    r = await client.post(f"/api/fatura/{ok['id']}/onayla", headers=t["headers"])
    assert r.json()["no"].endswith("000000001")


async def test_tenant_isolation(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("a")
    b = await make_tenant("b")
    cari = await _cari(client, a)
    f = await _fatura(client, a, cari, [_satir(None)])
    assert (await client.get(f"/api/fatura/{f['id']}", headers=b["headers"])).status_code == 404
    assert (await client.get("/api/fatura", headers=b["headers"])).json() == []
    assert (await client.post(f"/api/fatura/{f['id']}/onayla", headers=b["headers"])).status_code == 404
    assert (await client.delete(f"/api/fatura/{f['id']}", headers=b["headers"])).status_code == 404
    r = await client.post(
        "/api/fatura",
        json={"tip": "satis", "cari_id": cari, "satirlar": [_satir(None)]},
        headers=b["headers"],
    )
    assert r.status_code == 404
    assert (await client.get(f"/api/fatura/{f['id']}", headers=a["headers"])).json()["durum"] == "taslak"


async def test_validation(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    for bad in (
        _satir(None, kdv_orani=18),
        _satir(None, iskonto_yuzde="10", iskonto_tutar="1"),
        _satir(None, tevkifat_pay=5),
        _satir(None, iskonto_tutar="999999"),
    ):
        r = await client.post(
            "/api/fatura",
            json={"tip": "satis", "cari_id": cari, "satirlar": [bad]},
            headers=t["headers"],
        )
        assert r.status_code == 422
