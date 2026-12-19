from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

import pytest
from httpx import AsyncClient, Response
from lxml import etree

from app.domain.invoice import Fatura, Satir, Taraf
from app.domain.ubl_tr import build_invoice_xml
from app.modules.doviz.tcmb import TcmbClient
from tests.domain.test_ubl_schematron import schematron_failures
from tests.domain.test_ubl_xsd import _schema, _seller
from tests.test_doviz import FakeTcmb
from tests.test_efatura import ADRES, PROFIL

TARIH = "2026-10-08"
TARIH_YOK = "1870-01-05"
USD_ALIS = Decimal("49.1267")
NS_CAC = "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
NS_CBC = "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"
NS = {"cac": NS_CAC, "cbc": NS_CBC}


@pytest.fixture
def tcmb(monkeypatch: pytest.MonkeyPatch) -> FakeTcmb:
    fake = FakeTcmb(yayinli={date(2026, 10, 8)})
    monkeypatch.setattr(TcmbClient, "from_settings", classmethod(lambda cls: fake.client()))
    return fake


def r2(valor: Decimal) -> Decimal:
    return valor.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def beklenen_tl(satir: dict, kur: Decimal) -> tuple[Decimal, Decimal, Decimal]:
    matrah = r2(Decimal(satir["matrah"]) * kur)
    kdv = r2(matrah * Decimal(satir["kdv_orani"]) / Decimal(100))
    tevkifat = Decimal("0")
    if satir["tevkifat_pay"] is not None:
        tevkifat = r2(kdv * Decimal(satir["tevkifat_pay"]) / Decimal(satir["tevkifat_payda"]))
    return matrah, kdv, tevkifat


