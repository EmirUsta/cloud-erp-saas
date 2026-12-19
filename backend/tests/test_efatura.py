from __future__ import annotations

from decimal import Decimal

import pytest
from httpx import AsyncClient
from lxml import etree
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.hatalar import FIRMA_PROFILI_EKSIK_MESAJI
from app.core.kuyruk import bir_tur_calistir
from app.modules.efatura.service import gib_fatura_no
from app.modules.efatura.providers import GonderimSonuc, MockProvider, ProviderError, get_provider

NS = {"cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"}

PROFIL = {
    "unvan": "Test AS",
    "vkn": "1234567890",
    "vergi_dairesi": "Kadikoy",
    "adres": "Cadde 1",
    "il": "Istanbul",
    "ilce": "Kadikoy",
}


async def _setup(client: AsyncClient, t: dict, vergi_no: str | None = "9876543217", profil: bool = True, onay: bool = True) -> str:
    h = t["headers"]
    if profil:
        r = await client.put("/api/efatura/firma-profili", json=PROFIL, headers=h)
        assert r.status_code == 200, r.text
    r = await client.post("/api/cari", json={"unvan": "Acme", "vergi_no": vergi_no, "tip": "musteri"}, headers=h)
    assert r.status_code == 201, r.text
    cari = r.json()["id"]
    r = await client.post(
        "/api/fatura",
        json={
            "tip": "satis",
            "cari_id": cari,
            "satirlar": [
                {"miktar": "3", "birim_fiyat": "100", "kdv_orani": 20, "birim": "adet", "aciklama": "Mal"},
                {"miktar": "1", "birim_fiyat": "200", "kdv_orani": 20, "birim": "adet", "tevkifat_pay": 5, "tevkifat_payda": 10, "tevkifat_kodu": "604"},
            ],
        },
        headers=h,
    )
    assert r.status_code == 201, r.text
    fid = r.json()["id"]
    if onay:
        r = await client.post(f"/api/fatura/{fid}/onayla", headers=h)
        assert r.status_code == 200, r.text
    return fid


