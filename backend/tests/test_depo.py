from __future__ import annotations

import io
import os
import subprocess
import sys
import uuid
from decimal import Decimal
from pathlib import Path

import pytest
from httpx import AsyncClient
from openpyxl import Workbook
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import get_settings
from app.core.db import get_sessionmaker, set_tenant
from app.modules.stok.models import StokHareket
from tests.test_muhasebe_cekirdek import _connect, _tenant_id, _tenant_token, make_musavir

BACKEND_DIR = Path(__file__).resolve().parent.parent
PRE_DEPO_REV = "0016_cek_kaynak"


async def _urun(client: AsyncClient, t: dict, kod: str = "P1") -> str:
    r = await client.post(
        "/api/stok",
        json={"kod": kod, "ad": "Urun", "birim": "adet", "kdv_orani": 20, "alis_fiyati": "5", "satis_fiyati": "10"},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _cari(client: AsyncClient, t: dict) -> str:
    r = await client.post(
        "/api/cari", json={"unvan": "Acme", "vergi_no": None, "tip": "musteri"}, headers=t["headers"]
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _depo(client: AsyncClient, t: dict, kod: str, **over) -> dict:
    body = {"kod": kod, "ad": f"Depo {kod}"}
    body.update(over)
    r = await client.post("/api/stok/depolar", json=body, headers=t["headers"])
    assert r.status_code == 201, r.text
    return r.json()


async def _duzeltme(client: AsyncClient, t: dict, urun: str, miktar: str, depo: str | None = None):
    body = {"urun_id": urun, "miktar": miktar}
    if depo is not None:
        body["depo_id"] = depo
    r = await client.post("/api/stok/duzeltme", json=body, headers=t["headers"])
    assert r.status_code == 201, r.text
    return r.json()


async def _bakiye(client: AsyncClient, t: dict, urun: str, depo: str | None = None) -> dict:
    params = {"depo_id": depo} if depo is not None else None
    r = await client.get(f"/api/stok/{urun}/bakiye", params=params, headers=t["headers"])
    assert r.status_code == 200, r.text
    return r.json()


async def _merkez(client: AsyncClient, t: dict) -> str:
    depolar = (await client.get("/api/stok/depolar", headers=t["headers"])).json()
    return next(d["id"] for d in depolar if d["varsayilan"])


async def _hareketler(t: dict, urun: str) -> list[StokHareket]:
    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, uuid.UUID(await _tenant_id(t)))
            rows = await s.scalars(select(StokHareket).where(StokHareket.urun_id == uuid.UUID(urun)))
            return list(rows.all())


async def _erp_ozet(engine) -> dict[tuple[str, str], Decimal]:
    async with engine.connect() as conn:
        rows = await conn.execute(
            text("SELECT tenant_id, urun_id, sum(miktar) FROM stok_hareketleri GROUP BY tenant_id, urun_id")
        )
        return {(str(r[0]), str(r[1])): Decimal(r[2]) for r in rows}


@pytest.mark.skipif(
    os.environ.get("MIGRATION_ROUNDTRIP") != "1",
    reason="veritabanını geri alıp yükseltir; yalnızca MIGRATION_ROUNDTRIP=1 ile çalışır",
)
async def test_migration_roundtrip_preserves_balances() -> None:
    engine = create_async_engine(get_settings().database_url)
    try:
        onceki = await _erp_ozet(engine)
        try:
            subprocess.run(
                [sys.executable, "-m", "alembic", "downgrade", PRE_DEPO_REV], cwd=BACKEND_DIR, check=True
            )
        finally:
            subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND_DIR, check=True)
        sonra = await _erp_ozet(engine)
        assert sonra == onceki
        async with engine.connect() as conn:
            cift_varsayilan = await conn.scalar(
                text("SELECT count(*) FROM (SELECT tenant_id FROM depolar WHERE varsayilan GROUP BY tenant_id HAVING count(*) <> 1) x")
            )
            hatali_hareket = await conn.scalar(
                text(
                    "SELECT count(*) FROM stok_hareketleri h JOIN depolar d ON d.id = h.depo_id "
                    "WHERE d.tenant_id <> h.tenant_id OR NOT d.varsayilan"
                )
            )
            hatali_satir = await conn.scalar(
                text(
                    "SELECT count(*) FROM fatura_satirlari s JOIN depolar d ON d.id = s.depo_id "
                    "WHERE d.tenant_id <> s.tenant_id"
                )
            )
        assert cift_varsayilan == 0
        assert hatali_hareket == 0
        assert hatali_satir == 0
    finally:
        await engine.dispose()


