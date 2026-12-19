from __future__ import annotations

import importlib.util
import io
from datetime import date, time
from decimal import Decimal
from pathlib import Path

import pytest
from httpx import AsyncClient
from lxml import etree
from openpyxl import Workbook
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.domain.invoice import Fatura, Satir, Taraf
from app.domain.kimlik_no import tckn_gecerli_mi, vkn_gecerli_mi
from app.domain.ubl_irsaliye import Irsaliye, IrsaliyeSatir, build_despatch_xml
from app.domain.ubl_tr import NS_CAC, NS_CBC, PostaKodluTaraf, build_invoice_xml
from app.modules.cari.kimlik import ad_soyad_ayir, kimlik_hatasi
from tests.domain.test_ubl_schematron import schematron_failures
from tests.domain.test_ubl_xsd import _schema

BACKEND_DIR = Path(__file__).resolve().parent.parent
NS = {"cac": NS_CAC, "cbc": NS_CBC}
TCKN = "10000000146"
TCKN_2 = "10000000214"
VKN = "1234567890"
XLSX = ("a.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@pytest.mark.parametrize(
    ("deger", "beklenen"),
    [("10000000146", True), ("10000000214", True), ("12345678901", False), ("00000000000", False), ("1000000014", False)],
)
def test_tckn_algoritmasi(deger: str, beklenen: bool) -> None:
    assert tckn_gecerli_mi(deger) is beklenen


@pytest.mark.parametrize(
    ("deger", "beklenen"),
    [
        ("1234567890", True),
        ("3900383669", True),
        ("1460415308", True),
        ("9876543217", True),
        ("9876543210", False),
        ("1111111111", False),
        ("123456789", False),
        ("12345678901", False),
    ],
)
def test_vkn_algoritmasi(deger: str, beklenen: bool) -> None:
    assert vkn_gecerli_mi(deger) is beklenen


def test_kimlik_hatasi_kurallari() -> None:
    assert kimlik_hatasi(None, None, None) is None
    assert kimlik_hatasi(VKN, None, None) is None
    assert kimlik_hatasi("9876543210", None, None) is not None
    assert kimlik_hatasi("12345678901", "Ayşe", "Yılmaz") == "Geçersiz TCKN"
    assert kimlik_hatasi(TCKN, None, "Yılmaz") == "TCKN ile kayıtlı carilerde ad ve soyad zorunludur"
    assert kimlik_hatasi(TCKN, "Ayşe Nur", "  ") == "TCKN ile kayıtlı carilerde ad ve soyad zorunludur"
    assert kimlik_hatasi(TCKN, "Ayşe Nur", "Yılmaz") is None


def test_ad_soyad_ayir() -> None:
    assert ad_soyad_ayir("Ayşe Nur Yılmaz") == ("Ayşe Nur", "Yılmaz")
    assert ad_soyad_ayir("  Ali   Veli ") == ("Ali", "Veli")
    assert ad_soyad_ayir("Ali") == (None, "Ali")
    assert ad_soyad_ayir("   ") == (None, None)


def _fatura(alici: Taraf) -> Fatura:
    satici = Taraf("Satici AS", VKN, "Kadikoy", "Cad 1 No 2", "Istanbul", ilce="Kadikoy")
    return Fatura(
        no="ABC2026000000001",
        tarih=date(2026, 10, 7),
        satici=satici,
        alici=alici,
        satirlar=[Satir("Urun", Decimal("2"), Decimal("10.5"))],
        uuid="11111111-2222-3333-4444-555555555555",
    )


def _alici_tckn() -> Taraf:
    return Taraf("Ayşe Nur Yılmaz", TCKN, ad="Ayşe Nur", soyad="Yılmaz", adres="Kadıköy", ilce="Kadıköy")


def test_ubl_fatura_person_cari_ad_soyadindan() -> None:
    doc = etree.fromstring(build_invoice_xml(_fatura(_alici_tckn())))
    assert doc.xpath("//cac:AccountingCustomerParty//cac:Person/cbc:FirstName/text()", namespaces=NS) == ["Ayşe Nur"]
    assert doc.xpath("//cac:AccountingCustomerParty//cac:Person/cbc:FamilyName/text()", namespaces=NS) == ["Yılmaz"]


def test_ubl_fatura_tckn_alici_xsd_ve_schematron_yesil() -> None:
    xml = build_invoice_xml(_fatura(_alici_tckn()))
    schema = _schema()
    assert schema.validate(etree.fromstring(xml)), [f"{e.line}: {e.message}" for e in schema.error_log]
    assert schematron_failures(xml) == []


