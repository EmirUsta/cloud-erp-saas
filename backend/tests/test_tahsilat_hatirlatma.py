from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal
from importlib.util import find_spec
from urllib.parse import unquote

import jwt
import pytest
from httpx import AsyncClient
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.db import get_sessionmaker, set_tenant
from app.modules.hatirlatma import saat
from app.modules.hatirlatma.models import TahsilatHatirlatmasi
from app.modules.hatirlatma.tahsilat_service import telefon_wa_numarasi

BUGUN = date(2026, 10, 13)
LISTE = "/api/hatirlatma/tahsilat/vadesi-gecenler"
ONIZLEME = "/api/hatirlatma/tahsilat/onizleme"
GONDER = "/api/hatirlatma/tahsilat/gonder"
PROFIL = {
    "unvan": "Tahsilat Test AS",
    "vkn": "1234567890",
    "vergi_dairesi": "Kadikoy",
    "adres": "Cadde 1",
    "il": "Istanbul",
    "ilce": "Kadikoy",
}
IBAN = "TR330006100519786457841326"
KUYRUK_VAR = find_spec("app.core.kuyruk") is not None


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


async def _cari(
    client: AsyncClient,
    t: dict,
    unvan: str,
    telefon: str | None = None,
    email: str | None = None,
) -> str:
    body: dict = {"unvan": unvan, "tip": "musteri"}
    if telefon is not None:
        body["telefon"] = telefon
    if email is not None:
        body["email"] = email
    r = await client.post("/api/cari", json=body, headers=t["headers"])
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _hesap(client: AsyncClient, t: dict, ad: str = "Ana Kasa", tip: str = "kasa") -> str:
    r = await client.post("/api/kasa/hesaplar", json={"ad": ad, "tip": tip}, headers=t["headers"])
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _fatura(
    client: AsyncClient,
    t: dict,
    cari: str,
    tip: str = "satis",
    tarih: date = BUGUN - timedelta(days=10),
    vade: date | None = None,
) -> dict:
    body: dict = {
        "tip": tip,
        "cari_id": cari,
        "tarih": tarih.isoformat(),
        "satirlar": [{"miktar": "3", "birim_fiyat": "100", "kdv_orani": 20}],
    }
    if vade is not None:
        body["vade_tarihi"] = vade.isoformat()
    r = await client.post("/api/fatura", json=body, headers=t["headers"])
    assert r.status_code == 201, r.text
    fatura = r.json()
    r = await client.post(f"/api/fatura/{fatura['id']}/onayla", headers=t["headers"])
    assert r.status_code == 200, r.text
    return r.json()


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


async def _kayit_sayisi(tenant_id: str, cari: str) -> int:
    sonuc: list[int] = []

    async def say(session):
        sonuc.append(
            await session.scalar(
                select(func.count())
                .select_from(TahsilatHatirlatmasi)
                .where(TahsilatHatirlatmasi.cari_id == uuid.UUID(cari))
            )
        )

    await _ayarla(tenant_id, say)
    return sonuc[0]


async def _profil(client: AsyncClient, t: dict) -> None:
    r = await client.put("/api/efatura/firma-profili", json=PROFIL, headers=t["headers"])
    assert r.status_code == 200, r.text


