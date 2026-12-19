from __future__ import annotations

import logging
import uuid
from typing import Any

import pytest
from pydantic import BaseModel

from app.core import onbellek


class Deger(BaseModel):
    n: int


class SahteRedis:
    def __init__(self) -> None:
        self.veri: dict[str, str] = {}
        self.cagrilar: list[str] = []
        self.hata = False

    def _kontrol(self, islem: str) -> None:
        self.cagrilar.append(islem)
        if self.hata:
            raise ConnectionError("redis erişilemiyor")

    async def get(self, anahtar: str) -> Any:
        self._kontrol(f"get {anahtar}")
        return self.veri.get(anahtar)

    async def set(self, anahtar: str, deger: str, ex: int | None = None) -> bool:
        self._kontrol(f"set {anahtar}")
        self.veri[anahtar] = deger
        return True

    async def incr(self, anahtar: str) -> int:
        self._kontrol(f"incr {anahtar}")
        yeni = int(self.veri.get(anahtar, "0")) + 1
        self.veri[anahtar] = str(yeni)
        return yeni


@pytest.fixture
def redis(monkeypatch: pytest.MonkeyPatch) -> SahteRedis:
    istemci = SahteRedis()
    monkeypatch.setattr(onbellek, "_get_redis", lambda: istemci)
    monkeypatch.setattr(onbellek, "_devre_acik_bitis", 0.0)
    return istemci


class Sayac:
    def __init__(self) -> None:
        self.n = 0

    async def __call__(self) -> Deger:
        self.n += 1
        return Deger(n=self.n)


async def test_gecersiz_kilma_sonrasi_okuma_yeniden_hesaplar(redis: SahteRedis) -> None:
    tid = uuid.uuid4()
    sayac = Sayac()

    ilk = await onbellek.getir_veya_hesapla(tid, "panel", Deger, sayac)
    ikinci = await onbellek.getir_veya_hesapla(tid, "panel", Deger, sayac)
    assert ilk == ikinci == Deger(n=1)
    assert sayac.n == 1
    assert f"onb:{tid}:v0:panel" in redis.veri

    await onbellek.gecersiz_kil(tid)
    assert redis.veri[f"onb:{tid}:surum"] == "1"

    ucuncu = await onbellek.getir_veya_hesapla(tid, "panel", Deger, sayac)
    assert ucuncu == Deger(n=2)
    assert sayac.n == 2
    assert f"onb:{tid}:v1:panel" in redis.veri


async def test_redis_hatasinda_devre_acilir_ve_ikinci_istek_redise_gitmez(
    redis: SahteRedis, caplog: pytest.LogCaptureFixture
) -> None:
    tid = uuid.uuid4()
    sayac = Sayac()
    redis.hata = True

    with caplog.at_level(logging.WARNING, logger="app.core.onbellek"):
        ilk = await onbellek.getir_veya_hesapla(tid, "panel", Deger, sayac)
        cagri_sonrasi = len(redis.cagrilar)
        ikinci = await onbellek.getir_veya_hesapla(tid, "panel", Deger, sayac)
        await onbellek.gecersiz_kil(tid)

    assert ilk == Deger(n=1)
    assert ikinci == Deger(n=2)
    assert sayac.n == 2
    assert len(redis.cagrilar) == cagri_sonrasi == 1
    uyarilar = [r for r in caplog.records if r.name == "app.core.onbellek" and r.levelno == logging.WARNING]
    assert len(uyarilar) == 1
    assert uyarilar[0].exc_info is None


async def test_farkli_kiracilar_farkli_anahtar_kullanir(redis: SahteRedis) -> None:
    a = uuid.uuid4()
    b = uuid.uuid4()
    sayac_a = Sayac()
    sayac_b = Sayac()

    await onbellek.getir_veya_hesapla(a, "panel", Deger, sayac_a)
    await onbellek.getir_veya_hesapla(b, "panel", Deger, sayac_b)
    assert f"onb:{a}:v0:panel" in redis.veri
    assert f"onb:{b}:v0:panel" in redis.veri
    assert f"onb:{a}:v0:panel" != f"onb:{b}:v0:panel"

    await onbellek.gecersiz_kil(a)
    await onbellek.getir_veya_hesapla(a, "panel", Deger, sayac_a)
    await onbellek.getir_veya_hesapla(b, "panel", Deger, sayac_b)
    assert sayac_a.n == 2
    assert sayac_b.n == 1


async def test_etkin_degilken_redis_kullanilmaz(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(onbellek, "_get_redis", lambda: None)
    monkeypatch.setattr(onbellek, "_devre_acik_bitis", 0.0)
    sayac = Sayac()
    tid = uuid.uuid4()

    assert (await onbellek.getir_veya_hesapla(tid, "panel", Deger, sayac)) == Deger(n=1)
    await onbellek.gecersiz_kil(tid)
    assert (await onbellek.getir_veya_hesapla(tid, "panel", Deger, sayac)) == Deger(n=2)