async def test_varsayilan_depo_ilk_ihtiyacta_olusur(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    assert (await client.get("/api/stok/depolar", headers=t["headers"])).json() == []
    urun = await _urun(client, t)
    hareket = await _duzeltme(client, t, urun, "5")
    depolar = (await client.get("/api/stok/depolar", headers=t["headers"])).json()
    assert [(d["kod"], d["varsayilan"], d["aktif"]) for d in depolar] == [("MERKEZ", True, True)]
    assert hareket["depo_id"] == depolar[0]["id"]


async def test_depo_crud_ve_tek_varsayilan(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    d1 = await _depo(client, t, "D1")
    assert d1["varsayilan"] is True
    d2 = await _depo(client, t, "D2", varsayilan=True)
    assert d2["varsayilan"] is True
    liste = {d["kod"]: d for d in (await client.get("/api/stok/depolar", headers=t["headers"])).json()}
    assert liste["D1"]["varsayilan"] is False and liste["D2"]["varsayilan"] is True
    assert (await client.post("/api/stok/depolar", json={"kod": "D1", "ad": "x"}, headers=t["headers"])).status_code == 409
    assert (await client.patch(f"/api/stok/depolar/{d2['id']}", json={"varsayilan": False}, headers=t["headers"])).status_code == 422
    assert (await client.patch(f"/api/stok/depolar/{d2['id']}", json={"aktif": False}, headers=t["headers"])).status_code == 422
    r = await client.patch(f"/api/stok/depolar/{d1['id']}", json={"varsayilan": True, "adres": "Ankara"}, headers=t["headers"])
    assert r.status_code == 200 and r.json()["varsayilan"] is True and r.json()["adres"] == "Ankara"
    liste = (await client.get("/api/stok/depolar", headers=t["headers"])).json()
    assert sum(1 for d in liste if d["varsayilan"]) == 1
    assert (await client.patch(f"/api/stok/depolar/{d2['id']}", json={"aktif": False}, headers=t["headers"])).status_code == 200
    sil = await client.delete(f"/api/stok/depolar/{d2['id']}", headers=t["headers"])
    assert sil.status_code == 200 and sil.json()["islem"] == "silindi"
    assert (await client.delete(f"/api/stok/depolar/{d1['id']}", headers=t["headers"])).status_code == 422
    assert (await client.get(f"/api/stok/depolar/{uuid.uuid4()}", headers=t["headers"])).status_code == 404


async def test_kullanilan_depo_silinmez_pasiflesir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    urun = await _urun(client, t)
    await _duzeltme(client, t, urun, "1")
    d2 = await _depo(client, t, "D2")
    await _duzeltme(client, t, urun, "2", d2["id"])
    sil = await client.delete(f"/api/stok/depolar/{d2['id']}", headers=t["headers"])
    assert sil.status_code == 200 and sil.json()["islem"] == "pasiflestirildi"
    got = (await client.get(f"/api/stok/depolar/{d2['id']}", headers=t["headers"])).json()
    assert got["aktif"] is False
    assert Decimal((await _bakiye(client, t, urun, d2["id"]))["bakiye"]) == Decimal("2")


async def test_depo_bakiyesi_ve_toplam(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    urun = await _urun(client, t)
    await _duzeltme(client, t, urun, "10")
    merkez = await _merkez(client, t)
    d2 = await _depo(client, t, "D2")
    await _duzeltme(client, t, urun, "4", d2["id"])
    toplam = await _bakiye(client, t, urun)
    assert Decimal(toplam["bakiye"]) == Decimal("14") and toplam["depo_id"] is None
    kirilim = {d["depo_id"]: Decimal(d["bakiye"]) for d in toplam["depolar"]}
    assert kirilim == {merkez: Decimal("10"), d2["id"]: Decimal("4")}
    tek = await _bakiye(client, t, urun, d2["id"])
    assert Decimal(tek["bakiye"]) == Decimal("4") and tek["depolar"] is None and tek["depo_id"] == d2["id"]


async def test_transfer_tek_transaction_ve_bakiye(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    urun = await _urun(client, t)
    await _duzeltme(client, t, urun, "10")
    merkez = await _merkez(client, t)
    d2 = await _depo(client, t, "D2")
    r = await client.post(
        "/api/stok/transfer",
        json={"urun_id": urun, "kaynak_depo_id": merkez, "hedef_depo_id": d2["id"], "miktar": "3", "aciklama": "sevk"},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert Decimal(body["kaynak_bakiye"]) == Decimal("7") and Decimal(body["hedef_bakiye"]) == Decimal("3")
    assert Decimal((await _bakiye(client, t, urun))["bakiye"]) == Decimal("10")
    hs = await _hareketler(t, urun)
    transfer = [h for h in hs if h.kaynak_tip == "transfer"]
    assert len(transfer) == 2 and {h.kaynak_id for h in transfer} == {uuid.UUID(body["transfer_id"])}
    assert sorted((str(h.depo_id), h.miktar) for h in transfer) == sorted(
        [(merkez, Decimal("-3")), (d2["id"], Decimal("3"))]
    )


async def test_transfer_hatalari_hareket_yazmaz(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    urun = await _urun(client, t)
    await _duzeltme(client, t, urun, "10")
    merkez = await _merkez(client, t)
    d2 = await _depo(client, t, "D2")
    onceki = len(await _hareketler(t, urun))

    def body(**over) -> dict:
        base = {"urun_id": urun, "kaynak_depo_id": merkez, "hedef_depo_id": d2["id"], "miktar": "1"}
        base.update(over)
        return base

    assert (await client.post("/api/stok/transfer", json=body(hedef_depo_id=merkez), headers=t["headers"])).status_code == 422
    assert (await client.post("/api/stok/transfer", json=body(miktar="0"), headers=t["headers"])).status_code == 422
    assert (await client.post("/api/stok/transfer", json=body(miktar="-1"), headers=t["headers"])).status_code == 422
    assert (await client.post("/api/stok/transfer", json=body(hedef_depo_id=str(uuid.uuid4())), headers=t["headers"])).status_code == 422
    assert (await client.patch(f"/api/stok/depolar/{d2['id']}", json={"aktif": False}, headers=t["headers"])).status_code == 200
    assert (await client.post("/api/stok/transfer", json=body(), headers=t["headers"])).status_code == 422
    assert len(await _hareketler(t, urun)) == onceki

    await client.patch(f"/api/stok/depolar/{d2['id']}", json={"aktif": True}, headers=t["headers"])
    r = await client.post("/api/stok/transfer", json=body(miktar="25"), headers=t["headers"])
    assert r.status_code == 201
    assert Decimal(r.json()["kaynak_bakiye"]) == Decimal("-15")


async def test_fatura_satir_depo_onay_iptal(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    urun = await _urun(client, t)
    await _duzeltme(client, t, urun, "100")
    d2 = await _depo(client, t, "D2")
    await _duzeltme(client, t, urun, "10", d2["id"])
    r = await client.post(
        "/api/fatura",
        json={
            "tip": "satis",
            "cari_id": cari,
            "satirlar": [{"urun_id": urun, "miktar": "3", "birim_fiyat": "100", "kdv_orani": 20, "depo_id": d2["id"]}],
        },
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    fid = r.json()["id"]
    assert r.json()["satirlar"][0]["depo_id"] == d2["id"]
    assert (await client.post(f"/api/fatura/{fid}/onayla", headers=t["headers"])).status_code == 200
    assert Decimal((await _bakiye(client, t, urun, d2["id"]))["bakiye"]) == Decimal("7")
    assert Decimal((await _bakiye(client, t, urun))["bakiye"]) == Decimal("107")
    assert (await client.post(f"/api/fatura/{fid}/iptal", headers=t["headers"])).status_code == 200
    assert Decimal((await _bakiye(client, t, urun, d2["id"]))["bakiye"]) == Decimal("10")
    assert Decimal((await _bakiye(client, t, urun))["bakiye"]) == Decimal("110")


async def test_fatura_baslik_depo_ve_eski_tarz_varsayilan(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    urun = await _urun(client, t)
    await _duzeltme(client, t, urun, "50")
    merkez = await _merkez(client, t)
    d2 = await _depo(client, t, "D2")
    d3 = await _depo(client, t, "D3")

    def satir(**over) -> dict:
        base = {"urun_id": urun, "miktar": "1", "birim_fiyat": "10", "kdv_orani": 20}
        base.update(over)
        return base

    r = await client.post(
        "/api/fatura",
        json={
            "tip": "satis",
            "cari_id": cari,
            "depo_id": d2["id"],
            "satirlar": [satir(), satir(depo_id=d3["id"])],
        },
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    assert [s["depo_id"] for s in r.json()["satirlar"]] == [d2["id"], d3["id"]]

    eski = await client.post(
        "/api/fatura", json={"tip": "satis", "cari_id": cari, "satirlar": [satir(miktar="2")]}, headers=t["headers"]
    )
    assert eski.status_code == 201, eski.text
    assert eski.json()["satirlar"][0]["depo_id"] == merkez
    assert (await client.post(f"/api/fatura/{eski.json()['id']}/onayla", headers=t["headers"])).status_code == 200
    assert Decimal((await _bakiye(client, t, urun, merkez))["bakiye"]) == Decimal("48")

    pasif = await client.post(
        "/api/fatura",
        json={"tip": "satis", "cari_id": cari, "satirlar": [satir(depo_id=str(uuid.uuid4()))]},
        headers=t["headers"],
    )
    assert pasif.status_code == 422


async def test_fatura_onayi_pasif_depoya_yazmaz(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    urun = await _urun(client, t)
    await _duzeltme(client, t, urun, "5")
    d2 = await _depo(client, t, "D2")
    r = await client.post(
        "/api/fatura",
        json={"tip": "satis", "cari_id": cari, "depo_id": d2["id"], "satirlar": [{"urun_id": urun, "miktar": "1", "birim_fiyat": "10", "kdv_orani": 20}]},
        headers=t["headers"],
    )
    fid = r.json()["id"]
    await client.patch(f"/api/stok/depolar/{d2['id']}", json={"aktif": False}, headers=t["headers"])
    onay = await client.post(f"/api/fatura/{fid}/onayla", headers=t["headers"])
    assert onay.status_code == 422
    assert Decimal((await _bakiye(client, t, urun))["bakiye"]) == Decimal("5")


async def test_duzeltme_depo_ve_geriye_uyumluluk(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    urun = await _urun(client, t)
    eski = await _duzeltme(client, t, urun, "-1")
    merkez = await _merkez(client, t)
    assert eski["depo_id"] == merkez
    d2 = await _depo(client, t, "D2")
    yeni = await _duzeltme(client, t, urun, "2", d2["id"])
    assert yeni["depo_id"] == d2["id"]
    await client.patch(f"/api/stok/depolar/{d2['id']}", json={"aktif": False}, headers=t["headers"])
    r = await client.post(
        "/api/stok/duzeltme", json={"urun_id": urun, "miktar": "1", "depo_id": d2["id"]}, headers=t["headers"]
    )
    assert r.status_code == 422
    assert Decimal((await _bakiye(client, t, urun))["bakiye"]) == Decimal("1")


async def test_stok_durumu_depo_filtresi(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    urun = await _urun(client, t)
    await _duzeltme(client, t, urun, "10")
    merkez = await _merkez(client, t)
    d2 = await _depo(client, t, "D2")
    await _duzeltme(client, t, urun, "4", d2["id"])

    tum = (await client.get("/api/rapor/stok-durumu", headers=t["headers"])).json()
    satir = next(s for s in tum["satirlar"] if s["urun_id"] == urun)
    assert Decimal(satir["bakiye"]) == Decimal("14") and Decimal(tum["toplam_deger"]) == Decimal("140")
    assert {d["depo_id"] for d in satir["depolar"]} == {merkez, d2["id"]}
    assert tum["depo_id"] is None
    for alan in ("kod", "ad", "birim", "satis_fiyati", "deger"):
        assert alan in satir

    filtreli = (await client.get("/api/rapor/stok-durumu", params={"depo_id": d2["id"]}, headers=t["headers"])).json()
    f_satir = next(s for s in filtreli["satirlar"] if s["urun_id"] == urun)
    assert Decimal(f_satir["bakiye"]) == Decimal("4")
    assert [d["depo_id"] for d in f_satir["depolar"]] == [d2["id"]]
    assert filtreli["depo_id"] == d2["id"]
    assert (await client.get("/api/rapor/stok-durumu", params={"depo_id": str(uuid.uuid4())}, headers=t["headers"])).status_code == 404


async def test_goc_acilis_varsayilan_depoya(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    wb = Workbook()
    ws = wb.active
    for row in [["Kod", "Ad", "Açılış Miktarı"], ["GD1", "Urun", "7"]]:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    r = await client.post(
        "/api/goc/uygula/stok",
        files={"dosya": ("a.xlsx", buf.getvalue(), "application/octet-stream")},
        headers=t["headers"],
    )
    assert r.status_code == 200, r.text
    urun = next(x for x in (await client.get("/api/stok", headers=t["headers"])).json() if x["kod"] == "GD1")["id"]
    merkez = await _merkez(client, t)
    hs = await _hareketler(t, urun)
    assert len(hs) == 1 and hs[0].kaynak_tip == "acilis" and str(hs[0].depo_id) == merkez


async def test_tenant_izolasyonu_depo(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("a")
    b = await make_tenant("b")
    urun_a = await _urun(client, a)
    urun_b = await _urun(client, b)
    cari_b = await _cari(client, b)
    await _duzeltme(client, b, urun_b, "5")
    await _duzeltme(client, a, urun_a, "1")
    depo_a = await _depo(client, a, "DA")
    merkez_b = await _merkez(client, b)

    assert all(d["id"] != depo_a["id"] for d in (await client.get("/api/stok/depolar", headers=b["headers"])).json())
    assert (await client.get(f"/api/stok/depolar/{depo_a['id']}", headers=b["headers"])).status_code == 404
    assert (await client.get(f"/api/stok/{urun_b}/bakiye", params={"depo_id": depo_a["id"]}, headers=b["headers"])).status_code == 404
    assert (await client.get("/api/rapor/stok-durumu", params={"depo_id": depo_a["id"]}, headers=b["headers"])).status_code == 404
    assert (await client.post("/api/stok/duzeltme", json={"urun_id": urun_b, "miktar": "1", "depo_id": depo_a["id"]}, headers=b["headers"])).status_code == 422
    assert (
        await client.post(
            "/api/stok/transfer",
            json={"urun_id": urun_b, "kaynak_depo_id": merkez_b, "hedef_depo_id": depo_a["id"], "miktar": "1"},
            headers=b["headers"],
        )
    ).status_code == 422
    fr = await client.post(
        "/api/fatura",
        json={"tip": "satis", "cari_id": cari_b, "satirlar": [{"urun_id": urun_b, "miktar": "1", "birim_fiyat": "10", "kdv_orani": 20, "depo_id": depo_a["id"]}]},
        headers=b["headers"],
    )
    assert fr.status_code == 422
    assert (await client.patch(f"/api/stok/depolar/{depo_a['id']}", json={"ad": "x"}, headers=b["headers"])).status_code == 404
    assert Decimal((await _bakiye(client, a, urun_a))["bakiye"]) == Decimal("1")
    assert Decimal((await _bakiye(client, b, urun_b))["bakiye"]) == Decimal("5")


async def test_musavir_salt_okunur_depo(client: AsyncClient, make_tenant, make_musavir) -> None:
    t = await make_tenant("dep")
    urun = await _urun(client, t)
    await _duzeltme(client, t, urun, "3")
    depo = await _depo(client, t, "D2")
    m = await make_musavir()
    await _connect(client, t, m)
    headers = await _tenant_token(client, m, t)
    assert (await client.get("/api/stok/depolar", headers=headers)).status_code == 200
    assert (await client.get(f"/api/stok/depolar/{depo['id']}", headers=headers)).status_code == 200
    assert (await client.get(f"/api/stok/{urun}/bakiye", params={"depo_id": depo["id"]}, headers=headers)).status_code == 200
    assert (await client.get("/api/rapor/stok-durumu", params={"depo_id": depo["id"]}, headers=headers)).status_code == 200
    assert (await client.post("/api/stok/depolar", json={"kod": "X", "ad": "x"}, headers=headers)).status_code == 403
    assert (await client.patch(f"/api/stok/depolar/{depo['id']}", json={"ad": "y"}, headers=headers)).status_code == 403
    assert (await client.delete(f"/api/stok/depolar/{depo['id']}", headers=headers)).status_code == 403
    assert (
        await client.post(
            "/api/stok/transfer",
            json={"urun_id": urun, "kaynak_depo_id": await _merkez(client, t), "hedef_depo_id": depo["id"], "miktar": "1"},
            headers=headers,
        )
    ).status_code == 403
