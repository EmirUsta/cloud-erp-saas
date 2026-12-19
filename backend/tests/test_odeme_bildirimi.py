from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.core.config import get_settings
from app.core.db import get_sessionmaker, set_tenant
from app.modules.denetim.models import DenetimKaydi
from app.modules.destek import yonetim
from tests.test_abonelik import _ayarla, _kullanici_token, _simdi, _tenant_id


@pytest.fixture
def havale_ayar(monkeypatch: pytest.MonkeyPatch) -> None:
    ayar = get_settings()
    monkeypatch.setattr(ayar, "odeme_iban", "TR330006100519786457841326")
    monkeypatch.setattr(ayar, "odeme_alici_unvan", "Esnaf Defteri Yazılım Ltd. Şti.")
    monkeypatch.setattr(ayar, "odeme_banka", "Örnek Bankası")


def _istek(**ek: object) -> dict:
    bugun_disi = (_simdi() - timedelta(days=1)).date().isoformat()
    govde: dict = {
        "plan_kodu": "baslangic",
        "donem": "aylik",
        "tutar": "500.00",
        "odeme_tarihi": bugun_disi,
        "gonderen_ad": "Ali Veli",
        "dekont_no": "DK-42",
    }
    govde.update(ek)
    return govde


async def _cli(*argv: str) -> int:
    args = yonetim._parser().parse_args(list(argv))
    return await yonetim._ana(args)