async def test_profil_roundtrip(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await client.get("/api/efatura/firma-profili", headers=t["headers"])
    assert r.status_code == 404
    await client.put("/api/efatura/firma-profili", json=PROFIL, headers=t["headers"])
    r = await client.put("/api/efatura/firma-profili", json={**PROFIL, "unvan": "Yeni"}, headers=t["headers"])
    assert r.status_code == 200
    r = await client.get("/api/efatura/firma-profili", headers=t["headers"])
    assert r.json()["unvan"] == "Yeni"


async def test_profil_yok_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    fid = await _setup(client, t, profil=False)
    r = await client.post(f"/api/efatura/fatura/{fid}/gonder", headers=t["headers"])
    assert r.status_code == 422
    assert r.json()["detail"] == FIRMA_PROFILI_EKSIK_MESAJI


async def test_onaysiz_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    fid = await _setup(client, t, onay=False)
    r = await client.post(f"/api/efatura/fatura/{fid}/gonder", headers=t["headers"])
    assert r.status_code == 422


async def test_cari_vergi_no_yok_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    fid = await _setup(client, t, vergi_no=None)
    r = await client.post(f"/api/efatura/fatura/{fid}/gonder", headers=t["headers"])
    assert r.status_code == 422
    assert "vergi_no" in r.json()["detail"]


async def _isleri_bosalt() -> None:
    while await bir_tur_calistir(limit=100):
        pass


async def test_mock_gonderim_ve_409(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    h = t["headers"]
    fid = await _setup(client, t)
    r = await client.post(f"/api/efatura/fatura/{fid}/gonder", headers=h)
    assert r.status_code == 201, r.text
    g = r.json()
    assert g["durum"] == "kuyrukta" and g["saglayici"] == "mock" and g["saglayici_ref"] is None
    assert g["saklama_bitis"][:4].isdigit()
    r = await client.post(f"/api/efatura/fatura/{fid}/gonder", headers=h)
    assert r.status_code == 409
    await _isleri_bosalt()
    r = await client.get(f"/api/efatura/fatura/{fid}/gonderimler", headers=h)
    assert [x["durum"] for x in r.json()] == ["gonderildi"]
    assert r.json()[0]["saglayici_ref"].startswith("MOCK-")
    r = await client.post(f"/api/efatura/gonderim/{g['id']}/durum-guncelle", headers=h)
    assert r.status_code == 200 and r.json()["durum"] == "kabul"
    r = await client.get(f"/api/efatura/fatura/{fid}/gonderimler", headers=h)
    assert [x["durum"] for x in r.json()] == ["kabul"]
    r = await client.post(f"/api/efatura/fatura/{fid}/gonder", headers=h)
    assert r.status_code == 409


async def test_xml_toplam_eslesir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    h = t["headers"]
    fid = await _setup(client, t)
    r = await client.get(f"/api/efatura/fatura/{fid}/xml", headers=h)
    assert r.status_code == 200
    root = etree.fromstring(r.content)
    payable = Decimal(root.find(".//{*}LegalMonetaryTotal/cbc:PayableAmount", NS).text)
    fatura = (await client.get(f"/api/fatura/{fid}", headers=h)).json()
    assert payable == Decimal(fatura["genel_toplam"])
    assert root.find("cbc:ID", NS).text == gib_fatura_no(fatura["no"])


async def test_tenant_izolasyonu(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant()
    b = await make_tenant()
    fid = await _setup(client, a)
    r = await client.post(f"/api/efatura/fatura/{fid}/gonder", headers=a["headers"])
    gid = r.json()["id"]
    await client.put("/api/efatura/firma-profili", json=PROFIL, headers=b["headers"])
    assert (await client.post(f"/api/efatura/fatura/{fid}/gonder", headers=b["headers"])).status_code == 404
    assert (await client.get(f"/api/efatura/fatura/{fid}/xml", headers=b["headers"])).status_code == 404
    assert (await client.get(f"/api/efatura/fatura/{fid}/gonderimler", headers=b["headers"])).status_code == 404
    assert (await client.post(f"/api/efatura/gonderim/{gid}/durum-guncelle", headers=b["headers"])).status_code == 404
    rb = await client.get("/api/efatura/firma-profili", headers=b["headers"])
    assert rb.json()["unvan"] == PROFIL["unvan"]


async def test_bilinmeyen_provider(monkeypatch: pytest.MonkeyPatch, client: AsyncClient, make_tenant) -> None:
    with pytest.raises(ProviderError):
        get_provider("yok")
    assert isinstance(get_provider("mock"), MockProvider)
    from app.core.config import get_settings

    monkeypatch.setenv("EFATURA_PROVIDER", "yok")
    get_settings.cache_clear()
    try:
        t = await make_tenant()
        fid = await _setup(client, t)
        r = await client.post(f"/api/efatura/fatura/{fid}/gonder", headers=t["headers"])
        assert r.status_code == 503
        assert "yok" in r.json()["detail"]
    finally:
        monkeypatch.delenv("EFATURA_PROVIDER")
        get_settings.cache_clear()


GIB_NO = r"^[A-Z0-9]{3}20\d{2}\d{9}$"


def _schematron(xml: bytes, profile_type: str) -> list[str]:
    from tests.domain.test_ubl_schematron import schematron_failures

    return schematron_failures(xml, profile_type)


def _xsd(xml: bytes) -> None:
    from tests.domain.test_ubl_xsd import _schema

    schema = _schema()
    schema.assertValid(etree.fromstring(xml))


async def _fatura_xml(
    client: AsyncClient,
    t: dict,
    satirlar: list[dict],
    vergi_no: str = "9876543217",
    cari_extra: dict | None = None,
    unvan: str = "Acme",
) -> tuple[str, bytes]:
    h = t["headers"]
    await client.put("/api/efatura/firma-profili", json=PROFIL, headers=h)
    r = await client.post(
        "/api/cari",
        json={"unvan": unvan, "vergi_no": vergi_no, "tip": "musteri", **({"ad": unvan.rsplit(" ", 1)[0], "soyad": unvan.rsplit(" ", 1)[1]} if vergi_no and len(vergi_no) == 11 else {}), **(cari_extra or {})},
        headers=h,
    )
    assert r.status_code == 201, r.text
    r = await client.post("/api/fatura", json={"tip": "satis", "cari_id": r.json()["id"], "satirlar": satirlar}, headers=h)
    assert r.status_code == 201, r.text
    fid = r.json()["id"]
    r = await client.post(f"/api/fatura/{fid}/onayla", headers=h)
    assert r.status_code == 200, r.text
    return fid, b""


async def _xml(client: AsyncClient, t: dict, fid: str) -> bytes:
    r = await client.get(f"/api/efatura/fatura/{fid}/xml", headers=t["headers"])
    assert r.status_code == 200, r.text
    return r.content


ADRES = {"adres": "Cadde 5", "il": "Ankara", "ilce": "Cankaya", "vergi_dairesi": "Cankaya VD"}
MAL = {"miktar": "2", "birim_fiyat": "100", "kdv_orani": 20, "birim": "adet", "aciklama": "Mal"}


async def test_yeni_no_formati(client: AsyncClient, make_tenant) -> None:
    import re

    t = await make_tenant()
    fid, _ = await _fatura_xml(client, t, [MAL])
    f = (await client.get(f"/api/fatura/{fid}", headers=t["headers"])).json()
    assert re.match(GIB_NO, f["no"]) and f["no"].startswith("SAT")


def test_gib_fatura_no_eski_format() -> None:
    import re

    assert re.match(GIB_NO, gib_fatura_no("SF2026000001"))
    assert gib_fatura_no("SAT2026000000001") == "SAT2026000000001"


async def test_cari_adres_alanlari(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    h = t["headers"]
    r = await client.post("/api/cari", json={"unvan": "X", "tip": "musteri", **ADRES}, headers=h)
    assert r.status_code == 201
    assert r.json()["ulke"] == "Türkiye" and r.json()["il"] == "Ankara"
    r = await client.patch(f"/api/cari/{r.json()['id']}", json={"ulke": "Almanya", "adres": "Str 1"}, headers=h)
    assert r.json()["ulke"] == "Almanya" and r.json()["adres"] == "Str 1" and r.json()["il"] == "Ankara"


async def test_temelfatura_schematron(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    fid, _ = await _fatura_xml(client, t, [MAL], cari_extra=ADRES)
    xml = await _xml(client, t, fid)
    root = etree.fromstring(xml)
    assert "Cadde 5" in etree.tostring(root, encoding="unicode") and "Cankaya VD" in etree.tostring(root, encoding="unicode")
    _xsd(xml)
    assert _schematron(xml, "efatura") == []


async def test_tevkifatli_schematron(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    tev = {**MAL, "tevkifat_pay": 5, "tevkifat_payda": 10, "tevkifat_kodu": "604"}
    fid, _ = await _fatura_xml(client, t, [tev], cari_extra=ADRES)
    xml = await _xml(client, t, fid)
    _xsd(xml)
    assert _schematron(xml, "efatura") == []


async def test_istisnali_schematron(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    ist = {**MAL, "kdv_orani": 0, "istisna_kodu": "201", "istisna_sebebi": "Test istisna"}
    fid, _ = await _fatura_xml(client, t, [ist], cari_extra=ADRES)
    xml = await _xml(client, t, fid)
    _xsd(xml)
    assert _schematron(xml, "efatura") == []


async def test_earsiv_schematron(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    fid, _ = await _fatura_xml(client, t, [MAL], vergi_no="10000000146", unvan="Ali Veli", cari_extra=ADRES)
    xml = await _xml(client, t, fid)
    assert b"EARSIVFATURA" in xml
    _xsd(xml)
    assert _schematron(xml, "earchive") == []


async def test_istisna_kodu_eksik_gonderimde_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    fid, _ = await _fatura_xml(client, t, [{**MAL, "kdv_orani": 0}])
    r = await client.post(f"/api/efatura/fatura/{fid}/gonder", headers=t["headers"])
    assert r.status_code == 422 and "istisna_kodu" in r.json()["detail"]


async def test_tevkifat_kodu_eksik_gonderimde_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    fid, _ = await _fatura_xml(client, t, [{**MAL, "tevkifat_pay": 5, "tevkifat_payda": 10}])
    r = await client.post(f"/api/efatura/fatura/{fid}/gonder", headers=t["headers"])
    assert r.status_code == 422 and "tevkifat_kodu" in r.json()["detail"]


async def test_satir_kod_dogrulama_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    h = t["headers"]
    r = await client.post("/api/cari", json={"unvan": "A", "tip": "musteri"}, headers=h)
    cari = r.json()["id"]
    for bad in (
        {"tevkifat_pay": 5, "tevkifat_payda": 10, "tevkifat_kodu": "602"},
        {"tevkifat_kodu": "604"},
        {"tevkifat_pay": 5, "tevkifat_payda": 10, "tevkifat_kodu": "999"},
        {"kdv_orani": 20, "istisna_kodu": "201"},
        {"kdv_orani": 0, "istisna_kodu": "999"},
    ):
        r = await client.post("/api/fatura", json={"tip": "satis", "cari_id": cari, "satirlar": [{**MAL, **bad}]}, headers=h)
        assert r.status_code == 422, bad


async def test_basarisiz_gonderim_bes_denemeden_sonra_hata_ve_yeniden_gonderim(
    client: AsyncClient, make_tenant, monkeypatch
) -> None:
    t = await make_tenant()
    h = t["headers"]
    fid = await _setup(client, t)
    r = await client.post(f"/api/efatura/fatura/{fid}/gonder", headers=h)
    assert r.status_code == 201, r.text
    gid = r.json()["id"]

    async def patla(self, xml_bytes: bytes, fatura_no: str, ettn: str):
        raise RuntimeError("GİB erişilemiyor")

    async def bulunamadi_sorgu(self, saglayici_ref: str):
        return GonderimSonuc("bulunamadi", None, None)

    monkeypatch.setattr(MockProvider, "gonder", patla)
    monkeypatch.setattr(MockProvider, "durum_sorgula", bulunamadi_sorgu)
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    try:
        for _ in range(5):
            async with engine.begin() as conn:
                await conn.execute(
                    text("UPDATE isler SET calisma_zamani = now() WHERE veri->>'gonderim_id' = :g AND durum = 'bekliyor'"),
                    {"g": gid},
                )
            await bir_tur_calistir(limit=100)
    finally:
        await engine.dispose()

    r = await client.get(f"/api/efatura/fatura/{fid}/gonderimler", headers=h)
    assert [x["durum"] for x in r.json()] == ["gonderiliyor"]
    assert r.json()[0]["mesaj"] == "GİB erişilemiyor"
    r = await client.post(f"/api/efatura/fatura/{fid}/gonder", headers=h)
    assert r.status_code == 409

    async def bulunamadi(self, saglayici_ref: str):
        return GonderimSonuc("bulunamadi", None, None)

    monkeypatch.setattr(MockProvider, "durum_sorgula", bulunamadi)
    r = await client.post(f"/api/efatura/gonderim/{gid}/durum-guncelle", headers=h)
    assert r.status_code == 200 and r.json()["durum"] == "hata"
    monkeypatch.undo()
    r = await client.post(f"/api/efatura/fatura/{fid}/gonder", headers=h)
    assert r.status_code == 201, r.text
    await _isleri_bosalt()
    r = await client.get(f"/api/efatura/fatura/{fid}/gonderimler", headers=h)
    assert [x["durum"] for x in r.json()] == ["hata", "gonderildi"]