def test_ubl_irsaliye_alici_person_cari_ad_soyadindan() -> None:
    irsaliye = Irsaliye(
        no="IRS2026000000001",
        tarih=date(2026, 10, 7),
        saat=time(10, 0),
        sevk_tarihi=date(2026, 10, 7),
        gonderen=Taraf("Satici AS", VKN, "Kadikoy", "Cad 1", "Istanbul"),
        alici=PostaKodluTaraf("Ayşe Nur Yılmaz", TCKN, "Kadikoy", "Cad 2", "Istanbul", ad="Ayşe Nur", soyad="Yılmaz"),
        satirlar=[IrsaliyeSatir("Urun", Decimal("1"), "C62")],
        uuid="11111111-2222-3333-4444-555555555555",
        plaka="34ABC123",
    )
    doc = etree.fromstring(build_despatch_xml(irsaliye))
    assert doc.xpath("//cac:DeliveryCustomerParty//cac:Person/cbc:FirstName/text()", namespaces=NS) == ["Ayşe Nur"]
    assert doc.xpath("//cac:DeliveryCustomerParty//cac:Person/cbc:FamilyName/text()", namespaces=NS) == ["Yılmaz"]


async def test_cari_tckn_ad_soyad_zorunlu_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("ct1")
    r = await client.post(
        "/api/cari", json={"unvan": "Ayşe Nur Yılmaz", "vergi_no": TCKN, "tip": "musteri"}, headers=t["headers"]
    )
    assert r.status_code == 422
    assert "ad ve soyad" in r.text


async def test_cari_gecersiz_tckn_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("ct2")
    r = await client.post(
        "/api/cari",
        json={"unvan": "Ali Veli", "vergi_no": "12345678901", "tip": "musteri", "ad": "Ali", "soyad": "Veli"},
        headers=t["headers"],
    )
    assert r.status_code == 422
    assert "TCKN" in r.text


async def test_cari_gecersiz_vkn_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("ct3")
    r = await client.post("/api/cari", json={"unvan": "Acme", "vergi_no": "9876543210", "tip": "musteri"}, headers=t["headers"])
    assert r.status_code == 422
    assert "VKN" in r.text


