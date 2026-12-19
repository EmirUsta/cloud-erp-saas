from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from lxml import etree

from app.core.config import get_settings
from app.domain.ubl_tr import NS_CAC, NS_CBC, NS_INVOICE
from app.modules.efatura import nilvera
from app.modules.efatura.nilvera import NILVERA_UCLAR, NilveraProvider
from app.modules.efatura.providers import ProviderError, get_provider

FIXTURE_DIR = Path(__file__).parent / "fixtures" / "nilvera"
API_ANAHTAR = "test-nilvera-anahtari-0001"
VKN = "1234567890"
TEST_HOST = "apitest.nilvera.com"


def _fixture(ad: str) -> dict:
    return json.loads((FIXTURE_DIR / ad).read_text(encoding="utf-8"))


def _ubl_xml(alici_vkn: str = VKN, scheme: str = "VKN") -> bytes:
    kok = etree.Element(f"{{{NS_INVOICE}}}Invoice", nsmap={None: NS_INVOICE, "cac": NS_CAC, "cbc": NS_CBC})
    etree.SubElement(kok, f"{{{NS_CBC}}}ID").text = "ERP2026000000001"
    musteri = etree.SubElement(kok, f"{{{NS_CAC}}}AccountingCustomerParty")
    parti = etree.SubElement(musteri, f"{{{NS_CAC}}}Party")
    kimlik = etree.SubElement(parti, f"{{{NS_CAC}}}PartyIdentification")
    etree.SubElement(kimlik, f"{{{NS_CBC}}}ID", schemeID=scheme).text = alici_vkn
    return etree.tostring(kok, xml_declaration=True, encoding="UTF-8")


def _ubl_xml_ettn(ettn: str) -> bytes:
    kok = etree.fromstring(_ubl_xml())
    etree.SubElement(kok, f"{{{NS_CBC}}}UUID").text = ettn
    return etree.tostring(kok, xml_declaration=True, encoding="UTF-8")


class _Sunucu:
    def __init__(self, mukellef: int, yanitlar: list[httpx.Response | Exception]) -> None:
        self.mukellef = mukellef
        self.yanitlar = list(yanitlar)
        self.istekler: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.istekler.append(request)
        if request.method == "GET" and "/Check/TaxNumber/" in request.url.path:
            if self.mukellef == 200:
                return httpx.Response(200, json=_fixture("mukellef_evet.json"))
            return httpx.Response(404, json={"message": "Mükellef bulunamadı"})
        sonraki = self.yanitlar.pop(0)
        if isinstance(sonraki, Exception):
            raise sonraki
        return sonraki

    def gonderim_istekleri(self) -> list[httpx.Request]:
        return [r for r in self.istekler if r.method == "POST"]


def _saglayici(sunucu: _Sunucu) -> NilveraProvider:
    return NilveraProvider(API_ANAHTAR, transport=httpx.MockTransport(sunucu), geri_cekilme=0)


async def test_efatura_gonderimi_basarili(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "nilvera_ortam", "test")
    sunucu = _Sunucu(200, [httpx.Response(201, json=_fixture("gonder_efatura_basarili.json"))])
    xml = _ubl_xml()

    sonuc = await _saglayici(sunucu).gonder(xml, "ERP2026000000001", "ettn-1")

    assert sonuc.durum == "gonderildi"
    assert sonuc.saglayici_ref == "efatura:6f1c2a9e-3b7d-4c11-9a52-1e8d0f4b7a10"
    sorgu = sunucu.istekler[0]
    assert sorgu.method == "GET"
    assert sorgu.url.host == TEST_HOST
    assert sorgu.url.path == NILVERA_UCLAR["mukellef_sorgu"].format(vkn=VKN)
    istek = sunucu.gonderim_istekleri()[0]
    assert istek.url.host == TEST_HOST
    assert istek.url.path == NILVERA_UCLAR["efatura_gonder"]
    assert istek.headers["Authorization"] == f"Bearer {API_ANAHTAR}"
    assert istek.headers["Content-Type"] == "application/xml"
    assert istek.content == xml
    assert b"<Invoice" in istek.content


