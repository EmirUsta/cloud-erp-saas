from __future__ import annotations

from decimal import Decimal

from httpx import AsyncClient

from tests.test_muhasebe_cekirdek import _connect, _tenant_token, make_musavir


async def _kur(client: AsyncClient, make_tenant, prefix: str = "oto") -> dict:
    t = await make_tenant(prefix)
    r = await client.post("/api/muhasebe/baslat", headers=t["headers"])
    assert r.status_code == 200, r.text
    return t


async def _cari(client: AsyncClient, t: dict) -> str:
    r = await client.post(
        "/api/cari", json={"unvan": "Acme", "vergi_no": None, "tip": "musteri"}, headers=t["headers"]
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _satir(**kw) -> dict:
    base = {"miktar": "1", "birim_fiyat": "100", "kdv_orani": 20}
    base.update(kw)
    return base


async def _fatura_olustur(
    client: AsyncClient, t: dict, cari_id: str, satirlar: list[dict], tip: str = "satis", **kw
) -> dict:
    r = await client.post(
        "/api/fatura",
        json={"tip": tip, "cari_id": cari_id, "satirlar": satirlar, **kw},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _onayla(client: AsyncClient, t: dict, fatura_id: str) -> dict:
    r = await client.post(f"/api/fatura/{fatura_id}/onayla", headers=t["headers"])
    assert r.status_code == 200, r.text
    return r.json()


async def _fatura_onayli(
    client: AsyncClient, t: dict, cari_id: str, satirlar: list[dict], tip: str = "satis", **kw
) -> dict:
    f = await _fatura_olustur(client, t, cari_id, satirlar, tip, **kw)
    return await _onayla(client, t, f["id"])


async def _fisler(client: AsyncClient, t: dict) -> list[dict]:
    r = await client.get("/api/muhasebe/fisler", params={"limit": 500}, headers=t["headers"])
    assert r.status_code == 200, r.text
    return r.json()


def _kalemler_by_kod(fis: dict) -> dict[str, tuple[Decimal, Decimal]]:
    return {k["hesap_kod"]: (Decimal(k["borc"]), Decimal(k["alacak"])) for k in fis["kalemler"]}


def _net(fisler: list[dict], kod: str) -> Decimal:
    total = Decimal("0")
    for fis in fisler:
        for k in fis["kalemler"]:
            if k["hesap_kod"] == kod:
                total += Decimal(k["borc"]) - Decimal(k["alacak"])
    return total


async def _bakiye(client: AsyncClient, t: dict, cari_id: str) -> Decimal:
    r = await client.get(f"/api/cari-hareket/bakiye/{cari_id}", headers=t["headers"])
    assert r.status_code == 200, r.text
    return Decimal(r.json()["bakiye"])


async def _kasa_hesap(client: AsyncClient, t: dict, ad: str, tip: str) -> str:
    r = await client.post("/api/kasa/hesaplar", json={"ad": ad, "tip": tip}, headers=t["headers"])
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def test_muhasebe_baslatilmamis_hicbir_fis_uretmez(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("oto-yok")
    cari_id = await _cari(client, t)
    f = await _fatura_olustur(client, t, cari_id, [_satir()])
    f = await _onayla(client, t, f["id"])
    assert f["durum"] == "onayli"
    hesap_id = await _kasa_hesap(client, t, "Kasa", "kasa")
    r = await client.post(
        "/api/kasa/tahsilat",
        json={"hesap_id": hesap_id, "cari_id": cari_id, "tutar": "50"},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    assert await _fisler(client, t) == []
    assert await _bakiye(client, t, cari_id) == Decimal("70")
    r = await client.get("/api/muhasebe/muhasebelestirilmemis", headers=t["headers"])
    assert r.status_code == 404


async def test_satis_onayi_uc_kalem_ve_cari_mutabakati(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant)
    cari_id = await _cari(client, t)
    f = await _fatura_onayli(client, t, cari_id, [_satir(miktar="3", birim_fiyat="100")])
    fisler = await _fisler(client, t)
    assert len(fisler) == 1
    fis = fisler[0]
    assert fis["kaynak_tip"] == "fatura" and fis["kaynak_id"] == f["id"]
    kalem = _kalemler_by_kod(fis)
    assert kalem == {
        "120": (Decimal("360"), Decimal("0")),
        "600": (Decimal("0"), Decimal("300")),
        "391": (Decimal("0"), Decimal("60")),
    }
    assert sum(b for b, _ in kalem.values()) == sum(a for _, a in kalem.values())
    assert _net(fisler, "120") == await _bakiye(client, t, cari_id)


async def test_kdv_sifir_fatura_iki_kalem(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant)
    cari_id = await _cari(client, t)
    await _fatura_onayli(client, t, cari_id, [_satir(kdv_orani=0, birim_fiyat="100")])
    fis = (await _fisler(client, t))[0]
    assert _kalemler_by_kod(fis) == {
        "120": (Decimal("100"), Decimal("0")),
        "600": (Decimal("0"), Decimal("100")),
    }


async def test_alis_faturasi_kalemleri(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant)
    cari_id = await _cari(client, t)
    await _fatura_onayli(client, t, cari_id, [_satir(miktar="2", birim_fiyat="50")], tip="alis")
    fis = (await _fisler(client, t))[0]
    assert _kalemler_by_kod(fis) == {
        "153": (Decimal("100"), Decimal("0")),
        "191": (Decimal("20"), Decimal("0")),
        "320": (Decimal("0"), Decimal("120")),
    }


async def test_iptal_ters_fis_ve_net_sifir(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant)
    cari_id = await _cari(client, t)
    f = await _fatura_onayli(client, t, cari_id, [_satir(miktar="3", birim_fiyat="100")])
    r = await client.post(f"/api/fatura/{f['id']}/iptal", headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.json()["durum"] == "iptal"
    fisler = await _fisler(client, t)
    assert len(fisler) == 2
    assert sorted(x["kaynak_tip"] for x in fisler) == ["fatura", "iptal"]
    for kod in ("120", "600", "391"):
        assert _net(fisler, kod) == 0
    assert await _bakiye(client, t, cari_id) == 0


async def test_tevkifatli_fatura_fis_uretmez_ve_listelenir(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant)
    cari_id = await _cari(client, t)
    f = await _fatura_onayli(
        client,
        t,
        cari_id,
        [_satir(birim_fiyat="200", tevkifat_pay=5, tevkifat_payda=10)],
    )
    assert await _fisler(client, t) == []
    r = await client.get("/api/muhasebe/muhasebelestirilmemis", headers=t["headers"])
    assert r.status_code == 200, r.text
    satirlar = [x for x in r.json() if x["fatura_id"] == f["id"]]
    assert len(satirlar) == 1
    assert satirlar[0]["neden"] == "tevkifat"
    assert Decimal(satirlar[0]["genel_toplam"]) == Decimal(f["genel_toplam"])


async def test_elle_muhasebelestir_akisi(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant("oto-elle")
    cari_id = await _cari(client, t)
    onceki = await _fatura_onayli(client, t, cari_id, [_satir(birim_fiyat="100")])
    r = await client.post("/api/muhasebe/baslat", headers=t["headers"])
    assert r.status_code == 200, r.text
    tevkifatli = await _fatura_onayli(
        client, t, cari_id, [_satir(birim_fiyat="200", tevkifat_pay=5, tevkifat_payda=10)]
    )

    r = await client.get("/api/muhasebe/muhasebelestirilmemis", headers=t["headers"])
    nedenler = {x["fatura_id"]: x["neden"] for x in r.json()}
    assert nedenler == {onceki["id"]: "fis_yok", tevkifatli["id"]: "tevkifat"}

    r = await client.post(f"/api/muhasebe/fatura/{onceki['id']}/muhasebelestir", headers=t["headers"])
    assert r.status_code == 200, r.text
    assert r.json()["kaynak_tip"] == "fatura"
    assert _kalemler_by_kod(r.json()) == {
        "120": (Decimal("120"), Decimal("0")),
        "600": (Decimal("0"), Decimal("100")),
        "391": (Decimal("0"), Decimal("20")),
    }

    r = await client.post(f"/api/muhasebe/fatura/{onceki['id']}/muhasebelestir", headers=t["headers"])
    assert r.status_code == 409, r.text

    r = await client.post(f"/api/muhasebe/fatura/{tevkifatli['id']}/muhasebelestir", headers=t["headers"])
    assert r.status_code == 422, r.text
    assert r.json()["detail"] == "Manuel muhasebeleştirme gerekli"

    r = await client.get("/api/muhasebe/muhasebelestirilmemis", headers=t["headers"])
    assert [x["fatura_id"] for x in r.json()] == [tevkifatli["id"]]


async def test_donem_kilidi_fatura_onayini_geri_alir(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant)
    cari_id = await _cari(client, t)
    r = await client.put("/api/muhasebe/kilit", json={"tarih": "2026-12-31"}, headers=t["headers"])
    assert r.status_code == 200, r.text
    f = await _fatura_olustur(client, t, cari_id, [_satir()], tarih="2026-03-10")
    r = await client.post(f"/api/fatura/{f['id']}/onayla", headers=t["headers"])
    assert r.status_code == 409, r.text
    r = await client.get(f"/api/fatura/{f['id']}", headers=t["headers"])
    assert r.json()["durum"] == "taslak"
    assert r.json()["no"] is None
    assert await _fisler(client, t) == []
    assert await _bakiye(client, t, cari_id) == 0


async def test_tahsilat_ve_odeme_fisleri_hesap_eslemesi(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant)
    cari_id = await _cari(client, t)
    kasa_id = await _kasa_hesap(client, t, "Ana Kasa", "kasa")
    banka_id = await _kasa_hesap(client, t, "Vadesiz", "banka")

    async def hareket(path: str, hesap_id: str, tutar: str) -> str:
        r = await client.post(
            f"/api/kasa/{path}",
            json={"hesap_id": hesap_id, "cari_id": cari_id, "tutar": tutar},
            headers=t["headers"],
        )
        assert r.status_code == 201, r.text
        return r.json()["id"]

    tah_kasa = await hareket("tahsilat", kasa_id, "500")
    tah_banka = await hareket("tahsilat", banka_id, "200")
    ode_banka = await hareket("odeme", banka_id, "120.10")

    r = await client.put(
        "/api/muhasebe/ayarlar",
        json={"kasa_banka_hesap_esleme": {kasa_id: "101"}},
        headers=t["headers"],
    )
    assert r.status_code == 200, r.text
    tah_esle = await hareket("tahsilat", kasa_id, "70")

    fisler = {f["kaynak_id"]: f for f in await _fisler(client, t)}
    assert _kalemler_by_kod(fisler[tah_kasa]) == {
        "100": (Decimal("500"), Decimal("0")),
        "120": (Decimal("0"), Decimal("500")),
    }
    assert _kalemler_by_kod(fisler[tah_banka]) == {
        "102": (Decimal("200"), Decimal("0")),
        "120": (Decimal("0"), Decimal("200")),
    }
    assert _kalemler_by_kod(fisler[ode_banka]) == {
        "320": (Decimal("120.10"), Decimal("0")),
        "102": (Decimal("0"), Decimal("120.10")),
    }
    assert _kalemler_by_kod(fisler[tah_esle]) == {
        "101": (Decimal("70"), Decimal("0")),
        "120": (Decimal("0"), Decimal("70")),
    }
    assert fisler[ode_banka]["kaynak_tip"] == "odeme"
    assert fisler[tah_banka]["kaynak_tip"] == "tahsilat"


async def test_tenant_izolasyonu(client: AsyncClient, make_tenant) -> None:
    a = await _kur(client, make_tenant, "oto-a")
    b = await _kur(client, make_tenant, "oto-b")
    cari_a = await _cari(client, a)
    f = await _fatura_onayli(
        client, a, cari_a, [_satir(birim_fiyat="200", tevkifat_pay=5, tevkifat_payda=10)]
    )
    r = await client.get("/api/muhasebe/muhasebelestirilmemis", headers=b["headers"])
    assert r.status_code == 200 and r.json() == []
    r = await client.post(f"/api/muhasebe/fatura/{f['id']}/muhasebelestir", headers=b["headers"])
    assert r.status_code == 404
    r = await client.get("/api/muhasebe/muhasebelestirilmemis", headers=a["headers"])
    assert [x["fatura_id"] for x in r.json()] == [f["id"]]


async def test_musavir_token_muhasebelestir_403(client: AsyncClient, make_tenant, make_musavir) -> None:
    t = await _kur(client, make_tenant, "oto-mus")
    cari_id = await _cari(client, t)
    f = await _fatura_onayli(
        client, t, cari_id, [_satir(birim_fiyat="200", tevkifat_pay=5, tevkifat_payda=10)]
    )
    m = await make_musavir()
    await _connect(client, t, m)
    headers = await _tenant_token(client, m, t)
    r = await client.post(f"/api/muhasebe/fatura/{f['id']}/muhasebelestir", headers=headers)
    assert r.status_code == 403


async def test_donem_kilidi_tahsilat_ve_odeme_409_doner(client: AsyncClient, make_tenant) -> None:
    t = await _kur(client, make_tenant, "oto-kilit")
    cari_id = await _cari(client, t)
    hesap_id = await _kasa_hesap(client, t, "Kasa", "kasa")
    r = await client.put("/api/muhasebe/kilit", json={"tarih": "2026-12-31"}, headers=t["headers"])
    assert r.status_code == 200, r.text
    for yol in ("tahsilat", "odeme"):
        r = await client.post(
            f"/api/kasa/{yol}",
            json={"hesap_id": hesap_id, "cari_id": cari_id, "tutar": "50", "tarih": "2026-03-10T10:00:00+00:00"},
            headers=t["headers"],
        )
        assert r.status_code == 409, r.text
    r = await client.get("/api/kasa/hareketler", params={"hesap_id": hesap_id}, headers=t["headers"])
    assert r.json() == []
    assert await _bakiye(client, t, cari_id) == 0
    assert await _fisler(client, t) == []
