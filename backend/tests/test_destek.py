from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import text

from app.core import ratelimit
from app.core.config import get_settings
from app.core.db import get_sessionmaker, set_tenant
from app.modules.destek import service
from app.modules.destek.ayar import get_destek_ayar
from app.modules.destek.schemas import MesajAc
from app.modules.destek.service import GONDEREN_DESTEK
from tests.test_kullanici_yetki import _kullanici_olustur

ZARARLI = '<script>alert("x")</script><img src=x onerror="alert(1)"><b>kalın</b>'


def _talep(konu: str = "Fatura kesilemiyor", metin: str = "Yardım edin", **ek: object) -> dict:
    govde: dict = {"konu": konu, "kategori": "fatura", "oncelik": "normal", "metin": metin}
    govde.update(ek)
    return govde


async def _talep_ac(client: AsyncClient, t: dict, **ek: object) -> dict:
    r = await client.post("/api/destek/talepler", json=_talep(**ek), headers=t["headers"])
    assert r.status_code == 201, r.text
    return r.json()


async def _salt_okunur_headers(client: AsyncClient, t: dict) -> dict:
    email = f"okur-{uuid.uuid4().hex[:10]}@example.com"
    davet = await client.post(
        "/api/kullanicilar/davet", json={"email": email, "rol": "salt_okunur"}, headers=t["headers"]
    )
    assert davet.status_code == 201, davet.text
    kabul = await client.post(
        "/api/auth/davet-kabul",
        json={"kod": davet.json()["kod"], "ad": "Okur", "parola": "supersecret1"},
    )
    assert kabul.status_code == 201, kabul.text
    dogrula = await client.post("/api/dev/eposta-dogrula", json={"email": email})
    assert dogrula.status_code == 204, dogrula.text
    giris = await client.post(
        "/api/auth/login",
        json={"tenant_slug": t["slug"], "email": email, "password": "supersecret1"},
    )
    assert giris.status_code == 200, giris.text
    return {"Authorization": f"Bearer {giris.json()['access_token']}"}


async def _tenant_id(client: AsyncClient, t: dict) -> uuid.UUID:
    return uuid.UUID((await client.get("/api/auth/me", headers=t["headers"])).json()["tenant_id"])


async def test_talep_ac_listele_ve_getir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dst")
    olusan = await _talep_ac(client, t, sayfa_yolu="/fatura/yeni")
    assert olusan["durum"] == "acik"
    assert olusan["sayfa_yolu"] == "/fatura/yeni"
    assert len(olusan["mesajlar"]) == 1
    assert olusan["mesajlar"][0]["gonderen_tur"] == "kullanici"

    liste = await client.get("/api/destek/talepler", headers=t["headers"])
    assert liste.status_code == 200
    assert [x["id"] for x in liste.json()] == [olusan["id"]]
    assert "mesajlar" not in liste.json()[0]

    filtreli = await client.get("/api/destek/talepler", params={"durum": "kapali"}, headers=t["headers"])
    assert filtreli.json() == []

    detay = await client.get(f"/api/destek/talepler/{olusan['id']}", headers=t["headers"])
    assert detay.status_code == 200
    assert detay.json()["mesajlar"][0]["metin"] == "Yardım edin"


async def test_tarayici_bilgisi_kaydedilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dst")
    headers = {**t["headers"], "User-Agent": "Mozilla/5.0 Test"}
    r = await client.post("/api/destek/talepler", json=_talep(), headers=headers)
    assert r.status_code == 201
    assert r.json()["tarayici"] == "Mozilla/5.0 Test"


async def test_mesaj_ekle_ve_kapat(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dst")
    talep = await _talep_ac(client, t)
    tid = talep["id"]

    mesaj = await client.post(
        f"/api/destek/talepler/{tid}/mesajlar", json={"metin": "Ek bilgi"}, headers=t["headers"]
    )
    assert mesaj.status_code == 201, mesaj.text
    assert [m["metin"] for m in mesaj.json()["mesajlar"]] == ["Yardım edin", "Ek bilgi"]
    assert mesaj.json()["durum"] == "acik"

    kapat = await client.post(f"/api/destek/talepler/{tid}/kapat", headers=t["headers"])
    assert kapat.status_code == 200
    assert kapat.json()["durum"] == "kapali"
    assert (await client.post(f"/api/destek/talepler/{tid}/kapat", headers=t["headers"])).status_code == 200

    kapali_mesaj = await client.post(
        f"/api/destek/talepler/{tid}/mesajlar", json={"metin": "Hâlâ var"}, headers=t["headers"]
    )
    assert kapali_mesaj.status_code == 409


async def test_destek_yaniti_durumu_yanitlandi_yapar_ve_kullanici_acar(
    client: AsyncClient, make_tenant
) -> None:
    t = await make_tenant("dst")
    talep = await _talep_ac(client, t)
    tid = uuid.UUID(talep["id"])
    tenant_id = await _tenant_id(client, t)

    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, tenant_id)
            yanit = await service.destek_yaniti_ekle(s, tid, MesajAc(metin="Sorunu inceledik"))
            assert yanit.durum == "yanitlandi"
            assert yanit.mesajlar[-1].gonderen_tur == GONDEREN_DESTEK

    cevap = await client.post(
        f"/api/destek/talepler/{tid}/mesajlar", json={"metin": "Teşekkürler"}, headers=t["headers"]
    )
    assert cevap.json()["durum"] == "acik"


