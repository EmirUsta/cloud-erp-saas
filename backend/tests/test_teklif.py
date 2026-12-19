from __future__ import annotations

import asyncio
import base64
import json
import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from httpx import AsyncClient

from app.core.authz import YETKI_YOK
from app.core.hatalar import FIRMA_PROFILI_EKSIK_MESAJI

PROFIL = {
    "unvan": "Çağrı Ölçü Ticaret A.Ş.",
    "vkn": "1234567890",
    "vergi_dairesi": "Kadıköy",
    "adres": "Bağdat Caddesi No: 12",
    "il": "İstanbul",
    "ilce": "Kadıköy",
    "posta_kodu": "34700",
    "email": "muhasebe@cagri-olcu.example.com",
}

SATIRLAR = [
    {"aciklama": "Danışmanlık", "miktar": "3", "birim_fiyat": "100", "kdv_orani": 20, "iskonto_orani": "10"},
    {"aciklama": "Malzeme", "miktar": "2", "birim_fiyat": "50.5", "kdv_orani": 10},
    {"aciklama": "İhracat hizmeti", "miktar": "1", "birim_fiyat": "200", "kdv_orani": 0},
]


async def _eposta_dogrula(email: str) -> None:
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core.config import get_settings

    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                text("UPDATE users SET email_verified_at = now() WHERE email = :e"), {"e": email.lower()}
            )
    finally:
        await engine.dispose()


