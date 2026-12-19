from __future__ import annotations

import io
from decimal import Decimal

import pytest
from openpyxl import load_workbook
from pydantic import ValidationError
from starlette.requests import Request

from app.core.config import Settings
from app.core.ratelimit import client_ip
from app.modules.denetim.middleware import USER_AGENT_UZUNLUK, YOL_UZUNLUK, _metin_temizle
from app.modules.disa_aktar.service import _csv_hucre
from app.modules.rapor.export import build_xlsx

ZARARLI = [
    '=HYPERLINK("http://saldirgan.example","tikla")',
    "+cmd|' /C calc'!A0",
    "-2+3",
    "@SUM(1+1)",
    "\tgizli",
    "\rgizli",
]


class _Ayar:
    def __init__(self, count: int, proxies: list[str] | None = None) -> None:
        self.trusted_proxy_count = count
        self.trusted_proxies = proxies or []


def _istek(host: str, xff: str | None = None) -> Request:
    basliklar = [(b"x-forwarded-for", xff.encode())] if xff is not None else []
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/",
            "headers": basliklar,
            "client": (host, 1234),
            "query_string": b"",
        }
    )


def _hucre_ayrintisi(xlsx: bytes) -> dict[str, tuple[object, str, bool]]:
    wb = load_workbook(io.BytesIO(xlsx))
    sonuc: dict[str, tuple[object, str, bool]] = {}
    for satir in wb.active.iter_rows():
        for hucre in satir:
            if hucre.value is not None:
                sonuc[hucre.coordinate] = (hucre.value, hucre.data_type, bool(hucre.quotePrefix))
    return sonuc


def test_xlsx_formul_benzeri_metin_formul_olarak_yazilmaz() -> None:
    xlsx = build_xlsx("Test", ["Baslik"], [[z] for z in ZARARLI], preamble=[("Cari", ZARARLI[0])], footer=[ZARARLI[1]])
    wb = load_workbook(io.BytesIO(xlsx))
    for satir in wb.active.iter_rows():
        for hucre in satir:
            assert hucre.data_type != "f", f"{hucre.coordinate} formul olarak yazildi"
    ayrinti = _hucre_ayrintisi(xlsx)
    assert ayrinti["B1"] == (ZARARLI[0], "s", True)
    assert ayrinti["A4"] == (ZARARLI[0], "s", True)
    assert ayrinti["A6"] == (ZARARLI[2], "s", True)


def test_xlsx_normal_metin_etkilenmez() -> None:
    xlsx = build_xlsx("Test", ["Unvan"], [["Normal Ltd"]])
    ayrinti = _hucre_ayrintisi(xlsx)
    assert ayrinti["A2"] == ("Normal Ltd", "s", False)


def test_xlsx_decimal_ve_tamsayi_sayi_olarak_kalir() -> None:
    xlsx = build_xlsx(
        "Test",
        ["Matrah", "Adet"],
        [[Decimal("-1234.56"), 7], [Decimal("10"), None]],
        footer=[Decimal("-1224.56"), 17],
    )
    wb = load_workbook(io.BytesIO(xlsx))
    ws = wb.active
    assert float(ws["A2"].value) == -1234.56
    assert ws["A2"].data_type == "n"
    assert ws["B2"].value == 7 and ws["B2"].data_type == "n"
    assert ws["A2"].number_format == "#,##0.00"
    assert ws["A4"].data_type == "n"


def test_csv_formul_benzeri_metin_onekle_korunur() -> None:
    for zararli in ZARARLI:
        cikti = _csv_hucre(zararli)
        assert cikti == "'" + zararli


def test_csv_normal_deger_ve_sayi_degismez() -> None:
    assert _csv_hucre("Normal") == "Normal"
    assert _csv_hucre(Decimal("-1.5")) == "-1,5"
    assert _csv_hucre(None) == ""
    assert _csv_hucre(True) == "Evet"


def test_denetim_metin_temizleme_kontrol_karakterlerini_siler() -> None:
    ham = "Mozilla/5.0\r\nX-Injected: 1\t\x00\x1b[31m"
    temiz = _metin_temizle(ham, USER_AGENT_UZUNLUK)
    assert all(ord(k) >= 0x20 and ord(k) != 0x7F for k in temiz)
    assert "\r" not in temiz and "\n" not in temiz and "\t" not in temiz


def test_denetim_metin_temizleme_uzunluk_sinirlar() -> None:
    assert len(_metin_temizle("a" * 1000, USER_AGENT_UZUNLUK)) == USER_AGENT_UZUNLUK
    assert len(_metin_temizle("/x" * 1000, YOL_UZUNLUK)) == YOL_UZUNLUK
    assert _metin_temizle("/api/cari", YOL_UZUNLUK) == "/api/cari"


def test_kontrol_xff_varsayilan_ozel_ag_proxysine_guvenir(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.core.ratelimit.get_settings", lambda: _Ayar(1))
    assert client_ip(_istek("10.0.0.5", "1.2.3.4")) == "1.2.3.4"
    assert client_ip(_istek("127.0.0.1", "1.2.3.4")) == "1.2.3.4"
    assert client_ip(_istek("192.168.1.9", "1.2.3.4, 5.6.7.8")) == "5.6.7.8"


def test_kontrol_xff_genel_ip_dogrudan_baglantida_yok_sayilir(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.core.ratelimit.get_settings", lambda: _Ayar(1))
    assert client_ip(_istek("8.8.8.8", "1.2.3.4")) == "8.8.8.8"


def test_kontrol_xff_ozel_ag_olsa_da_allowlistte_degilse_yok_sayilir(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.core.ratelimit.get_settings", lambda: _Ayar(1, ["203.0.113.0/24"]))
    assert client_ip(_istek("10.0.0.5", "1.2.3.4")) == "10.0.0.5"


def test_kontrol_xff_allowlistteki_proxyden_gelir(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.core.ratelimit.get_settings", lambda: _Ayar(1, ["203.0.113.0/24"]))
    assert client_ip(_istek("203.0.113.7", "1.2.3.4")) == "1.2.3.4"


def test_kontrol_xff_proxy_sayisi_sifirken_guvenilmez(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.core.ratelimit.get_settings", lambda: _Ayar(0))
    assert client_ip(_istek("10.0.0.5", "1.2.3.4")) == "10.0.0.5"


def test_kontrol_xff_gecersiz_host_degerinde_dogrudan_doner(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.core.ratelimit.get_settings", lambda: _Ayar(1))
    istek = Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/",
            "headers": [(b"x-forwarded-for", b"1.2.3.4")],
            "client": None,
            "query_string": b"",
        }
    )
    assert client_ip(istek) == "unknown"


def test_kontrol_trusted_proxies_bozuk_cidr_reddedilir() -> None:
    with pytest.raises(ValidationError):
        Settings(jwt_secret="x" * 40, trusted_proxies=["bozuk-cidr"])


def test_kontrol_trusted_proxies_varsayilan_bos() -> None:
    assert Settings(jwt_secret="x" * 40).trusted_proxies == []
