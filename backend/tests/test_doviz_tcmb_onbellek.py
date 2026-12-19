from __future__ import annotations

import asyncio
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

import httpx
import pytest

from app.modules.doviz import tcmb
from app.modules.doviz.tcmb import TcmbBulten, TcmbClient, TcmbHatasi, TcmbKur

GECMIS = date(2024, 3, 11)
XML = (
    b'<?xml version="1.0" encoding="UTF-8"?>'
    b'<Tarih_Date Tarih="11.03.2024" Date="03/11/2024">'
    b'<Currency CurrencyCode="USD" Unit="1"><Unit>1</Unit><ForexBuying>32.1</ForexBuying>'
    b"<ForexSelling>32.2</ForexSelling><BanknoteBuying>32.0</BanknoteBuying>"
    b"<BanknoteSelling>32.3</BanknoteSelling></Currency>"
    b"</Tarih_Date>"
)


def _bulten(gun: date = GECMIS) -> TcmbBulten:
    kur = TcmbKur("USD", 1, Decimal("32.1"), Decimal("32.2"), Decimal("32.0"), Decimal("32.3"))
    return TcmbBulten(tarih=gun, kurlar=(kur,))


@pytest.fixture(autouse=True)
def _temiz_onbellek():
    tcmb._onbellek_temizle()
    yield
    tcmb._onbellek_temizle()


def _sayac_ag(monkeypatch: pytest.MonkeyPatch, sonuc=None, *, hata: Exception | None = None) -> list[date]:
    cagrilar: list[date] = []

    async def sahte(self: TcmbClient, gun: date):
        cagrilar.append(gun)
        if hata is not None:
            raise hata
        await asyncio.sleep(0.01)
        return _bulten(gun) if sonuc is None else sonuc

    monkeypatch.setattr(TcmbClient, "_ag_getir", sahte)
    return cagrilar


def _istemci(transport: httpx.AsyncBaseTransport | None = None) -> TcmbClient:
    return TcmbClient("https://tcmb.test/kurlar", 5.0, transport=transport)


async def test_gecmis_tarih_ikinci_cagrida_aga_gitmez(monkeypatch: pytest.MonkeyPatch) -> None:
    cagrilar = _sayac_ag(monkeypatch)
    istemci = _istemci()
    ilk = await istemci.bulten_getir(GECMIS)
    ikinci = await istemci.bulten_getir(GECMIS)
    assert ilk == ikinci == _bulten()
    assert cagrilar == [GECMIS]


async def test_bulunamayan_tarih_none_olarak_onbellenir(monkeypatch: pytest.MonkeyPatch) -> None:
    cagrilar: list[date] = []

    async def yok(self: TcmbClient, gun: date):
        cagrilar.append(gun)
        return None

    monkeypatch.setattr(TcmbClient, "_ag_getir", yok)
    istemci = _istemci()
    assert await istemci.bulten_getir(GECMIS) is None
    assert await istemci.bulten_getir(GECMIS) is None
    assert cagrilar == [GECMIS]


async def test_hata_onbellenmez(monkeypatch: pytest.MonkeyPatch) -> None:
    durum = {"hata": True}
    cagrilar: list[date] = []

    async def degisken(self: TcmbClient, gun: date):
        cagrilar.append(gun)
        if durum["hata"]:
            raise TcmbHatasi("TCMB'ye ulaşılamadı: ConnectError")
        return _bulten(gun)

    monkeypatch.setattr(TcmbClient, "_ag_getir", degisken)
    istemci = _istemci()
    with pytest.raises(TcmbHatasi):
        await istemci.bulten_getir(GECMIS)
    durum["hata"] = False
    assert await istemci.bulten_getir(GECMIS) == _bulten()
    assert cagrilar == [GECMIS, GECMIS]