def _email(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"


async def _cari(client: AsyncClient, t: dict, email: str | None = None) -> str:
    r = await client.post(
        "/api/cari",
        json={"unvan": "Çağrı Müşteri Ltd.", "vergi_no": None, "tip": "musteri", "email": email},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _firma(client: AsyncClient, t: dict) -> None:
    r = await client.put("/api/efatura/firma-profili", json=PROFIL, headers=t["headers"])
    assert r.status_code == 200, r.text


async def _teklif(client: AsyncClient, headers: dict, cari_id: str, **kw) -> dict:
    govde = {"cari_id": cari_id, "satirlar": SATIRLAR, **kw}
    r = await client.post("/api/teklif", json=govde, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


async def _akis(client: AsyncClient, headers: dict, teklif_id: str, *adimlar: str) -> None:
    for adim in adimlar:
        r = await client.post(f"/api/teklif/{teklif_id}/{adim}", headers=headers)
        assert r.status_code == 200, f"{adim}: {r.text}"


async def _davet_kullanici(client: AsyncClient, tenant: dict, rol: str) -> dict:
    email = _email(rol.replace("_", "-"))
    r = await client.post(
        "/api/kullanicilar/davet", json={"email": email, "rol": rol}, headers=tenant["headers"]
    )
    assert r.status_code == 201, r.text
    parola = "supersecret1"
    kabul = await client.post(
        "/api/auth/davet-kabul", json={"kod": r.json()["kod"], "ad": "Davetli", "parola": parola}
    )
    assert kabul.status_code == 201, kabul.text
    await _eposta_dogrula(email)
    login = await client.post(
        "/api/auth/login",
        json={"tenant_slug": tenant["slug"], "email": email, "password": parola},
    )
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


async def test_taslak_gonder_kabul_faturala_uctan_uca(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _firma(client, t)
    cari = await _cari(client, t)
    teklif = await _teklif(client, t["headers"], cari)
    assert teklif["durum"] == "taslak" and teklif["no"].startswith("TKL") and len(teklif["no"]) == 16

    await _akis(client, t["headers"], teklif["id"], "gonder", "kabul")
    r = await client.post(f"/api/teklif/{teklif['id']}/faturala", headers=t["headers"])
    assert r.status_code == 200, r.text
    faturalanan = r.json()
    assert faturalanan["durum"] == "faturalandi" and faturalanan["fatura_id"] is not None

    fatura = (await client.get(f"/api/fatura/{faturalanan['fatura_id']}", headers=t["headers"])).json()
    assert fatura["durum"] == "taslak" and fatura["tip"] == "satis"
    assert fatura["cari_id"] == cari
    assert len(fatura["satirlar"]) == len(teklif["satirlar"]) == 3
    for ts, fs in zip(teklif["satirlar"], fatura["satirlar"], strict=True):
        assert fs["aciklama"] == ts["aciklama"]
        assert Decimal(fs["miktar"]) == Decimal(ts["miktar"])
        assert Decimal(fs["birim_fiyat"]) == Decimal(ts["birim_fiyat"])
        assert fs["kdv_orani"] == ts["kdv_orani"]
        assert Decimal(fs["brut_tutar"]) == Decimal(ts["brut_tutar"])
        assert Decimal(fs["iskonto_hesap"]) == Decimal(ts["iskonto_tutar"])
        assert Decimal(fs["matrah"]) == Decimal(ts["matrah"])
        assert Decimal(fs["kdv_tutar"]) == Decimal(ts["kdv_tutar"])
        assert Decimal(fs["toplam"]) == Decimal(ts["toplam"])
    assert Decimal(fatura["matrah"]) == Decimal(teklif["ara_toplam"]) - Decimal(teklif["iskonto_toplam"])
    assert Decimal(fatura["kdv_toplam"]) == Decimal(teklif["kdv_toplam"])
    assert Decimal(fatura["genel_toplam"]) == Decimal(teklif["genel_toplam"])


async def test_ikinci_faturala_409(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _firma(client, t)
    teklif = await _teklif(client, t["headers"], await _cari(client, t))
    await _akis(client, t["headers"], teklif["id"], "gonder", "kabul", "faturala")
    r = await client.post(f"/api/teklif/{teklif['id']}/faturala", headers=t["headers"])
    assert r.status_code == 409, r.text


async def test_eszamanli_faturala_tek_fatura(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _firma(client, t)
    cari = await _cari(client, t)
    teklif = await _teklif(client, t["headers"], cari)
    await _akis(client, t["headers"], teklif["id"], "gonder", "kabul")

    yanitlar = await asyncio.gather(
        *(client.post(f"/api/teklif/{teklif['id']}/faturala", headers=t["headers"]) for _ in range(2))
    )
    assert sorted(y.status_code for y in yanitlar) == [200, 409]

    faturalar = (await client.get(f"/api/fatura?cari_id={cari}", headers=t["headers"])).json()
    assert len(faturalar) == 1
    teklif_son = (await client.get(f"/api/teklif/{teklif['id']}", headers=t["headers"])).json()
    assert teklif_son["fatura_id"] == faturalar[0]["id"]


async def test_gecerlilik_suresi_dolmus_kabul_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    bugun = date.today()
    teklif = await _teklif(
        client,
        t["headers"],
        cari,
        tarih=(bugun - timedelta(days=10)).isoformat(),
        gecerlilik_tarihi=(bugun - timedelta(days=5)).isoformat(),
    )
    await _akis(client, t["headers"], teklif["id"], "gonder")
    r = await client.post(f"/api/teklif/{teklif['id']}/kabul", headers=t["headers"])
    assert r.status_code == 422
    assert r.json()["detail"] == "Teklifin geçerlilik süresi dolmuş"


async def test_gecersiz_durum_gecisleri_409(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    cari = await _cari(client, t)
    teklif = await _teklif(client, t["headers"], cari)
    tid = teklif["id"]
    assert (await client.post(f"/api/teklif/{tid}/kabul", headers=t["headers"])).status_code == 409
    assert (await client.post(f"/api/teklif/{tid}/faturala", headers=t["headers"])).status_code == 409
    await _akis(client, t["headers"], tid, "gonder")
    assert (await client.post(f"/api/teklif/{tid}/gonder", headers=t["headers"])).status_code == 409
    assert (await client.patch(f"/api/teklif/{tid}", json={"notlar": "x"}, headers=t["headers"])).status_code == 409
    await _akis(client, t["headers"], tid, "ret")
    assert (await client.post(f"/api/teklif/{tid}/kabul", headers=t["headers"])).status_code == 409


async def test_taslak_patch_toplamlari_gunceller(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    teklif = await _teklif(client, t["headers"], await _cari(client, t))
    yeni = [{"aciklama": "Tek kalem", "miktar": "1", "birim_fiyat": "1000", "kdv_orani": 20}]
    r = await client.patch(f"/api/teklif/{teklif['id']}", json={"satirlar": yeni}, headers=t["headers"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(body["satirlar"]) == 1
    assert Decimal(body["genel_toplam"]) == Decimal("1200.0000")
    assert Decimal(body["kdv_toplam"]) == Decimal("200.0000")


async def test_tenant_izolasyonu_404(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("ta")
    b = await make_tenant("tb")
    await _firma(client, a)
    teklif = await _teklif(client, a["headers"], await _cari(client, a))
    tid = teklif["id"]
    assert (await client.get(f"/api/teklif/{tid}", headers=b["headers"])).status_code == 404
    assert (await client.get(f"/api/teklif/{tid}/pdf", headers=b["headers"])).status_code == 404
    assert (await client.post(f"/api/teklif/{tid}/gonder", headers=b["headers"])).status_code == 404
    assert (await client.post(f"/api/teklif/{tid}/faturala", headers=b["headers"])).status_code == 404
    liste = (await client.get("/api/teklif", headers=b["headers"])).json()
    assert all(x["id"] != tid for x in liste)


async def test_satis_olusturur_salt_okunur_403(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("rol")
    cari = await _cari(client, t)
    satis = await _davet_kullanici(client, t, "satis")
    salt = await _davet_kullanici(client, t, "salt_okunur")

    r = await client.post("/api/teklif", json={"cari_id": cari, "satirlar": SATIRLAR}, headers=satis)
    assert r.status_code == 201, r.text

    r = await client.post("/api/teklif", json={"cari_id": cari, "satirlar": SATIRLAR}, headers=salt)
    assert r.status_code == 403
    assert r.json()["detail"] == YETKI_YOK
    assert (await client.get("/api/teklif", headers=salt)).status_code == 200


async def test_pdf_turkce_icerik(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _firma(client, t)
    teklif = await _teklif(client, t["headers"], await _cari(client, t), notlar="Ödeme peşin, şartlar geçerli")
    r = await client.get(f"/api/teklif/{teklif['id']}/pdf", headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF")
    assert len(r.content) > 1000


async def test_pdf_firma_profili_yoksa_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    teklif = await _teklif(client, t["headers"], await _cari(client, t))
    r = await client.get(f"/api/teklif/{teklif['id']}/pdf", headers=t["headers"])
    assert r.status_code == 422
    assert r.json()["detail"] == FIRMA_PROFILI_EKSIK_MESAJI


async def _eposta_isleri(tenant_id: str) -> list[dict]:
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core.config import get_settings

    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    try:
        async with engine.begin() as conn:
            satirlar = await conn.execute(
                text("SELECT veri FROM isler WHERE tenant_id = :t AND tip = 'eposta_gonder' ORDER BY olusturma"),
                {"t": uuid.UUID(tenant_id)},
            )
            return [dict(s.veri) if isinstance(s.veri, dict) else json.loads(s.veri) for s in satirlar]
    finally:
        await engine.dispose()


async def test_gonder_eposta_kuyruga_pdf_ekiyle_alir(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _firma(client, t)
    cari = await _cari(client, t, email="musteri@cagri-musteri.example.com")
    teklif = await _teklif(client, t["headers"], cari)
    r = await client.post(f"/api/teklif/{teklif['id']}/gonder", json={"eposta": True}, headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.json()["durum"] == "gonderildi"

    isler = await _eposta_isleri(teklif["tenant_id"])
    assert len(isler) == 1
    veri = isler[0]
    assert veri["alici"] == "musteri@cagri-musteri.example.com"
    assert veri["konu"] == f"{PROFIL['unvan']} - Teklif {teklif['no']}"
    ek = veri["ekler"][0]
    assert ek["ad"] == f"Teklif-{teklif['no']}.pdf" and ek["mime"] == "application/pdf"
    assert base64.b64decode(ek["icerik_b64"]).startswith(b"%PDF")


async def test_gonder_alici_verilirse_o_adrese_gider(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _firma(client, t)
    teklif = await _teklif(client, t["headers"], await _cari(client, t))
    govde = {"eposta": True, "alici": "muhasebe@alici.example.com", "mesaj": "Merhaba, teklifimiz ekte."}
    r = await client.post(f"/api/teklif/{teklif['id']}/gonder", json=govde, headers=t["headers"])
    assert r.status_code == 200, r.text

    veri = (await _eposta_isleri(teklif["tenant_id"]))[0]
    assert veri["alici"] == "muhasebe@alici.example.com"
    assert veri["metin"] == "Merhaba, teklifimiz ekte."


async def test_gonder_alici_ve_cari_eposta_yoksa_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _firma(client, t)
    teklif = await _teklif(client, t["headers"], await _cari(client, t))
    r = await client.post(f"/api/teklif/{teklif['id']}/gonder", json={"eposta": True}, headers=t["headers"])
    assert r.status_code == 422
    assert r.json()["detail"] == "Carinin e-posta adresi yok"
    durum = (await client.get(f"/api/teklif/{teklif['id']}", headers=t["headers"])).json()["durum"]
    assert durum == "taslak"
    assert await _eposta_isleri(teklif["tenant_id"]) == []


async def test_gonder_govdesiz_eposta_kuyruğa_almaz(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _firma(client, t)
    teklif = await _teklif(client, t["headers"], await _cari(client, t, email="musteri@example.com"))
    r = await client.post(f"/api/teklif/{teklif['id']}/gonder", headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.json()["durum"] == "gonderildi"
    assert await _eposta_isleri(teklif["tenant_id"]) == []


async def _urun(client: AsyncClient, t: dict, kod: str, ad: str, tip: str = "stoklu", kdv: int = 20) -> str:
    r = await client.post(
        "/api/stok",
        json={
            "kod": kod,
            "ad": ad,
            "birim": "metre",
            "kdv_orani": kdv,
            "alis_fiyati": "20",
            "satis_fiyati": "24.50",
            "tip": tip,
        },
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _stok_girisi(client: AsyncClient, t: dict, urun: str, miktar: str) -> None:
    r = await client.post("/api/stok/duzeltme", json={"urun_id": urun, "miktar": miktar}, headers=t["headers"])
    assert r.status_code == 201, r.text


async def _bakiye(client: AsyncClient, t: dict, urun: str) -> Decimal:
    r = await client.get(f"/api/stok/{urun}/bakiye", headers=t["headers"])
    assert r.status_code == 200, r.text
    return Decimal(str(r.json()["bakiye"]))


async def test_urun_id_satiri_faturada_ve_onayda_stok_dusurur(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("tkl-stok")
    await _firma(client, t)
    cari = await _cari(client, t)
    kablo = await _urun(client, t, "KBL1", "Kablo")
    await _stok_girisi(client, t, kablo, "100")
    r = await client.post(
        "/api/teklif",
        json={
            "cari_id": cari,
            "satirlar": [{"urun_id": kablo, "miktar": "10", "birim_fiyat": "24.50"}],
        },
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    teklif = r.json()
    satir = teklif["satirlar"][0]
    assert satir["urun_id"] == kablo
    assert satir["aciklama"] == "Kablo"
    assert satir["kdv_orani"] == 20

    await _akis(client, t["headers"], teklif["id"], "gonder", "kabul", "faturala")
    fatura_id = (await client.get(f"/api/teklif/{teklif['id']}", headers=t["headers"])).json()["fatura_id"]
    fatura = (await client.get(f"/api/fatura/{fatura_id}", headers=t["headers"])).json()
    assert fatura["satirlar"][0]["urun_id"] == kablo

    assert await _bakiye(client, t, kablo) == Decimal("100")
    r = await client.post(f"/api/fatura/{fatura_id}/onayla", headers=t["headers"])
    assert r.status_code == 200, r.text
    assert await _bakiye(client, t, kablo) == Decimal("90")


async def test_urun_id_stok_yetersizse_fatura_onayi_409(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("tkl-yetersiz")
    await _firma(client, t)
    cari = await _cari(client, t)
    kablo = await _urun(client, t, "KBL2", "Kablo")
    await _stok_girisi(client, t, kablo, "5")
    teklif = (
        await client.post(
            "/api/teklif",
            json={"cari_id": cari, "satirlar": [{"urun_id": kablo, "miktar": "10", "birim_fiyat": "24.50"}]},
            headers=t["headers"],
        )
    ).json()
    await _akis(client, t["headers"], teklif["id"], "gonder", "kabul", "faturala")
    fatura_id = (await client.get(f"/api/teklif/{teklif['id']}", headers=t["headers"])).json()["fatura_id"]

    r = await client.post(f"/api/fatura/{fatura_id}/onayla", headers=t["headers"])
    assert r.status_code == 409, r.text
    assert await _bakiye(client, t, kablo) == Decimal("5")


async def test_hizmet_urunu_teklifte_stok_dusurmez(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("tkl-hizmet")
    await _firma(client, t)
    cari = await _cari(client, t)
    danismanlik = await _urun(client, t, "HZM1", "Danışmanlık", tip="hizmet", kdv=20)
    teklif = (
        await client.post(
            "/api/teklif",
            json={"cari_id": cari, "satirlar": [{"urun_id": danismanlik, "miktar": "2", "birim_fiyat": "100"}]},
            headers=t["headers"],
        )
    ).json()
    await _akis(client, t["headers"], teklif["id"], "gonder", "kabul", "faturala")
    fatura_id = (await client.get(f"/api/teklif/{teklif['id']}", headers=t["headers"])).json()["fatura_id"]

    r = await client.post(f"/api/fatura/{fatura_id}/onayla", headers=t["headers"])
    assert r.status_code == 200, r.text
    assert await _bakiye(client, t, danismanlik) == Decimal("0")


async def test_baska_tenant_urunu_teklifte_422(client: AsyncClient, make_tenant) -> None:
    a = await make_tenant("tkl-a")
    b = await make_tenant("tkl-b")
    await _firma(client, a)
    cari = await _cari(client, a)
    yabanci = await _urun(client, b, "YBC1", "Yabancı Ürün")
    r = await client.post(
        "/api/teklif",
        json={"cari_id": cari, "satirlar": [{"urun_id": yabanci, "miktar": "1", "birim_fiyat": "10", "kdv_orani": 20}]},
        headers=a["headers"],
    )
    assert r.status_code == 422, r.text
    assert r.json()["detail"] == "Ürün bulunamadı"


async def test_urun_yok_ve_kdv_yok_422(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("tkl-kdv")
    cari = await _cari(client, t)
    r = await client.post(
        "/api/teklif",
        json={"cari_id": cari, "satirlar": [{"miktar": "1", "birim_fiyat": "10"}]},
        headers=t["headers"],
    )
    assert r.status_code == 422, r.text


async def test_aciklama_bos_urun_adi_kdv_urunden(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("tkl-varsayilan")
    cari = await _cari(client, t)
    kablo = await _urun(client, t, "KBL3", "Kablo", kdv=10)
    r = await client.post(
        "/api/teklif",
        json={"cari_id": cari, "satirlar": [{"urun_id": kablo, "aciklama": "  ", "miktar": "1", "birim_fiyat": "10"}]},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    satir = r.json()["satirlar"][0]
    assert satir["aciklama"] == "Kablo"
    assert satir["kdv_orani"] == 10
