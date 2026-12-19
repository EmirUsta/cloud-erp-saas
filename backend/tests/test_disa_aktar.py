from __future__ import annotations

import csv
import io
import json
import zipfile

import pytest
from httpx import AsyncClient
from openpyxl import load_workbook

from app.core import ratelimit
from app.core.config import get_settings
from app.core.models import Base
from app.modules.disa_aktar.service import _gizli_kolon_mu
from tests.test_musavir import _connect, _tenant_token, make_musavir  # noqa: F401

GIZLI = {"password_hash", "token_version", "kod_hash", "token_hash"}
XLSX = "tum_veri.xlsx"
PROFIL = {
    "unvan": "Test AS",
    "vkn": "1234567890",
    "vergi_dairesi": "Kadikoy",
    "adres": "Cadde 1",
    "il": "Istanbul",
    "ilce": "Kadikoy",
}


async def _cari_ve_fatura(client: AsyncClient, t: dict, unvan: str, vergi_no: str | None = "9876543217") -> str:
    h = t["headers"]
    r = await client.post("/api/cari", json={"unvan": unvan, "vergi_no": vergi_no, "tip": "musteri"}, headers=h)
    assert r.status_code == 201, r.text
    cari = r.json()["id"]
    r = await client.post(
        "/api/fatura",
        json={"tip": "satis", "cari_id": cari, "satirlar": [{"miktar": "3", "birim_fiyat": "100", "kdv_orani": 20, "birim": "adet", "aciklama": "Mal"}]},
        headers=h,
    )
    assert r.status_code == 201, r.text
    fid = r.json()["id"]
    r = await client.post(f"/api/fatura/{fid}/onayla", headers=h)
    assert r.status_code == 200, r.text
    return fid