async def _cari(client: AsyncClient, t: dict, **extra: str) -> str:
    r = await client.post(
        "/api/cari",
        json={"unvan": "Acme", "vergi_no": None, "tip": "musteri", **extra},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _satir(**kw: object) -> dict:
    base = {"miktar": "1", "birim_fiyat": "100", "kdv_orani": 20}
    base.update(kw)
    return base


async def _taslak(client: AsyncClient, t: dict, cari: str, satirlar: list[dict], **kw: object) -> dict:
    r = await client.post(
        "/api/fatura",
        json={"tip": "satis", "cari_id": cari, "satirlar": satirlar, **kw},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _onayla(client: AsyncClient, t: dict, fid: str) -> Response:
    return await client.post(f"/api/fatura/{fid}/onayla", headers=t["headers"])


async def _get(client: AsyncClient, t: dict, fid: str) -> dict:
    r = await client.get(f"/api/fatura/{fid}", headers=t["headers"])
    assert r.status_code == 200, r.text
    return r.json()


async def _bakiye(client: AsyncClient, t: dict, cari: str) -> Decimal:
    r = await client.get(f"/api/cari-hareket/bakiye/{cari}", headers=t["headers"])
    assert r.status_code == 200, r.text
    return Decimal(r.json()["bakiye"])


def _toplam(satirlar: list[dict], alan: str) -> Decimal:
    return sum((Decimal(s[alan]) for s in satirlar), Decimal("0"))


async def test_usd_onayda_kur_sabitlenir_ve_tl_hesaplanir(client: AsyncClient, make_tenant, tcmb: FakeTcmb) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    f = await _taslak(
        client,
        t,
        cari,
        [
            _satir(miktar="3", birim_fiyat="100.37"),
            _satir(miktar="2", birim_fiyat="33.33", kdv_orani=10, iskonto_yuzde="7.5"),
            _satir(miktar="1", birim_fiyat="250", tevkifat_pay=5, tevkifat_payda=10, tevkifat_kodu="603"),
        ],
        para_birimi="usd",
        tarih=TARIH,
    )
    assert f["para_birimi"] == "USD" and f["kur"] is None and f["genel_toplam_tl"] is None

    r = await _onayla(client, t, f["id"])
    assert r.status_code == 200, r.text
    o = r.json()
    assert Decimal(o["kur"]) == USD_ALIS
    assert o["kur_kaynak"] == "tcmb" and o["kur_tarihi"] == TARIH

    for s in o["satirlar"]:
        assert (Decimal(s["matrah_tl"]), Decimal(s["kdv_tl"]), Decimal(s["tevkifat_tl"])) == beklenen_tl(s, USD_ALIS)
    matrah_tl = _toplam(o["satirlar"], "matrah_tl")
    kdv_tl = _toplam(o["satirlar"], "kdv_tl")
    tevkifat_tl = _toplam(o["satirlar"], "tevkifat_tl")
    assert Decimal(o["matrah_tl"]) == matrah_tl
    assert Decimal(o["kdv_toplam_tl"]) == kdv_tl
    assert Decimal(o["tevkifat_toplam_tl"]) == tevkifat_tl
    assert Decimal(o["genel_toplam_tl"]) == matrah_tl + kdv_tl - tevkifat_tl
    assert Decimal(o["genel_toplam"]) == Decimal(o["matrah"]) + Decimal(o["kdv_toplam"]) - Decimal(o["tevkifat_toplam"])
    assert await _bakiye(client, t, cari) == Decimal(o["genel_toplam_tl"])


async def test_elle_kur_tcmb_yerine_gecer(client: AsyncClient, make_tenant, tcmb: FakeTcmb) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    f = await _taslak(client, t, cari, [_satir(miktar="2", birim_fiyat="10")], para_birimi="USD", kur="50", tarih=TARIH)
    assert f["kur_kaynak"] == "elle" and Decimal(f["kur"]) == Decimal(50)
    r = await _onayla(client, t, f["id"])
    assert r.status_code == 200, r.text
    o = r.json()
    assert Decimal(o["kur"]) == Decimal(50) and o["kur_kaynak"] == "elle" and o["kur_tarihi"] == TARIH
    assert Decimal(o["matrah_tl"]) == Decimal(o["matrah"]) * 50
    assert Decimal(o["genel_toplam_tl"]) == Decimal(o["genel_toplam"]) * 50
    assert tcmb.istekler == []
    assert await _bakiye(client, t, cari) == Decimal(o["genel_toplam_tl"])


async def test_firma_kuru_tcmb_yerine_gecer(client: AsyncClient, make_tenant, tcmb: FakeTcmb) -> None:
    t = await make_tenant()
    r = await client.post(
        "/api/doviz/firma-kurlari",
        json={"tarih": TARIH, "para_birimi": "USD", "kur": "48.5"},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    cari = await _cari(client, t)
    f = await _taslak(client, t, cari, [_satir(miktar="1", birim_fiyat="100")], para_birimi="USD", tarih=TARIH)
    r = await _onayla(client, t, f["id"])
    assert r.status_code == 200, r.text
    o = r.json()
    assert Decimal(o["kur"]) == Decimal("48.5") and o["kur_kaynak"] == "firma"
    assert Decimal(o["genel_toplam_tl"]) == Decimal(o["genel_toplam"]) * Decimal("48.5")
    assert tcmb.istekler == []


async def test_kur_bulunamazsa_422_ve_hareket_yok(client: AsyncClient, make_tenant, tcmb: FakeTcmb) -> None:
    tcmb.yayinli = set()
    t = await make_tenant()
    cari = await _cari(client, t)
    urun_r = await client.post(
        "/api/stok",
        json={"kod": "KUR1", "ad": "Urun", "birim": "adet", "kdv_orani": 20, "alis_fiyati": "5", "satis_fiyati": "10"},
        headers=t["headers"],
    )
    assert urun_r.status_code == 201, urun_r.text
    urun = urun_r.json()["id"]
    f = await _taslak(
        client, t, cari, [_satir(urun_id=urun, miktar="2", birim_fiyat="10")], para_birimi="USD", tarih=TARIH_YOK
    )
    r = await _onayla(client, t, f["id"])
    assert r.status_code == 422, r.text
    assert r.json()["detail"].startswith("Kur bulunamadı")
    got = await _get(client, t, f["id"])
    assert got["durum"] == "taslak" and got["no"] is None and got["kur"] is None
    assert await _bakiye(client, t, cari) == 0
    hl = await client.get("/api/cari-hareket", params={"cari_id": cari}, headers=t["headers"])
    assert hl.json() == []
    stok = await client.get(f"/api/stok/{urun}/bakiye", headers=t["headers"])
    assert Decimal(stok.json()["bakiye"]) == 0


async def test_cok_satir_yuvarlama_baslik_satir_toplamina_esit(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    satirlar = [
        _satir(miktar="1.5", birim_fiyat="0.99", kdv_orani=1),
        _satir(miktar="7", birim_fiyat="12.345", kdv_orani=10, iskonto_tutar="0.07"),
        _satir(miktar="3", birim_fiyat="1.01", kdv_orani=20, tevkifat_pay=7, tevkifat_payda=10, tevkifat_kodu="603"),
        _satir(miktar="11", birim_fiyat="333.33", kdv_orani=20, iskonto_yuzde="3.3333"),
        _satir(miktar="0.3333", birim_fiyat="7.77", kdv_orani=10, tevkifat_pay=9, tevkifat_payda=10, tevkifat_kodu="602"),
        _satir(miktar="2", birim_fiyat="0.05", kdv_orani=20),
    ]
    f = await _taslak(client, t, cari, satirlar, para_birimi="EUR", kur="47.3333", tarih=TARIH)
    r = await _onayla(client, t, f["id"])
    assert r.status_code == 200, r.text
    o = r.json()
    kur = Decimal("47.3333")
    for s in o["satirlar"]:
        assert (Decimal(s["matrah_tl"]), Decimal(s["kdv_tl"]), Decimal(s["tevkifat_tl"])) == beklenen_tl(s, kur)
    assert Decimal(o["matrah_tl"]) == _toplam(o["satirlar"], "matrah_tl")
    assert Decimal(o["kdv_toplam_tl"]) == _toplam(o["satirlar"], "kdv_tl")
    assert Decimal(o["tevkifat_toplam_tl"]) == _toplam(o["satirlar"], "tevkifat_tl")
    assert Decimal(o["genel_toplam_tl"]) == (
        Decimal(o["matrah_tl"]) + Decimal(o["kdv_toplam_tl"]) - Decimal(o["tevkifat_toplam_tl"])
    )
    assert await _bakiye(client, t, cari) == Decimal(o["genel_toplam_tl"])


async def test_try_fatura_geriye_uyumlu(client: AsyncClient, make_tenant, tcmb: FakeTcmb) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    satirlar = [
        _satir(miktar="3", birim_fiyat="33.3333", iskonto_yuzde="10"),
        _satir(miktar="1", birim_fiyat="200", tevkifat_pay=5, tevkifat_payda=10, tevkifat_kodu="603"),
    ]
    f = await _taslak(client, t, cari, satirlar)
    assert f["para_birimi"] == "TRY" and Decimal(f["kur"]) == 1 and f["kur_kaynak"] == "sabit"
    assert Decimal(f["genel_toplam_tl"]) == Decimal(f["genel_toplam"])
    o = (await _onayla(client, t, f["id"])).json()
    assert Decimal(o["matrah_tl"]) == Decimal(o["matrah"])
    assert Decimal(o["kdv_toplam_tl"]) == Decimal(o["kdv_toplam"])
    assert Decimal(o["tevkifat_toplam_tl"]) == Decimal(o["tevkifat_toplam"])
    assert Decimal(o["genel_toplam_tl"]) == Decimal(o["genel_toplam"])
    for s in o["satirlar"]:
        assert Decimal(s["matrah_tl"]) == Decimal(s["matrah"])
        assert Decimal(s["kdv_tl"]) == Decimal(s["kdv_tutar"])
        assert Decimal(s["tevkifat_tl"]) == Decimal(s["tevkifat_tutar"])
    assert tcmb.istekler == []
    assert await _bakiye(client, t, cari) == Decimal(o["genel_toplam"])
    r = await client.post(
        "/api/fatura", json={"tip": "satis", "cari_id": cari, "satirlar": [_satir()], "kur": "2"}, headers=t["headers"]
    )
    assert r.status_code == 422


async def test_taslak_para_birimi_ve_kur_guncelleme(client: AsyncClient, make_tenant, tcmb: FakeTcmb) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    f = await _taslak(client, t, cari, [_satir(miktar="2", birim_fiyat="100")], tarih=TARIH)
    fid = f["id"]

    p = await client.patch(f"/api/fatura/{fid}", json={"para_birimi": "USD"}, headers=t["headers"])
    assert p.status_code == 200, p.text
    assert p.json()["kur"] is None and p.json()["kur_kaynak"] is None and p.json()["matrah_tl"] is None

    p = await client.patch(f"/api/fatura/{fid}", json={"kur": "40"}, headers=t["headers"])
    assert p.status_code == 200, p.text
    got = p.json()
    assert got["kur_kaynak"] == "elle" and Decimal(got["kur"]) == 40
    assert Decimal(got["matrah_tl"]) == Decimal(got["matrah"]) * 40

    p = await client.patch(f"/api/fatura/{fid}", json={"para_birimi": "TRY"}, headers=t["headers"])
    assert p.status_code == 200, p.text
    got = p.json()
    assert got["kur_kaynak"] == "sabit" and Decimal(got["kur"]) == 1
    assert Decimal(got["genel_toplam_tl"]) == Decimal(got["genel_toplam"])

    assert (await _onayla(client, t, fid)).status_code == 200
    p = await client.patch(f"/api/fatura/{fid}", json={"kur": "41"}, headers=t["headers"])
    assert p.status_code == 409


async def test_usd_iptal_bakiyeyi_sifirlar(client: AsyncClient, make_tenant, tcmb: FakeTcmb) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    f = await _taslak(client, t, cari, [_satir(miktar="2", birim_fiyat="25")], para_birimi="USD", tarih=TARIH)
    o = (await _onayla(client, t, f["id"])).json()
    assert await _bakiye(client, t, cari) == Decimal(o["genel_toplam_tl"])
    r = await client.post(f"/api/fatura/{f['id']}/iptal", headers=t["headers"])
    assert r.status_code == 200, r.text
    assert await _bakiye(client, t, cari) == 0


async def test_usd_muhasebe_fisi_tl_ve_dengeli(client: AsyncClient, make_tenant, tcmb: FakeTcmb) -> None:
    t = await make_tenant("fis")
    assert (await client.post("/api/muhasebe/baslat", headers=t["headers"])).status_code == 200
    ayar = (await client.get("/api/muhasebe/ayarlar", headers=t["headers"])).json()
    cari = await _cari(client, t)
    f = await _taslak(
        client,
        t,
        cari,
        [_satir(miktar="3", birim_fiyat="100.37"), _satir(miktar="2", birim_fiyat="33.33", kdv_orani=10)],
        para_birimi="USD",
        tarih=TARIH,
    )
    o = (await _onayla(client, t, f["id"])).json()
    r = await client.get("/api/muhasebe/fisler", params={"limit": 500}, headers=t["headers"])
    fis = next(x for x in r.json() if x["kaynak_id"] == f["id"])
    borc = sum(Decimal(k["borc"]) for k in fis["kalemler"])
    alacak = sum(Decimal(k["alacak"]) for k in fis["kalemler"])
    assert borc == alacak
    kalem = {k["hesap_kod"]: (Decimal(k["borc"]), Decimal(k["alacak"])) for k in fis["kalemler"]}
    assert kalem[ayar["alici_hesabi"]] == (Decimal(o["genel_toplam_tl"]), Decimal(0))
    assert kalem[ayar["satis_hesabi"]] == (Decimal(0), Decimal(o["matrah_tl"]))
    assert kalem[ayar["hesaplanan_kdv"]] == (Decimal(0), Decimal(o["kdv_toplam_tl"]))


async def test_usd_kdv_beyan_tl(client: AsyncClient, make_tenant, tcmb: FakeTcmb) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    f = await _taslak(
        client,
        t,
        cari,
        [
            _satir(miktar="3", birim_fiyat="100.37", kdv_orani=20),
            _satir(miktar="2", birim_fiyat="33.33", kdv_orani=10, iskonto_yuzde="7.5"),
            _satir(miktar="1", birim_fiyat="250", kdv_orani=20, tevkifat_pay=5, tevkifat_payda=10, tevkifat_kodu="603"),
        ],
        para_birimi="USD",
        tarih=TARIH,
    )
    o = (await _onayla(client, t, f["id"])).json()
    r = await client.get("/api/beyan/kdv", params={"yil": 2026, "ay": 10}, headers=t["headers"])
    assert r.status_code == 200, r.text
    beyan = r.json()
    oranlar = {x["kdv_orani"]: x for x in beyan["satis"]["oranlar"]}
    satirlar = o["satirlar"]
    for oran in (10, 20):
        ilgili = [s for s in satirlar if s["kdv_orani"] == oran]
        assert Decimal(oranlar[oran]["matrah"]) == _toplam(ilgili, "matrah_tl")
        assert Decimal(oranlar[oran]["kdv"]) == _toplam(ilgili, "kdv_tl")
    assert Decimal(beyan["ozet"]["satis_kdv_toplam"]) == _toplam(satirlar, "kdv_tl")
    assert Decimal(beyan["ozet"]["satis_tevkif_toplam"]) == _toplam(satirlar, "tevkifat_tl")


async def test_usd_efatura_xml_xsd_ve_schematron(client: AsyncClient, make_tenant, tcmb: FakeTcmb) -> None:
    t = await make_tenant()
    await client.put("/api/efatura/firma-profili", json=PROFIL, headers=t["headers"])
    cari = await _cari(client, t, vergi_no="9876543217", **ADRES)
    f = await _taslak(
        client,
        t,
        cari,
        [
            _satir(miktar="2", birim_fiyat="100", kdv_orani=20, birim="adet", aciklama="Mal"),
            _satir(miktar="1", birim_fiyat="200", kdv_orani=10, birim="adet", aciklama="Mal 2"),
        ],
        para_birimi="USD",
        tarih=TARIH,
    )
    assert (await _onayla(client, t, f["id"])).status_code == 200
    r = await client.get(f"/api/efatura/fatura/{f['id']}/xml", headers=t["headers"])
    assert r.status_code == 200, r.text
    xml = r.content
    root = etree.fromstring(xml)
    assert root.findtext("cbc:DocumentCurrencyCode", namespaces=NS) == "USD"
    rate = root.find("cac:PricingExchangeRate", namespaces=NS)
    assert rate is not None
    assert rate.findtext("cbc:SourceCurrencyCode", namespaces=NS) == "USD"
    assert rate.findtext("cbc:TargetCurrencyCode", namespaces=NS) == "TRY"
    assert rate.findtext("cbc:CalculationRate", namespaces=NS) == str(USD_ALIS)
    assert all(
        el.get("currencyID") == "USD"
        for el in root.iterfind(".//cac:LegalMonetaryTotal/*", namespaces=NS)
    )
    _schema().assertValid(root)
    assert schematron_failures(xml, "efatura") == []


def test_usd_kur_olmadan_xml_uretilmez() -> None:
    fatura = Fatura(
        no="ABC2026000000001",
        tarih=date(2026, 10, 7),
        satici=_seller(),
        alici=Taraf("Alici AS", "9876543217"),
        satirlar=[Satir("Urun", Decimal("1"), Decimal("100"))],
        uuid="11111111-2222-3333-4444-555555555555",
        para_birimi="USD",
    )
    with pytest.raises(ValueError, match="kur zorunlu"):
        build_invoice_xml(fatura)


def test_schematron_doviz_kur_bilgisi_zorunlu() -> None:
    fatura = Fatura(
        no="ABC2026000000001",
        tarih=date(2026, 10, 7),
        satici=_seller(),
        alici=Taraf("Alici AS", "9876543217"),
        satirlar=[Satir("Urun", Decimal("1"), Decimal("100"))],
        uuid="11111111-2222-3333-4444-555555555555",
        para_birimi="USD",
        kur=USD_ALIS,
    )
    xml = build_invoice_xml(fatura)
    assert schematron_failures(xml) == []
    doc = etree.fromstring(xml)
    for el in doc.xpath("//cac:PricingExchangeRate", namespaces=NS):
        el.getparent().remove(el)
    assert any("kur bilgisi zorunludur" in f for f in schematron_failures(etree.tostring(doc)))
