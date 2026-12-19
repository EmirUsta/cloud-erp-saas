from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from httpx import AsyncClient

TZ = ZoneInfo("Europe/Istanbul")


def _donem() -> tuple[int, int, str]:
    bugun = datetime.now(TZ).date()
    return bugun.year, bugun.month, bugun.isoformat()


async def _urun(client: AsyncClient, h: dict, kod: str, kdv: int, fiyat: str) -> str:
    r = await client.post(
        "/api/stok",
        json={"kod": kod, "ad": f"Ürün {kod}", "birim": "adet", "kdv_orani": kdv, "alis_fiyati": "10", "satis_fiyati": fiyat},
        headers=h,
    )
    assert r.status_code == 201, r.text
    urun_id = r.json()["id"]
    r = await client.post("/api/stok/duzeltme", json={"urun_id": urun_id, "miktar": "10"}, headers=h)
    assert r.status_code == 201, r.text
    return urun_id


async def _kdv(client: AsyncClient, t: dict, yil: int, ay: int) -> dict:
    r = await client.get("/api/beyan/kdv", params={"yil": yil, "ay": ay}, headers=t["headers"])
    assert r.status_code == 200, r.text
    return r.json()


def _oranlar(bolum: dict) -> dict[int, tuple[Decimal, Decimal]]:
    return {o["kdv_orani"]: (Decimal(o["matrah"]), Decimal(o["kdv"])) for o in bolum["oranlar"]}


async def test_perakende_satis_ve_iade_kdv_beyanina_girer(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("beyprk")
    h = t["headers"]
    assert (await client.post("/api/muhasebe/baslat", headers=h)).status_code in (200, 201)
    yil, ay, bugun = _donem()

    a = await _urun(client, h, "BP-A", 20, "120")
    b = await _urun(client, h, "BP-B", 10, "55")
    depo_id = next(d["id"] for d in (await client.get("/api/stok/depolar", headers=h)).json() if d["varsayilan"])
    assert (
        await client.post("/api/kasa/hesaplar", json={"ad": "Kasa", "tip": "kasa"}, headers=h)
    ).status_code == 201

    cari = (await client.post("/api/cari", json={"unvan": "Acme", "tip": "musteri"}, headers=h)).json()["id"]
    r = await client.post(
        "/api/fatura",
        json={
            "tip": "satis",
            "cari_id": cari,
            "tarih": bugun,
            "satirlar": [{"miktar": "1", "birim_fiyat": "1000", "kdv_orani": 20}],
        },
        headers=h,
    )
    assert r.status_code == 201, r.text
    r = await client.post(f"/api/fatura/{r.json()['id']}/onayla", headers=h)
    assert r.status_code == 200, r.text

    ilk = await client.post(
        "/api/perakende/fis",
        json={
            "istemci_id": str(uuid.uuid4()),
            "depo_id": depo_id,
            "satirlar": [{"urun_id": a, "miktar": "2"}, {"urun_id": b, "miktar": "1"}],
            "odeme": {"nakit": "295", "kart": "0"},
        },
        headers=h,
    )
    assert ilk.status_code == 201, ilk.text
    ikinci = await client.post(
        "/api/perakende/fis",
        json={
            "istemci_id": str(uuid.uuid4()),
            "depo_id": depo_id,
            "satirlar": [{"urun_id": a, "miktar": "1"}],
            "odeme": {"nakit": "120", "kart": "0"},
        },
        headers=h,
    )
    assert ikinci.status_code == 201, ikinci.text
    iade = await client.post(f"/api/perakende/fis/{ilk.json()['id']}/iade", headers=h)
    assert iade.status_code == 201, iade.text

    d = await _kdv(client, t, yil, ay)
    satis = _oranlar(d["satis"])
    assert satis[20] == (Decimal("1100.00"), Decimal("220.00"))
    assert satis[10] == (Decimal("0.00"), Decimal("0.00"))
    assert satis[1] == (Decimal("0.00"), Decimal("0.00"))
    assert satis[0] == (Decimal("0.00"), Decimal("0.00"))

    ozet = d["ozet"]
    assert Decimal(ozet["perakende_satis_kdv"]) == Decimal("20.00")
    assert Decimal(ozet["satis_kdv_toplam"]) == Decimal("220.00")
    assert Decimal(ozet["satis_tevkif_toplam"]) == Decimal("0.00")
    assert Decimal(ozet["hesaplanan_kdv"]) == Decimal("220.00")
    assert Decimal(ozet["fark"]) == Decimal("220.00")
    assert Decimal(ozet["odenecek_kdv"]) == Decimal("220.00")

    bos = await _kdv(client, t, 2000, 1)
    assert Decimal(bos["ozet"]["perakende_satis_kdv"]) == Decimal("0.00")
    assert Decimal(bos["ozet"]["satis_kdv_toplam"]) == Decimal("0.00")