async def test_baska_firmanin_talebi_gorulmez(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("dsta")
    b = await make_tenant("dstb")
    talep_a = await _talep_ac(client, a, konu="A firması talebi")
    tid = talep_a["id"]

    assert (await client.get("/api/destek/talepler", headers=b["headers"])).json() == []
    assert (await client.get(f"/api/destek/talepler/{tid}", headers=b["headers"])).status_code == 404
    assert (
        await client.post(f"/api/destek/talepler/{tid}/mesajlar", json={"metin": "x"}, headers=b["headers"])
    ).status_code == 404
    assert (await client.post(f"/api/destek/talepler/{tid}/kapat", headers=b["headers"])).status_code == 404

    kalan = await client.get(f"/api/destek/talepler/{tid}", headers=a["headers"])
    assert kalan.json()["durum"] == "acik"
    assert len(kalan.json()["mesajlar"]) == 1


async def test_baska_kullanicinin_talebi_detay_ve_mesajda_404(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dsty")
    tid = (await _talep_ac(client, t))["id"]
    satis, _, _ = await _kullanici_olustur(client, t, "satis")
    salt, _, _ = await _kullanici_olustur(client, t, "salt_okunur")

    for headers in (satis, salt):
        assert (await client.get(f"/api/destek/talepler/{tid}", headers=headers)).status_code == 404
        mesaj = await client.post(
            f"/api/destek/talepler/{tid}/mesajlar", json={"metin": "Dinliyorum"}, headers=headers
        )
        assert mesaj.status_code == 404

    kalan = await client.get(f"/api/destek/talepler/{tid}", headers=t["headers"])
    assert kalan.json()["durum"] == "acik"
    assert len(kalan.json()["mesajlar"]) == 1


async def test_liste_yalniz_kendi_talepleri_gosterir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dstl")
    yonetici_talep = (await _talep_ac(client, t, konu="Yönetici talebi"))["id"]
    satis, _, _ = await _kullanici_olustur(client, t, "satis")
    satis_talep = (await _talep_ac(client, {"headers": satis}, konu="Satış talebi"))["id"]

    satis_liste = await client.get("/api/destek/talepler", headers=satis)
    assert satis_liste.status_code == 200
    assert [x["id"] for x in satis_liste.json()] == [satis_talep]

    yonetici_liste = await client.get("/api/destek/talepler", headers=t["headers"])
    assert {x["id"] for x in yonetici_liste.json()} == {yonetici_talep, satis_talep}


async def test_yonetici_baska_kullanicinin_talebini_yonetir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dsty")
    satis, _, _ = await _kullanici_olustur(client, t, "satis")
    tid = (await _talep_ac(client, {"headers": satis}))["id"]

    detay = await client.get(f"/api/destek/talepler/{tid}", headers=t["headers"])
    assert detay.status_code == 200
    assert detay.json()["id"] == tid

    mesaj = await client.post(
        f"/api/destek/talepler/{tid}/mesajlar", json={"metin": "Yöneticiden yanıt"}, headers=t["headers"]
    )
    assert mesaj.status_code == 201, mesaj.text
    assert mesaj.json()["mesajlar"][-1]["metin"] == "Yöneticiden yanıt"

    kapat = await client.post(f"/api/destek/talepler/{tid}/kapat", headers=t["headers"])
    assert kapat.status_code == 200, kapat.text
    assert kapat.json()["durum"] == "kapali"


async def test_rls_veritabani_seviyesinde(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("dsta")
    b = await make_tenant("dstb")
    talep_a = await _talep_ac(client, a)
    tid_b = await _tenant_id(client, b)

    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, tid_b)
            sayi = (
                await s.execute(
                    text("SELECT count(*) FROM destek_talepleri WHERE id = :id"), {"id": talep_a["id"]}
                )
            ).scalar_one()
            mesaj_sayi = (
                await s.execute(
                    text("SELECT count(*) FROM destek_mesajlari WHERE talep_id = :id"), {"id": talep_a["id"]}
                )
            ).scalar_one()
    assert sayi == 0
    assert mesaj_sayi == 0


async def test_html_ve_script_duz_metin_olarak_saklanir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dst")
    talep = await _talep_ac(client, t, konu="<b>Konu</b> & <i>x</i>", metin=ZARARLI)
    assert talep["konu"] == "<b>Konu</b> & <i>x</i>"
    assert talep["mesajlar"][0]["metin"] == ZARARLI

    detay = await client.get(f"/api/destek/talepler/{talep['id']}", headers=t["headers"])
    assert detay.json()["mesajlar"][0]["metin"] == ZARARLI

    tenant_id = await _tenant_id(client, t)
    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, tenant_id)
            ham = (
                await s.execute(
                    text("SELECT metin FROM destek_mesajlari WHERE talep_id = :id"), {"id": talep["id"]}
                )
            ).scalar_one()
    assert ham == ZARARLI


@pytest.mark.parametrize(
    "govde",
    [
        _talep(konu="ab"),
        _talep(konu="x" * 151),
        _talep(metin=""),
        _talep(metin="x" * 4001),
        _talep(metin="   "),
        _talep(metin="kötü\x00karakter"),
        _talep(sayfa_yolu="fatura/yeni"),
        _talep(sayfa_yolu="/" + "a" * 512),
        _talep(kategori="bilinmeyen"),
        _talep(oncelik="cok_acil"),
        {**_talep(), "ekstra": 1},
    ],
)
async def test_gecersiz_girdi_reddedilir(client: AsyncClient, make_tenant, govde: dict) -> None:
    t = await make_tenant("dst")
    r = await client.post("/api/destek/talepler", json=govde, headers=t["headers"])
    assert r.status_code == 422, r.text


async def test_sinir_degerleri_kabul_edilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dst")
    r = await client.post(
        "/api/destek/talepler",
        json=_talep(konu="x" * 150, metin="y" * 4000, sayfa_yolu="/" + "a" * 511, oncelik="acil"),
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    assert r.json()["oncelik"] == "acil"


async def test_mesaj_uzunluk_siniri(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dst")
    talep = await _talep_ac(client, t)
    r = await client.post(
        f"/api/destek/talepler/{talep['id']}/mesajlar", json={"metin": "x" * 4001}, headers=t["headers"]
    )
    assert r.status_code == 422


async def test_kimlik_dogrulamasi_zorunlu(client: AsyncClient) -> None:
    assert (await client.post("/api/destek/talepler", json=_talep())).status_code == 401
    assert (await client.get("/api/destek/talepler")).status_code == 401


async def test_salt_okunur_rol_talep_acabilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("dst")
    okur = await _salt_okunur_headers(client, t)
    r = await client.post("/api/destek/talepler", json=_talep(), headers=okur)
    assert r.status_code == 201, r.text
    tid = r.json()["id"]
    mesaj = await client.post(f"/api/destek/talepler/{tid}/mesajlar", json={"metin": "Bir de şu"}, headers=okur)
    assert mesaj.status_code == 201, mesaj.text
    assert (await client.get("/api/destek/talepler", headers=okur)).status_code == 200


async def test_talep_acma_rate_limit_firma_basina_dakikada_bes(
    client: AsyncClient, make_tenant, monkeypatch: pytest.MonkeyPatch
) -> None:
    t = await make_tenant("dst")
    monkeypatch.setattr(get_settings(), "rate_limit_enabled", True)
    ratelimit.reset_memory()
    try:
        kodlar = [
            (await client.post("/api/destek/talepler", json=_talep(), headers=t["headers"])).status_code
            for _ in range(6)
        ]
        assert kodlar == [201, 201, 201, 201, 201, 429]
        r = await client.post("/api/destek/talepler", json=_talep(), headers=t["headers"])
        assert "Retry-After" in r.headers
        mesaj = await client.post(
            f"/api/destek/talepler/{(await client.get('/api/destek/talepler', headers=t['headers'])).json()[0]['id']}/mesajlar",
            json={"metin": "Mesaj sınırı etkilemez"},
            headers=t["headers"],
        )
        assert mesaj.status_code == 201
    finally:
        monkeypatch.setattr(get_settings(), "rate_limit_enabled", False)
        ratelimit.reset_memory()


async def test_destek_eposta_bildirimi(client: AsyncClient, make_tenant, monkeypatch: pytest.MonkeyPatch) -> None:
    import app.modules.destek.router as router_modulu

    gonderilen: list[tuple[str, str, str]] = []

    async def kaydet(to: str, subject: str, body_text: str) -> None:
        gonderilen.append((to, subject, body_text))

    monkeypatch.setattr(router_modulu, "safe_send", kaydet)
    ayar = get_destek_ayar()
    monkeypatch.setattr(ayar, "support_email", "destek@example.com")
    t = await make_tenant("dst")
    await _talep_ac(client, t, konu="Eposta testi", metin=ZARARLI)
    assert len(gonderilen) == 1
    to, subject, govde = gonderilen[0]
    assert to == "destek@example.com"
    assert "Eposta testi" in govde
    assert ZARARLI in govde
    assert "Eposta testi" not in subject

    monkeypatch.setattr(ayar, "support_email", "")
    await _talep_ac(client, t, konu="Sessiz talep")
    assert len(gonderilen) == 1


def test_support_email_dogrulama() -> None:
    from app.modules.destek.ayar import DestekAyar

    assert DestekAyar(support_email="").support_email == ""
    assert DestekAyar(support_email=" destek@ornek.com ").support_email == "destek@ornek.com"
    with pytest.raises(ValueError):
        DestekAyar(support_email="gecersiz")
    with pytest.raises(ValueError):
        DestekAyar(support_email="a@b.com\nBcc: x@y.com")
