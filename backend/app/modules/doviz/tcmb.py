from __future__ import annotations

import asyncio
import re
import time
from collections import OrderedDict
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

import httpx
from lxml import etree

from app.core.config import get_settings
from app.core.zaman import bugun_istanbul
from app.modules.doviz.errors import TcmbHatasi

ISO_KOD = re.compile(r"[A-Z]{3}")


@dataclass(frozen=True)
class TcmbKur:
    para_birimi: str
    birim: int
    doviz_alis: Decimal | None
    doviz_satis: Decimal | None
    efektif_alis: Decimal | None
    efektif_satis: Decimal | None


@dataclass(frozen=True)
class TcmbBulten:
    tarih: date
    kurlar: tuple[TcmbKur, ...]


def _decimal(text: str | None) -> Decimal | None:
    if text is None or not text.strip():
        return None
    try:
        value = Decimal(text.strip())
    except InvalidOperation as exc:
        raise TcmbHatasi("TCMB kur değeri sayı değil") from exc
    if not value.is_finite() or value < 0:
        raise TcmbHatasi("TCMB kur değeri geçersiz")
    return value


def bulten_ayristir(xml: bytes) -> TcmbBulten:
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False)
    try:
        root = etree.fromstring(xml, parser)
    except etree.XMLSyntaxError as exc:
        raise TcmbHatasi("TCMB XML ayrıştırılamadı") from exc
    if root.getroottree().docinfo.doctype:
        raise TcmbHatasi("DTD içeren TCMB yanıtı reddedildi")
    if root.tag != "Tarih_Date":
        raise TcmbHatasi("Beklenmeyen TCMB kök elemanı")
    try:
        tarih = datetime.strptime(root.get("Tarih", ""), "%d.%m.%Y").date()
    except ValueError as exc:
        raise TcmbHatasi("TCMB bülten tarihi geçersiz") from exc

    kurlar: dict[str, TcmbKur] = {}
    for el in root.findall("Currency"):
        kod = (el.get("CurrencyCode") or "").strip().upper()
        if not ISO_KOD.fullmatch(kod):
            raise TcmbHatasi("TCMB para birimi kodu geçersiz")
        try:
            birim = int(el.findtext("Unit") or "")
        except ValueError as exc:
            raise TcmbHatasi("TCMB birim değeri geçersiz") from exc
        if birim <= 0:
            raise TcmbHatasi("TCMB birim değeri geçersiz")
        kurlar[kod] = TcmbKur(
            para_birimi=kod,
            birim=birim,
            doviz_alis=_decimal(el.findtext("ForexBuying")),
            doviz_satis=_decimal(el.findtext("ForexSelling")),
            efektif_alis=_decimal(el.findtext("BanknoteBuying")),
            efektif_satis=_decimal(el.findtext("BanknoteSelling")),
        )
    if not kurlar:
        raise TcmbHatasi("TCMB bülteninde kur yok")
    return TcmbBulten(tarih=tarih, kurlar=tuple(kurlar.values()))


BUGUN_TTL_SANIYE = 900.0
ONBELLEK_BOYUT = 64
KILIT_TEMIZLEME_ESIGI = 256

_OnbellekAnahtari = tuple[str, httpx.AsyncBaseTransport | None, date]

_onbellek: OrderedDict[_OnbellekAnahtari, tuple[TcmbBulten | None, float | None]] = OrderedDict()
_kilitler: dict[_OnbellekAnahtari, asyncio.Lock] = {}
_kilit_dongusu: asyncio.AbstractEventLoop | None = None


def _onbellek_temizle() -> None:
    global _kilit_dongusu
    _onbellek.clear()
    _kilitler.clear()
    _kilit_dongusu = None


def _onbellekten_oku(anahtar: _OnbellekAnahtari) -> tuple[TcmbBulten | None, bool]:
    kayit = _onbellek.get(anahtar)
    if kayit is None:
        return None, False
    bulten, son_gecerlilik = kayit
    if son_gecerlilik is not None and time.monotonic() >= son_gecerlilik:
        del _onbellek[anahtar]
        return None, False
    _onbellek.move_to_end(anahtar)
    return bulten, True


def _onbellege_yaz(anahtar: _OnbellekAnahtari, bulten: TcmbBulten | None, bugun: bool) -> None:
    son_gecerlilik = time.monotonic() + BUGUN_TTL_SANIYE if bugun else None
    _onbellek[anahtar] = (bulten, son_gecerlilik)
    _onbellek.move_to_end(anahtar)
    while len(_onbellek) > ONBELLEK_BOYUT:
        _onbellek.popitem(last=False)


def _kilit_al(anahtar: _OnbellekAnahtari) -> asyncio.Lock:
    global _kilit_dongusu
    dongu = asyncio.get_running_loop()
    if _kilit_dongusu is not dongu:
        _kilitler.clear()
        _kilit_dongusu = dongu
    if len(_kilitler) > KILIT_TEMIZLEME_ESIGI:
        for eski, kilit in list(_kilitler.items()):
            if not kilit.locked():
                del _kilitler[eski]
    kilit = _kilitler.get(anahtar)
    if kilit is None:
        kilit = _kilitler[anahtar] = asyncio.Lock()
    return kilit


class TcmbClient:
    def __init__(
        self,
        base_url: str,
        timeout: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._transport = transport

    @classmethod
    def from_settings(cls) -> TcmbClient:
        settings = get_settings()
        return cls(settings.tcmb_base_url, settings.tcmb_timeout)

    def url_for(self, gun: date) -> str:
        if gun == bugun_istanbul():
            return f"{self._base_url}/today.xml"
        return f"{self._base_url}/{gun:%Y%m}/{gun:%d%m%Y}.xml"

    async def bulten_getir(self, gun: date) -> TcmbBulten | None:
        anahtar: _OnbellekAnahtari = (self._base_url, self._transport, gun)
        bulunan, var = _onbellekten_oku(anahtar)
        if var:
            return bulunan
        async with _kilit_al(anahtar):
            bulunan, var = _onbellekten_oku(anahtar)
            if var:
                return bulunan
            bulten = await self._ag_getir(gun)
            _onbellege_yaz(anahtar, bulten, bugun=gun == bugun_istanbul())
            return bulten

    async def _ag_getir(self, gun: date) -> TcmbBulten | None:
        try:
            async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as http:
                response = await http.get(self.url_for(gun))
        except httpx.HTTPError as exc:
            raise TcmbHatasi(f"TCMB'ye ulaşılamadı: {type(exc).__name__}") from exc
        if response.status_code == 404:
            return None
        if response.status_code != 200:
            raise TcmbHatasi(f"TCMB HTTP {response.status_code} döndü")
        return bulten_ayristir(response.content)