async def test_ayni_tarih_eszamanli_istekler_tek_aga_iner(monkeypatch: pytest.MonkeyPatch) -> None:
    cagrilar = _sayac_ag(monkeypatch)
    istemci = _istemci()
    sonuclar = await asyncio.gather(*(istemci.bulten_getir(GECMIS) for _ in range(8)))
    assert all(s == _bulten() for s in sonuclar)
    assert cagrilar == [GECMIS]


async def test_farkli_tarihler_birbirini_bekletmez_ve_ayri_cagrilir(monkeypatch: pytest.MonkeyPatch) -> None:
    cagrilar = _sayac_ag(monkeypatch)
    istemci = _istemci()
    await asyncio.gather(
        istemci.bulten_getir(GECMIS), istemci.bulten_getir(GECMIS + timedelta(days=1))
    )
    assert sorted(cagrilar) == [GECMIS, GECMIS + timedelta(days=1)]


async def test_bugunun_verisi_ttl_sonra_yenilenir(monkeypatch: pytest.MonkeyPatch) -> None:
    bugun = date.today()
    saat = [1000.0]
    monkeypatch.setattr(tcmb, "time", SimpleNamespace(monotonic=lambda: saat[0]))
    cagrilar = _sayac_ag(monkeypatch)
    istemci = _istemci()
    await istemci.bulten_getir(bugun)
    saat[0] += tcmb.BUGUN_TTL_SANIYE - 1
    await istemci.bulten_getir(bugun)
    assert cagrilar == [bugun]
    saat[0] += 2
    await istemci.bulten_getir(bugun)
    assert cagrilar == [bugun, bugun]


async def test_gecmis_tarih_ttl_sonrasinda_da_onbellekte_kalir(monkeypatch: pytest.MonkeyPatch) -> None:
    saat = [0.0]
    monkeypatch.setattr(tcmb, "time", SimpleNamespace(monotonic=lambda: saat[0]))
    cagrilar = _sayac_ag(monkeypatch)
    istemci = _istemci()
    await istemci.bulten_getir(GECMIS)
    saat[0] += 10 * tcmb.BUGUN_TTL_SANIYE
    await istemci.bulten_getir(GECMIS)
    assert cagrilar == [GECMIS]


async def test_boyut_siniri_en_eski_kaydi_atar(monkeypatch: pytest.MonkeyPatch) -> None:
    cagrilar = _sayac_ag(monkeypatch)
    istemci = _istemci()
    ilk = GECMIS
    for i in range(tcmb.ONBELLEK_BOYUT + 1):
        await istemci.bulten_getir(ilk + timedelta(days=i))
    assert len(tcmb._onbellek) == tcmb.ONBELLEK_BOYUT
    cagrilar.clear()
    await istemci.bulten_getir(ilk + timedelta(days=tcmb.ONBELLEK_BOYUT))
    assert cagrilar == []
    await istemci.bulten_getir(ilk)
    assert cagrilar == [ilk]


async def test_farkli_base_url_ayri_onbellenir(monkeypatch: pytest.MonkeyPatch) -> None:
    cagrilar = _sayac_ag(monkeypatch)
    await TcmbClient("https://a.test", 5.0).bulten_getir(GECMIS)
    await TcmbClient("https://b.test", 5.0).bulten_getir(GECMIS)
    assert len(cagrilar) == 2


async def test_httpx_katmani_ikinci_cagrida_istek_atmaz() -> None:
    istekler: list[str] = []

    def isleyici(request: httpx.Request) -> httpx.Response:
        istekler.append(str(request.url))
        return httpx.Response(200, content=XML)

    istemci = _istemci(httpx.MockTransport(isleyici))
    ilk = await istemci.bulten_getir(GECMIS)
    ikinci = await istemci.bulten_getir(GECMIS)
    assert ilk is not None and ilk == ikinci
    assert istekler == ["https://tcmb.test/kurlar/202403/11032024.xml"]


async def test_httpx_hata_durumu_korunur() -> None:
    def isleyici(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    istemci = _istemci(httpx.MockTransport(isleyici))
    with pytest.raises(TcmbHatasi, match="HTTP 500"):
        await istemci.bulten_getir(GECMIS)
