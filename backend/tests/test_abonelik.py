from __future__ import annotations

import uuid
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi import HTTPException
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.authz import YETKI_YOK
from app.core.config import get_settings
from app.core.db import get_sessionmaker, set_tenant
from app.core.security import decode_token
from app.modules.abonelik import planlar
from app.modules.abonelik.service import KILIT_MESAJI, _getir_veya_olustur, limit_kontrol


def _simdi() -> datetime:
    return datetime.now(timezone.utc)


def _tenant_id(t: dict) -> str:
    return decode_token(t["tokens"]["access_token"], "access")["tenant_id"]


async def _ayarla(tenant_id: str, **alanlar: object) -> None:
    kolonlar = ", ".join(f"{anahtar} = :{anahtar}" for anahtar in alanlar)
    tid = uuid.UUID(tenant_id)
    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, tid)
            await _getir_veya_olustur(s, tid, _simdi())
            await s.execute(
                text(f"UPDATE abonelikler SET {kolonlar} WHERE tenant_id = :tid"),
                {**alanlar, "tid": tid},
            )


async def _limit(tenant_id: str, kaynak: str) -> None:
    tid = uuid.UUID(tenant_id)
    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, tid)
            await limit_kontrol(s, tid, kaynak)


async def _satir_ham(tenant_id: str, sql: str, params: dict) -> None:
    tid = uuid.UUID(tenant_id)
    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, tid)
            await s.execute(text(sql), params)


@pytest.fixture
def mock_ortam(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "app_env", "test")


def _plan_guncelle(monkeypatch: pytest.MonkeyPatch, kod: str, **alanlar: int | None) -> None:
    monkeypatch.setitem(planlar.PLANLAR, kod, replace(planlar.PLANLAR[kod], **alanlar))


async def _kullanici_token(client: AsyncClient, t: dict, rol: str) -> dict:
    email = f"{rol}-{uuid.uuid4().hex[:8]}@example.com"
    davet = await client.post(
        "/api/kullanicilar/davet", json={"email": email, "rol": rol}, headers=t["headers"]
    )
    assert davet.status_code == 201, davet.text
    kabul = await client.post(
        "/api/auth/davet-kabul",
        json={"kod": davet.json()["kod"], "ad": "Davetli", "parola": "supersecret1"},
    )
    assert kabul.status_code == 201, kabul.text
    dogrula = await client.post("/api/dev/eposta-dogrula", json={"email": email})
    assert dogrula.status_code == 204, dogrula.text
    login = await client.post(
        "/api/auth/login",
        json={"tenant_slug": t["slug"], "email": email, "password": "supersecret1"},
    )
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


