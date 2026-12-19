from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from app.domain.money import round_amount

HUNDRED = Decimal("100")


@dataclass(frozen=True)
class StopajTuru:
    kod: str
    etiket: str
    dayanak: str
    oran: Decimal


STOPAJ_TURLERI: dict[str, StopajTuru] = {
    t.kod: t
    for t in (
        StopajTuru("serbest_meslek", "Serbest meslek kazancı", "GVK 94/2-b", Decimal("20")),
        StopajTuru("kira", "Kira ödemesi", "GVK 94/5-a", Decimal("20")),
        StopajTuru("ciftci_alim_2", "Çiftçiden tarımsal ürün alımı (%2)", "GVK 94/11", Decimal("2")),
        StopajTuru("ciftci_alim_4", "Çiftçiden tarımsal ürün alımı (%4)", "GVK 94/11", Decimal("4")),
    )
}


def stopaj_turu_bilgi(kod: str) -> StopajTuru:
    tur = STOPAJ_TURLERI.get(kod)
    if tur is None:
        raise ValueError(f"bilinmeyen stopaj türü: {kod}")
    return tur


def stopaj_hesapla(matrah: Decimal, kod: str) -> tuple[Decimal, Decimal]:
    tur = stopaj_turu_bilgi(kod)
    return tur.oran, round_amount(matrah * tur.oran / HUNDRED)
