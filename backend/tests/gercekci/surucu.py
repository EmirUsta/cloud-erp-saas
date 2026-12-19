from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

import httpx
import jwt

from app.core.config import get_settings
from tests.gercekci.veri import Uretici

TZ_OFEST = "+03:00"


class SenaryoHatasi(RuntimeError):
    pass


def _str(deger: Any) -> Any:
    if isinstance(deger, Decimal):
        return str(deger)
    return deger


def _tarih_zamani(tarih: date | datetime | None) -> str | None:
    if tarih is None:
        return None
    if isinstance(tarih, datetime):
        return tarih.isoformat()
    return f"{tarih.isoformat()}T12:00:00{TZ_OFEST}"


class Senaryo:
    def __init__(self, client: httpx.AsyncClient, tenant: dict, tohum: int = 1):
        self.client = client
        self.tenant = tenant
        self.headers = tenant["headers"]
        claims = jwt.decode(tenant["tokens"]["access_token"], get_settings().jwt_secret, algorithms=["HS256"])
        self.tenant_id = uuid.UUID(claims["tenant_id"])
        self.u = Uretici(tohum)
        self.cariler: list[dict] = []
        self.urunler: list[dict] = []
        self.hesaplar: list[dict] = []
        self.faturalar: list[dict] = []

    async def istek(self, metod: str, url: str, beklenen: tuple[int, ...] = (200, 201, 204), **kw: Any) -> httpx.Response:
        r = await self.client.request(metod, url, headers=self.headers, **kw)
        if r.status_code not in beklenen:
            raise SenaryoHatasi(f"{metod} {url} -> {r.status_code}: {r.text}")
        return r

    async def get(self, url: str, **params: Any) -> Any:
        r = await self.istek("GET", url, beklenen=(200,), params={k: v for k, v in params.items() if v is not None})
        return r.json()

    async def cari_ekle(self, tip: str = "musteri", kimlik: str = "vkn", **ek: Any) -> dict:
        govde = self.u.cari_bilgisi(tip, kimlik)
        govde.update(ek)
        cari = (await self.istek("POST", "/api/cari", beklenen=(201,), json=govde)).json()
        self.cariler.append(cari)
        return cari

    async def urun_ekle(self, urun: dict, tip: str = "stoklu", barkod: str | None = None) -> dict:
        govde = {
            "kod": urun["kod"],
            "ad": urun["ad"],
            "birim": urun["birim"],
            "kdv_orani": int(urun["kdv_orani"]),
            "alis_fiyati": str(urun["alis_fiyati"]),
            "satis_fiyati": str(urun["satis_fiyati"]),
            "aktif": True,
            "tip": tip,
        }
        if barkod is not None:
            govde["barkod"] = barkod
        kayit = (await self.istek("POST", "/api/stok", beklenen=(201,), json=govde)).json()
        self.urunler.append(kayit)
        return kayit

    async def stok_giris(self, urun: dict, miktar: Decimal | str, depo_id: str | None = None, aciklama: str | None = None) -> dict:
        govde = {"urun_id": urun["id"], "miktar": _str(Decimal(str(miktar))), "depo_id": depo_id, "aciklama": aciklama or "Açılış stoku"}
        return (await self.istek("POST", "/api/stok/duzeltme", beklenen=(201,), json=govde)).json()

    async def kasa_hesap(self, ad: str, tip: str = "kasa", para_birimi: str = "TRY", iban: str | None = None) -> dict:
        govde = {"ad": ad, "tip": tip, "para_birimi": para_birimi, "iban": iban}
        hesap = (await self.istek("POST", "/api/kasa/hesaplar", beklenen=(201,), json=govde)).json()
        self.hesaplar.append(hesap)
        return hesap

    async def muhasebe_baslat(self) -> dict:
        return (await self.istek("POST", "/api/muhasebe/baslat", beklenen=(200,))).json()

    def _satir(self, s: dict, tip: str, tevkifat: dict | None) -> dict:
        satir: dict[str, Any] = {}
        urun = s.get("urun")
        if urun is not None:
            satir["urun_id"] = urun["id"]
            satir["birim"] = urun["birim"]
            fiyat_alani = "satis_fiyati" if tip == "satis" else "alis_fiyati"
            satir["birim_fiyat"] = _str(Decimal(str(s.get("birim_fiyat", urun[fiyat_alani]))))
        else:
            satir["birim"] = s.get("birim", "adet")
            satir["birim_fiyat"] = _str(Decimal(str(s["birim_fiyat"])))
        satir["miktar"] = _str(Decimal(str(s["miktar"])))
        for alan in ("aciklama", "kdv_orani", "iskonto_yuzde", "iskonto_tutar", "depo_id", "stopaj_turu", "istisna_kodu", "istisna_sebebi"):
            if s.get(alan) is not None:
                satir[alan] = _str(s[alan])
        if "birim" in s:
            satir["birim"] = s["birim"]
        if tevkifat is not None and tip == "satis" and "tevkifat_kodu" not in s:
            satir["tevkifat_kodu"] = tevkifat["kodu"]
            satir["tevkifat_pay"] = tevkifat["pay"]
            satir["tevkifat_payda"] = tevkifat["payda"]
        elif s.get("tevkifat_kodu") is not None:
            satir["tevkifat_kodu"] = s["tevkifat_kodu"]
            satir["tevkifat_pay"] = s["tevkifat_pay"]
            satir["tevkifat_payda"] = s["tevkifat_payda"]
        return satir

    async def _fatura(
        self,
        tip: str,
        cari: dict,
        satirlar: list[dict],
        vade_gun: int,
        tevkifat: dict | None,
        doviz: dict | None,
        tarih: date | None,
    ) -> dict:
        bugun = tarih or date.today()
        govde: dict[str, Any] = {
            "tip": tip,
            "cari_id": cari["id"],
            "tarih": bugun.isoformat(),
            "vade_tarihi": (bugun + timedelta(days=vade_gun)).isoformat(),
            "satirlar": [self._satir(s, tip, tevkifat) for s in satirlar],
        }
        if doviz is not None:
            govde["para_birimi"] = doviz["para_birimi"]
            govde["kur"] = _str(Decimal(str(doviz["kur"])))
        taslak = (await self.istek("POST", "/api/fatura", beklenen=(201,), json=govde)).json()
        onayli = (await self.istek("POST", f"/api/fatura/{taslak['id']}/onayla", beklenen=(200,))).json()
        self.faturalar.append(onayli)
        return onayli

    async def satis_faturasi(
        self,
        cari: dict,
        satirlar: list[dict],
        vade_gun: int = 30,
        tevkifat: dict | None = None,
        doviz: dict | None = None,
        tarih: date | None = None,
    ) -> dict:
        return await self._fatura("satis", cari, satirlar, vade_gun, tevkifat, doviz, tarih)

    async def alis_faturasi(
        self,
        cari: dict,
        satirlar: list[dict],
        vade_gun: int = 30,
        tevkifat: dict | None = None,
        doviz: dict | None = None,
        tarih: date | None = None,
    ) -> dict:
        return await self._fatura("alis", cari, satirlar, vade_gun, tevkifat, doviz, tarih)

    async def fatura_iptal(self, fatura: dict) -> dict:
        return (await self.istek("POST", f"/api/fatura/{fatura['id']}/iptal", beklenen=(200,))).json()

    async def _kasa_hareketi(self, yol: str, hesap: dict, cari: dict, tutar: Decimal | str, tarih: date | datetime | None, aciklama: str | None, kur: Decimal | str | None) -> dict:
        govde: dict[str, Any] = {
            "hesap_id": hesap["id"],
            "cari_id": cari["id"],
            "tutar": _str(Decimal(str(tutar))),
            "tarih": _tarih_zamani(tarih),
            "aciklama": aciklama,
            "kur": _str(Decimal(str(kur))) if kur is not None else None,
        }
        govde = {k: v for k, v in govde.items() if v is not None}
        return (await self.istek("POST", f"/api/kasa/{yol}", beklenen=(201,), json=govde)).json()

    async def tahsilat(self, cari: dict, tutar: Decimal | str, hesap: dict, tarih: date | datetime | None = None, aciklama: str | None = None, kur: Decimal | str | None = None) -> dict:
        return await self._kasa_hareketi("tahsilat", hesap, cari, tutar, tarih, aciklama, kur)

    async def odeme(self, cari: dict, tutar: Decimal | str, hesap: dict, tarih: date | datetime | None = None, aciklama: str | None = None, kur: Decimal | str | None = None) -> dict:
        return await self._kasa_hareketi("odeme", hesap, cari, tutar, tarih, aciklama, kur)

    async def cek_al(self, cari: dict, tutar: Decimal | str, vade: date, no: str, banka_adi: str = "Akbank", tarih: date | None = None) -> dict:
        govde = {
            "tur": "alinan_cek",
            "no": no,
            "banka_adi": banka_adi,
            "vade": vade.isoformat(),
            "tutar": _str(Decimal(str(tutar))),
            "cari_id": cari["id"],
            "tarih": tarih.isoformat() if tarih else None,
        }
        govde = {k: v for k, v in govde.items() if v is not None}
        return (await self.istek("POST", "/api/cek", beklenen=(201,), json=govde)).json()

    async def banka_ekstresi_yukle(self, hesap: dict, csv_metin: str, dosya_adi: str = "ekstre.csv") -> dict:
        r = await self.istek(
            "POST",
            f"/api/banka/ekstre/{hesap['id']}",
            beklenen=(201,),
            files={"dosya": (dosya_adi, csv_metin.encode("utf-8"), "text/csv")},
        )
        return r.json()

    async def kdv_beyan(self, yil: int, ay: int) -> dict:
        return await self.get("/api/beyan/kdv", yil=yil, ay=ay)

    async def mizan(self, baslangic: date | None = None, bitis: date | None = None, tum: bool = False) -> dict:
        return await self.get(
            "/api/muhasebe/mizan",
            baslangic=baslangic.isoformat() if baslangic else None,
            bitis=bitis.isoformat() if bitis else None,
            tum=str(tum).lower(),
        )

    def _teklif_satiri(self, s: dict) -> dict:
        satir: dict[str, Any] = {
            "aciklama": s["aciklama"],
            "miktar": _str(Decimal(str(s["miktar"]))),
            "birim": s.get("birim", "adet"),
            "birim_fiyat": _str(Decimal(str(s["birim_fiyat"]))),
            "kdv_orani": s["kdv_orani"],
        }
        if s.get("iskonto_orani") is not None:
            satir["iskonto_orani"] = _str(Decimal(str(s["iskonto_orani"])))
        return satir

    async def teklif_olustur(self, cari: dict, satirlar: list[dict], tarih: date, gecerlilik: date | None = None) -> dict:
        govde: dict[str, Any] = {
            "cari_id": cari["id"],
            "tarih": tarih.isoformat(),
            "gecerlilik_tarihi": gecerlilik.isoformat() if gecerlilik else None,
            "satirlar": [self._teklif_satiri(s) for s in satirlar],
        }
        govde = {k: v for k, v in govde.items() if v is not None}
        return (await self.istek("POST", "/api/teklif", beklenen=(201,), json=govde)).json()

    async def teklif_islem(self, teklif: dict, islem: str, beklenen: tuple[int, ...] = (200,)) -> httpx.Response:
        return await self.istek("POST", f"/api/teklif/{teklif['id']}/{islem}", beklenen=beklenen)

    async def teklif_faturala(self, teklif: dict) -> dict:
        return (await self.istek("POST", f"/api/teklif/{teklif['id']}/faturala", beklenen=(200,))).json()

    async def taslak_onayla(self, fatura: dict) -> dict:
        onayli = (await self.istek("POST", f"/api/fatura/{fatura['id']}/onayla", beklenen=(200,))).json()
        self.faturalar.append(onayli)
        return onayli

    async def fatura_getir(self, fatura_id: str) -> dict:
        return await self.get(f"/api/fatura/{fatura_id}")

    async def cek_ciro(self, cek: dict, cari: dict, tarih: date) -> dict:
        govde = {"cari_id": cari["id"], "tarih": tarih.isoformat()}
        return (await self.istek("POST", f"/api/cek/{cek['id']}/ciro", beklenen=(200,), json=govde)).json()

    async def banka_satirlari(self, hesap: dict | None = None, durum: str | None = None) -> list[dict]:
        return await self.get(
            "/api/banka/satirlar",
            hesap_id=hesap["id"] if hesap else None,
            durum=durum,
            limit=500,
        )

    async def banka_toplu_onayla(self, esik: str = "90", hesap: dict | None = None) -> dict:
        govde: dict[str, Any] = {"esik": esik}
        if hesap is not None:
            govde["hesap_id"] = hesap["id"]
        return (await self.istek("POST", "/api/banka/satirlar/toplu-onayla", beklenen=(200,), json=govde)).json()

    async def banka_satir_onayla(self, satir_id: str, cari: dict, fatura: dict | None = None) -> dict:
        govde: dict[str, Any] = {"cari_id": cari["id"]}
        if fatura is not None:
            govde["fatura_id"] = fatura["id"]
        return (await self.istek("POST", f"/api/banka/satirlar/{satir_id}/onayla", beklenen=(200,), json=govde)).json()

    async def banka_satir_yoksay(self, satir_id: str) -> dict:
        return (await self.istek("POST", f"/api/banka/satirlar/{satir_id}/yoksay", beklenen=(200,))).json()

    async def vadesi_gecenler(self, limit: int = 200) -> dict:
        return await self.get("/api/hatirlatma/tahsilat/vadesi-gecenler", limit=limit)

    async def musavir_bagla(self, musavir_email: str, musavir_headers: dict) -> dict:
        davet = (await self.istek("POST", "/api/musavir-davet", beklenen=(201,), json={"email": musavir_email})).json()
        kabul = await self.client.post("/api/musavir/davetler/kabul", json={"kod": davet["kod"]}, headers=musavir_headers)
        if kabul.status_code != 204:
            raise SenaryoHatasi(f"musavir davet kabul -> {kabul.status_code}: {kabul.text}")
        token = await self.client.post(f"/api/musavir/firmalar/{self.tenant_id}/token", headers=musavir_headers)
        if token.status_code != 200:
            raise SenaryoHatasi(f"musavir firma token -> {token.status_code}: {token.text}")
        return {"Authorization": f"Bearer {token.json()['access_token']}"}
