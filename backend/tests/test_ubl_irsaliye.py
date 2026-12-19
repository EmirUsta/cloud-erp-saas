from __future__ import annotations

import re
import uuid

import pytest
from httpx import AsyncClient
from lxml import etree

from tests.test_irsaliye import _irsaliye, _islem, _satir, _stok_girisi, _urun
from app.core.hatalar import FIRMA_PROFILI_EKSIK_MESAJI

NS = {
    "d": "urn:oasis:names:specification:ubl:schema:xsd:DespatchAdvice-2",
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
}

PROFIL = {
    "unvan": "Test AS",
    "vkn": "1234567890",
    "vergi_dairesi": "Kadikoy",
    "adres": "Cadde 1",
    "il": "Istanbul",
    "ilce": "Kadikoy",
}

PLAKA = "34 ABC 123"
SOFOR_TCKN = "10000000146"


async def _profil(client: AsyncClient, t: dict) -> None:
    r = await client.put("/api/efatura/firma-profili", json=PROFIL, headers=t["headers"])
    assert r.status_code == 200, r.text


async def _cari(client: AsyncClient, t: dict, vergi_no: str | None = "9876543217", unvan: str = "Acme") -> str:
    r = await client.post(
        "/api/cari", json={"unvan": unvan, "vergi_no": vergi_no, "tip": "musteri", **({"ad": unvan.rsplit(" ", 1)[0], "soyad": unvan.rsplit(" ", 1)[1]} if vergi_no and len(vergi_no) == 11 else {})}, headers=t["headers"]
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _satis(client: AsyncClient, t: dict, cari: str, urun: str, **over: object) -> dict:
    extra: dict[str, object] = {"arac_plaka": PLAKA, "sofor_adi": "Ali Veli", "sofor_tckn": SOFOR_TCKN}
    extra.update(over)
    return await _irsaliye(client, t, "satis", cari, [_satir(urun, miktar="3")], **extra)


async def _onayli(client: AsyncClient, t: dict, **over: object) -> dict:
    await _profil(client, t)
    cari = await _cari(client, t)
    urun = await _urun(client, t)
    await _stok_girisi(client, t, urun, "10")
    irs = await _satis(client, t, cari, urun, **over)
    r = await _islem(client, t, irs["id"], "onayla")
    assert r.status_code == 200, r.text
    return r.json()


async def _xml(client: AsyncClient, t: dict, irsaliye_id: str):
    return await client.get(f"/api/irsaliye/{irsaliye_id}/xml", headers=t["headers"])


def _xsd(xml: bytes) -> None:
    from tests.domain.test_ubl_irsaliye_domain import _schema

    schema = _schema()
    schema.assertValid(etree.fromstring(xml))


async def test_onayli_satis_xml_uretilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    irs = await _onayli(client, t)
    r = await _xml(client, t, irs["id"])
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("application/xml")
    _xsd(r.content)
    doc = etree.fromstring(r.content)
    assert re.fullmatch(r"IRS\d{4}\d{9}", doc.xpath("/d:DespatchAdvice/cbc:ID", namespaces=NS)[0].text)
    assert doc.xpath("/d:DespatchAdvice/cbc:ID", namespaces=NS)[0].text == irs["no"]
    assert doc.xpath("/d:DespatchAdvice/cbc:ProfileID", namespaces=NS)[0].text == "TEMELIRSALIYE"
    plate = doc.xpath(
        "/d:DespatchAdvice/cac:Shipment/cac:ShipmentStage/cac:TransportMeans/cac:RoadTransport/cbc:LicensePlateID",
        namespaces=NS,
    )[0]
    assert plate.text == "34ABC123"


async def test_xml_tekrar_ayni_ve_uuid_deterministik(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    irs = await _onayli(client, t)
    first = await _xml(client, t, irs["id"])
    second = await _xml(client, t, irs["id"])
    assert first.content == second.content
    doc = etree.fromstring(first.content)
    expected = uuid.uuid5(uuid.NAMESPACE_URL, f"erp-irsaliye:{irs['id']}")
    assert doc.xpath("/d:DespatchAdvice/cbc:UUID", namespaces=NS)[0].text == str(expected)


async def test_tckn_alici_person_olarak_yazilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _profil(client, t)
    cari = await _cari(client, t, vergi_no="10000000146", unvan="Ali Veli")
    urun = await _urun(client, t)
    await _stok_girisi(client, t, urun, "10")
    irs = await _satis(client, t, cari, urun)
    assert (await _islem(client, t, irs["id"], "onayla")).status_code == 200
    r = await _xml(client, t, irs["id"])
    assert r.status_code == 200, r.text
    _xsd(r.content)
    doc = etree.fromstring(r.content)
    customer = "/d:DespatchAdvice/cac:DeliveryCustomerParty/cac:Party"
    assert doc.xpath(f"{customer}/cac:PartyIdentification/cbc:ID", namespaces=NS)[0].get("schemeID") == "TCKN"
    assert doc.xpath(f"{customer}/cac:Person/cbc:FirstName", namespaces=NS)[0].text == "Ali"
    assert doc.xpath(f"{customer}/cac:Person/cbc:FamilyName", namespaces=NS)[0].text == "Veli"


async def test_teslim_ve_sevk_tarihi_xmlde(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    irs = await _onayli(client, t, sevk_tarihi="2026-10-09")
    doc = etree.fromstring((await _xml(client, t, irs["id"])).content)
    assert doc.xpath("/d:DespatchAdvice/cac:Shipment/cac:Delivery/cac:Despatch/cbc:ActualDespatchDate", namespaces=NS)[0].text == "2026-10-09"


async def test_taslak_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _profil(client, t)
    cari = await _cari(client, t)
    urun = await _urun(client, t)
    irs = await _satis(client, t, cari, urun)
    r = await _xml(client, t, irs["id"])
    assert r.status_code == 422
    assert "onaylı" in r.json()["detail"]


async def test_alis_irsaliyesi_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _profil(client, t)
    cari = await _cari(client, t)
    urun = await _urun(client, t)
    irs = await _irsaliye(
        client, t, "alis", cari, [_satir(urun, miktar="4", birim_fiyat=None)], no="TDF-77", arac_plaka=PLAKA
    )
    assert (await _islem(client, t, irs["id"], "onayla")).status_code == 200
    r = await _xml(client, t, irs["id"])
    assert r.status_code == 422
    assert "satış" in r.json()["detail"]


async def test_iptal_irsaliye_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    irs = await _onayli(client, t)
    assert (await _islem(client, t, irs["id"], "iptal")).status_code == 200
    r = await _xml(client, t, irs["id"])
    assert r.status_code == 422


async def test_faturalanmis_onayli_irsaliye_xml_verir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    irs = await _onayli(client, t)
    assert (await _islem(client, t, irs["id"], "fatura")).status_code == 201
    r = await _xml(client, t, irs["id"])
    assert r.status_code == 200, r.text
    _xsd(r.content)


async def test_firma_profili_yok_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    urun = await _urun(client, t)
    await _stok_girisi(client, t, urun, "10")
    irs = await _satis(client, t, cari, urun)
    assert (await _islem(client, t, irs["id"], "onayla")).status_code == 200
    r = await _xml(client, t, irs["id"])
    assert r.status_code == 422
    assert r.json()["detail"] == FIRMA_PROFILI_EKSIK_MESAJI


async def test_cari_vergi_no_yok_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _profil(client, t)
    cari = await _cari(client, t, vergi_no=None)
    urun = await _urun(client, t)
    await _stok_girisi(client, t, urun, "10")
    irs = await _satis(client, t, cari, urun)
    assert (await _islem(client, t, irs["id"], "onayla")).status_code == 200
    r = await _xml(client, t, irs["id"])
    assert r.status_code == 422
    assert "vergi_no" in r.json()["detail"]


async def test_plaka_yok_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _profil(client, t)
    cari = await _cari(client, t)
    urun = await _urun(client, t)
    await _stok_girisi(client, t, urun, "10")
    irs = await _satis(client, t, cari, urun, arac_plaka=None)
    assert (await _islem(client, t, irs["id"], "onayla")).status_code == 200
    r = await _xml(client, t, irs["id"])
    assert r.status_code == 422
    assert "plaka" in r.json()["detail"]


async def test_tek_kelimelik_sofor_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    irs = await _onayli(client, t, sofor_adi="Ali", sofor_tckn=SOFOR_TCKN)
    r = await _xml(client, t, irs["id"])
    assert r.status_code == 422
    assert "soyad" in r.json()["detail"]


async def test_bilinmeyen_irsaliye_404(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    r = await _xml(client, t, str(uuid.uuid4()))
    assert r.status_code == 404


async def test_tenant_izolasyonu_404(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant()
    b = await make_tenant()
    irs = await _onayli(client, a)
    assert (await _xml(client, a, irs["id"])).status_code == 200
    assert (await _xml(client, b, irs["id"])).status_code == 404
