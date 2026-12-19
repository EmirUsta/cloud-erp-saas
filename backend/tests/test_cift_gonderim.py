from __future__ import annotations

from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core import kuyruk
from app.core.kuyruk import bir_tur_calistir
from app.core.email import SmtpEmailSender, tekil_alici
from app.modules.efatura import service
from app.modules.efatura.providers import GonderimSonuc, MockProvider, ProviderError
from tests.test_efatura import _setup
from tests.test_kuyruk import _erp_calistir, _erp_satir, _is_kuyruga_al, _isleri_bosalt, _tenant_id


class SahteProvider:
    name = "sahte"

    def __init__(self) -> None:
        self.gonderilen: list[str] = []
        self.sorgulanan: list[str] = []
        self.kabul: dict[str, str] = {}

    async def gonder(self, xml_bytes: bytes, fatura_no: str, ettn: str) -> GonderimSonuc:
        self.gonderilen.append(ettn)
        self.kabul[ettn] = f"SAHTE-{ettn}"
        return GonderimSonuc("gonderildi", self.kabul[ettn], "iletildi")

    async def durum_sorgula(self, saglayici_ref: str) -> GonderimSonuc:
        self.sorgulanan.append(saglayici_ref)
        if saglayici_ref.startswith("ettn:"):
            ettn = saglayici_ref[len("ettn:") :]
            if ettn in self.kabul:
                return GonderimSonuc("kabul", self.kabul[ettn], "sağlayıcıda var")
            return GonderimSonuc("bulunamadi", None, None)
        return GonderimSonuc("kabul", saglayici_ref, None)


async def _gonderim_listesi(client: AsyncClient, fid: str, h: dict) -> list[dict]:
    r = await client.get(f"/api/efatura/fatura/{fid}/gonderimler", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


async def _zamanla_ve_calistir(gonderim_id: str) -> None:
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                text("UPDATE isler SET calisma_zamani = now() WHERE veri->>'gonderim_id' = :g AND durum = 'bekliyor'"),
                {"g": gonderim_id},
            )
    finally:
        await engine.dispose()
    while await bir_tur_calistir(limit=100):
        pass


async def test_kabul_edilip_yanit_kaybolunca_yeniden_gonderilmez(
    client: AsyncClient, make_tenant, monkeypatch
) -> None:
    t = await make_tenant()
    h = t["headers"]
    fid = await _setup(client, t)
    r = await client.post(f"/api/efatura/fatura/{fid}/gonder", headers=h)
    assert r.status_code == 201, r.text
    gid = r.json()["id"]

    sahte = SahteProvider()

    async def saglayici(session: Any) -> SahteProvider:
        return sahte

    monkeypatch.setattr(service, "gonderim_saglayicisi", saglayici)
    gercek_yaz = service._durum_yaz
    cokme = {"tetiklendi": False}

    async def cokertici(*args: Any, **kwargs: Any) -> bool:
        if args[3] == "gonderildi" and not cokme["tetiklendi"]:
            cokme["tetiklendi"] = True
            raise RuntimeError("simüle edilmiş çökme")
        return await gercek_yaz(*args, **kwargs)

    monkeypatch.setattr(service, "_durum_yaz", cokertici)
    await bir_tur_calistir(limit=100)
    kayit = (await _gonderim_listesi(client, fid, h))[0]
    assert kayit["durum"] == "gonderiliyor"
    assert len(sahte.gonderilen) == 1

    await _zamanla_ve_calistir(gid)

    assert len(sahte.gonderilen) == 1
    assert sahte.sorgulanan == [f"ettn:{sahte.gonderilen[0]}"]
    kayit = (await _gonderim_listesi(client, fid, h))[0]
    assert kayit["durum"] == "kabul"
    assert kayit["saglayici_ref"] == f"SAHTE-{sahte.gonderilen[0]}"


