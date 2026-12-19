from __future__ import annotations

import asyncio
from typing import Any

import httpx
from lxml import etree

from app.core.config import get_settings
from app.domain.ubl_tr import NS_CAC, NS_CBC
from app.modules.efatura.providers import GonderimSonuc, ProviderError

NILVERA_UCLAR: dict[str, str] = {
    "efatura_gonder": "/einvoice/Send/Xml",
    "earsiv_gonder": "/earchive/Send/Xml",
    "mukellef_sorgu": "/general/GlobalCompany/Check/TaxNumber/{vkn}",
    "efatura_durum": "/einvoice/Sales/{uuid}/Status",
    "earsiv_durum": "/earchive/Sales/{uuid}/Status",
}

NILVERA_ORTAMLAR = frozenset({"test", "canli"})
ZAMAN_ASIMI_SANIYE = 30.0
YENIDEN_DENEME_SAYISI = 2
GERI_CEKILME_SANIYE = 0.5
YENIDEN_DENEME_MESAJI = "e-Fatura sağlayıcısına ulaşılamadı, gönderim yeniden denenecek"

NILVERA_DOGRULAMA_ESLEME: dict[str, str] = {
    "vkn": "Alıcı VKN bilgisi geçersiz",
    "tckn": "Alıcı TCKN bilgisi geçersiz",
    "schematron": "Fatura GİB şematron kurallarına uymuyor",
    "xsd": "Fatura XML'i UBL şemasına uymuyor",
    "mükerrer": "Bu fatura daha önce gönderilmiş",
    "duplicate": "Bu fatura daha önce gönderilmiş",
    "tarih": "Fatura tarihi geçersiz",
}

NILVERA_DURUM_ESLEME: dict[str, str] = {
    "accepted": "kabul",
    "approved": "kabul",
    "rejected": "reddedildi",
    "declined": "reddedildi",
    "waiting": "gonderildi",
    "sent": "gonderildi",
    "queued": "gonderildi",
    "processing": "gonderildi",
}

_KANAL_DURUM_UCU = {"efatura": "efatura_durum", "earsiv": "earsiv_durum"}
_NS = {"cac": NS_CAC, "cbc": NS_CBC}
BULUNAMADI = "bulunamadi"
ETTN_REF_ONEKI = "ettn:"


def _base_url() -> str:
    settings = get_settings()
    ortam = settings.nilvera_ortam.strip().lower()
    if ortam not in NILVERA_ORTAMLAR:
        raise ProviderError(f"Bilinmeyen Nilvera ortamı: {ortam!r}")
    if ortam == "test":
        return settings.nilvera_api_url_test
    return settings.nilvera_api_url_canli


def _alici_kimligi(xml_bytes: bytes) -> str:
    try:
        kok = etree.fromstring(xml_bytes)
    except etree.XMLSyntaxError as exc:
        raise ProviderError("Fatura XML'i okunamadı") from exc
    kimlikler = kok.xpath(
        "cac:AccountingCustomerParty/cac:Party/cac:PartyIdentification/cbc:ID", namespaces=_NS
    )
    if not kimlikler or not (kimlikler[0].text or "").strip():
        raise ProviderError("Alıcı VKN/TCKN XML'de bulunamadı")
    return kimlikler[0].text.strip()


def _metinleri_topla(govde: Any) -> list[str]:
    if isinstance(govde, str):
        return [govde]
    if isinstance(govde, list):
        return [metin for oge in govde for metin in _metinleri_topla(oge)]
    if isinstance(govde, dict):
        metinler: list[str] = []
        for anahtar in ("message", "Message", "title", "detail", "error", "Errors", "errors"):
            if anahtar in govde:
                metinler.extend(_metinleri_topla(govde[anahtar]))
        return metinler
    return []


def _yanit_metni(yanit: httpx.Response) -> str:
    try:
        govde = yanit.json()
    except ValueError:
        return yanit.text.strip()
    return " ".join(_metinleri_topla(govde)).strip()


def _dogrulama_mesaji(yanit: httpx.Response) -> str:
    metin = _yanit_metni(yanit)
    kucuk = metin.lower()
    for anahtar, mesaj in NILVERA_DOGRULAMA_ESLEME.items():
        if anahtar in kucuk:
            return mesaj
    if metin:
        return f"Nilvera fatura doğrulamasından geçemedi: {metin}"
    return "Nilvera fatura doğrulamasından geçemedi"


def _hata(yanit: httpx.Response) -> ProviderError:
    if yanit.status_code == 401:
        return ProviderError("Nilvera API anahtarı geçersiz")
    if yanit.status_code == 400:
        return ProviderError(_dogrulama_mesaji(yanit))
    return ProviderError(f"Nilvera hatası (HTTP {yanit.status_code})")


