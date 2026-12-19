from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import jwt
import pytest
from httpx import AsyncClient
from sqlalchemy import select, text

from app.core.config import get_settings
from app.core.db import get_sessionmaker, set_tenant
from app.modules.banka.models import EkstreIcerik, EkstreSatir
from app.modules.hatirlatma import saat

ISTANBUL = ZoneInfo("Europe/Istanbul")
BUGUN = date(2026, 10, 9)
LISTE = "/api/hatirlatmalar"


class Saat:
    def __init__(self, gun: date) -> None:
        self.gun = gun


@pytest.fixture
def saat_ayari(monkeypatch: pytest.MonkeyPatch) -> Saat:
    s = Saat(BUGUN)
    monkeypatch.setattr(saat, "bugun", lambda: s.gun)
    return s


def _h(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _tenant_id(t: dict) -> str:
    return jwt.decode(t["tokens"]["access_token"], get_settings().jwt_secret, algorithms=["HS256"])["tenant_id"]


async def _cari(client: AsyncClient, t: dict, unvan: str, tip: str = "musteri") -> str:
    r = await client.post("/api/cari", json={"unvan": unvan, "tip": tip}, headers=t["headers"])
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _hesap(client: AsyncClient, t: dict, ad: str = "Ana Kasa", tip: str = "kasa") -> str:
    r = await client.post("/api/kasa/hesaplar", json={"ad": ad, "tip": tip}, headers=t["headers"])
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _urun(client: AsyncClient, t: dict) -> None:
    r = await client.post(
        "/api/stok",
        json={"kod": "P1", "ad": "Ürün", "birim": "adet", "kdv_orani": 20, "alis_fiyati": "5", "satis_fiyati": "10"},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text


async def _fatura(
    client: AsyncClient,
    t: dict,
    cari: str,
    tip: str = "satis",
    tarih: date = BUGUN - timedelta(days=10),
    vade: date | None = None,
    onayla: bool = True,
    miktar: str = "3",
) -> dict:
    body: dict = {
        "tip": tip,
        "cari_id": cari,
        "tarih": tarih.isoformat(),
        "satirlar": [{"miktar": miktar, "birim_fiyat": "100", "kdv_orani": 20}],
    }
    if vade is not None:
        body["vade_tarihi"] = vade.isoformat()
    r = await client.post("/api/fatura", json=body, headers=t["headers"])
    assert r.status_code == 201, r.text
    fatura = r.json()
    if onayla:
        r = await client.post(f"/api/fatura/{fatura['id']}/onayla", headers=t["headers"])
        assert r.status_code == 200, r.text
        fatura = r.json()
    return fatura


async def _liste(client: AsyncClient, t: dict, gun: int = 7) -> dict:
    r = await client.get(LISTE, params={"gun": gun}, headers=t["headers"])
    assert r.status_code == 200, r.text
    return r.json()


def _turler(liste: dict, tur: str) -> list[dict]:
    return [o for o in liste["ogeler"] if o["tur"] == tur]


async def _ayarla(tenant_id: str, fn) -> None:
    async with get_sessionmaker()() as session:
        async with session.begin():
            await set_tenant(session, uuid.UUID(tenant_id))
            await fn(session)


async def _kullanici(client: AsyncClient, t: dict, rol: str) -> dict:
    email = f"{rol}-{uuid.uuid4().hex[:8]}@example.com"
    r = await client.post("/api/kullanicilar/davet", json={"email": email, "rol": rol}, headers=t["headers"])
    assert r.status_code == 201, r.text
    kod = r.json()["kod"]
    r = await client.post("/api/auth/davet-kabul", json={"kod": kod, "ad": "Davetli", "parola": "supersecret1"})
    assert r.status_code == 201, r.text
    dogrula = await client.post("/api/dev/eposta-dogrula", json={"email": email})
    assert dogrula.status_code == 204, dogrula.text
    login = await client.post(
        "/api/auth/login",
        json={"tenant_slug": t["slug"], "email": email, "password": "supersecret1"},
    )
    assert login.status_code == 200, login.text
    return {"headers": _h(login.json()["access_token"])}


async def test_alacak_vadesi_gecmis_yuksek_onem(client: AsyncClient, make_tenant, saat_ayari: Saat) -> None:
    t = await make_tenant("hat-alacak")
    cari = await _cari(client, t, "Gecikmeli Müşteri A.Ş.")
    fatura = await _fatura(client, t, cari, vade=BUGUN - timedelta(days=3))

    liste = await _liste(client, t)
    alacaklar = _turler(liste, "alacak_vade")
    assert len(alacaklar) == 1
    oge = alacaklar[0]
    assert oge["onem"] == "yuksek"
    assert "Gecikmeli Müşteri A.Ş." in oge["baslik"]
    assert oge["tarih"] == (BUGUN - timedelta(days=3)).isoformat()
    assert oge["baglanti"] == f"/fatura/{fatura['id']}"
    assert Decimal(oge["tutar"]) == Decimal(fatura["genel_toplam"])
    assert oge["anahtar"] == f"alacak_vade:{fatura['id']}"


async def test_alacak_vadesi_yaklasan_orta_onem_ve_pencere(client: AsyncClient, make_tenant, saat_ayari: Saat) -> None:
    t = await make_tenant("hat-yaklasan")
    cari = await _cari(client, t, "Yaklaşan Müşteri")
    await _fatura(client, t, cari, vade=BUGUN + timedelta(days=5))

    yakin = _turler(await _liste(client, t, gun=7), "alacak_vade")
    assert [o["onem"] for o in yakin] == ["orta"]
    uzak = _turler(await _liste(client, t, gun=2), "alacak_vade")
    assert uzak == []


async def test_borc_vadesi_gecmis(client: AsyncClient, make_tenant, saat_ayari: Saat) -> None:
    t = await make_tenant("hat-borc")
    tedarikci = await _cari(client, t, "Tedarikçi Ltd.", tip="tedarikci")
    await _fatura(client, t, tedarikci, tip="alis", vade=BUGUN - timedelta(days=2))

    borclar = _turler(await _liste(client, t), "borc_vade")
    assert len(borclar) == 1
    assert borclar[0]["onem"] == "yuksek"
    assert "Tedarikçi Ltd." in borclar[0]["baslik"]


async def test_odenen_fatura_fifo_ile_acik_sayilmaz(client: AsyncClient, make_tenant, saat_ayari: Saat) -> None:
    t = await make_tenant("hat-fifo")
    cari = await _cari(client, t, "FIFO Müşteri")
    hesap = await _hesap(client, t)
    eski = await _fatura(client, t, cari, tarih=BUGUN - timedelta(days=30), vade=BUGUN - timedelta(days=20))
    yeni = await _fatura(client, t, cari, tarih=BUGUN - timedelta(days=5), vade=BUGUN + timedelta(days=2))
    odeme = Decimal(eski["genel_toplam"])
    r = await client.post(
        "/api/kasa/tahsilat",
        json={"hesap_id": hesap, "cari_id": cari, "tutar": str(odeme)},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text

    alacaklar = _turler(await _liste(client, t), "alacak_vade")
    anahtarlar = [o["anahtar"] for o in alacaklar]
    assert anahtarlar == [f"alacak_vade:{yeni['id']}"]
    assert alacaklar[0]["onem"] == "orta"
    assert Decimal(alacaklar[0]["tutar"]) == Decimal(yeni["genel_toplam"])


async def test_cek_vadesi_gecmis(client: AsyncClient, make_tenant, saat_ayari: Saat) -> None:
    t = await make_tenant("hat-cek")
    cari = await _cari(client, t, "Çekli Müşteri")
    body = {
        "tur": "alinan_cek",
        "no": "CEK-1",
        "banka_adi": "Akbank",
        "vade": (BUGUN - timedelta(days=1)).isoformat(),
        "tutar": "750",
        "cari_id": cari,
    }
    r = await client.post("/api/cek", json=body, headers=t["headers"])
    assert r.status_code == 201, r.text
    cek_id = r.json()["id"]

    cekler = _turler(await _liste(client, t), "cek_vade")
    assert len(cekler) == 1
    assert cekler[0]["onem"] == "yuksek"
    assert cekler[0]["baglanti"] == f"/cek/{cek_id}"
    assert Decimal(cekler[0]["tutar"]) == Decimal("750")


async def test_taslak_eski_fatura(client: AsyncClient, make_tenant, saat_ayari: Saat) -> None:
    t = await make_tenant("hat-taslak")
    cari = await _cari(client, t, "Taslak Müşteri")
    eski = await _fatura(client, t, cari, tarih=BUGUN - timedelta(days=10), onayla=False)
    await _fatura(client, t, cari, tarih=BUGUN - timedelta(days=2), onayla=False)

    taslaklar = _turler(await _liste(client, t), "taslak_fatura")
    assert [o["anahtar"] for o in taslaklar] == [f"taslak_fatura:{eski['id']}"]
    assert taslaklar[0]["onem"] == "orta"


async def test_muhasebe_bekleyen_fatura(client: AsyncClient, make_tenant, saat_ayari: Saat) -> None:
    t = await make_tenant("hat-muh")
    cari = await _cari(client, t, "Muhasebesiz Müşteri")
    await _fatura(client, t, cari, tarih=BUGUN - timedelta(days=1))
    assert _turler(await _liste(client, t), "muhasebe_bekleyen") == []

    r = await client.post("/api/muhasebe/baslat", headers=t["headers"])
    assert r.status_code == 200, r.text
    bekleyen = _turler(await _liste(client, t), "muhasebe_bekleyen")
    assert len(bekleyen) == 1
    assert bekleyen[0]["baglanti"] == "/muhasebe"


async def test_banka_ekstre_bekleyen(client: AsyncClient, make_tenant, saat_ayari: Saat) -> None:
    t = await make_tenant("hat-banka")
    hesap = await _hesap(client, t, ad="Vadesiz", tip="banka")
    tenant_id = _tenant_id(t)

    async def ekle(session):
        icerik = EkstreIcerik(
            tenant_id=uuid.UUID(tenant_id),
            hesap_id=uuid.UUID(hesap),
            dosya_adi="ekstre.csv",
            dosya_hash=uuid.uuid4().hex + uuid.uuid4().hex[:32],
            satir_sayisi=2,
        )
        session.add(icerik)
        await session.flush()
        for i in range(2):
            session.add(
                EkstreSatir(
                    tenant_id=uuid.UUID(tenant_id),
                    icerik_id=icerik.id,
                    hesap_id=uuid.UUID(hesap),
                    tarih=BUGUN - timedelta(days=1 + i),
                    aciklama=f"Havale {i}",
                    tutar=Decimal("100"),
                    durum="bekliyor",
                    dedupe_key=uuid.uuid4().hex,
                )
            )

    await _ayarla(tenant_id, ekle)
    bankalar = _turler(await _liste(client, t), "banka_ekstre")
    assert len(bankalar) == 1
    assert bankalar[0]["baslik"].startswith("2 banka ekstre satırı")
    assert bankalar[0]["tarih"] == (BUGUN - timedelta(days=2)).isoformat()


async def test_kurulum_eksik_adimlar(client: AsyncClient, make_tenant, saat_ayari: Saat) -> None:
    t = await make_tenant("hat-kurulum")
    kurulum = _turler(await _liste(client, t), "kurulum_eksik")
    assert len(kurulum) == 1
    assert kurulum[0]["onem"] == "bilgi"
    assert kurulum[0]["baglanti"] == "/kurulum"
    assert "ilk cari" in kurulum[0]["aciklama"]


async def test_kdv_beyan_son_gunu_pencerede(client: AsyncClient, make_tenant, saat_ayari: Saat) -> None:
    t = await make_tenant("hat-kdv")
    saat_ayari.gun = date(2026, 10, 25)
    kdv = _turler(await _liste(client, t, gun=7), "kdv_beyan")
    assert len(kdv) == 1
    assert kdv[0]["tarih"] == "2026-10-28"
    assert kdv[0]["onem"] == "yuksek"
    assert kdv[0]["anahtar"] == "kdv_beyan:2026-10"

    saat_ayari.gun = date(2026, 10, 20)
    assert _turler(await _liste(client, t, gun=7), "kdv_beyan") == []


async def test_deneme_bitisi(client: AsyncClient, make_tenant, saat_ayari: Saat) -> None:
    t = await make_tenant("hat-deneme")
    r = await client.get("/api/abonelik", headers=t["headers"])
    assert r.status_code == 200, r.text
    bitis = datetime.combine(BUGUN + timedelta(days=2), datetime.min.time(), tzinfo=ISTANBUL)

    async def ayarla(session):
        await session.execute(
            text("UPDATE abonelikler SET durum = 'deneme', deneme_bitis = :b"), {"b": bitis}
        )

    await _ayarla(_tenant_id(t), ayarla)
    deneme = _turler(await _liste(client, t), "deneme_bitis")
    assert len(deneme) == 1
    assert deneme[0]["onem"] == "yuksek"
    assert deneme[0]["tarih"] == (BUGUN + timedelta(days=2)).isoformat()


async def test_siralama_onem_once(client: AsyncClient, make_tenant, saat_ayari: Saat) -> None:
    t = await make_tenant("hat-sira")
    cari = await _cari(client, t, "Sıra Müşteri")
    await _fatura(client, t, cari, vade=BUGUN + timedelta(days=4))
    await _fatura(client, t, cari, vade=BUGUN - timedelta(days=4), tarih=BUGUN - timedelta(days=20))
    oneler = [o["onem"] for o in (await _liste(client, t))["ogeler"]]
    rank = {"yuksek": 0, "orta": 1, "bilgi": 2}
    assert oneler == sorted(oneler, key=lambda x: rank[x])


async def test_ertele_ve_suresi_dolunca_geri_gelir(client: AsyncClient, make_tenant, saat_ayari: Saat) -> None:
    t = await make_tenant("hat-ertele")
    cari = await _cari(client, t, "Erteleme Müşteri")
    fatura = await _fatura(client, t, cari, vade=BUGUN - timedelta(days=1))
    anahtar = f"alacak_vade:{fatura['id']}"

    r = await client.post(f"{LISTE}/ertele", json={"anahtar": anahtar, "gun": 3}, headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.json()["ertele_bitis"] == (BUGUN + timedelta(days=3)).isoformat()
    assert _turler(await _liste(client, t), "alacak_vade") == []

    saat_ayari.gun = BUGUN + timedelta(days=2)
    assert _turler(await _liste(client, t), "alacak_vade") == []

    saat_ayari.gun = BUGUN + timedelta(days=3)
    assert len(_turler(await _liste(client, t), "alacak_vade")) == 1


async def test_gizle_ve_geri_al(client: AsyncClient, make_tenant, saat_ayari: Saat) -> None:
    t = await make_tenant("hat-gizle")
    cari = await _cari(client, t, "Gizleme Müşteri")
    fatura = await _fatura(client, t, cari, vade=BUGUN - timedelta(days=1))
    anahtar = f"alacak_vade:{fatura['id']}"

    r = await client.post(f"{LISTE}/gizle", json={"anahtar": anahtar}, headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.json()["gizle"] is True
    saat_ayari.gun = BUGUN + timedelta(days=365)
    assert _turler(await _liste(client, t, gun=7), "alacak_vade") == []

    r = await client.delete(f"{LISTE}/tercih/{anahtar}", headers=t["headers"])
    assert r.status_code == 204, r.text
    assert len(_turler(await _liste(client, t), "alacak_vade")) == 1


async def test_tercih_kullaniciya_ozel(client: AsyncClient, make_tenant, saat_ayari: Saat) -> None:
    t = await make_tenant("hat-kullanici")
    diger = await _kullanici(client, t, "muhasebe")
    cari = await _cari(client, t, "Kullanıcı Müşteri")
    fatura = await _fatura(client, t, cari, vade=BUGUN - timedelta(days=1))
    anahtar = f"alacak_vade:{fatura['id']}"

    r = await client.post(f"{LISTE}/gizle", json={"anahtar": anahtar}, headers=t["headers"])
    assert r.status_code == 200, r.text
    assert _turler(await _liste(client, t), "alacak_vade") == []

    diger_liste = await client.get(LISTE, params={"gun": 7}, headers=diger["headers"])
    assert diger_liste.status_code == 200, diger_liste.text
    assert [o["anahtar"] for o in _turler(diger_liste.json(), "alacak_vade")] == [anahtar]


async def test_salt_okunur_gorur(client: AsyncClient, make_tenant, saat_ayari: Saat) -> None:
    t = await make_tenant("hat-salt")
    cari = await _cari(client, t, "Salt Müşteri")
    await _fatura(client, t, cari, vade=BUGUN - timedelta(days=1))
    okuyucu = await _kullanici(client, t, "salt_okunur")

    r = await client.get(LISTE, params={"gun": 7}, headers=okuyucu["headers"])
    assert r.status_code == 200, r.text
    assert len(_turler(r.json(), "alacak_vade")) == 1


async def test_gun_siniri(client: AsyncClient, make_tenant, saat_ayari: Saat) -> None:
    t = await make_tenant("hat-gun")
    assert (await client.get(LISTE, params={"gun": 91}, headers=t["headers"])).status_code == 422
    assert (await client.get(LISTE, params={"gun": -1}, headers=t["headers"])).status_code == 422
    r = await client.post(f"{LISTE}/ertele", json={"anahtar": "x", "gun": 0}, headers=t["headers"])
    assert r.status_code == 422


async def test_rls_tercihler_kiracilar_arasi_gorunmez(client: AsyncClient, make_tenant, saat_ayari: Saat) -> None:
    a = await make_tenant("hat-rls-a")
    b = await make_tenant("hat-rls-b")
    cari = await _cari(client, a, "RLS Müşteri")
    fatura = await _fatura(client, a, cari, vade=BUGUN - timedelta(days=1))
    anahtar = f"alacak_vade:{fatura['id']}"
    r = await client.post(f"{LISTE}/gizle", json={"anahtar": anahtar}, headers=a["headers"])
    assert r.status_code == 200, r.text

    async def b_tarafi(session):
        sayi = await session.scalar(select(text("count(*)")).select_from(text("hatirlatma_tercihleri")))
        assert sayi == 0

    await _ayarla(_tenant_id(b), b_tarafi)

    async def a_tarafi(session):
        sayi = await session.scalar(select(text("count(*)")).select_from(text("hatirlatma_tercihleri")))
        assert sayi == 1

    await _ayarla(_tenant_id(a), a_tarafi)
