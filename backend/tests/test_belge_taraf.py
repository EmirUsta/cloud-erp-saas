from __future__ import annotations

import importlib.util
import shutil
import subprocess
import uuid
from pathlib import Path

import pytest
from httpx import AsyncClient
from lxml import etree
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings

BACKEND_DIR = Path(__file__).resolve().parent.parent
PAROLA = "supersecret1"
TCKN = "10000000146"
EFATURA_NS = {"cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"}

PROFIL = {
    "unvan": "Test AS",
    "vkn": "1234567890",
    "vergi_dairesi": "Kadikoy",
    "adres": "Cadde 1",
    "il": "Istanbul",
    "ilce": "Kadikoy",
    "posta_kodu": "34700",
}
SATIRLAR = [{"miktar": "2", "birim_fiyat": "100", "kdv_orani": 20, "birim": "adet", "aciklama": "Hizmet"}]

needs_pdftotext = pytest.mark.skipif(shutil.which("pdftotext") is None, reason="pdftotext yok")


async def _profil(client: AsyncClient, t: dict, unvan: str = "Test AS") -> None:
    r = await client.put("/api/efatura/firma-profili", json={**PROFIL, "unvan": unvan}, headers=t["headers"])
    assert r.status_code == 200, r.text


async def _cari(
    client: AsyncClient, t: dict, unvan: str = "Alfa Ticaret", vergi_no: str | None = "9876543217"
) -> str:
    r = await client.post(
        "/api/cari",
        json={
            "unvan": unvan,
            "vergi_no": vergi_no,
            "tip": "musteri",
            "vergi_dairesi": "Besiktas",
            "adres": "Eski Cadde 1",
            "il": "Istanbul",
            "ilce": "Besiktas",
            "posta_kodu": "34340",
            "email": "alfa@example.com",
            "telefon": "02121234567",
            **({"ad": unvan.rsplit(" ", 1)[0], "soyad": unvan.rsplit(" ", 1)[1]} if vergi_no and len(vergi_no) == 11 else {}),
        },
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _cari_guncelle(client: AsyncClient, t: dict, cari: str, **alanlar: str) -> None:
    r = await client.patch(f"/api/cari/{cari}", json=alanlar, headers=t["headers"])
    assert r.status_code == 200, r.text


async def _fatura(
    client: AsyncClient, t: dict, cari: str, *, tip: str = "satis", onayla: bool = True
) -> str:
    r = await client.post(
        "/api/fatura",
        json={"tip": tip, "cari_id": cari, "satirlar": SATIRLAR},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    fid = r.json()["id"]
    if onayla:
        r = await client.post(f"/api/fatura/{fid}/onayla", headers=t["headers"])
        assert r.status_code == 200, r.text
    return fid


async def _urun(client: AsyncClient, t: dict) -> str:
    r = await client.post(
        "/api/stok",
        json={"kod": "BT1", "ad": "Urun", "birim": "adet", "kdv_orani": 20, "alis_fiyati": "5", "satis_fiyati": "10"},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _irsaliye_onayli(client: AsyncClient, t: dict, cari: str) -> str:
    urun = await _urun(client, t)
    r = await client.post(
        "/api/stok/duzeltme", json={"urun_id": urun, "miktar": "10"}, headers=t["headers"]
    )
    assert r.status_code == 201, r.text
    r = await client.post(
        "/api/irsaliye",
        json={
            "tip": "satis",
            "cari_id": cari,
            "arac_plaka": "34 ABC 123",
            "satirlar": [{"urun_id": urun, "miktar": "3", "birim": "adet", "birim_fiyat": "100"}],
        },
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    iid = r.json()["id"]
    r = await client.post(f"/api/irsaliye/{iid}/onayla", headers=t["headers"])
    assert r.status_code == 200, r.text
    return iid


async def _tenant_id(client: AsyncClient, t: dict) -> uuid.UUID:
    r = await client.get("/api/auth/me", headers=t["headers"])
    assert r.status_code == 200, r.text
    return uuid.UUID(r.json()["tenant_id"])


async def _efatura_xml(client: AsyncClient, t: dict, fid: str) -> bytes:
    r = await client.get(f"/api/efatura/fatura/{fid}/xml", headers=t["headers"])
    assert r.status_code == 200, r.text
    return r.content


async def _pdf_metni(client: AsyncClient, t: dict, fid: str, tmp_path: Path) -> str:
    r = await client.get(f"/api/fatura/{fid}/pdf", headers=t["headers"])
    assert r.status_code == 200, r.text
    yol = tmp_path / f"{uuid.uuid4().hex}.pdf"
    yol.write_bytes(r.content)
    sonuc = subprocess.run(["pdftotext", "-layout", str(yol), "-"], capture_output=True, text=True, check=True)
    return sonuc.stdout


async def _fatura_detay(client: AsyncClient, t: dict, fid: str) -> dict:
    r = await client.get(f"/api/fatura/{fid}", headers=t["headers"])
    assert r.status_code == 200, r.text
    return r.json()


async def test_onayli_fatura_api_eski_alici_degerini_gosterir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("bt1")
    await _profil(client, t)
    cari = await _cari(client, t)
    fid = await _fatura(client, t, cari)
    await _cari_guncelle(client, t, cari, unvan="Beta Lojistik", adres="Yeni Cadde 9")

    detay = await _fatura_detay(client, t, fid)
    assert detay["alici_bilgi"]["unvan"] == "Alfa Ticaret"
    assert detay["alici_bilgi"]["adres"] == "Eski Cadde 1"
    assert detay["alici_bilgi"]["vergi_no"] == "9876543217"
    assert detay["satici_bilgi"]["unvan"] == "Test AS"
    assert detay["satici_bilgi"]["vergi_no"] == "1234567890"


async def test_onayli_fatura_efatura_xml_eski_alici_degerini_tasir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("bt2")
    await _profil(client, t)
    cari = await _cari(client, t)
    fid = await _fatura(client, t, cari)
    await _cari_guncelle(client, t, cari, unvan="Beta Lojistik", adres="Yeni Cadde 9")

    xml = (await _efatura_xml(client, t, fid)).decode("utf-8")
    assert "Alfa Ticaret" in xml
    assert "Eski Cadde 1" in xml
    assert "Beta Lojistik" not in xml
    assert "Yeni Cadde 9" not in xml


@needs_pdftotext
async def test_onayli_fatura_pdf_eski_alici_degerini_gosterir(client: AsyncClient, make_tenant, tmp_path) -> None:
    t = await make_tenant("bt3")
    await _profil(client, t)
    cari = await _cari(client, t)
    fid = await _fatura(client, t, cari)
    await _cari_guncelle(client, t, cari, unvan="Beta Lojistik")

    metin = await _pdf_metni(client, t, fid, tmp_path)
    assert "Alfa Ticaret" in metin
    assert "Beta Lojistik" not in metin


async def test_onay_sonrasi_satici_profili_degisince_belge_eski_saticiyi_gosterir(
    client: AsyncClient, make_tenant
) -> None:
    t = await make_tenant("bt4")
    await _profil(client, t)
    cari = await _cari(client, t)
    fid = await _fatura(client, t, cari)
    await _profil(client, t, unvan="Yeni Firma AS")

    detay = await _fatura_detay(client, t, fid)
    assert detay["satici_bilgi"]["unvan"] == "Test AS"
    xml = (await _efatura_xml(client, t, fid)).decode("utf-8")
    assert "Test AS" in xml
    assert "Yeni Firma AS" not in xml


async def test_taslak_fatura_canli_cariyi_gosterir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("bt5")
    await _profil(client, t)
    cari = await _cari(client, t)
    fid = await _fatura(client, t, cari, onayla=False)
    await _cari_guncelle(client, t, cari, unvan="Beta Lojistik", adres="Yeni Cadde 9")

    detay = await _fatura_detay(client, t, fid)
    assert detay["durum"] == "taslak"
    assert detay["alici_bilgi"]["unvan"] == "Beta Lojistik"
    assert detay["alici_bilgi"]["adres"] == "Yeni Cadde 9"
    assert detay["satici_bilgi"]["unvan"] == "Test AS"


async def test_onay_sonrasi_cari_degisikligi_onaylanmis_belgeye_yansimaz(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("bt6")
    await _profil(client, t)
    cari = await _cari(client, t)
    fid = await _fatura(client, t, cari, onayla=False)
    await _cari_guncelle(client, t, cari, unvan="Ara Unvan")
    r = await client.post(f"/api/fatura/{fid}/onayla", headers=t["headers"])
    assert r.status_code == 200, r.text
    await _cari_guncelle(client, t, cari, unvan="Son Unvan")

    detay = await _fatura_detay(client, t, fid)
    assert detay["alici_bilgi"]["unvan"] == "Ara Unvan"


async def test_alis_faturasinda_taraflar_rolune_gore_yazilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("bt7")
    await _profil(client, t)
    cari = await _cari(client, t)
    fid = await _fatura(client, t, cari, tip="alis")
    await _cari_guncelle(client, t, cari, unvan="Beta Lojistik")

    detay = await _fatura_detay(client, t, fid)
    assert detay["satici_bilgi"]["unvan"] == "Alfa Ticaret"
    assert detay["alici_bilgi"]["unvan"] == "Test AS"


async def test_onayli_irsaliye_api_ve_xml_eski_alici_degerini_tasir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("bt8")
    await _profil(client, t)
    cari = await _cari(client, t)
    iid = await _irsaliye_onayli(client, t, cari)
    await _cari_guncelle(client, t, cari, unvan="Beta Lojistik", adres="Yeni Cadde 9")

    r = await client.get(f"/api/irsaliye/{iid}", headers=t["headers"])
    assert r.status_code == 200, r.text
    detay = r.json()
    assert detay["alici_bilgi"]["unvan"] == "Alfa Ticaret"
    assert detay["satici_bilgi"]["unvan"] == "Test AS"

    r = await client.get(f"/api/irsaliye/{iid}/xml", headers=t["headers"])
    assert r.status_code == 200, r.text
    xml = r.text
    assert "Alfa Ticaret" in xml
    assert "Beta Lojistik" not in xml
    assert "Yeni Cadde 9" not in xml


async def test_taslak_irsaliye_canli_cariyi_gosterir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("bt9")
    await _profil(client, t)
    cari = await _cari(client, t)
    urun = await _urun(client, t)
    r = await client.post(
        "/api/irsaliye",
        json={
            "tip": "satis",
            "cari_id": cari,
            "satirlar": [{"urun_id": urun, "miktar": "1", "birim": "adet", "birim_fiyat": "100"}],
        },
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    iid = r.json()["id"]
    await _cari_guncelle(client, t, cari, unvan="Beta Lojistik")

    r = await client.get(f"/api/irsaliye/{iid}", headers=t["headers"])
    assert r.json()["durum"] == "taslak"
    assert r.json()["alici_bilgi"]["unvan"] == "Beta Lojistik"


async def test_taslaktan_iptal_edilen_irsaliye_anlik_goruntu_alir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("bt10")
    await _profil(client, t)
    cari = await _cari(client, t)
    urun = await _urun(client, t)
    r = await client.post(
        "/api/irsaliye",
        json={
            "tip": "satis",
            "cari_id": cari,
            "satirlar": [{"urun_id": urun, "miktar": "1", "birim": "adet", "birim_fiyat": "100"}],
        },
        headers=t["headers"],
    )
    iid = r.json()["id"]
    r = await client.post(f"/api/irsaliye/{iid}/iptal", headers=t["headers"])
    assert r.status_code == 200, r.text
    await _cari_guncelle(client, t, cari, unvan="Beta Lojistik")

    r = await client.get(f"/api/irsaliye/{iid}", headers=t["headers"])
    assert r.json()["durum"] == "iptal"
    assert r.json()["alici_bilgi"]["unvan"] == "Alfa Ticaret"


async def test_kvkk_anonimlestirme_onayli_fatura_alicisini_degistirmez(
    client: AsyncClient, make_tenant
) -> None:
    t = await make_tenant("bt11")
    await _profil(client, t)
    cari = await _cari(client, t, unvan="Ayse Yilmaz", vergi_no=TCKN)
    fid = await _fatura(client, t, cari)

    r = await client.post(f"/api/kvkk/cari/{cari}/anonimlestir", json={"parola": PAROLA}, headers=t["headers"])
    assert r.status_code == 200, r.text
    kayit = (await client.get(f"/api/cari/{cari}", headers=t["headers"])).json()
    assert kayit["unvan"] != "Ayse Yilmaz"

    detay = await _fatura_detay(client, t, fid)
    assert detay["alici_bilgi"]["unvan"] == "Ayse Yilmaz"
    assert detay["alici_bilgi"]["vergi_no"] == TCKN
    xml = (await _efatura_xml(client, t, fid)).decode("utf-8")
    assert "Ayse Yilmaz" in xml
    assert TCKN in xml


async def test_backfill_onayli_belgeleri_o_anki_cari_ve_profille_doldurur(client: AsyncClient, make_tenant) -> None:
    spec = importlib.util.spec_from_file_location(
        "migrasyon_0048_belge_taraf", BACKEND_DIR / "alembic" / "versions" / "0048_belge_taraf.py"
    )
    assert spec is not None and spec.loader is not None
    mig = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mig)

    t = await make_tenant("bt12")
    await _profil(client, t)
    cari = await _cari(client, t)
    fid = await _fatura(client, t, cari)
    iid = await _irsaliye_onayli(client, t, cari)
    taslak = await _fatura(client, t, cari, onayla=False)
    tid = await _tenant_id(client, t)

    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tid)})
            await conn.execute(text("UPDATE faturalar SET alici_bilgi = NULL, satici_bilgi = NULL"))
            await conn.execute(text("UPDATE irsaliyeler SET alici_bilgi = NULL, satici_bilgi = NULL"))

        await _cari_guncelle(client, t, cari, unvan="Beta Lojistik")

        async with engine.begin() as conn:
            await conn.run_sync(lambda sync: mig._tenant_doldur(sync, tid))

        async with engine.begin() as conn:
            await conn.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tid)})
            satir = (
                await conn.execute(text("SELECT alici_bilgi->>'unvan', satici_bilgi->>'unvan' FROM faturalar WHERE id = :id"), {"id": fid})
            ).one()
            taslak_satir = (
                await conn.execute(text("SELECT alici_bilgi FROM faturalar WHERE id = :id"), {"id": taslak})
            ).one()
            irs_satir = (
                await conn.execute(text("SELECT alici_bilgi->>'unvan' FROM irsaliyeler WHERE id = :id"), {"id": iid})
            ).one()
    finally:
        await engine.dispose()

    assert satir == ("Beta Lojistik", "Test AS")
    assert taslak_satir == (None,)
    assert irs_satir == ("Beta Lojistik",)
    assert (await _fatura_detay(client, t, fid))["alici_bilgi"]["unvan"] == "Beta Lojistik"
