from __future__ import annotations

import io
import subprocess
import tempfile
from pathlib import Path
from decimal import Decimal

from httpx import AsyncClient
from openpyxl import load_workbook


async def _cari(client: AsyncClient, t: dict, unvan: str = "Acme") -> str:
    r = await client.post("/api/cari", json={"unvan": unvan, "tip": "musteri"}, headers=t["headers"])
    assert r.status_code == 201
    return r.json()["id"]


async def _hesap(client: AsyncClient, t: dict) -> str:
    r = await client.post("/api/kasa/hesaplar", json={"ad": "Ana Kasa", "tip": "kasa"}, headers=t["headers"])
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _urun(client: AsyncClient, t: dict) -> str:
    r = await client.post(
        "/api/stok",
        json={"kod": "P1", "ad": "Ürün", "birim": "adet", "kdv_orani": 20, "alis_fiyati": "5", "satis_fiyati": "10"},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _onayli_fatura(client: AsyncClient, t: dict, cari: str, urun: str | None, tip: str = "satis") -> dict:
    r = await client.post(
        "/api/fatura",
        json={
            "tip": tip,
            "cari_id": cari,
            "satirlar": [{"urun_id": urun, "miktar": "3", "birim_fiyat": "100", "kdv_orani": 20}],
        },
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    r = await client.post(f"/api/fatura/{r.json()['id']}/onayla", headers=t["headers"])
    assert r.status_code == 200, r.text
    return r.json()


async def _tahsilat(client, t, hesap, cari, tutar, tarih=None) -> None:
    body = {"hesap_id": hesap, "cari_id": cari, "tutar": tutar}
    if tarih:
        body["tarih"] = tarih
    r = await client.post("/api/kasa/tahsilat", json=body, headers=t["headers"])
    assert r.status_code == 201, r.text


async def test_ekstre_kapanis_esittir_bakiye(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    hesap = await _hesap(client, t)
    await _onayli_fatura(client, t, cari, None)
    await _tahsilat(client, t, hesap, cari, "100")
    r = await client.get(f"/api/rapor/cari-ekstre/{cari}", headers=t["headers"])
    assert r.status_code == 200, r.text
    e = r.json()
    b = await client.get(f"/api/cari-hareket/bakiye/{cari}", headers=t["headers"])
    assert Decimal(e["kapanis_bakiyesi"]) == Decimal(b.json()["bakiye"]) == Decimal("260")
    assert Decimal(e["acilis_bakiyesi"]) == 0
    assert len(e["satirlar"]) == 2
    assert Decimal(e["satirlar"][0]["bakiye"]) == Decimal("360")
    assert Decimal(e["satirlar"][1]["bakiye"]) == Decimal("260")
    assert isinstance(e["kapanis_bakiyesi"], str)


async def test_ekstre_tarih_filtresi_acilis(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    hesap = await _hesap(client, t)
    await _tahsilat(client, t, hesap, cari, "100", "2020-01-15T10:00:00Z")
    await _tahsilat(client, t, hesap, cari, "40", "2020-03-10T10:00:00Z")
    r = await client.get(
        f"/api/rapor/cari-ekstre/{cari}",
        params={"baslangic": "2020-02-01", "bitis": "2020-03-31"},
        headers=t["headers"],
    )
    e = r.json()
    assert Decimal(e["acilis_bakiyesi"]) == Decimal("-100")
    assert len(e["satirlar"]) == 1
    assert Decimal(e["kapanis_bakiyesi"]) == Decimal("-140")
    r = await client.get(
        f"/api/rapor/cari-ekstre/{cari}", params={"bitis": "2020-02-01"}, headers=t["headers"]
    )
    assert Decimal(r.json()["kapanis_bakiyesi"]) == Decimal("-100")


async def test_ekstre_xlsx_pdf(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t, "Şişli Çağrı İğdır Öğüt Ümit")
    await _onayli_fatura(client, t, cari, None)
    r = await client.get(
        f"/api/rapor/cari-ekstre/{cari}", params={"format": "xlsx"}, headers=t["headers"]
    )
    assert r.status_code == 200
    assert "spreadsheetml" in r.headers["content-type"]
    ws = load_workbook(io.BytesIO(r.content)).active
    values = [[c.value for c in row] for row in ws.iter_rows()]
    flat = [v for row in values for v in row]
    assert "Şişli Çağrı İğdır Öğüt Ümit" in flat
    header_row = next(row for row in ws.iter_rows() if row[0].value == "Tarih")
    assert header_row[0].font.bold
    data_row = next(row for row in ws.iter_rows() if row[1].value == "borc")
    assert Decimal(str(data_row[3].value)) == Decimal("360")
    assert data_row[3].number_format == "#,##0.00"
    r = await client.get(
        f"/api/rapor/cari-ekstre/{cari}", params={"format": "pdf"}, headers=t["headers"]
    )
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/pdf")
    assert r.content.startswith(b"%PDF")


async def test_cari_bakiyeler(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    a = await _cari(client, t, "A")
    await _cari(client, t, "B")
    await _onayli_fatura(client, t, a, None)
    r = await client.get("/api/rapor/cari-bakiyeler", headers=t["headers"])
    assert len(r.json()) == 2
    r = await client.get(
        "/api/rapor/cari-bakiyeler", params={"sadece_bakiyeli": "true"}, headers=t["headers"]
    )
    items = r.json()
    assert len(items) == 1 and items[0]["cari_id"] == a and Decimal(items[0]["bakiye"]) == Decimal("360")
    r = await client.get("/api/rapor/cari-bakiyeler", params={"format": "pdf"}, headers=t["headers"])
    assert r.content.startswith(b"%PDF")
    r = await client.get("/api/rapor/cari-bakiyeler", params={"format": "xlsx"}, headers=t["headers"])
    assert load_workbook(io.BytesIO(r.content)).active.max_row == 3


async def test_stok_durumu(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    urun = await _urun(client, t)
    await _onayli_fatura(client, t, cari, urun, tip="alis")
    r = await client.get("/api/rapor/stok-durumu", headers=t["headers"])
    d = r.json()
    assert Decimal(d["satirlar"][0]["bakiye"]) == 3
    assert Decimal(d["satirlar"][0]["deger"]) == Decimal("30")
    assert Decimal(d["toplam_deger"]) == Decimal("30")
    r = await client.get("/api/rapor/stok-durumu", params={"format": "xlsx"}, headers=t["headers"])
    assert load_workbook(io.BytesIO(r.content)).active.max_row == 3


async def test_satis_ozeti_iptal_haric(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    await _onayli_fatura(client, t, cari, None)
    f2 = await _onayli_fatura(client, t, cari, None)
    await client.post(f"/api/fatura/{f2['id']}/iptal", headers=t["headers"])
    await _onayli_fatura(client, t, cari, None, tip="alis")
    r = await client.get("/api/rapor/satis-ozeti", headers=t["headers"])
    o = r.json()
    assert Decimal(o["satis"]["matrah"]) == Decimal("300")
    assert Decimal(o["satis"]["kdv"]) == Decimal("60")
    assert Decimal(o["satis"]["toplam"]) == Decimal("360")
    assert len(o["satis"]["aylik"]) == 1
    assert Decimal(o["alis"]["toplam"]) == Decimal("360")
    r = await client.get(
        "/api/rapor/satis-ozeti", params={"baslangic": "2001-01-01", "bitis": "2001-12-31"}, headers=t["headers"]
    )
    assert Decimal(r.json()["satis"]["toplam"]) == 0
    r = await client.get("/api/rapor/satis-ozeti", params={"format": "xlsx"}, headers=t["headers"])
    assert load_workbook(io.BytesIO(r.content)).active.max_row >= 3


async def test_kasa_ozeti(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    hesap = await _hesap(client, t)
    await _tahsilat(client, t, hesap, cari, "75.5")
    r = await client.get("/api/rapor/kasa-ozeti", headers=t["headers"])
    d = r.json()
    assert len(d["toplamlar"]) == 1 and Decimal(d["toplamlar"][0]["toplam"]) == Decimal("75.5")
    assert len(d["hesaplar"]) == 1


async def test_kasa_ozeti_para_birimi_ayri(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    h1 = await _hesap(client, t)
    r = await client.post(
        "/api/kasa/hesaplar",
        json={"ad": "Dolar", "tip": "banka", "para_birimi": "USD"},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    await _tahsilat(client, t, h1, cari, "100")
    await _tahsilat(client, t, r.json()["id"], cari, "30")
    d = (await client.get("/api/rapor/kasa-ozeti", headers=t["headers"])).json()
    got = {x["para_birimi"]: Decimal(x["toplam"]) for x in d["toplamlar"]}
    assert got == {"TRY": Decimal("100"), "USD": Decimal("30")}


async def test_ekstre_istanbul_gun_siniri(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    hesap = await _hesap(client, t)
    await _tahsilat(client, t, hesap, cari, "10", "2026-10-07T20:30:00Z")
    await _tahsilat(client, t, hesap, cari, "20", "2026-10-07T21:30:00Z")
    gun7 = (
        await client.get(
            f"/api/rapor/cari-ekstre/{cari}",
            params={"baslangic": "2026-10-07", "bitis": "2026-10-07"},
            headers=t["headers"],
        )
    ).json()
    assert [Decimal(x["alacak"]) for x in gun7["satirlar"]] == [Decimal("10")]
    gun8 = (
        await client.get(
            f"/api/rapor/cari-ekstre/{cari}",
            params={"baslangic": "2026-10-08", "bitis": "2026-10-08"},
            headers=t["headers"],
        )
    ).json()
    assert [Decimal(x["alacak"]) for x in gun8["satirlar"]] == [Decimal("20")]
    assert Decimal(gun8["acilis_bakiyesi"]) == Decimal("-10")


async def test_pdf_turkce_karakterler(client: AsyncClient, make_tenant) -> None:
    unvan = "Şişli Çağdaş İnşaat Güneş Öğütücü Ürünleri A.Ş. ığüşöçİĞÜŞÖÇ"
    t = await make_tenant()
    cari = await _cari(client, t, unvan)
    await _onayli_fatura(client, t, cari, None)
    for url in (f"/api/rapor/cari-ekstre/{cari}", "/api/rapor/cari-bakiyeler"):
        r = await client.get(url, params={"format": "pdf"}, headers=t["headers"])
        assert r.status_code == 200
        pdf = Path(tempfile.mkdtemp()) / "r.pdf"
        pdf.write_bytes(r.content)
        out = subprocess.run(
            ["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True, check=True
        ).stdout
        flat = " ".join(out.split())
        assert unvan in flat or "ığüşöçİĞÜŞÖÇ" in flat
        assert "Şişli Çağdaş İnşaat" in flat


async def test_rapor_tenant_izolasyonu(client: AsyncClient, make_tenant) -> None:
    t1 = await make_tenant()
    t2 = await make_tenant()
    cari = await _cari(client, t1)
    hesap = await _hesap(client, t1)
    await _onayli_fatura(client, t1, cari, None)
    await _tahsilat(client, t1, hesap, cari, "10")
    r = await client.get(f"/api/rapor/cari-ekstre/{cari}", headers=t2["headers"])
    assert r.status_code == 404
    assert (await client.get("/api/rapor/cari-bakiyeler", headers=t2["headers"])).json() == []
    assert (await client.get("/api/rapor/stok-durumu", headers=t2["headers"])).json()["satirlar"] == []
    o = (await client.get("/api/rapor/satis-ozeti", headers=t2["headers"])).json()
    assert Decimal(o["satis"]["toplam"]) == 0
    k = (await client.get("/api/rapor/kasa-ozeti", headers=t2["headers"])).json()
    assert k["hesaplar"] == [] and k["toplamlar"] == []