def _govde_alani(yanit: httpx.Response, anahtarlar: tuple[str, ...]) -> str:
    try:
        govde = yanit.json()
    except ValueError as exc:
        raise ProviderError("Nilvera yanıtı çözümlenemedi") from exc
    if isinstance(govde, dict):
        for anahtar in anahtarlar:
            deger = govde.get(anahtar)
            if isinstance(deger, str) and deger:
                return deger
    raise ProviderError("Nilvera yanıtında belge kimliği yok")


class NilveraProvider:
    name = "nilvera"

    def __init__(
        self,
        api_anahtar: str,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        geri_cekilme: float = GERI_CEKILME_SANIYE,
    ) -> None:
        if not api_anahtar:
            raise ProviderError("Nilvera API anahtarı tanımlı değil")
        self._api_anahtar = api_anahtar
        self._base_url = _base_url()
        self._transport = transport
        self._geri_cekilme = geri_cekilme

    def _istemci(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self._base_url,
            headers={"Authorization": f"Bearer {self._api_anahtar}", "Accept": "application/json"},
            timeout=ZAMAN_ASIMI_SANIYE,
            transport=self._transport,
        )

    async def _istek(self, istemci: httpx.AsyncClient, metod: str, yol: str, **kwargs: Any) -> httpx.Response:
        deneme = 0
        while True:
            try:
                yanit = await istemci.request(metod, yol, **kwargs)
            except httpx.TransportError as exc:
                raise ProviderError(YENIDEN_DENEME_MESAJI, yeniden_denenebilir=True) from exc
            if yanit.status_code != 429 and yanit.status_code < 500:
                return yanit
            if deneme >= YENIDEN_DENEME_SAYISI:
                raise ProviderError(
                    f"Nilvera geçici olarak yanıt vermiyor (HTTP {yanit.status_code})",
                    yeniden_denenebilir=True,
                )
            deneme += 1
            await asyncio.sleep(self._geri_cekilme * deneme)

    async def _mukellef_mi(self, istemci: httpx.AsyncClient, vkn: str) -> bool:
        yanit = await self._istek(istemci, "GET", NILVERA_UCLAR["mukellef_sorgu"].format(vkn=vkn))
        if yanit.status_code == 200:
            return True
        if yanit.status_code == 404:
            return False
        raise _hata(yanit)

    async def gonder(self, xml_bytes: bytes, fatura_no: str, ettn: str) -> GonderimSonuc:
        vkn = _alici_kimligi(xml_bytes)
        async with self._istemci() as istemci:
            efatura = await self._mukellef_mi(istemci, vkn)
            if efatura:
                kanal, yol = "efatura", NILVERA_UCLAR["efatura_gonder"]
            else:
                kanal, yol = "earsiv", NILVERA_UCLAR["earsiv_gonder"]
            yanit = await self._istek(
                istemci, "POST", yol, content=xml_bytes, headers={"Content-Type": "application/xml"}
            )
        if yanit.status_code not in (200, 201, 202):
            raise _hata(yanit)
        belge_uuid = _govde_alani(yanit, ("uuid", "id"))
        return GonderimSonuc("gonderildi", f"{kanal}:{belge_uuid}", f"{fatura_no} Nilvera'ya iletildi")

    async def durum_sorgula(self, saglayici_ref: str) -> GonderimSonuc:
        if saglayici_ref.startswith(ETTN_REF_ONEKI):
            return await self._ettn_sorgula(saglayici_ref[len(ETTN_REF_ONEKI) :])
        kanal, _, belge_uuid = saglayici_ref.partition(":")
        uc_anahtari = _KANAL_DURUM_UCU.get(kanal)
        if uc_anahtari is None or not belge_uuid:
            raise ProviderError("Geçersiz Nilvera referansı")
        async with self._istemci() as istemci:
            yanit = await self._istek(istemci, "GET", NILVERA_UCLAR[uc_anahtari].format(uuid=belge_uuid))
        if yanit.status_code != 200:
            raise _hata(yanit)
        return _durum_sonucu(yanit, saglayici_ref)

    async def _ettn_sorgula(self, ettn: str) -> GonderimSonuc:
        async with self._istemci() as istemci:
            for kanal, uc_anahtari in _KANAL_DURUM_UCU.items():
                yanit = await self._istek(istemci, "GET", NILVERA_UCLAR[uc_anahtari].format(uuid=ettn))
                if yanit.status_code == 200:
                    return _durum_sonucu(yanit, f"{kanal}:{ettn}")
                if yanit.status_code != 404:
                    raise _hata(yanit)
        return GonderimSonuc(BULUNAMADI, None, "Nilvera'da gönderim bulunamadı")


def _durum_sonucu(yanit: httpx.Response, saglayici_ref: str) -> GonderimSonuc:
    durum_metni = _govde_alani(yanit, ("status", "durum", "Status")).lower()
    durum = NILVERA_DURUM_ESLEME.get(durum_metni, "gonderildi")
    return GonderimSonuc(durum, saglayici_ref, f"Nilvera durumu: {durum_metni}")