async def _banka_iban(client: AsyncClient, t: dict) -> None:
    r = await client.post(
        "/api/kasa/hesaplar",
        json={"ad": "Vadesiz", "tip": "banka", "iban": IBAN},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text


async def _tahsilat(client: AsyncClient, t: dict, hesap: str, cari: str, tutar: Decimal) -> None:
    r = await client.post(
        "/api/kasa/tahsilat",
        json={"hesap_id": hesap, "cari_id": cari, "tutar": str(tutar)},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text


async def _vadesi(client: AsyncClient, t: dict, **params: int) -> dict:
    r = await client.get(LISTE, params=params, headers=t["headers"])
    assert r.status_code == 200, r.text
    return r.json()


def _oge(liste: dict, cari: str) -> dict | None:
    for o in liste["ogeler"]:
        if o["cari_id"] == cari:
            return o
    return None


async def _ayarla(tenant_id: str, fn) -> None:
    async with get_sessionmaker()() as session:
        async with session.begin():
            await set_tenant(session, uuid.UUID(tenant_id))
            await fn(session)


async def test_kismi_tahsilat_fifo_kalan(client: AsyncClient, make_tenant, saat_ayari: Saat) -> None:
    t = await make_tenant("tah-fifo")
    cari = await _cari(client, t, "FIFO Gecikmeli A.Ş.")
    hesap = await _hesap(client, t)
    eski = await _fatura(client, t, cari, tarih=BUGUN - timedelta(days=30), vade=BUGUN - timedelta(days=20))
    yeni = await _fatura(client, t, cari, tarih=BUGUN - timedelta(days=10), vade=BUGUN - timedelta(days=5))
    await _tahsilat(client, t, hesap, cari, Decimal("100"))

    oge = _oge(await _vadesi(client, t), cari)
    assert oge is not None
    faturalar = {f["fatura_id"]: f for f in oge["faturalar"]}
    assert Decimal(faturalar[eski["id"]]["kalan"]) == Decimal("260")
    assert Decimal(faturalar[yeni["id"]]["kalan"]) == Decimal("360")
    assert Decimal(oge["toplam_gecikmis"]) == Decimal("620")
    assert oge["en_uzun_gecikme_gun"] == 20
    assert oge["fatura_sayisi"] == 2
    assert [f["fatura_id"] for f in oge["faturalar"]] == [eski["id"], yeni["id"]]
    assert faturalar[eski["id"]]["gecikme_gun"] == 20
    assert faturalar[yeni["id"]]["gecikme_gun"] == 5


async def test_tam_odenen_eski_fatura_listede_yok(client: AsyncClient, make_tenant, saat_ayari: Saat) -> None:
    t = await make_tenant("tah-tam")
    cari = await _cari(client, t, "Tam Ödeyen Ltd.")
    hesap = await _hesap(client, t)
    eski = await _fatura(client, t, cari, tarih=BUGUN - timedelta(days=30), vade=BUGUN - timedelta(days=20))
    yeni = await _fatura(client, t, cari, tarih=BUGUN - timedelta(days=10), vade=BUGUN - timedelta(days=5))
    await _tahsilat(client, t, hesap, cari, Decimal(eski["genel_toplam"]))

    oge = _oge(await _vadesi(client, t), cari)
    assert oge is not None
    assert [f["fatura_id"] for f in oge["faturalar"]] == [yeni["id"]]
    assert Decimal(oge["toplam_gecikmis"]) == Decimal(yeni["genel_toplam"])


async def test_vadesi_gelmemis_fatura_listede_yok(client: AsyncClient, make_tenant, saat_ayari: Saat) -> None:
    t = await make_tenant("tah-gelmemis")
    cari = await _cari(client, t, "Vadesi Gelmemiş A.Ş.")
    gecmis = await _fatura(client, t, cari, tarih=BUGUN - timedelta(days=20), vade=BUGUN - timedelta(days=3))
    await _fatura(client, t, cari, tarih=BUGUN - timedelta(days=2), vade=BUGUN + timedelta(days=5))

    oge = _oge(await _vadesi(client, t), cari)
    assert oge is not None
    assert [f["fatura_id"] for f in oge["faturalar"]] == [gecmis["id"]]


async def test_vadesi_gelmemis_cari_hic_listelenmez(client: AsyncClient, make_tenant, saat_ayari: Saat) -> None:
    t = await make_tenant("tah-yeni")
    cari = await _cari(client, t, "Yeni Müşteri")
    await _fatura(client, t, cari, vade=BUGUN + timedelta(days=10))

    assert _oge(await _vadesi(client, t), cari) is None


async def test_iptal_edilmis_fatura_listede_yok(client: AsyncClient, make_tenant, saat_ayari: Saat) -> None:
    t = await make_tenant("tah-iptal")
    cari = await _cari(client, t, "İptal Müşteri")
    iptal = await _fatura(client, t, cari, vade=BUGUN - timedelta(days=4))
    r = await client.post(f"/api/fatura/{iptal['id']}/iptal", headers=t["headers"])
    assert r.status_code == 200, r.text

    assert _oge(await _vadesi(client, t), cari) is None


async def test_iptal_sonrasi_diger_faturalar_dogru_kalir(
    client: AsyncClient, make_tenant, saat_ayari: Saat
) -> None:
    t = await make_tenant("tah-iptal-fifo")
    cari = await _cari(client, t, "İptal FIFO Ltd.")
    kalan = await _fatura(client, t, cari, tarih=BUGUN - timedelta(days=30), vade=BUGUN - timedelta(days=20))
    iptal = await _fatura(client, t, cari, tarih=BUGUN - timedelta(days=10), vade=BUGUN - timedelta(days=5))
    r = await client.post(f"/api/fatura/{iptal['id']}/iptal", headers=t["headers"])
    assert r.status_code == 200, r.text

    oge = _oge(await _vadesi(client, t), cari)
    assert oge is not None
    assert [f["fatura_id"] for f in oge["faturalar"]] == [kalan["id"]]
    assert Decimal(oge["toplam_gecikmis"]) == Decimal(kalan["genel_toplam"])


async def test_sayfalama(client: AsyncClient, make_tenant, saat_ayari: Saat) -> None:
    t = await make_tenant("tah-sayfa")
    for i in range(3):
        cari = await _cari(client, t, f"Sayfa Müşteri {i}")
        await _fatura(client, t, cari, vade=BUGUN - timedelta(days=i + 1))

    ilk = await _vadesi(client, t, limit=2, offset=0)
    son = await _vadesi(client, t, limit=2, offset=2)
    assert ilk["toplam"] == 3
    assert len(ilk["ogeler"]) == 2
    assert len(son["ogeler"]) == 1
    assert ilk["ogeler"][0]["en_uzun_gecikme_gun"] == 3


async def test_onizleme_metin_ve_whatsapp_url(client: AsyncClient, make_tenant, saat_ayari: Saat) -> None:
    t = await make_tenant("tah-onizleme")
    await _profil(client, t)
    await _banka_iban(client, t)
    cari = await _cari(client, t, "Önizleme Müşteri", telefon="0532 123 45 67")
    await _fatura(client, t, cari, vade=BUGUN - timedelta(days=7))

    r = await client.get(f"{ONIZLEME}/{cari}", headers=t["headers"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert "Tahsilat Test AS" in body["konu"]
    assert "Sayın Önizleme Müşteri," in body["metin"]
    assert "Tahsilat Test AS nezdindeki 1 adet faturanızın toplam 360,00 TL" in body["metin"]
    assert IBAN in body["metin"]
    assert body["metin"].endswith("İyi çalışmalar.")
    url = body["whatsapp_url"]
    assert url.startswith("https://wa.me/905321234567?text=")
    assert unquote(url.split("?text=", 1)[1]) == body["metin"]


async def test_onizleme_telefon_yoksa_whatsapp_url_null(client: AsyncClient, make_tenant, saat_ayari: Saat) -> None:
    t = await make_tenant("tah-telsiz")
    await _profil(client, t)
    cari = await _cari(client, t, "Telefonsuz Müşteri")
    await _fatura(client, t, cari, vade=BUGUN - timedelta(days=2))

    r = await client.get(f"{ONIZLEME}/{cari}", headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.json()["whatsapp_url"] is None


async def test_onizleme_vadesi_gecmis_yoksa_422(client: AsyncClient, make_tenant, saat_ayari: Saat) -> None:
    t = await make_tenant("tah-422")
    await _profil(client, t)
    cari = await _cari(client, t, "Temiz Müşteri")
    await _fatura(client, t, cari, vade=BUGUN + timedelta(days=4))

    r = await client.get(f"{ONIZLEME}/{cari}", headers=t["headers"])
    assert r.status_code == 422, r.text


async def test_whatsapp_gonderim_kaydi_ve_24_saat_kurali(
    client: AsyncClient, make_tenant, saat_ayari: Saat
) -> None:
    t = await make_tenant("tah-wa")
    await _profil(client, t)
    cari = await _cari(client, t, "WA Müşteri", telefon="0532 123 45 67")
    await _fatura(client, t, cari, vade=BUGUN - timedelta(days=6))

    r = await client.post(f"{GONDER}/{cari}", json={"kanal": "whatsapp"}, headers=t["headers"])
    assert r.status_code == 201, r.text
    assert r.json()["kanal"] == "whatsapp"
    assert Decimal(r.json()["tutar"]) == Decimal("360")

    ikinci = await client.post(f"{GONDER}/{cari}", json={"kanal": "whatsapp"}, headers=t["headers"])
    assert ikinci.status_code == 429
    assert ikinci.json()["detail"] == "Bu cariye son 24 saatte hatırlatma gönderildi"

    assert await _kayit_sayisi(_tenant_id(t), cari) == 1


async def test_whatsapp_telefon_gecersizse_422(client: AsyncClient, make_tenant, saat_ayari: Saat) -> None:
    t = await make_tenant("tah-tel-gecersiz")
    await _profil(client, t)
    cari = await _cari(client, t, "Sabit Hat Müşteri", telefon="0212 123 45 67")
    await _fatura(client, t, cari, vade=BUGUN - timedelta(days=6))

    r = await client.post(f"{GONDER}/{cari}", json={"kanal": "whatsapp"}, headers=t["headers"])
    assert r.status_code == 422


async def test_eposta_email_yoksa_422(client: AsyncClient, make_tenant, saat_ayari: Saat) -> None:
    t = await make_tenant("tah-mail-yok")
    await _profil(client, t)
    cari = await _cari(client, t, "Mailsiz Müşteri")
    await _fatura(client, t, cari, vade=BUGUN - timedelta(days=6))

    r = await client.post(f"{GONDER}/{cari}", json={"kanal": "eposta"}, headers=t["headers"])
    assert r.status_code == 422


@pytest.mark.skipif(KUYRUK_VAR, reason="kuyruk modülü mevcut; 503 yolu geçerli değil")
async def test_eposta_kuyruk_yoksa_503_kayit_yok(client: AsyncClient, make_tenant, saat_ayari: Saat) -> None:
    t = await make_tenant("tah-503")
    await _profil(client, t)
    cari = await _cari(client, t, "Kuyruksuz Müşteri", email="kuyruksuz@example.com")
    await _fatura(client, t, cari, vade=BUGUN - timedelta(days=6))

    r = await client.post(f"{GONDER}/{cari}", json={"kanal": "eposta"}, headers=t["headers"])
    assert r.status_code == 503
    assert r.json()["detail"] == "E-posta kuyruğu hazır değil"

    assert await _kayit_sayisi(_tenant_id(t), cari) == 0


@pytest.mark.skipif(not KUYRUK_VAR, reason="kuyruk modülü yok; kuyruk yolu test edilemez")
async def test_eposta_kuyruga_alinir_ve_kayit_yazilir(
    client: AsyncClient, make_tenant, saat_ayari: Saat
) -> None:
    t = await make_tenant("tah-mail")
    await _profil(client, t)
    cari = await _cari(client, t, "Mail Müşteri", email="mail-musteri@example.com")
    await _fatura(client, t, cari, vade=BUGUN - timedelta(days=6))

    r = await client.post(f"{GONDER}/{cari}", json={"kanal": "eposta"}, headers=t["headers"])
    assert r.status_code == 201, r.text
    assert r.json()["kanal"] == "eposta"
    assert await _kayit_sayisi(_tenant_id(t), cari) == 1

    async def kuyruk_isleri(session):
        from app.core.kuyruk import ISLER

        sayi = await session.scalar(
            select(func.count())
            .select_from(ISLER)
            .where(ISLER.c.tip == "eposta_gonder", ISLER.c.veri["alici"].as_string() == "mail-musteri@example.com")
        )
        sonuc.append(sayi)

    sonuc: list[int] = []
    await _ayarla(_tenant_id(t), kuyruk_isleri)
    assert sonuc == [1]


async def test_salt_okunur_gonderemez_ama_listeleyebilir(
    client: AsyncClient, make_tenant, saat_ayari: Saat
) -> None:
    t = await make_tenant("tah-salt")
    await _profil(client, t)
    cari = await _cari(client, t, "Salt Müşteri", telefon="05321234567")
    await _fatura(client, t, cari, vade=BUGUN - timedelta(days=6))
    salt = await _kullanici(client, t, "salt_okunur")

    r = await client.post(f"{GONDER}/{cari}", json={"kanal": "whatsapp"}, headers=salt["headers"])
    assert r.status_code == 403
    r = await client.get(LISTE, headers=salt["headers"])
    assert r.status_code == 200, r.text


async def test_rls_baska_kiracinin_alacagi_gorunmez(
    client: AsyncClient, make_tenant, saat_ayari: Saat
) -> None:
    a = await make_tenant("tah-rls-a")
    b = await make_tenant("tah-rls-b")
    cari = await _cari(client, a, "A Kiracısı Müşteri")
    await _fatura(client, a, cari, vade=BUGUN - timedelta(days=6))

    liste_b = await _vadesi(client, b)
    assert liste_b["toplam"] == 0
    assert _oge(liste_b, cari) is None

    r = await client.get(f"{ONIZLEME}/{cari}", headers=b["headers"])
    assert r.status_code == 404


def test_telefon_wa_numarasi_normalize() -> None:
    assert telefon_wa_numarasi("0532 123 45 67") == "905321234567"
    assert telefon_wa_numarasi("+90 532 123 45 67") == "905321234567"
    assert telefon_wa_numarasi("05321234567") == "905321234567"
    assert telefon_wa_numarasi("5321234567") == "905321234567"
    assert telefon_wa_numarasi("0212 123 45 67") is None
    assert telefon_wa_numarasi("123") is None
    assert telefon_wa_numarasi("") is None
    assert telefon_wa_numarasi(None) is None