async def test_deneme_tembel_baslatma(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("abnd")
    r = await client.get("/api/abonelik", headers=t["headers"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["plan"]["kod"] == "profesyonel"
    assert body["durum"] == "deneme"
    deneme = datetime.fromisoformat(body["deneme_bitis"])
    kalan = deneme - _simdi()
    assert timedelta(days=29) < kalan < timedelta(days=31)
    assert body["deneme_kalan_gun"] in (29, 30)
    assert body["kayit_kilitli"] is False
    assert body["kullanim"]["kullanici"]["kullanilan"] == 1
    assert body["kullanim"]["kullanici"]["limit"] == 10


async def test_planlar_listesi_ve_musavir_paketi_secilemez(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("abpl")
    r = await client.get("/api/abonelik/planlar", headers=t["headers"])
    assert r.status_code == 200, r.text
    kodlar = {p["kod"]: p for p in r.json()["planlar"]}
    assert set(kodlar) == {"ucretsiz", "baslangic", "profesyonel", "musavir_paketi"}
    assert kodlar["musavir_paketi"]["secilebilir"] is False
    assert kodlar["ucretsiz"]["kullanici"] == 1
    assert kodlar["profesyonel"]["aylik_fatura"] is None
    assert Decimal(kodlar["profesyonel"]["fiyat_aylik"]) == planlar.plan_fiyat("profesyonel")

    r = await client.post("/api/abonelik/degistir", json={"plan": "musavir_paketi"}, headers=t["headers"])
    assert r.status_code == 422, r.text


async def test_kullanim_sayimi_depo(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("abks")
    before = (await client.get("/api/abonelik", headers=t["headers"])).json()
    base = before["kullanim"]["depo"]["kullanilan"]
    r = await client.post(
        "/api/stok/depolar", json={"kod": "D1", "ad": "Depo Bir"}, headers=t["headers"]
    )
    assert r.status_code == 201, r.text
    after = (await client.get("/api/abonelik", headers=t["headers"])).json()
    assert after["kullanim"]["depo"]["kullanilan"] == base + 1


async def test_limit_asimi_yeni_kaydi_engeller(
    client: AsyncClient, make_tenant, monkeypatch: pytest.MonkeyPatch
) -> None:
    t = await make_tenant("ablim")
    tid = _tenant_id(t)
    _plan_guncelle(monkeypatch, "profesyonel", kullanici=1)
    with pytest.raises(HTTPException) as hata:
        await _limit(tid, "kullanici_davet")
    assert hata.value.status_code == 402
    assert "limitinize ulaştınız" in str(hata.value.detail)
    assert "iletişime geçin" in str(hata.value.detail)


async def test_limit_asimi_altinda_gecer(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("ablow")
    await _limit(_tenant_id(t), "depo_olustur")
    await _limit(_tenant_id(t), "fatura_onay")


async def test_limit_kaynak_gecersiz(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("abkay")
    with pytest.raises(ValueError):
        await _limit(_tenant_id(t), "bilinmeyen")


async def test_okuma_asla_engellenmez(
    client: AsyncClient, make_tenant, monkeypatch: pytest.MonkeyPatch
) -> None:
    t = await make_tenant("abokn")
    tid = _tenant_id(t)
    _plan_guncelle(monkeypatch, "profesyonel", kullanici=0, depo=0)
    r = await client.get("/api/abonelik", headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.json()["kayit_kilitli"] is False
    assert any("limitinize ulaştınız" in u for u in r.json()["uyarilar"])
    assert (await client.get("/api/kullanicilar", headers=t["headers"])).status_code == 200
    assert (await client.get("/api/stok/depolar", headers=t["headers"])).status_code == 200

    await _ayarla(tid, durum="odeme_bekliyor", odeme_gecikme_baslangic=_simdi() - timedelta(days=40))
    r = await client.get("/api/abonelik", headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.json()["kayit_kilitli"] is True
    assert r.json()["uyarilar"][0] == KILIT_MESAJI
    assert (await client.get("/api/kullanicilar", headers=t["headers"])).status_code == 200
    assert (await client.get("/api/stok/depolar", headers=t["headers"])).status_code == 200
    assert (await client.get("/api/abonelik/planlar", headers=t["headers"])).status_code == 200


async def test_odeme_gecikme_toleransi(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("abtol")
    tid = _tenant_id(t)
    await _ayarla(tid, plan="profesyonel", durum="odeme_bekliyor", odeme_gecikme_baslangic=_simdi() - timedelta(days=10))
    await _limit(tid, "depo_olustur")
    r = await client.get("/api/abonelik", headers=t["headers"])
    assert r.json()["kayit_kilitli"] is False
    assert r.json()["odeme_tolerans_bitis"] is not None

    await _ayarla(tid, odeme_gecikme_baslangic=_simdi() - timedelta(days=15))
    with pytest.raises(HTTPException) as hata:
        await _limit(tid, "depo_olustur")
    assert hata.value.status_code == 402
    assert hata.value.detail == KILIT_MESAJI
    r = await client.get("/api/abonelik", headers=t["headers"])
    assert r.json()["kayit_kilitli"] is True


async def test_deneme_bitince_odeme_bekler(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("abdb")
    tid = _tenant_id(t)
    bitis = _simdi() - timedelta(days=1)
    await _ayarla(tid, deneme_bitis=bitis)
    r = await client.get("/api/abonelik", headers=t["headers"])
    body = r.json()
    assert body["durum"] == "odeme_bekliyor"
    assert body["kayit_kilitli"] is False
    assert datetime.fromisoformat(body["odeme_tolerans_bitis"]) == bitis + timedelta(days=14)


async def test_yukseltme_odeme_gelene_kadar_uygulanmaz(client: AsyncClient, make_tenant, mock_ortam) -> None:
    t = await make_tenant("abyuk")
    tid = _tenant_id(t)
    await _ayarla(tid, plan="baslangic", durum="aktif", donem_bitis=_simdi() + timedelta(days=10))
    r = await client.post("/api/abonelik/degistir", json={"plan": "profesyonel"}, headers=t["headers"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["abonelik"]["plan"]["kod"] == "baslangic"
    assert body["abonelik"]["bekleyen_plan"] == "profesyonel"
    assert body["abonelik"]["durum"] == "odeme_bekliyor"
    assert body["abonelik"]["kayit_kilitli"] is False
    assert body["odeme_gerekli"] is True
    assert Decimal(body["tutar"]) == planlar.plan_fiyat("profesyonel")
    assert any("ödeme bekleniyor" in u for u in body["abonelik"]["uyarilar"])

    r = await client.get("/api/abonelik", headers=t["headers"])
    assert r.json()["plan"]["kod"] == "baslangic"

    r = await client.post("/api/abonelik/odeme", json={"basarili": False}, headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.json()["abonelik"]["plan"]["kod"] == "baslangic"
    assert r.json()["abonelik"]["bekleyen_plan"] == "profesyonel"
    assert r.json()["abonelik"]["kayit_kilitli"] is False

    r = await client.post("/api/abonelik/odeme", json={"basarili": True}, headers=t["headers"])
    assert r.status_code == 200, r.text
    body = r.json()["abonelik"]
    assert body["plan"]["kod"] == "profesyonel"
    assert body["bekleyen_plan"] is None
    assert body["durum"] == "aktif"


async def test_ucretsizden_ucretli_yukseltme_tolerans_tanimaz(client: AsyncClient, make_tenant, mock_ortam) -> None:
    t = await make_tenant("abucy")
    tid = _tenant_id(t)
    await _ayarla(tid, plan="ucretsiz", durum="iptal", donem_bitis=None, odeme_gecikme_baslangic=None)
    r = await client.post("/api/abonelik/degistir", json={"plan": "baslangic"}, headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.json()["abonelik"]["plan"]["kod"] == "ucretsiz"
    assert r.json()["abonelik"]["durum"] == "odeme_bekliyor"
    assert r.json()["abonelik"]["odeme_tolerans_bitis"] is None

    r = await client.post("/api/abonelik/odeme", json={"basarili": True}, headers=t["headers"])
    assert r.status_code == 200, r.text
    body = r.json()["abonelik"]
    assert body["plan"]["kod"] == "baslangic"
    assert body["durum"] == "aktif"
    assert body["bekleyen_plan"] is None


async def test_bekleyen_yukseltme_donem_sonunda_kendiliginden_uygulanmaz(
    client: AsyncClient, make_tenant
) -> None:
    t = await make_tenant("abyd")
    tid = _tenant_id(t)
    await _ayarla(tid, plan="baslangic", durum="aktif", donem_bitis=_simdi() + timedelta(days=10))
    await client.post("/api/abonelik/degistir", json={"plan": "profesyonel"}, headers=t["headers"])
    await _ayarla(tid, donem_bitis=_simdi() - timedelta(days=1))
    r = await client.get("/api/abonelik", headers=t["headers"])
    body = r.json()
    assert body["plan"]["kod"] == "baslangic"
    assert body["bekleyen_plan"] == "profesyonel"
    assert body["durum"] == "odeme_bekliyor"
    assert body["odeme_tolerans_bitis"] is not None


async def test_bekleyen_yukseltme_iptal_edilebilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("abyi")
    tid = _tenant_id(t)
    await _ayarla(tid, plan="baslangic", durum="aktif", donem_bitis=_simdi() + timedelta(days=10))
    await client.post("/api/abonelik/degistir", json={"plan": "profesyonel"}, headers=t["headers"])
    r = await client.post("/api/abonelik/degistir", json={"plan": "baslangic"}, headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.json()["abonelik"]["bekleyen_plan"] is None
    assert r.json()["abonelik"]["durum"] == "aktif"


async def test_deneme_icinde_ucretli_plan_odeme_onayina_kadar_uygulanmaz(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("abdeg")
    r = await client.post("/api/abonelik/degistir", json={"plan": "baslangic"}, headers=t["headers"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["abonelik"]["plan"]["kod"] == "profesyonel"
    assert body["abonelik"]["bekleyen_plan"] == "baslangic"
    assert body["abonelik"]["durum"] == "deneme"
    assert body["odeme_gerekli"] is True
    assert Decimal(body["tutar"]) == planlar.plan_fiyat("baslangic")
    assert any("ödeme bekleniyor" in u for u in body["abonelik"]["uyarilar"])

    r = await client.get("/api/abonelik", headers=t["headers"])
    assert r.json()["plan"]["kod"] == "profesyonel"
    assert r.json()["bekleyen_plan"] == "baslangic"

    r = await client.post("/api/abonelik/degistir", json={"plan": "ucretsiz"}, headers=t["headers"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["abonelik"]["plan"]["kod"] == "ucretsiz"
    assert body["abonelik"]["durum"] == "iptal"
    assert body["abonelik"]["bekleyen_plan"] is None
    assert body["odeme_gerekli"] is False


async def test_deneme_icinde_ayni_plan_sonrasi_profesyonel_secimi_409(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("abdg2")
    r = await client.post("/api/abonelik/degistir", json={"plan": "profesyonel"}, headers=t["headers"])
    assert r.status_code == 409, r.text


async def test_deneme_bitince_bekleyen_ucretli_plan_borc_olur(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("abdbb")
    tid = _tenant_id(t)
    await client.post("/api/abonelik/degistir", json={"plan": "baslangic"}, headers=t["headers"])
    bitis = _simdi() - timedelta(days=1)
    await _ayarla(tid, deneme_bitis=bitis)
    r = await client.get("/api/abonelik", headers=t["headers"])
    body = r.json()
    assert body["plan"]["kod"] == "baslangic"
    assert body["durum"] == "odeme_bekliyor"
    assert body["bekleyen_plan"] is None
    assert datetime.fromisoformat(body["odeme_tolerans_bitis"]) == bitis + timedelta(days=14)


async def test_dusurme_donem_sonunda_uygulanir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("abdus")
    tid = _tenant_id(t)
    await _ayarla(tid, plan="profesyonel", durum="aktif", donem_bitis=_simdi() + timedelta(days=10))
    r = await client.post("/api/abonelik/degistir", json={"plan": "baslangic"}, headers=t["headers"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["abonelik"]["plan"]["kod"] == "profesyonel"
    assert body["abonelik"]["bekleyen_plan"] == "baslangic"
    assert body["odeme_gerekli"] is False
    assert any("tarihinde uygulanacak" in u for u in body["abonelik"]["uyarilar"])

    await _ayarla(tid, donem_bitis=_simdi() - timedelta(days=1))
    r = await client.get("/api/abonelik", headers=t["headers"])
    body = r.json()
    assert body["plan"]["kod"] == "baslangic"
    assert body["bekleyen_plan"] is None
    assert body["durum"] == "odeme_bekliyor"


async def test_bekleyen_dusurme_iptal_edilebilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("abdiptal")
    tid = _tenant_id(t)
    await _ayarla(tid, plan="profesyonel", durum="aktif", donem_bitis=_simdi() + timedelta(days=10))
    await client.post("/api/abonelik/degistir", json={"plan": "baslangic"}, headers=t["headers"])
    r = await client.post("/api/abonelik/degistir", json={"plan": "profesyonel"}, headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.json()["abonelik"]["bekleyen_plan"] is None


async def test_limit_asan_dusurme_uyari(
    client: AsyncClient, make_tenant, monkeypatch: pytest.MonkeyPatch
) -> None:
    t = await make_tenant("abuyr")
    tid = _tenant_id(t)
    _plan_guncelle(monkeypatch, "ucretsiz", kullanici=0)
    await _ayarla(tid, plan="profesyonel", durum="aktif", donem_bitis=_simdi() + timedelta(days=10))
    r = await client.post("/api/abonelik/degistir", json={"plan": "ucretsiz"}, headers=t["headers"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["abonelik"]["bekleyen_plan"] == "ucretsiz"
    assert any("Kullanıcı için Ücretsiz paketinin limiti 0" in u for u in body["uyarilar"])
    assert "Mevcut kayıtlarınız silinmez" in body["uyarilar"][0]


async def test_ucretsiz_iptal_donem_sonunda(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("abiptal")
    tid = _tenant_id(t)
    await _ayarla(tid, plan="profesyonel", durum="aktif", donem_bitis=_simdi() - timedelta(days=1))
    r = await client.post("/api/abonelik/degistir", json={"plan": "ucretsiz"}, headers=t["headers"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["abonelik"]["plan"]["kod"] == "ucretsiz"
    assert body["abonelik"]["durum"] == "iptal"
    assert body["abonelik"]["donem_bitis"] is None


async def test_yalniz_yonetici_degistirebilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("abrol")
    for rol in ("muhasebe", "satis", "salt_okunur"):
        headers = await _kullanici_token(client, t, rol)
        r = await client.post("/api/abonelik/degistir", json={"plan": "baslangic"}, headers=headers)
        assert r.status_code == 403, f"{rol}: {r.text}"
        assert r.json()["detail"] == YETKI_YOK
        r = await client.post("/api/abonelik/odeme", json={"basarili": True}, headers=headers)
        assert r.status_code == 403, f"{rol}: {r.text}"
        assert (await client.get("/api/abonelik", headers=headers)).status_code == 200


async def test_mock_odeme_basarili_ve_basarisiz(
    client: AsyncClient, make_tenant, mock_ortam
) -> None:
    t = await make_tenant("abmock")
    r = await client.post("/api/abonelik/odeme", json={"basarili": False}, headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.json()["basarili"] is False
    assert r.json()["abonelik"]["durum"] == "deneme"

    r = await client.post("/api/abonelik/odeme", json={"basarili": True}, headers=t["headers"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["basarili"] is True
    assert body["abonelik"]["durum"] == "aktif"
    donem = datetime.fromisoformat(body["abonelik"]["donem_bitis"])
    assert timedelta(days=29) < donem - _simdi() < timedelta(days=31)
    r = await client.post("/api/abonelik/odeme", json={"basarili": True}, headers=t["headers"])
    assert r.status_code == 409, r.text


async def test_odeme_ortam_disi_404(client: AsyncClient, make_tenant, monkeypatch: pytest.MonkeyPatch) -> None:
    t = await make_tenant("abprod")
    monkeypatch.setattr(get_settings(), "app_env", "production")
    r = await client.post("/api/abonelik/odeme", json={"basarili": True}, headers=t["headers"])
    assert r.status_code == 404


async def test_ucretsizde_odeme_yok(client: AsyncClient, make_tenant, mock_ortam) -> None:
    t = await make_tenant("abucr")
    await client.post("/api/abonelik/degistir", json={"plan": "ucretsiz"}, headers=t["headers"])
    r = await client.post("/api/abonelik/odeme", json={"basarili": True}, headers=t["headers"])
    assert r.status_code == 409, r.text


async def test_gecikmeli_odeme_basarili_ile_duzelir(
    client: AsyncClient, make_tenant, mock_ortam
) -> None:
    t = await make_tenant("abgec")
    tid = _tenant_id(t)
    await _ayarla(tid, plan="baslangic", durum="odeme_bekliyor", odeme_gecikme_baslangic=_simdi() - timedelta(days=3))
    r = await client.post("/api/abonelik/odeme", json={"basarili": True}, headers=t["headers"])
    assert r.status_code == 200, r.text
    body = r.json()["abonelik"]
    assert body["durum"] == "aktif"
    assert body["odeme_gecikme_baslangic"] is None
    assert body["kayit_kilitli"] is False


async def test_rls_ve_append_only(client: AsyncClient, make_tenant, mock_ortam) -> None:
    a = await make_tenant("abrla")
    b = await make_tenant("abrlb")
    ta, tb = _tenant_id(a), _tenant_id(b)
    await client.post("/api/abonelik/odeme", json={"basarili": True}, headers=a["headers"])
    ga = (await client.get("/api/abonelik", headers=a["headers"])).json()
    gb = (await client.get("/api/abonelik", headers=b["headers"])).json()
    assert ga["durum"] == "aktif"
    assert gb["durum"] == "deneme"

    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, uuid.UUID(tb))
            sayi = await s.scalar(
                text("SELECT count(*) FROM abonelikler WHERE tenant_id = :tid"), {"tid": uuid.UUID(ta)}
            )
            assert sayi == 0
            odeme_sayi = await s.scalar(
                text("SELECT count(*) FROM abonelik_odemeleri WHERE tenant_id = :tid"),
                {"tid": uuid.UUID(ta)},
            )
            assert odeme_sayi == 0

    with pytest.raises(DBAPIError):
        await _satir_ham(
            ta,
            "UPDATE abonelik_odemeleri SET tutar = 0 WHERE tenant_id = :tid",
            {"tid": uuid.UUID(ta)},
        )
    with pytest.raises(DBAPIError):
        await _satir_ham(
            ta,
            "DELETE FROM abonelik_odemeleri WHERE tenant_id = :tid",
            {"tid": uuid.UUID(ta)},
        )