async def test_odeme_bilgisi_havale_bilgileri_ve_aciklama_kodu(
    client: AsyncClient, make_tenant, havale_ayar
) -> None:
    t = await make_tenant("obilg")
    r = await client.get("/api/abonelik/odeme-bilgisi?plan=baslangic", headers=t["headers"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["iban"] == "TR330006100519786457841326"
    assert body["alici_unvan"] == "Esnaf Defteri Yazılım Ltd. Şti."
    assert body["banka"] == "Örnek Bankası"
    assert body["aciklama_kodu"].endswith("-BASLANGIC")
    assert t["slug"][:12].upper() in body["aciklama_kodu"]

    r = await client.get("/api/abonelik/odeme-bilgisi", headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.json()["aciklama_kodu"] == t["slug"][:12].upper()


async def test_odeme_bilgisi_yapilandirilmamissa_503(
    client: AsyncClient, make_tenant, monkeypatch: pytest.MonkeyPatch
) -> None:
    t = await make_tenant("obyok")
    monkeypatch.setattr(get_settings(), "odeme_iban", "")
    r = await client.get("/api/abonelik/odeme-bilgisi", headers=t["headers"])
    assert r.status_code == 503, r.text


async def test_bildirim_cli_onayi_ile_plan_aktif(
    client: AsyncClient, make_tenant, havale_ayar, capsys: pytest.CaptureFixture[str]
) -> None:
    t = await make_tenant("obonay")
    tid = _tenant_id(t)
    r = await client.post("/api/abonelik/odeme-bildirimi", json=_istek(), headers=t["headers"])
    assert r.status_code == 201, r.text
    kayit = r.json()
    assert kayit["durum"] == "bekliyor"
    assert kayit["plan_kodu"] == "baslangic"

    r = await client.get("/api/abonelik/odeme-bildirimleri", headers=t["headers"])
    assert r.status_code == 200, r.text
    assert [k["id"] for k in r.json()] == [kayit["id"]]

    capsys.readouterr()
    assert await _cli("odeme-listele") == 0
    listede = capsys.readouterr().out
    assert kayit["id"] in listede

    assert await _cli("odeme-onayla", kayit["id"], "--tenant-id", str(tid), "--not", "Dekont kontrol edildi") == 0
    onay = capsys.readouterr().out
    assert '"durum": "onaylandi"' in onay

    r = await client.get("/api/abonelik", headers=t["headers"])
    body = r.json()
    assert body["plan"]["kod"] == "baslangic"
    assert body["durum"] == "aktif"
    assert body["bekleyen_plan"] is None
    assert body["kayit_kilitli"] is False
    donem = datetime.fromisoformat(body["donem_bitis"])
    assert timedelta(days=27) < donem - _simdi() < timedelta(days=32)

    r = await client.get("/api/abonelik/odeme-bildirimleri", headers=t["headers"])
    assert r.json()[0]["durum"] == "onaylandi"
    assert r.json()[0]["karar_notu"] == "Dekont kontrol edildi"

    assert await _cli("odeme-onayla", kayit["id"], "--not", "tekrar") == 1


async def test_yillik_donem_bir_yil_sonrasina_uzanir(
    client: AsyncClient, make_tenant, havale_ayar
) -> None:
    t = await make_tenant("oyil")
    tid = _tenant_id(t)
    r = await client.post(
        "/api/abonelik/odeme-bildirimi",
        json=_istek(plan_kodu="profesyonel", donem="yillik", tutar="18000.00"),
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    assert await _cli("odeme-onayla", r.json()["id"], "--tenant-id", str(tid), "--not", "ok") == 0
    body = (await client.get("/api/abonelik", headers=t["headers"])).json()
    assert body["plan"]["kod"] == "profesyonel"
    donem = datetime.fromisoformat(body["donem_bitis"])
    assert timedelta(days=364) < donem - _simdi() < timedelta(days=366)


async def test_reddedilen_bildirim_plani_degistirmez(
    client: AsyncClient, make_tenant, havale_ayar, capsys: pytest.CaptureFixture[str]
) -> None:
    t = await make_tenant("oredd")
    tid = _tenant_id(t)
    await _ayarla(tid, plan="baslangic", durum="aktif", donem_bitis=_simdi() + timedelta(days=10))
    r = await client.post("/api/abonelik/odeme-bildirimi", json=_istek(), headers=t["headers"])
    assert r.status_code == 201, r.text
    bildirim_id = r.json()["id"]

    assert await _cli("odeme-reddet", bildirim_id, "--tenant-id", str(tid), "--not", "Tutar eksik") == 0
    capsys.readouterr()

    body = (await client.get("/api/abonelik", headers=t["headers"])).json()
    assert body["plan"]["kod"] == "baslangic"
    assert body["durum"] == "aktif"
    liste = (await client.get("/api/abonelik/odeme-bildirimleri", headers=t["headers"])).json()
    assert liste[0]["durum"] == "reddedildi"
    assert liste[0]["karar_notu"] == "Tutar eksik"

    assert await _cli("odeme-onayla", bildirim_id, "--tenant-id", str(tid), "--not", "geç") == 1


def test_red_notu_zorunlu() -> None:
    with pytest.raises(SystemExit):
        yonetim._parser().parse_args(["odeme-reddet", str(uuid.uuid4()), "--tenant-id", str(uuid.uuid4())])


async def test_ayni_plan_icin_ikinci_bekleyen_bildirim_409(client: AsyncClient, make_tenant, havale_ayar) -> None:
    t = await make_tenant("odup")
    r = await client.post("/api/abonelik/odeme-bildirimi", json=_istek(), headers=t["headers"])
    assert r.status_code == 201, r.text
    r = await client.post("/api/abonelik/odeme-bildirimi", json=_istek(tutar="500.00"), headers=t["headers"])
    assert r.status_code == 409, r.text
    r = await client.post(
        "/api/abonelik/odeme-bildirimi",
        json=_istek(plan_kodu="profesyonel", tutar="1500.00"),
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text


async def test_bildirim_girdi_dogrulamasi(client: AsyncClient, make_tenant, havale_ayar) -> None:
    t = await make_tenant("ogird")
    r = await client.post("/api/abonelik/odeme-bildirimi", json=_istek(tutar="0"), headers=t["headers"])
    assert r.status_code == 422, r.text
    r = await client.post("/api/abonelik/odeme-bildirimi", json=_istek(plan_kodu="musavir_paketi"), headers=t["headers"])
    assert r.status_code == 422, r.text
    gelecek = (_simdi() + timedelta(days=5)).date().isoformat()
    r = await client.post("/api/abonelik/odeme-bildirimi", json=_istek(odeme_tarihi=gelecek), headers=t["headers"])
    assert r.status_code == 422, r.text


async def test_deneme_iken_ucretli_plan_onayla_uygulanir(
    client: AsyncClient, make_tenant, havale_ayar
) -> None:
    t = await make_tenant("odeneme")
    tid = _tenant_id(t)
    r = await client.post("/api/abonelik/degistir", json={"plan": "baslangic"}, headers=t["headers"])
    assert r.json()["abonelik"]["plan"]["kod"] == "profesyonel"
    assert (await client.get("/api/abonelik", headers=t["headers"])).json()["durum"] == "deneme"

    r = await client.post("/api/abonelik/odeme-bildirimi", json=_istek(), headers=t["headers"])
    assert r.status_code == 201, r.text
    assert await _cli("odeme-onayla", r.json()["id"], "--tenant-id", str(tid), "--not", "ok") == 0
    body = (await client.get("/api/abonelik", headers=t["headers"])).json()
    assert body["plan"]["kod"] == "baslangic"
    assert body["durum"] == "aktif"
    assert body["bekleyen_plan"] is None


async def test_yalniz_yonetici_bildirim_veremez_ve_goremez(client: AsyncClient, make_tenant, havale_ayar) -> None:
    t = await make_tenant("oyetki")
    headers = await _kullanici_token(client, t, "muhasebe")
    r = await client.post("/api/abonelik/odeme-bildirimi", json=_istek(), headers=headers)
    assert r.status_code == 403, r.text
    r = await client.get("/api/abonelik/odeme-bildirimleri", headers=headers)
    assert r.status_code == 403, r.text
    r = await client.get("/api/abonelik/odeme-bilgisi", headers=headers)
    assert r.status_code == 200, r.text


async def test_rls_baska_firmanin_bildirimini_gormez(client: AsyncClient, make_tenant, havale_ayar) -> None:
    a = await make_tenant("orlsa")
    b = await make_tenant("orlsb")
    ta, tb = _tenant_id(a), _tenant_id(b)
    r = await client.post("/api/abonelik/odeme-bildirimi", json=_istek(), headers=a["headers"])
    assert r.status_code == 201, r.text
    bildirim_id = r.json()["id"]

    assert (await client.get("/api/abonelik/odeme-bildirimleri", headers=b["headers"])).json() == []

    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, uuid.UUID(tb))
            sayi = await s.scalar(
                text("SELECT count(*) FROM odeme_bildirimleri WHERE tenant_id = :tid"),
                {"tid": uuid.UUID(ta)},
            )
            assert sayi == 0
            gorunen = await s.scalar(
                text("SELECT count(*) FROM odeme_bildirimleri WHERE id = :id"), {"id": uuid.UUID(bildirim_id)}
            )
            assert gorunen == 0

    assert await _cli("odeme-onayla", bildirim_id, "--tenant-id", str(_tenant_id(b)), "--not", "x") == 1
    durum = (await client.get("/api/abonelik/odeme-bildirimleri", headers=a["headers"])).json()[0]["durum"]
    assert durum == "bekliyor"


async def test_rls_bildirim_satirinda_tenant_yazilamaz(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("orwa")
    b = await make_tenant("orwb")
    ta, tb = _tenant_id(a), _tenant_id(b)
    with pytest.raises(DBAPIError):
        async with get_sessionmaker()() as s:
            async with s.begin():
                await set_tenant(s, uuid.UUID(tb))
                await s.execute(
                    text(
                        "INSERT INTO odeme_bildirimleri (id, tenant_id, plan_kodu, donem, tutar, odeme_tarihi, "
                        "gonderen_ad, durum) VALUES (:id, :tid, 'baslangic', 'aylik', 1, :t, 'Sahte', 'bekliyor')"
                    ),
                    {"id": uuid.uuid4(), "tid": uuid.UUID(ta), "t": (_simdi() - timedelta(days=1)).date()},
                )


async def test_dusuk_tutar_zorla_olmadan_onaylanmaz_zorlayinca_denetlenir(
    client: AsyncClient, make_tenant, havale_ayar, capsys: pytest.CaptureFixture[str]
) -> None:
    t = await make_tenant("odusuk")
    tid = _tenant_id(t)
    r = await client.post("/api/abonelik/odeme-bildirimi", json=_istek(tutar="100.00"), headers=t["headers"])
    assert r.status_code == 201, r.text
    kayit_id = r.json()["id"]

    capsys.readouterr()
    assert await _cli("odeme-onayla", kayit_id, "--tenant-id", str(tid)) == 1
    assert "düşük" in capsys.readouterr().err
    bekleyen = (await client.get("/api/abonelik/odeme-bildirimleri", headers=t["headers"])).json()
    assert bekleyen[0]["durum"] == "bekliyor"

    assert await _cli("odeme-onayla", kayit_id, "--tenant-id", str(tid), "--zorla") == 0
    async with get_sessionmaker()() as s:
        async with s.begin():
            await set_tenant(s, tid)
            olaylar = (
                await s.scalars(select(DenetimKaydi.olay).where(DenetimKaydi.tenant_id == tid))
            ).all()
    assert "abonelik_havale_zorla" in olaylar
