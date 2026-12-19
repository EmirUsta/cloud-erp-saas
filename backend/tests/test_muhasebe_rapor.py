from __future__ import annotations

from tests.test_musavir import make_musavir

import io
import shutil
import subprocess
import tempfile
import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path

import jwt
import pytest
from httpx import AsyncClient
from openpyxl import load_workbook
from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import get_sessionmaker, set_tenant
from app.modules.muhasebe.service import fis_olustur


def _h(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _tenant_id(t: dict) -> uuid.UUID:
    return uuid.UUID(
        jwt.decode(t["tokens"]["access_token"], get_settings().jwt_secret, algorithms=["HS256"])["tenant_id"]
    )


async def _connect(client: AsyncClient, t: dict, m: dict) -> None:
    r = await client.post("/api/musavir-davet", json={"email": m["email"]}, headers=t["headers"])
    assert r.status_code == 201, r.text
    kod = r.json()["kod"]
    r = await client.post("/api/musavir/davetler/kabul", json={"kod": kod}, headers=m["headers"])
    assert r.status_code == 204, r.text


async def _kur(client: AsyncClient, make_tenant, prefix: str = "mr") -> dict:
    t = await make_tenant(prefix)
    r = await client.post("/api/muhasebe/baslat", headers=t["headers"])
    assert r.status_code == 200, r.text
    return t


def _k(kod: str, borc: str = "0", alacak: str = "0") -> dict:
    return {"hesap_kod": kod, "borc": borc, "alacak": alacak}


async def _fis(t: dict, tarih: str, kalemler: list[dict]) -> None:
    tid = _tenant_id(t)
    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, tid)
            await fis_olustur(s, tid, date.fromisoformat(tarih), "rapor testi", kalemler, "manuel")


async def _veri(t: dict) -> None:
    await _fis(t, "2026-01-15", [_k("102", borc="1000"), _k("600", alacak="1000")])
    await _fis(t, "2026-03-10", [_k("320", borc="200"), _k("102", alacak="200")])
    await _fis(t, "2026-03-20", [_k("101", borc="300"), _k("600", alacak="300")])


def _satir(liste: list[dict], kod: str) -> dict:
    return next(s for s in liste if s["hesap_kod"] == kod)


