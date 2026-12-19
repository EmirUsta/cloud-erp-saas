from __future__ import annotations

import asyncio
import uuid
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from httpx import AsyncClient
from sqlalchemy import func, select

from app.core.db import get_sessionmaker, set_tenant
from app.modules.denetim.models import DenetimKaydi
from app.modules.stok.models import StokHareket

TZ = ZoneInfo("Europe/Istanbul")
PERAKENDE_TIPLERI = ("perakende", "perakende_iade")


def _bugun() -> str:
    return datetime.now(TZ).date().isoformat()


async def _urun(client: AsyncClient, h: dict, kod: str, kdv: int, fiyat: str) -> dict:
    r = await client.post(
        "/api/stok",
        json={"kod": kod, "ad": f"Ürün {kod}", "birim": "adet", "kdv_orani": kdv, "alis_fiyati": "10", "satis_fiyati": fiyat},
        headers=h,
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _stok_gir(client: AsyncClient, h: dict, urun_id: str, miktar: int) -> None:
    r = await client.post("/api/stok/duzeltme", json={"urun_id": urun_id, "miktar": str(miktar)}, headers=h)
    assert r.status_code == 201, r.text


async def _kurulum(client: AsyncClient, t: dict, stok: int = 10, muhasebe: bool = True) -> dict:
    h = t["headers"]
    if muhasebe:
        assert (await client.post("/api/muhasebe/baslat", headers=h)).status_code in (200, 201)
    a = await _urun(client, h, "A", 20, "120")
    b = await _urun(client, h, "B", 10, "55")
    for urun in (a, b):
        await _stok_gir(client, h, urun["id"], stok)
    depolar = (await client.get("/api/stok/depolar", headers=h)).json()
    depo_id = next(d["id"] for d in depolar if d["varsayilan"])
    kasa = (await client.post("/api/kasa/hesaplar", json={"ad": "Kasa", "tip": "kasa"}, headers=h)).json()
    pos = (await client.post("/api/kasa/hesaplar", json={"ad": "POS", "tip": "banka"}, headers=h)).json()
    return {"a": a["id"], "b": b["id"], "depo": depo_id, "kasa": kasa["id"], "pos": pos["id"]}


def _govde(k: dict, nakit: str = "0", kart: str = "0", istemci: uuid.UUID | None = None, miktar_a: str = "2", miktar_b: str = "1") -> dict:
    return {
        "istemci_id": str(istemci or uuid.uuid4()),
        "depo_id": k["depo"],
        "satirlar": [{"urun_id": k["a"], "miktar": miktar_a}, {"urun_id": k["b"], "miktar": miktar_b}],
        "odeme": {"nakit": nakit, "kart": kart},
    }


async def _stok_bakiye(client: AsyncClient, h: dict, urun_id: str) -> Decimal:
    r = await client.get(f"/api/stok/{urun_id}/bakiye", headers=h)
    return Decimal(r.json()["bakiye"])


async def _kasa_bakiye(client: AsyncClient, h: dict, hesap_id: str) -> Decimal:
    r = await client.get(f"/api/kasa/hesaplar/{hesap_id}/bakiye", headers=h)
    return Decimal(r.json()["bakiye"])


async def _fisler(client: AsyncClient, h: dict) -> list[dict]:
    r = await client.get("/api/muhasebe/fisler", params={"limit": 500}, headers=h)
    assert r.status_code == 200, r.text
    return [f for f in r.json() if f["kaynak_tip"] in PERAKENDE_TIPLERI]


def _hesap_net(fisler: list[dict], kod: str) -> Decimal:
    toplam = Decimal(0)
    for fis in fisler:
        for kalem in fis["kalemler"]:
            if kalem["hesap_kod"] == kod:
                toplam += Decimal(kalem["borc"]) - Decimal(kalem["alacak"])
    return toplam


async def _rol_kullanici(client: AsyncClient, t: dict, rol: str) -> dict:
    email = f"{rol}-{uuid.uuid4().hex[:10]}@example.com"
    davet = await client.post("/api/kullanicilar/davet", json={"email": email, "rol": rol}, headers=t["headers"])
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


async def test_satis_stok_kasa_muhasebe_tutarli(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("prk")
    h = t["headers"]
    k = await _kurulum(client, t)

    r = await client.post("/api/perakende/fis", json=_govde(k, nakit="200", kart="95"), headers=h)
    assert r.status_code == 201, r.text
    fis = r.json()
    assert fis["no"].startswith("PRK") and len(fis["no"]) == 3 + 4 + 9
    assert Decimal(fis["toplam_kdv_dahil"]) == Decimal("295.0000")
    assert Decimal(fis["matrah_toplam"]) == Decimal("250.0000")
    assert Decimal(fis["kdv_toplam"]) == Decimal("45.0000")
    assert Decimal(fis["para_ustu"]) == Decimal("0")

    assert await _stok_bakiye(client, h, k["a"]) == Decimal("8")
    assert await _stok_bakiye(client, h, k["b"]) == Decimal("9")
    assert await _kasa_bakiye(client, h, k["kasa"]) == Decimal("200")
    assert await _kasa_bakiye(client, h, k["pos"]) == Decimal("95")

    fisler = await _fisler(client, h)
    assert len(fisler) == 1
    assert fisler[0]["kaynak_id"] == fis["id"]
    for f in fisler:
        assert sum(Decimal(x["borc"]) for x in f["kalemler"]) == sum(Decimal(x["alacak"]) for x in f["kalemler"])
    assert _hesap_net(fisler, "100") == Decimal("200")
    assert _hesap_net(fisler, "102") == Decimal("95")
    assert _hesap_net(fisler, "600") == Decimal("-250")
    assert _hesap_net(fisler, "391") == Decimal("-45")


async def test_karma_odeme_ve_para_ustu(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("prk")
    h = t["headers"]
    k = await _kurulum(client, t)

    r = await client.post("/api/perakende/fis", json=_govde(k, nakit="300"), headers=h)
    assert r.status_code == 201, r.text
    assert Decimal(r.json()["para_ustu"]) == Decimal("5")
    assert Decimal(r.json()["nakit"]) == Decimal("295")
    assert await _kasa_bakiye(client, h, k["kasa"]) == Decimal("295")

    r = await client.post("/api/perakende/fis", json=_govde(k, nakit="100", kart="200"), headers=h)
    assert r.status_code == 201, r.text
    assert Decimal(r.json()["para_ustu"]) == Decimal("5")
    assert await _kasa_bakiye(client, h, k["kasa"]) == Decimal("390")
    assert await _kasa_bakiye(client, h, k["pos"]) == Decimal("200")


async def test_odeme_yetersiz_ve_kart_fazlasi_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("prk")
    h = t["headers"]
    k = await _kurulum(client, t)
    r = await client.post("/api/perakende/fis", json=_govde(k, nakit="200", kart="90"), headers=h)
    assert r.status_code == 422, r.text
    r = await client.post("/api/perakende/fis", json=_govde(k, nakit="0", kart="300"), headers=h)
    assert r.status_code == 422, r.text
    assert await _stok_bakiye(client, h, k["a"]) == Decimal("10")


async def test_kart_hesabi_yoksa_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("prk")
    h = t["headers"]
    k = await _kurulum(client, t)
    assert (await client.delete(f"/api/kasa/hesaplar/{k['pos']}", headers=h)).status_code == 204
    r = await client.post("/api/perakende/fis", json=_govde(k, nakit="0", kart="295"), headers=h)
    assert r.status_code == 422, r.text


async def test_iade_her_seyi_sifirlar(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("prk")
    h = t["headers"]
    k = await _kurulum(client, t)
    r = await client.post("/api/perakende/fis", json=_govde(k, nakit="200", kart="95"), headers=h)
    assert r.status_code == 201, r.text
    fis_id = r.json()["id"]

    r = await client.post(f"/api/perakende/fis/{fis_id}/iade", headers=h)
    assert r.status_code == 201, r.text
    assert r.json()["durum"] == "iade"
    assert r.json()["iade_edilen_fis_id"] == fis_id

    assert await _stok_bakiye(client, h, k["a"]) == Decimal("10")
    assert await _stok_bakiye(client, h, k["b"]) == Decimal("10")
    assert await _kasa_bakiye(client, h, k["kasa"]) == Decimal("0")
    assert await _kasa_bakiye(client, h, k["pos"]) == Decimal("0")

    fisler = await _fisler(client, h)
    assert {f["kaynak_tip"] for f in fisler} == set(PERAKENDE_TIPLERI)
    for kod in ("100", "102", "600", "391"):
        assert _hesap_net(fisler, kod) == Decimal("0")

    detay = await client.get(f"/api/perakende/fis/{fis_id}", headers=h)
    assert detay.json()["iade_fis_id"] == r.json()["id"]

    ozet = await client.get("/api/perakende/gun-ozeti", params={"tarih": _bugun()}, headers=h)
    assert Decimal(ozet.json()["iade_toplam"]) == Decimal("295")
    assert Decimal(ozet.json()["net_toplam"]) == Decimal("0")

    ikinci = await client.post(f"/api/perakende/fis/{fis_id}/iade", headers=h)
    assert ikinci.status_code == 409, ikinci.text
    iade_fis = await client.post(f"/api/perakende/fis/{r.json()['id']}/iade", headers=h)
    assert iade_fis.status_code == 409, iade_fis.text


async def test_ayni_istemci_id_tek_fis(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("prk")
    h = t["headers"]
    k = await _kurulum(client, t)
    istemci = uuid.uuid4()
    r1 = await client.post("/api/perakende/fis", json=_govde(k, nakit="295", istemci=istemci), headers=h)
    r2 = await client.post("/api/perakende/fis", json=_govde(k, nakit="295", istemci=istemci), headers=h)
    assert r1.status_code == 201, r1.text
    assert r2.status_code == 200, r2.text
    assert r1.json()["id"] == r2.json()["id"]
    assert await _stok_bakiye(client, h, k["a"]) == Decimal("8")
    assert await _kasa_bakiye(client, h, k["kasa"]) == Decimal("295")
    assert len(await _fisler(client, h)) == 1


async def test_satis_rolu_fiyat_override_403(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("prk")
    k = await _kurulum(client, t)
    satis = await _rol_kullanici(client, t, "satis")
    govde = _govde(k, nakit="0")
    govde["satirlar"][0]["birim_fiyat_kdv_dahil"] = "0"
    govde["odeme"]["nakit"] = "0"

    r = await client.post("/api/perakende/fis", json=govde, headers=satis)

    assert r.status_code == 403, r.text
    assert r.json()["detail"] == "Fiyat değiştirme yetkiniz yok"
    assert await _stok_bakiye(client, t["headers"], k["a"]) == Decimal("10")
    assert await _kasa_bakiye(client, t["headers"], k["kasa"]) == Decimal("0")
    assert await _fisler(client, t["headers"]) == []


async def test_yonetici_fiyat_override_201_ve_denetim_kaydi(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("prk")
    h = t["headers"]
    k = await _kurulum(client, t)
    govde = _govde(k, nakit="255")
    govde["satirlar"][0]["birim_fiyat_kdv_dahil"] = "100"

    r = await client.post("/api/perakende/fis", json=govde, headers=h)

    assert r.status_code == 201, r.text
    assert Decimal(r.json()["toplam_kdv_dahil"]) == Decimal("255")
    assert await _kasa_bakiye(client, h, k["kasa"]) == Decimal("255")
    async with get_sessionmaker()() as session:
        async with session.begin():
            await set_tenant(session, uuid.UUID(await _tenant_id(client, h)))
            kayitlar = (
                await session.scalars(
                    select(DenetimKaydi).where(DenetimKaydi.olay == "perakende_fiyat_override")
                )
            ).all()
    assert len(kayitlar) == 1
    kayit = kayitlar[0]
    assert kayit.kimlik_turu == "kullanici"
    assert kayit.kullanici_id is not None
    assert r.json()["no"] in kayit.yol
    assert f"urun={k['a']}" in kayit.yol
    assert "liste=120" in kayit.yol
    assert "uygulanan=100" in kayit.yol


async def test_sifir_tutarli_fis_yalniz_yonetici(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("prk")
    h = t["headers"]
    k = await _kurulum(client, t)
    bedava = await _urun(client, h, "BDV", 10, "0")
    await _stok_gir(client, h, bedava["id"], 5)
    govde = {
        "istemci_id": str(uuid.uuid4()),
        "depo_id": k["depo"],
        "satirlar": [{"urun_id": bedava["id"], "miktar": "1"}],
        "odeme": {"nakit": "0", "kart": "0"},
    }
    satis = await _rol_kullanici(client, t, "satis")

    r_satis = await client.post("/api/perakende/fis", json=govde, headers=satis)
    assert r_satis.status_code == 403, r_satis.text
    assert r_satis.json()["detail"] == "Sıfır tutarlı fiş yalnız yönetici tarafından oluşturulabilir"
    assert await _fisler(client, h) == []
    assert await _stok_bakiye(client, h, bedava["id"]) == Decimal("5")

    r_yonetici = await client.post("/api/perakende/fis", json=govde, headers=h)
    assert r_yonetici.status_code == 201, r_yonetici.text
    assert Decimal(r_yonetici.json()["toplam_kdv_dahil"]) == Decimal("0")


async def test_ayni_istemci_id_farkli_tutar_409_tek_kayit(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("prk")
    h = t["headers"]
    k = await _kurulum(client, t)
    istemci = uuid.uuid4()
    ilk = await client.post("/api/perakende/fis", json=_govde(k, nakit="295", istemci=istemci), headers=h)
    ikinci = await client.post("/api/perakende/fis", json=_govde(k, nakit="300", istemci=istemci), headers=h)

    assert ilk.status_code == 201, ilk.text
    assert ikinci.status_code == 409, ikinci.text
    assert ikinci.json()["detail"] == "Aynı işlem kimliği farklı içerikle kullanıldı"
    assert len(await _fisler(client, h)) == 1
    assert await _stok_bakiye(client, h, k["a"]) == Decimal("8")
    assert await _kasa_bakiye(client, h, k["kasa"]) == Decimal("295")


async def test_stok_yetersiz_409(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("prk")
    h = t["headers"]
    k = await _kurulum(client, t, stok=1)
    r = await client.post("/api/perakende/fis", json=_govde(k, nakit="500", miktar_a="2", miktar_b="1"), headers=h)
    assert r.status_code == 409, r.text
    assert r.json()["detail"] == "Stok yetersiz: Ürün A"
    assert await _stok_bakiye(client, h, k["a"]) == Decimal("1")
    assert await _kasa_bakiye(client, h, k["kasa"]) == Decimal("0")


async def test_es_zamanli_son_stoklu_urun(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("prk")
    h = t["headers"]
    k = await _kurulum(client, t, stok=1)
    govde = {"depo_id": k["depo"], "satirlar": [{"urun_id": k["a"], "miktar": "1"}], "odeme": {"nakit": "120", "kart": "0"}}
    istekler = [
        client.post("/api/perakende/fis", json={**govde, "istemci_id": str(uuid.uuid4())}, headers=h)
        for _ in range(2)
    ]
    sonuclar = await asyncio.gather(*istekler)
    assert sorted(r.status_code for r in sonuclar) == [201, 409]
    assert await _stok_bakiye(client, h, k["a"]) == Decimal("0")
    assert await _kasa_bakiye(client, h, k["kasa"]) == Decimal("120")


async def test_muhasebe_baslatilmamissa_fis_olusur_yevmiye_yok(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("prk")
    h = t["headers"]
    k = await _kurulum(client, t, muhasebe=False)
    r = await client.post("/api/perakende/fis", json=_govde(k, nakit="295"), headers=h)
    assert r.status_code == 201, r.text
    assert await _fisler(client, h) == []
    assert await _kasa_bakiye(client, h, k["kasa"]) == Decimal("295")


async def test_gun_sonu_fark_ve_tekil(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("prk")
    h = t["headers"]
    k = await _kurulum(client, t)
    await client.post("/api/perakende/fis", json=_govde(k, nakit="295"), headers=h)
    ozet = (await client.get("/api/perakende/gun-ozeti", params={"tarih": _bugun()}, headers=h)).json()
    assert ozet["fis_sayisi"] == 1
    assert Decimal(ozet["net_toplam"]) == Decimal("295")
    oranlar = {k_["kdv_orani"]: Decimal(k_["tutar_kdv_dahil"]) for k_ in ozet["kdv_kirilim"]}
    assert oranlar == {10: Decimal("55"), 20: Decimal("240")}

    body = {"tarih": _bugun(), "z_no": "Z-1", "z_toplam": "300", "nakit_sayim": "295"}
    r = await client.post("/api/perakende/gun-sonu", json=body, headers=h)
    assert r.status_code == 201, r.text
    assert Decimal(r.json()["sistem_toplam"]) == Decimal("295")
    assert Decimal(r.json()["fark"]) == Decimal("5")

    ikinci = await client.post("/api/perakende/gun-sonu", json=body, headers=h)
    assert ikinci.status_code == 409, ikinci.text


async def test_tenant_izolasyonu_404(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("prk")
    b = await make_tenant("prk")
    ka = await _kurulum(client, a)
    kb = await _kurulum(client, b)
    r = await client.post("/api/perakende/fis", json=_govde(ka, nakit="295"), headers=a["headers"])
    fis_id = r.json()["id"]
    assert (await client.get(f"/api/perakende/fis/{fis_id}", headers=b["headers"])).status_code == 404
    assert (await client.post(f"/api/perakende/fis/{fis_id}/iade", headers=b["headers"])).status_code == 404
    r = await client.post("/api/perakende/fis", json=_govde(kb, nakit="295"), headers=a["headers"])
    assert r.status_code == 404, r.text


async def test_rol_yetkileri(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("prk")
    k = await _kurulum(client, t)
    satis = await _rol_kullanici(client, t, "satis")
    muhasebe = await _rol_kullanici(client, t, "muhasebe")
    salt = await _rol_kullanici(client, t, "salt_okunur")

    assert (await client.post("/api/perakende/fis", json=_govde(k, nakit="295"), headers=salt)).status_code == 403
    assert (await client.post("/api/perakende/fis", json=_govde(k, nakit="295"), headers=muhasebe)).status_code == 403
    assert (await client.post("/api/perakende/fis", json=_govde(k, nakit="295"), headers=satis)).status_code == 201

    body = {"tarih": _bugun(), "z_no": "Z-2", "z_toplam": "295"}
    assert (await client.post("/api/perakende/gun-sonu", json=body, headers=satis)).status_code == 403
    assert (await client.post("/api/perakende/gun-sonu", json=body, headers=salt)).status_code == 403
    assert (await client.post("/api/perakende/gun-sonu", json=body, headers=muhasebe)).status_code == 201
    assert (await client.get("/api/perakende/gun-ozeti", params={"tarih": _bugun()}, headers=salt)).status_code == 200


async def _tenant_id(client: AsyncClient, h: dict) -> str:
    return (await client.get("/api/auth/me", headers=h)).json()["tenant_id"]


async def _stok_hareket_say(tenant_id: str, urun_id: str) -> int:
    async with get_sessionmaker()() as session:
        async with session.begin():
            await set_tenant(session, uuid.UUID(tenant_id))
            return await session.scalar(
                select(func.count()).select_from(StokHareket).where(StokHareket.urun_id == uuid.UUID(urun_id))
            )


async def test_hizmet_urun_satisinda_stok_hareketi_yok(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("prk")
    h = t["headers"]
    k = await _kurulum(client, t)
    r = await client.post(
        "/api/stok",
        json={"kod": "HZM", "ad": "Hizmet", "birim": "adet", "kdv_orani": 20, "alis_fiyati": "0", "satis_fiyati": "50", "tip": "hizmet"},
        headers=h,
    )
    assert r.status_code == 201, r.text
    hizmet_id = r.json()["id"]
    assert r.json()["tip"] == "hizmet"

    govde = {
        "istemci_id": str(uuid.uuid4()),
        "depo_id": k["depo"],
        "satirlar": [{"urun_id": hizmet_id, "miktar": "1"}],
        "odeme": {"nakit": "50", "kart": "0"},
    }
    r = await client.post("/api/perakende/fis", json=govde, headers=h)
    assert r.status_code == 201, r.text
    assert await _stok_hareket_say(await _tenant_id(client, h), hizmet_id) == 0
    assert await _stok_bakiye(client, h, hizmet_id) == Decimal("0")
    assert await _kasa_bakiye(client, h, k["kasa"]) == Decimal("50")

    iade = await client.post(f"/api/perakende/fis/{r.json()['id']}/iade", headers=h)
    assert iade.status_code == 201, iade.text
    assert await _stok_hareket_say(await _tenant_id(client, h), hizmet_id) == 0


async def test_barkodlu_urun_barkodla_bulunup_satilir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("prk")
    h = t["headers"]
    k = await _kurulum(client, t)
    barkod = "4006381333931"
    r = await client.post(
        "/api/stok",
        json={"kod": "BRK", "ad": "Barkodlu", "birim": "adet", "kdv_orani": 10, "alis_fiyati": "5", "satis_fiyati": "20", "barkod": barkod},
        headers=h,
    )
    assert r.status_code == 201, r.text
    urun_id = r.json()["id"]
    await _stok_gir(client, h, urun_id, 5)

    bul = await client.get(f"/api/stok/barkod/{barkod}", headers=h)
    assert bul.status_code == 200, bul.text
    assert bul.json()["id"] == urun_id
    assert bul.json()["barkod"] == barkod

    govde = {
        "istemci_id": str(uuid.uuid4()),
        "depo_id": k["depo"],
        "satirlar": [{"urun_id": bul.json()["id"], "miktar": "2"}],
        "odeme": {"nakit": "40", "kart": "0"},
    }
    r = await client.post("/api/perakende/fis", json=govde, headers=h)
    assert r.status_code == 201, r.text
    assert r.json()["satirlar"][0]["barkod"] == barkod
    assert await _stok_bakiye(client, h, urun_id) == Decimal("3")
    assert await _kasa_bakiye(client, h, k["kasa"]) == Decimal("40")


async def test_muhasebe_kaynak_tip_filtresi_perakende(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("prk")
    h = t["headers"]
    k = await _kurulum(client, t)
    r = await client.post("/api/perakende/fis", json=_govde(k, nakit="295"), headers=h)
    assert r.status_code == 201, r.text
    r = await client.post(f"/api/perakende/fis/{r.json()['id']}/iade", headers=h)
    assert r.status_code == 201, r.text

    for tip in PERAKENDE_TIPLERI:
        r = await client.get("/api/muhasebe/fisler", params={"kaynak_tip": tip}, headers=h)
        assert r.status_code == 200, r.text
        assert r.json() and all(f["kaynak_tip"] == tip for f in r.json())
