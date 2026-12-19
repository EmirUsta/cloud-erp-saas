from __future__ import annotations

from collections.abc import Callable

from httpx import AsyncClient
from sqlalchemy import event

from app.core.db import get_engine

PROFIL = {
    "unvan": "Liste Firma AS",
    "vkn": "1234567890",
    "vergi_dairesi": "Kadikoy",
    "adres": "Cadde 1",
    "il": "Istanbul",
    "ilce": "Kadikoy",
    "posta_kodu": "34700",
}


class SorguSayaci:
    def __init__(self) -> None:
        self.adet = 0

    def __call__(self, conn, cursor, statement, parameters, context, executemany) -> None:
        self.adet += 1


async def _sorgu_sayisi_ile(client: AsyncClient, t: dict, path: str) -> tuple[int, list[dict]]:
    sayac = SorguSayaci()
    engine = get_engine().sync_engine
    event.listen(engine, "before_cursor_execute", sayac)
    try:
        r = await client.get(path, headers=t["headers"])
    finally:
        event.remove(engine, "before_cursor_execute", sayac)
    assert r.status_code == 200, r.text
    return sayac.adet, r.json()


async def _profil(client: AsyncClient, t: dict) -> None:
    r = await client.put("/api/efatura/firma-profili", json=PROFIL, headers=t["headers"])
    assert r.status_code == 200, r.text


async def _cari(client: AsyncClient, t: dict, unvan: str) -> str:
    r = await client.post(
        "/api/cari",
        json={"unvan": unvan, "vergi_no": None, "tip": "musteri", "adres": f"{unvan} adres", "il": "Ankara"},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _urun(client: AsyncClient, t: dict) -> str:
    r = await client.post(
        "/api/stok",
        json={"kod": "LST-1", "ad": "Liste Urun", "birim": "adet", "kdv_orani": 20, "alis_fiyati": "5", "satis_fiyati": "10"},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    urun_id = r.json()["id"]
    r = await client.post("/api/stok/duzeltme", json={"urun_id": urun_id, "miktar": "100"}, headers=t["headers"])
    assert r.status_code == 201, r.text
    return urun_id


async def _fatura_taslak(client: AsyncClient, t: dict, cari: str, urun: str) -> str:
    r = await client.post(
        "/api/fatura",
        json={
            "tip": "satis",
            "cari_id": cari,
            "satirlar": [{"urun_id": urun, "miktar": "1", "birim_fiyat": "100", "kdv_orani": 20}],
        },
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _irsaliye_taslak(client: AsyncClient, t: dict, cari: str, urun: str) -> str:
    r = await client.post(
        "/api/irsaliye",
        json={"tip": "satis", "cari_id": cari, "satirlar": [{"urun_id": urun, "miktar": "1", "birim_fiyat": "100"}]},
        headers=t["headers"],
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _kademeli_olc(
    client: AsyncClient, t: dict, yarat: Callable[[int], object], path: str, n_ilk: int, n_son: int
) -> tuple[int, int, list[dict]]:
    sayi_ilk = None
    for i in range(n_son):
        await yarat(i)
        if i + 1 == n_ilk:
            sayi_ilk, _ = await _sorgu_sayisi_ile(client, t, path)
    sayi_son, liste = await _sorgu_sayisi_ile(client, t, path)
    assert sayi_ilk is not None
    return sayi_ilk, sayi_son, liste


async def test_fatura_liste_sorgu_sayisi_kayittan_bagimsiz(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _profil(client, t)
    urun = await _urun(client, t)
    ids: list[str] = []

    async def yarat(i: int) -> None:
        cari = await _cari(client, t, f"Musteri {i}")
        ids.append(await _fatura_taslak(client, t, cari, urun))

    sayi_1, sayi_10, liste = await _kademeli_olc(client, t, yarat, "/api/fatura", 1, 10)
    assert len(liste) == 10
    assert sayi_1 == sayi_10

    for kayit in liste:
        tekil = (await client.get(f"/api/fatura/{kayit['id']}", headers=t["headers"])).json()
        assert kayit["satici_bilgi"] == tekil["satici_bilgi"]
        assert kayit["alici_bilgi"] == tekil["alici_bilgi"]
        assert kayit["satici_bilgi"]["unvan"] == "Liste Firma AS"
        assert kayit["alici_bilgi"]["unvan"].startswith("Musteri ")


async def test_fatura_liste_onayli_anlik_goruntu_onceligi(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _profil(client, t)
    urun = await _urun(client, t)
    cari = await _cari(client, t, "Anlik Musteri")
    onayli_id = await _fatura_taslak(client, t, cari, urun)
    r = await client.post(f"/api/fatura/{onayli_id}/onayla", headers=t["headers"])
    assert r.status_code == 200, r.text
    await _fatura_taslak(client, t, cari, urun)
    r = await client.patch(f"/api/cari/{cari}", json={"unvan": "Yeni Unvan"}, headers=t["headers"])
    assert r.status_code == 200, r.text

    _, liste = await _sorgu_sayisi_ile(client, t, "/api/fatura")
    by_id = {k["id"]: k for k in liste}
    assert by_id[onayli_id]["alici_bilgi"]["unvan"] == "Anlik Musteri"
    taslaklar = [k for k in liste if k["durum"] == "taslak"]
    assert len(taslaklar) == 1
    assert taslaklar[0]["alici_bilgi"]["unvan"] == "Yeni Unvan"


async def test_irsaliye_liste_sorgu_sayisi_kayittan_bagimsiz(client: AsyncClient, make_tenant) -> None:
    t = await make_tenant()
    await _profil(client, t)
    urun = await _urun(client, t)

    async def yarat(i: int) -> None:
        cari = await _cari(client, t, f"Irsaliye Musteri {i}")
        await _irsaliye_taslak(client, t, cari, urun)

    sayi_1, sayi_10, liste = await _kademeli_olc(client, t, yarat, "/api/irsaliye", 1, 10)
    assert len(liste) == 10
    assert sayi_1 == sayi_10

    for kayit in liste:
        tekil = (await client.get(f"/api/irsaliye/{kayit['id']}", headers=t["headers"])).json()
        assert kayit["satici_bilgi"] == tekil["satici_bilgi"]
        assert kayit["alici_bilgi"] == tekil["alici_bilgi"]
        assert kayit["satici_bilgi"]["unvan"] == "Liste Firma AS"