async def test_ettn_istek_govdesinde_cbc_uuid_olarak_tasinir(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "nilvera_ortam", "test")
    ettn = "6b1e0c3a-2f4d-5a8e-9c7b-0d1e2f3a4b5c"
    sunucu = _Sunucu(200, [httpx.Response(201, json=_fixture("gonder_efatura_basarili.json"))])

    await _saglayici(sunucu).gonder(_ubl_xml_ettn(ettn), "ERP2026000000007", ettn)

    govde = etree.fromstring(sunucu.gonderim_istekleri()[0].content)
    assert govde.xpath("cbc:UUID/text()", namespaces={"cbc": NS_CBC}) == [ettn]


async def test_ettn_sorgusu_efatura_sonra_earsiv_dener(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "nilvera_ortam", "test")
    ettn = "6b1e0c3a-2f4d-5a8e-9c7b-0d1e2f3a4b5c"
    sunucu = _Sunucu(200, [httpx.Response(404, json={"message": "yok"}), httpx.Response(200, json={"status": "Accepted"})])

    sonuc = await _saglayici(sunucu).durum_sorgula(f"ettn:{ettn}")

    assert sonuc.durum == "kabul"
    assert sonuc.saglayici_ref == f"earsiv:{ettn}"
    yollar = [r.url.path for r in sunucu.istekler if r.method == "GET" and "/Check/" not in r.url.path]
    assert yollar == [
        NILVERA_UCLAR["efatura_durum"].format(uuid=ettn),
        NILVERA_UCLAR["earsiv_durum"].format(uuid=ettn),
    ]


async def test_ettn_sorgusunda_hic_kayit_yoksa_bulunamadi(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "nilvera_ortam", "test")
    ettn = "6b1e0c3a-2f4d-5a8e-9c7b-0d1e2f3a4b5c"
    sunucu = _Sunucu(200, [httpx.Response(404, json={"message": "yok"}), httpx.Response(404, json={"message": "yok"})])

    sonuc = await _saglayici(sunucu).durum_sorgula(f"ettn:{ettn}")

    assert sonuc.durum == nilvera.BULUNAMADI
    assert sonuc.saglayici_ref is None


async def test_alici_mukellef_degilse_earsiv_ucuna_yonlenir(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "nilvera_ortam", "test")
    sunucu = _Sunucu(404, [httpx.Response(200, json=_fixture("gonder_earsiv_basarili.json"))])

    sonuc = await _saglayici(sunucu).gonder(_ubl_xml(), "ERP2026000000002", "ettn-2")

    assert sonuc.saglayici_ref == "earsiv:a4d2e8f1-7c3b-4e96-8b21-5f0c9d6e3a77"
    istek = sunucu.gonderim_istekleri()[0]
    assert istek.url.path == NILVERA_UCLAR["earsiv_gonder"]
    assert b"<Invoice" in istek.content


async def test_401_api_anahtari_gecersiz(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "nilvera_ortam", "test")
    sunucu = _Sunucu(200, [httpx.Response(401, json=_fixture("hata_401.json"))])

    with pytest.raises(ProviderError) as hata:
        await _saglayici(sunucu).gonder(_ubl_xml(), "ERP2026000000003", "ettn-3")

    assert str(hata.value) == "Nilvera API anahtarı geçersiz"
    assert hata.value.yeniden_denenebilir is False
    assert len(sunucu.gonderim_istekleri()) == 1


async def test_400_dogrulama_hatasi_turkce_mesaja_eslenir(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "nilvera_ortam", "test")
    sunucu = _Sunucu(200, [httpx.Response(400, json=_fixture("hata_400_dogrulama.json"))])

    with pytest.raises(ProviderError) as hata:
        await _saglayici(sunucu).gonder(_ubl_xml(), "ERP2026000000004", "ettn-4")

    assert str(hata.value) == "Alıcı VKN bilgisi geçersiz"
    assert hata.value.yeniden_denenebilir is False
    assert len(sunucu.gonderim_istekleri()) == 1