async def test_kalici_saglayici_hatasi_yeniden_denenmez(client: AsyncClient, make_tenant, monkeypatch) -> None:
    t = await make_tenant()
    h = t["headers"]
    fid = await _setup(client, t)
    r = await client.post(f"/api/efatura/fatura/{fid}/gonder", headers=h)
    assert r.status_code == 201, r.text
    gid = r.json()["id"]

    class Reddeden(SahteProvider):
        async def gonder(self, xml_bytes: bytes, fatura_no: str, ettn: str) -> GonderimSonuc:
            self.gonderilen.append(ettn)
            raise ProviderError("Alıcı VKN bilgisi geçersiz")

    sahte = Reddeden()

    async def saglayici(session: Any) -> Reddeden:
        return sahte

    monkeypatch.setattr(service, "gonderim_saglayicisi", saglayici)
    await _zamanla_ve_calistir(gid)

    assert len(sahte.gonderilen) == 1
    kayit = (await _gonderim_listesi(client, fid, h))[0]
    assert kayit["durum"] == "hata"
    assert kayit["mesaj"] == "Alıcı VKN bilgisi geçersiz"


@pytest.mark.parametrize(
    ("eski", "yeni", "gecerli"),
    [
        ("kuyrukta", "gonderiliyor", True),
        ("gonderiliyor", "gonderildi", True),
        ("gonderiliyor", "kabul", True),
        ("gonderildi", "kabul", True),
        ("gonderildi", "reddedildi", True),
        ("kabul", "kabul", True),
        ("hata", "kuyrukta", True),
        ("kabul", "gonderildi", False),
        ("kabul", "kuyrukta", False),
        ("kabul", "hata", False),
        ("reddedildi", "kabul", False),
        ("gonderildi", "gonderiliyor", False),
        ("gonderildi", "kuyrukta", False),
    ],
)
def test_durum_gecis_tablosu(eski: str, yeni: str, gecerli: bool) -> None:
    assert service.gecis_gecerli_mi(eski, yeni) is gecerli


async def test_geriye_durum_gecisi_durum_guncellemede_reddedilir(
    client: AsyncClient, make_tenant, monkeypatch
) -> None:
    t = await make_tenant()
    h = t["headers"]
    fid = await _setup(client, t)
    r = await client.post(f"/api/efatura/fatura/{fid}/gonder", headers=h)
    gid = r.json()["id"]
    await _zamanla_ve_calistir(gid)

    async def kabul(self, saglayici_ref: str) -> GonderimSonuc:
        return GonderimSonuc("kabul", saglayici_ref, None)

    monkeypatch.setattr(MockProvider, "durum_sorgula", kabul)
    r = await client.post(f"/api/efatura/gonderim/{gid}/durum-guncelle", headers=h)
    assert r.json()["durum"] == "kabul"

    async def geri(self, saglayici_ref: str) -> GonderimSonuc:
        return GonderimSonuc("gonderildi", saglayici_ref, None)

    monkeypatch.setattr(MockProvider, "durum_sorgula", geri)
    r = await client.post(f"/api/efatura/gonderim/{gid}/durum-guncelle", headers=h)
    assert r.status_code == 200 and r.json()["durum"] == "kabul"


@pytest.mark.parametrize(
    "adres",
    ["a@example.com, b@example.com", "a@example.com;b@example.com", "a@example.com\r\nBcc: c@example.com",
     "a@example.com b@example.com", "", "gecersiz-adres", None],
)
def test_tekil_alici_coklu_ve_gecersiz_adresi_reddeder(adres: Any) -> None:
    assert tekil_alici(adres) is None


def test_tekil_alici_tek_gecerli_adresi_kabul_eder() -> None:
    assert tekil_alici("musteri@example.com") == "musteri@example.com"


class KayitEden:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    async def send(self, to: str, subject: str, body_text: str, ekler=()) -> None:
        self.calls.append((to, subject))