async def test_cari_tckn_ad_soyad_ile_olusur(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("ct4")
    r = await client.post(
        "/api/cari",
        json={"unvan": "Ayşe Nur Yılmaz", "vergi_no": TCKN, "tip": "musteri", "ad": "Ayşe Nur", "soyad": "Yılmaz"},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    assert r.json()["ad"] == "Ayşe Nur" and r.json()["soyad"] == "Yılmaz"


async def test_cari_guncellemede_kimlik_kurali(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("ct5")
    r = await client.post("/api/cari", json={"unvan": "Acme", "vergi_no": VKN, "tip": "musteri"}, headers=t["headers"])
    assert r.status_code == 201, r.text
    cari = r.json()["id"]
    r = await client.patch(f"/api/cari/{cari}", json={"vergi_no": TCKN}, headers=t["headers"])
    assert r.status_code == 422
    r = await client.patch(f"/api/cari/{cari}", json={"telefon": "05321234567"}, headers=t["headers"])
    assert r.status_code == 200, r.text
    r = await client.patch(
        f"/api/cari/{cari}", json={"vergi_no": TCKN, "ad": "Ayşe Nur", "soyad": "Yılmaz"}, headers=t["headers"]
    )
    assert r.status_code == 200, r.text
    assert r.json()["soyad"] == "Yılmaz"
    r = await client.patch(f"/api/cari/{cari}", json={"ad": None}, headers=t["headers"])
    assert r.status_code == 422


def _xlsx(rows: list[list]) -> bytes:
    wb = Workbook()
    ws = wb.active
    for satir in rows:
        ws.append(satir)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


async def test_goc_cari_tckn_ad_soyad(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("ct6")
    data = _xlsx(
        [
            ["Ünvan", "Vergi No", "Ad", "Soyad"],
            ["Ayşe Nur Yılmaz", TCKN, "Ayşe Nur", "Yılmaz"],
            ["Ali Veli", TCKN_2, None, None],
        ]
    )
    r = await client.post(
        "/api/goc/uygula/cari", files={"dosya": ("a.xlsx", data, XLSX[1])}, headers=t["headers"]
    )
    assert r.status_code == 200, r.text
    cariler = {c["vergi_no"]: c for c in (await client.get("/api/cari", headers=t["headers"])).json()}
    assert (cariler[TCKN]["ad"], cariler[TCKN]["soyad"]) == ("Ayşe Nur", "Yılmaz")
    assert (cariler[TCKN_2]["ad"], cariler[TCKN_2]["soyad"]) == ("Ali", "Veli")


async def test_goc_gecersiz_tckn_satir_hatasi(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("ct7")
    data = _xlsx([["Ünvan", "Vergi No", "Ad", "Soyad"], ["Ali Veli", "12345678901", "Ali", "Veli"]])
    r = await client.post(
        "/api/goc/onizleme/cari", files={"dosya": ("a.xlsx", data, XLSX[1])}, headers=t["headers"]
    )
    assert r.status_code == 200, r.text
    assert r.json()["hatalar"] and r.json()["hatalar"][0]["alan"] == "vergi_no"


async def test_pazaryeri_tckn_musteri_ad_soyad(make_tenant) -> None:
    from app.core.db import get_sessionmaker, set_tenant
    from app.modules.identity.models import Tenant
    from app.modules.pazaryeri.providers import SiparisMusteri
    from app.modules.pazaryeri.service import _cari_bul_veya_olustur
    from sqlalchemy import select

    t = await make_tenant("ct8")
    async with get_sessionmaker()() as s:
        async with s.begin():
            tenant_id = await s.scalar(select(Tenant.id).where(Tenant.slug == t["slug"]))
            await set_tenant(s, tenant_id)
            tckn_cari = await _cari_bul_veya_olustur(s, tenant_id, SiparisMusteri(ad="Ayşe Nur Yılmaz", tckn_vkn=TCKN))
            assert (tckn_cari.ad, tckn_cari.soyad) == ("Ayşe Nur", "Yılmaz")
            gecersiz = await _cari_bul_veya_olustur(s, tenant_id, SiparisMusteri(ad="Ali Veli", tckn_vkn="12345678901"))
            assert gecersiz.vergi_no is None and gecersiz.ad is None and gecersiz.soyad is None


def _migrasyon_0050():
    spec = importlib.util.spec_from_file_location(
        "migrasyon_0050_cari_ad_soyad", BACKEND_DIR / "alembic" / "versions" / "0050_cari_ad_soyad.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


async def test_0050_backfill_unvanin_son_kelimesi_soyad(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("ct9")
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    try:
        async with engine.begin() as conn:
            rls_muaf = await conn.scalar(
                text("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user")
            )
            if not rls_muaf:
                pytest.skip("RLS muaf rol gerekli")
            tenant_id = await conn.scalar(text("SELECT id FROM tenants WHERE slug = :s"), {"s": t["slug"]})
            for unvan, vergi in (
                ("Ayşe Nur Yılmaz", TCKN),
                ("Ali", TCKN_2),
                ("Acme Ltd", VKN),
            ):
                await conn.execute(
                    text(
                        "INSERT INTO cariler (id, tenant_id, unvan, vergi_no, tip, ulke, created_at) "
                        "VALUES (gen_random_uuid(), :t, :u, :v, 'musteri', 'Türkiye', now())"
                    ),
                    {"t": tenant_id, "u": unvan, "v": vergi},
                )
            await conn.execute(text(_migrasyon_0050().BACKFILL_SQL))
            satirlar = {
                r.unvan: (r.ad, r.soyad)
                for r in await conn.execute(
                    text("SELECT unvan, ad, soyad FROM cariler WHERE tenant_id = :t"), {"t": tenant_id}
                )
            }
    finally:
        await engine.dispose()
    assert satirlar["Ayşe Nur Yılmaz"] == ("Ayşe Nur", "Yılmaz")
    assert satirlar["Ali"] == (None, "Ali")
    assert satirlar["Acme Ltd"] == (None, None)


async def test_anlik_goruntu_ve_efatura_xml_ad_soyad_icerir(client: AsyncClient, make_tenant) -> None:
    from tests.test_belge_taraf import _cari as bt_cari
    from tests.test_belge_taraf import _efatura_xml, _fatura as bt_fatura, _fatura_detay, _profil

    t = await make_tenant("ct10")
    await _profil(client, t)
    cari = await bt_cari(client, t, unvan="Ayşe Nur Yılmaz", vergi_no=TCKN)
    fid = await bt_fatura(client, t, cari)
    detay = await _fatura_detay(client, t, fid)
    assert (detay["alici_bilgi"]["ad"], detay["alici_bilgi"]["soyad"]) == ("Ayşe Nur", "Yılmaz")
    doc = etree.fromstring(await _efatura_xml(client, t, fid))
    assert doc.xpath("//cac:AccountingCustomerParty//cac:Person/cbc:FirstName/text()", namespaces=NS) == ["Ayşe Nur"]
    assert doc.xpath("//cac:AccountingCustomerParty//cac:Person/cbc:FamilyName/text()", namespaces=NS) == ["Yılmaz"]
