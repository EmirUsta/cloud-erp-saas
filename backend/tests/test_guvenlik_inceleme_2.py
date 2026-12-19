from __future__ import annotations

import csv
import io
import re
import smtplib
import uuid
import zipfile
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from httpx import AsyncClient
from starlette.requests import Request

from app.core import ratelimit
from app.core.config import get_settings
from app.core.email import SmtpEmailSender
from app.modules.abonelik import planlar
from app.modules.destek import bildirim
from app.modules.destek.ayar import DestekAyar
from tests.test_fatura_belge import PROFIL
from tests.test_kullanici_yetki import _kullanici_olustur

GELEN_FIXTURE = Path(__file__).parent / "fixtures" / "gelen" / "tedarikci_temel.xml"
PAZARYERI = "/api/pazaryeri"


def _zip_csv_baslik(raw: bytes) -> list[str]:
    satirlar = list(csv.reader(io.StringIO(raw.decode("utf-8-sig")), delimiter=";"))
    return satirlar[0]


async def _zip(client: AsyncClient, t: dict) -> zipfile.ZipFile:
    r = await client.get("/api/disa-aktar/tam", headers=t["headers"])
    assert r.status_code == 200, r.text
    return zipfile.ZipFile(io.BytesIO(r.content))


async def _cari_id(client: AsyncClient, t: dict) -> str:
    r = await client.post(
        "/api/cari", json={"unvan": "Acme", "vergi_no": None, "tip": "musteri"}, headers=t["headers"]
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _onayli_fatura(client: AsyncClient, t: dict, tarih: date | None = None) -> str:
    cari = await _cari_id(client, t)
    govde: dict = {
        "tip": "satis",
        "cari_id": cari,
        "satirlar": [{"urun_id": None, "miktar": "1", "birim_fiyat": "100", "kdv_orani": 20, "aciklama": "Mal"}],
    }
    if tarih is not None:
        govde["tarih"] = tarih.isoformat()
    r = await client.post("/api/fatura", json=govde, headers=t["headers"])
    assert r.status_code == 201, r.text
    fid = r.json()["id"]
    onay = await client.post(f"/api/fatura/{fid}/onayla", headers=t["headers"])
    assert onay.status_code == 200, onay.text
    return fid


async def _urun_id(client: AsyncClient, t: dict, kod: str) -> str:
    r = await client.post(
        "/api/stok",
        json={"kod": kod, "ad": f"Ürün {kod}", "birim": "adet", "kdv_orani": 20, "alis_fiyati": "5", "satis_fiyati": "10"},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _baglanti_id(client: AsyncClient, t: dict) -> str:
    r = await client.post(
        f"{PAZARYERI}/baglantilar", json={"pazaryeri": "mock", "ad": "Mock"}, headers=t["headers"]
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


# --- Pazaryeri ---------------------------------------------------------------


async def test_kontrol_disa_aktarimda_pazaryeri_sifreli_bilgisi_yer_almaz(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("gi2-dx")
    r = await client.post(
        f"{PAZARYERI}/baglantilar",
        json={"pazaryeri": "trendyol", "ad": "TY", "api_anahtar": "ANAHTAR-1234", "api_gizli": "gizli-deger"},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    zf = await _zip(client, t)
    dosyalar = [n for n in zf.namelist() if n.endswith("pazaryeri_baglantilari.csv")]
    assert dosyalar, zf.namelist()
    raw = zf.read(dosyalar[0])
    baslik = _zip_csv_baslik(raw)
    assert "api_bilgileri_sifreli" not in baslik, f"pazaryeri sifreli API bilgisi tam disa aktarimda: {baslik}"


async def test_kontrol_pazaryeri_422_yaniti_api_gizli_degerini_yansitmaz(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("gi2-422")
    r = await client.post(
        f"{PAZARYERI}/baglantilar",
        json={"pazaryeri": "trendyol", "ad": "TY", "api_gizli": "SIR-4455-DEGER"},
        headers=t["headers"],
    )
    assert r.status_code == 422
    assert "SIR-4455-DEGER" not in r.text, f"422 yanitinda API gizli degeri: {r.text}"


async def test_kontrol_pazaryeri_baglanti_yazma_yalniz_yonetici(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("gi2-pzrbac")
    bid = await _baglanti_id(client, t)
    satis, _, _ = await _kullanici_olustur(client, t, "satis")
    salt, _, _ = await _kullanici_olustur(client, t, "salt_okunur")
    govde = {"pazaryeri": "mock", "ad": "Yetkisiz"}
    for h in (satis, salt):
        assert (await client.post(f"{PAZARYERI}/baglantilar", json=govde, headers=h)).status_code == 403
        assert (await client.delete(f"{PAZARYERI}/baglantilar/{bid}", headers=h)).status_code == 403


async def test_kontrol_pazaryeri_kiracilar_arasi_izolasyon(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("gi2-pza")
    b = await make_tenant("gi2-pzb")
    bid = await _baglanti_id(client, a)
    urun = await _urun_id(client, a, "GI2-A")
    esleme = await client.post(
        f"{PAZARYERI}/eslemeler",
        json={"pazaryeri": "mock", "barkod": "1112223334445", "urun_id": urun},
        headers=a["headers"],
    )
    assert esleme.status_code == 201, esleme.text
    esleme_id = esleme.json()["id"]
    assert (await client.post(f"{PAZARYERI}/{bid}/senkron", json={}, headers=b["headers"])).status_code == 404
    assert (await client.delete(f"{PAZARYERI}/baglantilar/{bid}", headers=b["headers"])).status_code == 404
    assert (await client.delete(f"{PAZARYERI}/eslemeler/{esleme_id}", headers=b["headers"])).status_code == 404
    capraz = await client.post(
        f"{PAZARYERI}/eslemeler",
        json={"pazaryeri": "mock", "barkod": "9998887776665", "urun_id": urun},
        headers=b["headers"],
    )
    assert capraz.status_code == 404, capraz.text
    assert (await client.get(f"{PAZARYERI}/eslemeler", headers=b["headers"])).json() == []


# --- Hatirlatma --------------------------------------------------------------


async def test_kontrol_hatirlatma_tercihi_diger_kullaniciyi_etkilemez(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("gi2-htr")
    satis, _, _ = await _kullanici_olustur(client, t, "satis")
    liste_b = (await client.get("/api/hatirlatmalar", headers=satis)).json()["ogeler"]
    assert any(o["anahtar"] == "kurulum_eksik" for o in liste_b), "test on kosulu: kurulum_eksik gorunmeli"
    r = await client.post("/api/hatirlatmalar/gizle", json={"anahtar": "kurulum_eksik"}, headers=t["headers"])
    assert r.status_code == 200, r.text
    liste_a = (await client.get("/api/hatirlatmalar", headers=t["headers"])).json()["ogeler"]
    assert all(o["anahtar"] != "kurulum_eksik" for o in liste_a)
    liste_b_sonra = (await client.get("/api/hatirlatmalar", headers=satis)).json()["ogeler"]
    assert any(o["anahtar"] == "kurulum_eksik" for o in liste_b_sonra)


# --- Destek ------------------------------------------------------------------


def _talep_govde() -> dict:
    return {"konu": "Fatura sorunu", "kategori": "fatura", "metin": "Yardım"}


async def test_kontrol_destek_talep_kiracilar_arasi_izole(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("gi2-dsa")
    b = await make_tenant("gi2-dsb")
    talep = await client.post("/api/destek/talepler", json=_talep_govde(), headers=a["headers"])
    assert talep.status_code == 201, talep.text
    tid = talep.json()["id"]
    assert (await client.get(f"/api/destek/talepler/{tid}", headers=b["headers"])).status_code == 404
    assert (
        await client.post(f"/api/destek/talepler/{tid}/mesajlar", json={"metin": "sizma"}, headers=b["headers"])
    ).status_code == 404
    assert (await client.post(f"/api/destek/talepler/{tid}/kapat", headers=b["headers"])).status_code == 404
    assert (await client.get("/api/destek/talepler", headers=b["headers"])).json() == []


def test_kontrol_destek_bildirim_konusu_satir_sonu_iceremez() -> None:
    talep = SimpleNamespace(
        id=uuid.uuid4(),
        tenant_id=uuid.uuid4(),
        konu="Merhaba\r\nBcc: saldirgan@example.com",
        kategori="fatura",
        oncelik="acil",
        sayfa_yolu="/fatura",
        tarayici="ua",
    )
    konu, govde = bildirim.talep_bildirimi(talep, "metin")
    assert "\n" not in konu and "\r" not in konu
    assert "Bcc" not in konu


def test_kontrol_destek_support_email_baslik_enjeksiyonu_reddedilir() -> None:
    with pytest.raises(ValueError):
        DestekAyar(support_email="destek@example.com\r\nBcc: saldirgan@example.com")


# --- Fatura gonderim ---------------------------------------------------------


async def test_kontrol_fatura_gonderim_kiracilar_arasi_izole(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("gi2-fga")
    b = await make_tenant("gi2-fgb")
    fid = await _onayli_fatura(client, a)
    assert (
        await client.post(
            f"/api/fatura/{fid}/gonder", json={"alici_email": "musteri@example.com"}, headers=b["headers"]
        )
    ).status_code == 404
    assert (await client.get(f"/api/fatura/{fid}/gonderimler", headers=b["headers"])).status_code == 404


async def test_kontrol_fatura_gonder_konu_satir_sonu_reddedilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("gi2-crlf")
    fid = await _onayli_fatura(client, t)
    r = await client.post(
        f"/api/fatura/{fid}/gonder",
        json={"alici_email": "musteri@example.com", "konu": "Merhaba\r\nBcc: saldirgan@example.com"},
        headers=t["headers"],
    )
    assert r.status_code == 422, r.text


async def test_kontrol_fatura_gonder_ayni_ip_onuncu_istekten_sonra_429(make_tenant, monkeypatch) -> None:
    ayar = get_settings().model_copy(
        update={"rate_limit_enabled": True, "trusted_proxy_count": 0, "trusted_proxies": [], "redis_url": ""}
    )
    monkeypatch.setattr("app.core.ratelimit.get_settings", lambda: ayar)
    tid = str(uuid.uuid4())
    istek = Request({"type": "http", "method": "POST", "path": "/", "headers": [], "client": ("198.51.100.7", 1), "query_string": b""})
    for _ in range(10):
        await ratelimit.enforce(istek, "fatura_gonder", 10, tid)
    with pytest.raises(HTTPException) as hata:
        await ratelimit.enforce(istek, "fatura_gonder", 10, tid)
    assert hata.value.status_code == 429


async def _gonder_hazir(client: AsyncClient, t: dict) -> None:
    r = await client.put("/api/efatura/firma-profili", json=PROFIL, headers=t["headers"])
    assert r.status_code == 200, r.text


async def _gonder_ayar(monkeypatch: pytest.MonkeyPatch) -> None:
    ayar = get_settings().model_copy(
        update={
            "rate_limit_enabled": True,
            "trusted_proxy_count": 1,
            "trusted_proxies": ["127.0.0.0/8"],
            "redis_url": "",
        }
    )
    monkeypatch.setattr("app.core.ratelimit.get_settings", lambda: ayar)


async def test_kontrol_fatura_gonder_firma_siniri_ip_degissede_asilir(
    client: AsyncClient, make_tenant, monkeypatch
) -> None:
    t = await make_tenant("gi2-fgf")
    await _gonder_hazir(client, t)
    fid = await _onayli_fatura(client, t)
    await _gonder_ayar(monkeypatch)
    kodlar = []
    for i in range(30):
        r = await client.post(
            f"/api/fatura/{fid}/gonder",
            json={"alici_email": "musteri@example.com"},
            headers={**t["headers"], "X-Forwarded-For": f"203.0.113.{i + 1}"},
        )
        kodlar.append(r.status_code)
    assert kodlar.count(429) == 20, f"ayni firma 30 e-postayi IP degistirerek gonderebildi: {kodlar}"


async def test_kontrol_fatura_gonder_dogrulanmamis_yonetici_varken_gunluk_kota(
    client: AsyncClient, make_tenant, monkeypatch
) -> None:
    from app.modules.fatura_belge import service as belge_service
    from app.modules.fatura_belge.schemas import FaturaBelgeAyar

    t = await make_tenant("gi2-fgg")
    await _gonder_hazir(client, t)
    fid = await _onayli_fatura(client, t)
    davet = await client.post(
        "/api/kullanicilar/davet",
        json={"email": f"dogrulanmamis-{uuid.uuid4().hex[:10]}@example.com", "rol": "yonetici"},
        headers=t["headers"],
    )
    assert davet.status_code == 201, davet.text
    kabul = await client.post(
        "/api/auth/davet-kabul",
        json={"kod": davet.json()["kod"], "ad": "Dogrulanmamis", "parola": "supersecret1"},
    )
    assert kabul.status_code == 201, kabul.text
    monkeypatch.setattr(
        belge_service, "get_ayar", lambda: FaturaBelgeAyar(dogrulanmamis_gunluk_limiti=2)
    )
    await _gonder_ayar(monkeypatch)
    kodlar = []
    for i in range(3):
        r = await client.post(
            f"/api/fatura/{fid}/gonder",
            json={"alici_email": "musteri@example.com"},
            headers={**t["headers"], "X-Forwarded-For": f"198.51.100.{i + 1}"},
        )
        kodlar.append(r.status_code)
    assert kodlar == [201, 201, 429], kodlar


async def test_kontrol_fatura_gonder_mesajda_url_siniri(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("gi2-fgu")
    await _gonder_hazir(client, t)
    fid = await _onayli_fatura(client, t)
    mesaj = "Ödeme: https://a.example.com https://b.example.com www.c.example.com"
    r = await client.post(
        f"/api/fatura/{fid}/gonder",
        json={"alici_email": "musteri@example.com", "mesaj": mesaj},
        headers=t["headers"],
    )
    assert r.status_code == 422, r.text


async def test_kontrol_smtp_konu_satir_sonu_baslik_enjeksiyonu_engellenir(monkeypatch) -> None:
    baglanti = {"sayac": 0}

    class _Sahte:
        def __init__(self, *a, **k) -> None:
            baglanti["sayac"] += 1

        def __enter__(self):
            return self

        def __exit__(self, *a) -> None:
            return None

        def starttls(self, **k) -> None:
            return None

        def send_message(self, msg) -> None:
            baglanti["mesaj"] = msg

    monkeypatch.setattr(smtplib, "SMTP", _Sahte)
    ayar = SimpleNamespace(
        smtp_host="smtp.example.com", smtp_port=587, smtp_user="", smtp_password="", smtp_from="noreply@example.com"
    )
    gonderici = SmtpEmailSender(ayar)
    with pytest.raises(ValueError):
        gonderici._send_sync("musteri@example.com", "Konu\r\nBcc: saldirgan@example.com", "govde", ())
    assert "mesaj" not in baglanti


# --- Gelen fatura ------------------------------------------------------------


def _ubl_satirli(satir_sayisi: int) -> bytes:
    metin = GELEN_FIXTURE.read_text(encoding="utf-8")
    blok = re.search(r"<cac:InvoiceLine>.*?</cac:InvoiceLine>", metin, re.S)
    assert blok is not None
    return metin.replace(blok.group(0), blok.group(0) * satir_sayisi, 1).encode("utf-8")


async def test_kontrol_gelen_fatura_satir_sayisi_siniri_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("gi2-gfs")
    icerik = _ubl_satirli(2000)
    assert len(icerik) < 5 * 1024 * 1024
    r = await client.post(
        "/api/gelen-fatura/onizle",
        files={"dosya": ("cok_satir.xml", icerik, "application/xml")},
        headers=t["headers"],
    )
    assert r.status_code == 422, f"2000 satirlik gelen fatura kabul edildi: {r.status_code}"
    assert "en fazla 500 satır" in r.text


async def test_kontrol_gelen_fatura_zip_yol_gecisi_adi_basename_olur(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("gi2-zs")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("../../../evil.xml", GELEN_FIXTURE.read_bytes())
    r = await client.post(
        "/api/gelen-fatura/onizle",
        files={"dosya": ("zs.zip", buf.getvalue(), "application/zip")},
        headers=t["headers"],
    )
    assert r.status_code < 500, r.text
    assert "../" not in r.text


# --- Abonelik ----------------------------------------------------------------


async def test_kontrol_abonelik_degistir_ve_odeme_yalniz_yonetici(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("gi2-abr")
    satis, _, _ = await _kullanici_olustur(client, t, "satis")
    assert (await client.post("/api/abonelik/degistir", json={"plan": "baslangic"}, headers=satis)).status_code == 403
    assert (await client.post("/api/abonelik/odeme", json={"basarili": True}, headers=satis)).status_code == 403


async def test_kontrol_abonelik_mock_odeme_uretimde_kapali(client: AsyncClient, make_tenant, monkeypatch) -> None:
    t = await make_tenant("gi2-abp")
    ayar = get_settings().model_copy(update={"app_env": "production"})
    monkeypatch.setattr("app.modules.abonelik.router.get_settings", lambda: ayar)
    r = await client.post("/api/abonelik/odeme", json={"basarili": True}, headers=t["headers"])
    assert r.status_code == 404


async def test_kontrol_abonelik_ayni_ay_fatura_limiti_uygulanir(client: AsyncClient, make_tenant, monkeypatch) -> None:
    t = await make_tenant("gi2-abl")
    monkeypatch.setitem(
        planlar.PLANLAR, planlar.DENEME_PLANI, replace(planlar.PLANLAR[planlar.DENEME_PLANI], aylik_fatura=1)
    )
    await _onayli_fatura(client, t)
    cari = await _cari_id(client, t)
    r = await client.post(
        "/api/fatura",
        json={"tip": "satis", "cari_id": cari, "satirlar": [{"urun_id": None, "miktar": "1", "birim_fiyat": "5", "kdv_orani": 20, "aciklama": "x"}]},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    onay = await client.post(f"/api/fatura/{r.json()['id']}/onayla", headers=t["headers"])
    assert onay.status_code == 402, onay.text


async def test_kontrol_abonelik_fatura_limiti_geriye_tarihli_faturayla_asilmaz(
    client: AsyncClient, make_tenant, monkeypatch
) -> None:
    t = await make_tenant("gi2-abg")
    monkeypatch.setitem(
        planlar.PLANLAR, planlar.DENEME_PLANI, replace(planlar.PLANLAR[planlar.DENEME_PLANI], aylik_fatura=2)
    )
    onceki_ay = date.today().replace(day=1) - timedelta(days=5)
    for _ in range(2):
        await _onayli_fatura(client, t, tarih=onceki_ay)
    cari = await _cari_id(client, t)
    r = await client.post(
        "/api/fatura",
        json={"tip": "satis", "cari_id": cari, "tarih": onceki_ay.isoformat(), "satirlar": [{"urun_id": None, "miktar": "1", "birim_fiyat": "5", "kdv_orani": 20, "aciklama": "x"}]},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    onay = await client.post(f"/api/fatura/{r.json()['id']}/onayla", headers=t["headers"])
    assert onay.status_code == 402, f"aylik fatura limiti geriye tarihli faturalarla asildi: {onay.status_code}"


async def test_kontrol_fatura_tarih_araligi_onayda_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("gi2-far")
    cari = await _cari_id(client, t)
    satir = [{"urun_id": None, "miktar": "1", "birim_fiyat": "5", "kdv_orani": 20, "aciklama": "x"}]
    for tarih in (date.today() - timedelta(days=400), date.today() + timedelta(days=60)):
        r = await client.post(
            "/api/fatura",
            json={"tip": "satis", "cari_id": cari, "tarih": tarih.isoformat(), "satirlar": satir},
            headers=t["headers"],
        )
        assert r.status_code == 201, r.text
        onay = await client.post(f"/api/fatura/{r.json()['id']}/onayla", headers=t["headers"])
        assert onay.status_code == 422, onay.text
        assert "aralığında" in onay.text


async def test_kontrol_fatura_ve_irsaliye_satir_sayisi_siniri(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("gi2-fss")
    cari = await _cari_id(client, t)
    satir = {"urun_id": None, "miktar": "1", "birim_fiyat": "5", "kdv_orani": 20, "aciklama": "x"}
    r = await client.post(
        "/api/fatura", json={"tip": "satis", "cari_id": cari, "satirlar": [satir] * 501}, headers=t["headers"]
    )
    assert r.status_code == 422, r.text
    urun = str(uuid.uuid4())
    r = await client.post(
        "/api/irsaliye",
        json={
            "tip": "satis",
            "cari_id": cari,
            "satirlar": [{"urun_id": urun, "miktar": "1"}] * 501,
        },
        headers=t["headers"],
    )
    assert r.status_code == 422, r.text


# --- Kur farki ---------------------------------------------------------------


async def test_kontrol_kur_farki_fis_yalniz_muhasebe_ve_yonetici(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("gi2-kf")
    satis, _, _ = await _kullanici_olustur(client, t, "satis")
    salt, _, _ = await _kullanici_olustur(client, t, "salt_okunur")
    for h in (satis, salt):
        r = await client.post("/api/muhasebe/kur-farki/degerleme", json={"tarih": "2026-09-30"}, headers=h)
        assert r.status_code == 403, r.text
        r = await client.post("/api/muhasebe/kur-farki/gerceklesen/kesim", json={"bitis": "2026-09-30"}, headers=h)
        assert r.status_code == 403, r.text


# --- Stok --------------------------------------------------------------------


async def test_kontrol_stok_bakiyeler_kiracilar_arasi_izole(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("gi2-sta")
    b = await make_tenant("gi2-stb")
    urun = await _urun_id(client, a, "GI2-BK")
    depo = await client.post(
        "/api/stok/depolar", json={"kod": "GI2", "ad": "Depo A", "varsayilan": True}, headers=a["headers"]
    )
    assert depo.status_code == 201, depo.text
    depo_a = depo.json()["id"]
    assert (await client.get(f"/api/stok/bakiyeler?urun_id={urun}", headers=b["headers"])).json() == []
    assert (await client.get(f"/api/stok/bakiyeler?depo_id={depo_a}", headers=b["headers"])).status_code == 404


# --- Panel -------------------------------------------------------------------


async def test_kontrol_panel_kurulum_kiracilar_arasi_izole(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("gi2-pna")
    b = await make_tenant("gi2-pnb")
    await _cari_id(client, a)

    def tamam(durum: dict, kod: str) -> bool:
        return next(x["tamam"] for x in durum["adimlar"] if x["kod"] == kod)

    kur_a = (await client.get("/api/panel/kurulum", headers=a["headers"])).json()
    kur_b = (await client.get("/api/panel/kurulum", headers=b["headers"])).json()
    assert tamam(kur_a, "ilk_cari") is True
    assert tamam(kur_b, "ilk_cari") is False


async def test_kontrol_dogrulama_hatasi_girdiyi_yansitmaz(client) -> None:
    r = await client.post(
        "/api/auth/register",
        json={"tenant_name": "X", "tenant_slug": "yansima-x", "email": "bozuk", "password": "Kisa1"},
    )
    assert r.status_code == 422
    assert "Kisa1" not in r.text and "bozuk" not in r.text
    assert all("input" not in h for h in r.json()["detail"])