async def test_mizan_dengeli_tum_donem(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant)
    await _veri(t)
    r = await client.get("/api/muhasebe/mizan", headers=t["headers"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["dengeli"] is True
    assert body["tum"] is False
    assert Decimal(body["toplam"]["donem_borc"]) == Decimal("1500")
    assert Decimal(body["toplam"]["donem_alacak"]) == Decimal("1500")
    assert Decimal(body["toplam"]["kapanis_borc"]) == Decimal(body["toplam"]["kapanis_alacak"])
    s102 = _satir(body["satirlar"], "102")
    assert Decimal(s102["kapanis_borc"]) == Decimal("800")
    assert Decimal(s102["kapanis_alacak"]) == Decimal("0")
    s600 = _satir(body["satirlar"], "600")
    assert Decimal(s600["kapanis_alacak"]) == Decimal("1300")
    assert all(s["hesap_kod"] != "100" for s in body["satirlar"])
    assert isinstance(s102["donem_borc"], str)


async def test_mizan_acilis_filtreli(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant)
    await _veri(t)
    r = await client.get(
        "/api/muhasebe/mizan",
        params={"baslangic": "2026-03-01", "bitis": "2026-03-31"},
        headers=t["headers"],
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["dengeli"] is True
    s102 = _satir(body["satirlar"], "102")
    assert Decimal(s102["acilis_borc"]) == Decimal("1000")
    assert Decimal(s102["acilis_alacak"]) == Decimal("0")
    assert Decimal(s102["donem_borc"]) == Decimal("0")
    assert Decimal(s102["donem_alacak"]) == Decimal("200")
    assert Decimal(s102["kapanis_borc"]) == Decimal("800")
    s600 = _satir(body["satirlar"], "600")
    assert Decimal(s600["acilis_alacak"]) == Decimal("1000")
    assert Decimal(s600["donem_alacak"]) == Decimal("300")
    assert Decimal(s600["kapanis_alacak"]) == Decimal("1300")
    s101 = _satir(body["satirlar"], "101")
    assert Decimal(s101["acilis_borc"]) == Decimal("0")
    assert Decimal(s101["donem_borc"]) == Decimal("300")
    assert Decimal(body["toplam"]["acilis_borc"]) == Decimal("1000")
    assert Decimal(body["toplam"]["acilis_alacak"]) == Decimal("1000")


async def test_mizan_tum_ve_hareketsiz_donem(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant)
    await _veri(t)
    tum = (await client.get("/api/muhasebe/mizan", params={"tum": "true"}, headers=t["headers"])).json()
    assert any(s["hesap_kod"] == "100" for s in tum["satirlar"])
    assert len(tum["satirlar"]) > len((await client.get("/api/muhasebe/mizan", headers=t["headers"])).json()["satirlar"])
    bos = (
        await client.get(
            "/api/muhasebe/mizan",
            params={"baslangic": "2025-01-01", "bitis": "2025-12-31"},
            headers=t["headers"],
        )
    ).json()
    assert bos["satirlar"] == []
    assert bos["dengeli"] is True


async def test_mizan_xlsx_ve_pdf(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant)
    await _veri(t)
    r = await client.get("/api/muhasebe/mizan", params={"format": "xlsx"}, headers=t["headers"])
    assert r.status_code == 200, r.text
    assert "spreadsheetml" in r.headers["content-type"]
    ws = load_workbook(io.BytesIO(r.content)).active
    basliklar = [c.value for c in next(row for row in ws.iter_rows() if row[0].value == "Hesap Kodu")]
    assert basliklar[:3] == ["Hesap Kodu", "Hesap Adı", "Açılış Borç"]
    satir = next(row for row in ws.iter_rows(values_only=True) if row[0] == "102")
    assert float(satir[6]) == 800.0
    genel = next(row for row in ws.iter_rows(values_only=True) if row[0] == "Genel Toplam")
    assert float(genel[4]) == 1500.0 and float(genel[5]) == 1500.0

    r = await client.get("/api/muhasebe/mizan", params={"format": "pdf"}, headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.content.startswith(b"%PDF")
    if shutil.which("pdftotext") is None:
        pytest.skip("pdftotext yok")
    pdf = Path(tempfile.mkdtemp()) / "mizan.pdf"
    pdf.write_bytes(r.content)
    out = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True, check=True).stdout
    flat = " ".join(out.split())
    assert "Alınan Çekler" in flat
    assert "Bankalar" in flat


async def test_defter_kebir_yuruyen_bakiye(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant)
    await _veri(t)
    r = await client.get("/api/muhasebe/defter-kebir/102", headers=t["headers"])
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["normal_bakiye"] == "borc"
    assert d["bakiye_formulu"] == "borc-alacak"
    assert [Decimal(s["bakiye"]) for s in d["satirlar"]] == [Decimal("1000"), Decimal("800")]
    assert [s["bakiye_yonu"] for s in d["satirlar"]] == ["borc", "borc"]
    assert Decimal(d["kapanis_bakiyesi"]) == Decimal("800")
    assert d["kapanis_yonu"] == "borc"

    r = await client.get(
        "/api/muhasebe/defter-kebir/102",
        params={"baslangic": "2026-03-01", "bitis": "2026-03-31"},
        headers=t["headers"],
    )
    d = r.json()
    assert Decimal(d["acilis_bakiyesi"]) == Decimal("1000")
    assert len(d["satirlar"]) == 1
    assert Decimal(d["satirlar"][0]["bakiye"]) == Decimal("800")
    assert Decimal(d["kapanis_bakiyesi"]) == Decimal("800")
    assert Decimal(d["toplam_alacak"]) == Decimal("200")

    d = (await client.get("/api/muhasebe/defter-kebir/600", headers=t["headers"])).json()
    assert d["normal_bakiye"] == "alacak"
    assert d["bakiye_formulu"] == "alacak-borc"
    assert [Decimal(s["bakiye"]) for s in d["satirlar"]] == [Decimal("1000"), Decimal("1300")]
    assert Decimal(d["kapanis_bakiyesi"]) == Decimal("1300")
    assert d["kapanis_yonu"] == "alacak"

    d = (await client.get("/api/muhasebe/defter-kebir/320", headers=t["headers"])).json()
    assert d["normal_bakiye"] == "alacak"
    assert Decimal(d["kapanis_bakiyesi"]) == Decimal("-200")
    assert d["kapanis_yonu"] == "borc"


async def test_defter_kebir_maliyet_hesabi_borc_normal(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant)
    await _fis(t, "2026-03-10", [_k("621", borc="400"), _k("153", alacak="400")])
    d = (await client.get("/api/muhasebe/defter-kebir/621", headers=t["headers"])).json()
    assert d["normal_bakiye"] == "borc"
    assert d["bakiye_formulu"] == "borc-alacak"
    assert Decimal(d["kapanis_bakiyesi"]) == Decimal("400")
    assert d["kapanis_yonu"] == "borc"


async def test_defter_kebir_xlsx_ve_404(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant)
    await _veri(t)
    r = await client.get("/api/muhasebe/defter-kebir/102", params={"format": "xlsx"}, headers=t["headers"])
    assert r.status_code == 200, r.text
    ws = load_workbook(io.BytesIO(r.content)).active
    degerler = [row[0] for row in ws.iter_rows(values_only=True)]
    assert "Hesap Kodu" in degerler
    assert (await client.get("/api/muhasebe/defter-kebir/999", headers=t["headers"])).status_code == 404
    assert (await client.get("/api/muhasebe/defter-kebir/ABC", headers=t["headers"])).status_code == 404


async def test_yevmiye_sirasi_ve_toplam(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant)
    await _veri(t)
    d = (await client.get("/api/muhasebe/yevmiye", headers=t["headers"])).json()
    fis_nolari = [f["fis_no"] for f in d["fisler"]]
    assert fis_nolari == sorted(fis_nolari)
    assert len(d["fisler"]) == 3
    assert [f["tarih"] for f in d["fisler"]] == ["2026-01-15", "2026-03-10", "2026-03-20"]
    for f in d["fisler"]:
        siralar = [k["sira"] for k in f["kalemler"]]
        assert siralar == sorted(siralar)
        assert f["toplam_borc"] == f["toplam_alacak"]
    assert Decimal(d["toplam_borc"]) == Decimal("1500")
    assert d["dengeli"] is True

    r = await client.get("/api/muhasebe/yevmiye", params={"format": "pdf"}, headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.content.startswith(b"%PDF")
    r = await client.get("/api/muhasebe/yevmiye", params={"format": "xlsx"}, headers=t["headers"])
    assert r.status_code == 200, r.text
    ws = load_workbook(io.BytesIO(r.content)).active
    assert any(row[0] == "Dönem Toplamı" for row in ws.iter_rows(values_only=True))


async def test_hesap_ozeti(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant)
    await _veri(t)
    r = await client.get("/api/muhasebe/hesap-ozeti", headers=t["headers"])
    assert r.status_code == 200, r.text
    d = r.json()
    gruplar = {g["grup"]: g for g in d["gruplar"]}
    assert len(gruplar) >= 9
    assert gruplar["1"]["ad"] == "Dönen Varlıklar"
    assert Decimal(gruplar["1"]["borc"]) == Decimal("1300")
    assert Decimal(gruplar["1"]["alacak"]) == Decimal("200")
    assert Decimal(gruplar["1"]["bakiye"]) == Decimal("1100")
    assert gruplar["1"]["bakiye_yonu"] == "borc"
    assert gruplar["1"]["hesap_sayisi"] >= 1
    assert gruplar["6"]["bakiye_yonu"] == "alacak"
    assert Decimal(gruplar["6"]["alacak"]) == Decimal("1300")
    assert Decimal(gruplar["3"]["borc"]) == Decimal("200")
    assert d["dengeli"] is True
    assert Decimal(d["toplam_borc"]) == Decimal(d["toplam_alacak"])


async def test_tenant_izolasyonu(client: AsyncClient, make_tenant) -> None:
    a = await _kur(client, make_tenant, "ra")
    b = await _kur(client, make_tenant, "rb")
    await _veri(a)
    await _fis(b, "2026-03-05", [_k("102", borc="50"), _k("600", alacak="50")])

    mb = (await client.get("/api/muhasebe/mizan", headers=b["headers"])).json()
    assert Decimal(mb["toplam"]["donem_borc"]) == Decimal("50")
    assert [s["hesap_kod"] for s in mb["satirlar"]] == ["102", "600"]

    db = (await client.get("/api/muhasebe/defter-kebir/102", headers=b["headers"])).json()
    assert [Decimal(s["borc"]) for s in db["satirlar"]] == [Decimal("50")]

    yb = (await client.get("/api/muhasebe/yevmiye", headers=b["headers"])).json()
    assert len(yb["fisler"]) == 1

    ma = (await client.get("/api/muhasebe/mizan", headers=a["headers"])).json()
    assert Decimal(ma["toplam"]["donem_borc"]) == Decimal("1500")


async def test_gecersiz_aralik_422(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant)
    r = await client.get(
        "/api/muhasebe/mizan",
        params={"baslangic": "2026-03-31", "bitis": "2026-03-01"},
        headers=t["headers"],
    )
    assert r.status_code == 422


async def test_musavir_salt_okunur_rapor_200(client: AsyncClient, make_tenant, make_musavir) -> None:
    t = await _kur(client, make_tenant)
    await _veri(t)
    m = await make_musavir()
    await _connect(client, t, m)
    r = await client.post(
        f"/api/musavir/firmalar/{_tenant_id(t)}/token", headers=m["headers"]
    )
    assert r.status_code == 200, r.text
    mt = _h(r.json()["access_token"])

    assert (await client.get("/api/muhasebe/mizan", headers=mt)).status_code == 200
    assert (await client.get("/api/muhasebe/mizan", params={"format": "pdf"}, headers=mt)).status_code == 200
    assert (await client.get("/api/muhasebe/defter-kebir/102", headers=mt)).status_code == 200
    assert (await client.get("/api/muhasebe/yevmiye", headers=mt)).status_code == 200
    assert (await client.get("/api/muhasebe/hesap-ozeti", headers=mt)).status_code == 200
    assert (await client.post("/api/muhasebe/fisler", json={"tarih": "2026-03-01", "kalemler": [_k("102", borc="1"), _k("600", alacak="1")]}, headers=mt)).status_code == 403