@pytest.mark.parametrize("alici", ["a@example.com, b@example.com", "a@example.com;b@example.com", "x y@example.com"])
async def test_eposta_isi_coklu_alicida_gondermez(monkeypatch, alici: str) -> None:
    gonderen = KayitEden()
    monkeypatch.setattr(kuyruk, "get_email_sender", lambda: gonderen)
    with pytest.raises(ValueError, match="Geçersiz alıcı adresi"):
        await kuyruk._eposta_gonder({"alici": alici, "konu": "k", "metin": "m", "ekler": []}, None)
    assert gonderen.calls == []


async def test_eposta_isi_tek_alicida_bir_kez_gonderir(monkeypatch) -> None:
    gonderen = KayitEden()
    monkeypatch.setattr(kuyruk, "get_email_sender", lambda: gonderen)
    await kuyruk._eposta_gonder({"alici": "musteri@example.com", "konu": "k", "metin": "m", "ekler": []}, None)
    assert gonderen.calls == [("musteri@example.com", "k")]


class KimlikYakalayan(SmtpEmailSender):
    def __init__(self) -> None:
        self.kimlikler: list[str | None] = []

    def _send_sync(
        self, to: str, subject: str, body_text: str, ekler: Any, message_id: str | None = None
    ) -> None:
        self.kimlikler.append(message_id)


async def test_kesinti_sonrasi_eposta_ikinci_kez_gonderilmez(make_tenant, monkeypatch) -> None:
    await _isleri_bosalt()
    tid = _tenant_id(await make_tenant("cift-eposta"))
    gonderen = KayitEden()
    monkeypatch.setattr(kuyruk, "get_email_sender", lambda: gonderen)
    gercek_bitir = kuyruk._bitir
    kesinti = {"tetiklendi": False}

    async def kesintili_bitir(is_id: Any, sonuc: str, hata: Any, sessionmaker: Any) -> Any:
        if sonuc == "tamam" and not kesinti["tetiklendi"]:
            kesinti["tetiklendi"] = True
            raise RuntimeError("simüle edilmiş kesinti")
        return await gercek_bitir(is_id, sonuc, hata, sessionmaker)

    monkeypatch.setattr(kuyruk, "_bitir", kesintili_bitir)
    is_id = await _is_kuyruga_al(
        tid, "eposta_gonder", {"alici": "musteri@example.com", "konu": "k", "metin": "m", "ekler": []}
    )
    with pytest.raises(RuntimeError, match="simüle edilmiş kesinti"):
        await bir_tur_calistir(limit=100)
    assert len(gonderen.calls) == 1

    await _erp_calistir("UPDATE isler SET durum = 'bekliyor', calisma_zamani = now() WHERE id = :id", {"id": is_id})
    await _isleri_bosalt()

    assert gonderen.calls == [("musteri@example.com", "k")]
    assert (await _erp_satir(is_id))["durum"] == "tamam"


async def test_smtp_mesaj_kimligi_is_kimligine_gore_uretilir(make_tenant, monkeypatch) -> None:
    await _isleri_bosalt()
    tid = _tenant_id(await make_tenant("cift-msgid"))
    yakalayan = KimlikYakalayan()
    monkeypatch.setattr(kuyruk, "get_email_sender", lambda: yakalayan)
    is_id = await _is_kuyruga_al(
        tid, "eposta_gonder", {"alici": "musteri@example.com", "konu": "k", "metin": "m", "ekler": []}
    )
    await bir_tur_calistir(limit=100)
    assert yakalayan.kimlikler == [f"<{is_id}@{get_settings().alan_adi}>"]


async def test_mock_saglayici_yalnizca_kendi_referanslarini_bulur() -> None:
    saglayici = MockProvider()
    assert (await saglayici.durum_sorgula("ettn:6f1c2d3e")).durum == "bulunamadi"
    assert (await saglayici.durum_sorgula("bilinmeyen-ref")).durum == "bulunamadi"
    assert (await saglayici.durum_sorgula("MOCK-0123456789abcdef")).durum == "kabul"