async def test_503_sonra_basari_yeniden_denemeyle_gonderilir(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "nilvera_ortam", "test")
    sunucu = _Sunucu(
        200,
        [
            httpx.Response(503, json=_fixture("hata_503.json")),
            httpx.Response(201, json=_fixture("gonder_efatura_basarili.json")),
        ],
    )

    sonuc = await _saglayici(sunucu).gonder(_ubl_xml(), "ERP2026000000005", "ettn-5")

    assert sonuc.saglayici_ref == "efatura:6f1c2a9e-3b7d-4c11-9a52-1e8d0f4b7a10"
    assert len(sunucu.gonderim_istekleri()) == 2


async def test_surekli_503_en_cok_iki_yeniden_deneme_sonra_yeniden_denebilir_hata(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "nilvera_ortam", "test")
    sunucu = _Sunucu(200, [httpx.Response(503, json=_fixture("hata_503.json")) for _ in range(3)])

    with pytest.raises(ProviderError) as hata:
        await _saglayici(sunucu).gonder(_ubl_xml(), "ERP2026000000006", "ettn-6")

    assert hata.value.yeniden_denenebilir is True
    assert len(sunucu.gonderim_istekleri()) == 3


async def test_zaman_asimi_yeniden_denebilir_hata(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "nilvera_ortam", "test")
    istek_nesnesi = httpx.Request("POST", f"https://{TEST_HOST}{NILVERA_UCLAR['efatura_gonder']}")
    sunucu = _Sunucu(200, [httpx.ReadTimeout("zaman aşımı", request=istek_nesnesi)])

    with pytest.raises(ProviderError) as hata:
        await _saglayici(sunucu).gonder(_ubl_xml(), "ERP2026000000007", "ettn-7")

    assert str(hata.value) == "e-Fatura sağlayıcısına ulaşılamadı, gönderim yeniden denenecek"
    assert hata.value.yeniden_denenebilir is True


async def test_durum_sorgusu_kabul(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "nilvera_ortam", "test")
    sunucu = _Sunucu(200, [httpx.Response(200, json=_fixture("durum_kabul.json"))])

    sonuc = await _saglayici(sunucu).durum_sorgula("efatura:6f1c2a9e-3b7d-4c11-9a52-1e8d0f4b7a10")

    assert sonuc.durum == "kabul"
    assert sonuc.saglayici_ref == "efatura:6f1c2a9e-3b7d-4c11-9a52-1e8d0f4b7a10"
    istek = sunucu.istekler[0]
    assert istek.method == "GET"
    assert istek.url.path == "/einvoice/Sales/6f1c2a9e-3b7d-4c11-9a52-1e8d0f4b7a10/Status"


async def test_gecersiz_referans_reddedilir() -> None:
    sunucu = _Sunucu(200, [])
    with pytest.raises(ProviderError):
        await _saglayici(sunucu).durum_sorgula("MOCK-abc")


async def test_ortam_test_ise_test_adresi_kullanilir(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "nilvera_ortam", "test")
    assert _saglayici(_Sunucu(404, []))._base_url == get_settings().nilvera_api_url_test


async def test_ortam_canli_ise_canli_adresi_kullanilir(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "nilvera_ortam", "canli")
    assert _saglayici(_Sunucu(404, []))._base_url == get_settings().nilvera_api_url_canli


async def test_bilinmeyen_ortam_reddedilir(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "nilvera_ortam", "uretim-gibi")
    with pytest.raises(ProviderError):
        NilveraProvider(API_ANAHTAR)


async def test_kayit_defterinden_nilvera_olusturulur(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "nilvera_ortam", "test")
    monkeypatch.setattr(get_settings(), "app_env", "production")
    saglayici = get_provider("nilvera", api_anahtar=API_ANAHTAR)
    assert isinstance(saglayici, NilveraProvider)
    assert saglayici.name == "nilvera"


async def test_kayit_defterinde_api_anahtarsiz_nilvera_reddedilir() -> None:
    with pytest.raises(ProviderError):
        get_provider("nilvera")


async def test_xml_alici_kimligi_okunur() -> None:
    assert nilvera._alici_kimligi(_ubl_xml("9876543210")) == "9876543210"


async def test_xml_alici_kimligi_yoksa_hata() -> None:
    with pytest.raises(ProviderError):
        nilvera._alici_kimligi(b"<Invoice xmlns='urn:oasis:names:specification:ubl:schema:xsd:Invoice-2'/>")