async def _zip(client: AsyncClient, t: dict) -> zipfile.ZipFile:
    r = await client.get("/api/disa-aktar/tam", headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/zip"
    assert "attachment" in r.headers["content-disposition"]
    assert r.content[:4] == b"PK\x03\x04"
    return zipfile.ZipFile(io.BytesIO(r.content))


def _csv(zf: zipfile.ZipFile, ad: str) -> tuple[list[str], list[list[str]]]:
    raw = zf.read(ad)
    assert raw.startswith(b"\xef\xbb\xbf")
    satirlar = list(csv.reader(io.StringIO(raw.decode("utf-8-sig")), delimiter=";"))
    return satirlar[0], satirlar[1:]


async def test_zip_icerigi_manifestle_tutarli(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("disa")
    await _cari_ve_fatura(client, t, "Zip Test A.Ş.")
    zf = await _zip(client, t)
    manifest = json.loads(zf.read("manifest.json"))
    assert manifest["sema_surumu"]
    assert manifest["firma_id"]
    assert XLSX in zf.namelist()

    tablo_adlari = {x["tablo"] for x in manifest["tablolar"]}
    assert {"cariler", "faturalar", "fatura_satirlari", "users", "roles", "user_roles"} <= tablo_adlari

    toplam = 0
    for x in manifest["tablolar"]:
        basliklar, satirlar = _csv(zf, x["csv"])
        assert len(satirlar) == x["satir_sayisi"], x["tablo"]
        assert not GIZLI & set(basliklar), x["tablo"]
        toplam += x["satir_sayisi"]
    assert manifest["toplam_satir"] == toplam

    cari_basliklar, cari_satirlar = _csv(zf, "csv/cariler.csv")
    assert any("Zip Test A.Ş." == s[cari_basliklar.index("unvan")] for s in cari_satirlar)

    kitap = load_workbook(io.BytesIO(zf.read(XLSX)))
    for x in manifest["tablolar"]:
        if x["xlsx_sayfa"]:
            ws = kitap[x["tablo"]]
            assert ws.max_row - 1 == x["satir_sayisi"], x["tablo"]
            assert not GIZLI & {c.value for c in ws[1]}, x["tablo"]
        else:
            assert x["tablo"] not in kitap.sheetnames


async def test_gizli_kolonlar_haric_ve_kara_liste(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("gizli")
    await _cari_ve_fatura(client, t, "Gizli Kontrol Ltd.")
    zf = await _zip(client, t)
    manifest = json.loads(zf.read("manifest.json"))
    haric = set(manifest["haric_tutulan_kolonlar"])
    assert {"users.password_hash", "users.token_version", "kullanici_davetleri.kod_hash", "musavir_firmalar.kod_hash"} <= haric
    assert "users.totp_secret_enc" in haric and "users.totp_aktif" not in haric
    for ad in zf.namelist():
        if ad.endswith(".csv"):
            basliklar, _ = _csv(zf, ad)
            assert not GIZLI & set(basliklar), ad
            assert not any("token" in b or "password" in b for b in basliklar), ad
    assert "email_tokenlari" not in {x["tablo"] for x in manifest["tablolar"]}
    assert "tenants" not in {x["tablo"] for x in manifest["tablolar"]}


async def test_baska_firma_verisi_yok(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("firmaa")
    b = await make_tenant("firmab")
    await _cari_ve_fatura(client, a, "Yalniz Firma A Ltd.")
    await _cari_ve_fatura(client, b, "Yalniz Firma B Ltd.", vergi_no="1111111114")
    zf = await _zip(client, a)
    metinler = []
    for ad in zf.namelist():
        if ad.endswith(".csv"):
            metinler.append(zf.read(ad).decode("utf-8-sig"))
    tum = "\n".join(metinler)
    assert "Yalniz Firma A Ltd." in tum
    assert "Yalniz Firma B Ltd." not in tum
    assert b["email"] not in tum
    assert b["slug"] not in tum


async def test_xlsx_formul_enjeksiyonu_metin_kalir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("xlsx")
    await _cari_ve_fatura(client, t, "=1+1", vergi_no=None)
    zf = await _zip(client, t)
    ws = load_workbook(io.BytesIO(zf.read(XLSX)))["cariler"]
    hucreler = [c for row in ws.iter_rows() for c in row if c.value == "=1+1"]
    assert hucreler and all(c.data_type == "s" for c in hucreler)


async def test_efatura_xml_ayri_klasorde(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("xml")
    h = t["headers"]
    assert (await client.put("/api/efatura/firma-profili", json=PROFIL, headers=h)).status_code == 200
    fid = await _cari_ve_fatura(client, t, "XML Musteri A.Ş.")
    r = await client.post(f"/api/efatura/fatura/{fid}/gonder", headers=h)
    assert r.status_code == 201, r.text
    gid = r.json()["id"]
    zf = await _zip(client, t)
    manifest = json.loads(zf.read("manifest.json"))
    xml_adi = f"efatura_xml/{gid}.xml"
    assert xml_adi in zf.namelist()
    assert b"Invoice" in zf.read(xml_adi)
    xml_dosyalari = [n for n in zf.namelist() if n.startswith("efatura_xml/")]
    assert len(xml_dosyalari) == manifest["efatura_xml_sayisi"] == 1
    basliklar, satirlar = _csv(zf, "csv/efatura_gonderimleri.csv")
    assert "xml" not in basliklar and "xml_dosya" in basliklar
    assert satirlar[0][basliklar.index("xml_dosya")] == xml_adi


async def test_musavir_ve_muhasebe_reddedilir(client: AsyncClient, make_tenant, make_musavir) -> None:
    t = await make_tenant("musavirdisa")
    m = await make_musavir()
    await _connect(client, t, m)
    token = await _tenant_token(client, m, t)
    r = await client.get("/api/disa-aktar/tam", headers=token)
    assert r.status_code == 403, r.text


async def test_tenant_basina_dakikada_iki(client: AsyncClient, make_tenant, monkeypatch: pytest.MonkeyPatch) -> None:
    t = await make_tenant("limit")
    monkeypatch.setattr(get_settings(), "rate_limit_enabled", True)
    ratelimit.reset_memory()
    try:
        assert (await client.get("/api/disa-aktar/tam", headers=t["headers"])).status_code == 200
        assert (await client.get("/api/disa-aktar/tam", headers=t["headers"])).status_code == 200
        r = await client.get("/api/disa-aktar/tam", headers=t["headers"])
        assert r.status_code == 429
        assert "Retry-After" in r.headers
    finally:
        monkeypatch.setattr(get_settings(), "rate_limit_enabled", False)
        ratelimit.reset_memory()


BILINEN_GIZLI_KOLONLAR = frozenset(
    {
        "email_tokenlari.token_hash",
        "oturumlar.token_hash",
        "efatura_entegrator_ayarlari.api_anahtar_sifreli",
        "efatura_entegrator_ayarlari.api_anahtar_son4",
        "mfa_kurtarma_kodlari.code_hash",
        "musavirler.password_hash",
        "musavirler.token_version",
        "musavirler.totp_secret_enc",
        "musavirler.totp_son_adim",
        "users.password_hash",
        "users.token_version",
        "users.totp_secret_enc",
        "users.totp_son_adim",
        "kullanici_davetleri.kod_hash",
        "musavir_firmalar.kod_hash",
        "pazaryeri_baglantilari.api_anahtar_son4",
        "pazaryeri_baglantilari.api_bilgileri_sifreli",
    }
)


def test_bilinen_gizli_kolonlar_tum_modellerde_haric() -> None:
    import app.main

    assert app.main.create_app is not None
    bulunan = frozenset(
        f"{tablo.name}.{kolon.name}"
        for tablo in Base.metadata.sorted_tables
        for kolon in tablo.c
        if _gizli_kolon_mu(kolon.name)
    )
    yeni = sorted(bulunan - BILINEN_GIZLI_KOLONLAR)
    kayip = sorted(BILINEN_GIZLI_KOLONLAR - bulunan)
    assert not yeni, f"yeni gizli olabilecek kolonlar: {yeni} (kara listeye alın veya ACIK_KOLONLAR'a ekleyin)"
    assert not kayip, f"bilinen gizli kolonlar artık filtrelenmiyor: {kayip}"


async def test_sir_kolonlari_zip_icinde_yok(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("sir")
    zf = await _zip(client, t)
    manifest = json.loads(zf.read("manifest.json"))
    haric = set(manifest["haric_tutulan_kolonlar"])
    assert {
        "oturumlar.token_hash",
        "efatura_entegrator_ayarlari.api_anahtar_sifreli",
        "efatura_entegrator_ayarlari.api_anahtar_son4",
    } <= haric
    yasak = {"token_hash", "api_anahtar_sifreli", "api_anahtar_son4", "api_bilgileri_sifreli"}
    for ad in zf.namelist():
        if ad.endswith(".csv"):
            basliklar, _ = _csv(zf, ad)
            assert not yasak & set(basliklar), ad
    kitap = load_workbook(io.BytesIO(zf.read(XLSX)))
    for ws in kitap.worksheets:
        assert not yasak & {c.value for c in ws[1]}, ws.title


def test_pazaryeri_api_kolonlari_disa_aktarilmaz() -> None:
    assert _gizli_kolon_mu("api_bilgileri_sifreli")
    assert _gizli_kolon_mu("api_anahtar_son4")
    assert _gizli_kolon_mu("api_gizli_bir_sey")
    assert _gizli_kolon_mu("ornek_sifreli")
    assert not _gizli_kolon_mu("ad")
    assert not _gizli_kolon_mu("totp_aktif")
    assert not _gizli_kolon_mu("dosya_hash")
