from __future__ import annotations

import re
import uuid
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from decimal import Decimal

from app.modules.banka.normalize import compact, normalize

MIN_GUVEN = Decimal("40")
AMBIGUITY_GAP = Decimal("10")

_STOPWORDS = frozenset(
    {
        "as", "a", "s", "ltd", "sti", "san", "tic", "ve", "ticaret", "sanayi", "anonim",
        "sirketi", "limited", "koll", "ith", "ihr", "pazarlama", "ve",
    }
)
_TAX_RE = re.compile(r"(?<!\d)(\d{10,11})(?!\d)")
_RAKAMLAR = "0123456789"


@dataclass(frozen=True)
class CariAday:
    id: uuid.UUID
    unvan: str
    vergi_no: str | None


@dataclass(frozen=True)
class FaturaAday:
    id: uuid.UUID
    no: str
    cari_id: uuid.UUID
    tip: str
    genel_toplam: Decimal


@dataclass(frozen=True)
class Oneri:
    cari_id: uuid.UUID | None
    fatura_id: uuid.UUID | None
    guven: Decimal


BOS = Oneri(None, None, Decimal("0"))


@dataclass(frozen=True)
class _CariOn:
    id: uuid.UUID
    vergi_no: str | None
    tokens: tuple[str, ...]
    unvan_norm: str


def _unvan_tokens(unvan: str) -> list[str]:
    seen: list[str] = []
    for tok in normalize(unvan).split():
        if len(tok) >= 3 and tok not in _STOPWORDS and tok not in seen:
            seen.append(tok)
    return seen


def _kelime_sinirli(metin: str, unvan_norm: str) -> bool:
    return bool(unvan_norm) and f" {unvan_norm} " in f" {metin} "


def _unvan_skor(
    tokens: Sequence[str], desc_tokens: set[str], desc_norm: str, unvan_norm: str
) -> Decimal:
    if not tokens:
        return Decimal(0)
    if _kelime_sinirli(desc_norm, unvan_norm):
        return Decimal(65)
    hit = sum(1 for t in tokens if t in desc_tokens)
    if hit == len(tokens):
        return Decimal(65)
    if hit >= 2 and hit * 2 >= len(tokens):
        return Decimal(45)
    return Decimal(0)


def _numara_siniri(metin: str, bas: int, bitis: int) -> bool:
    return (bas == 0 or metin[bas - 1] not in _RAKAMLAR) and (
        bitis == len(metin) or metin[bitis] not in _RAKAMLAR
    )


def _kelime_siniri(metin: str, bas: int, bitis: int) -> bool:
    return (bas == 0 or metin[bas - 1] == " ") and (bitis == len(metin) or metin[bitis] == " ")


def _altdizgiler(
    metin: str,
    uzunluklar: tuple[int, ...],
    sinir: Callable[[str, int, int], bool],
) -> Iterator[str]:
    n = len(metin)
    for i in range(n):
        for uzunluk in uzunluklar:
            bitis = i + uzunluk
            if bitis > n:
                break
            if sinir(metin, i, bitis):
                yield metin[i:bitis]


class Eslestirici:
    def __init__(self, cariler: Sequence[CariAday], faturalar: Sequence[FaturaAday]) -> None:
        self._cariler: list[_CariOn] = [
            _CariOn(c.id, c.vergi_no, tuple(_unvan_tokens(c.unvan)), normalize(c.unvan))
            for c in cariler
        ]
        self._faturalar: list[FaturaAday] = list(faturalar)

        self._token_idx: dict[str, list[int]] = {}
        self._unvan_idx: dict[str, list[int]] = {}
        self._vergi_idx: dict[str, list[int]] = {}
        for p, c in enumerate(self._cariler):
            if c.tokens:
                for tok in c.tokens:
                    self._token_idx.setdefault(tok, []).append(p)
                self._unvan_idx.setdefault(c.unvan_norm, []).append(p)
            if c.vergi_no:
                self._vergi_idx.setdefault(c.vergi_no, []).append(p)

        self._no_idx: dict[str, list[int]] = {}
        self._esler: dict[tuple[uuid.UUID, str, Decimal], list[FaturaAday]] = {}
        for p, f in enumerate(self._faturalar):
            no = compact(f.no)
            if no:
                self._no_idx.setdefault(no, []).append(p)
            self._esler.setdefault((f.cari_id, f.tip, f.genel_toplam), []).append(f)

        self._no_uzunluk: tuple[int, ...] = tuple(sorted({len(k) for k in self._no_idx}))
        self._unvan_uzunluk: tuple[int, ...] = tuple(sorted({len(k) for k in self._unvan_idx}))

    def eslestir(self, aciklama: str | None, referans: str | None, tutar: Decimal) -> Oneri:
        text = f"{aciklama or ''} {referans or ''}"
        desc_norm = normalize(text)
        desc_tokens = set(desc_norm.split())
        desc_compact = compact(text)
        if not desc_compact:
            return BOS
        mutlak = abs(tutar)
        yon = "satis" if tutar > 0 else "alis"

        skorlar: dict[uuid.UUID, Decimal] = {}
        fatura_no_cari: dict[uuid.UUID, FaturaAday] = {}

        bulunan_no = {
            dizge
            for dizge in _altdizgiler(desc_compact, self._no_uzunluk, _numara_siniri)
            if dizge in self._no_idx
        }
        fatura_pozisyonlari = sorted({p for dizge in bulunan_no for p in self._no_idx[dizge]})
        for p in fatura_pozisyonlari:
            f = self._faturalar[p]
            skorlar[f.cari_id] = max(skorlar.get(f.cari_id, Decimal(0)), Decimal(90))
            fatura_no_cari[f.cari_id] = f

        vergi_nolar = set(_TAX_RE.findall(text.replace(" ", "")))
        aday: set[int] = set()
        for tok in desc_tokens:
            aday.update(self._token_idx.get(tok, ()))
        for vergi in vergi_nolar:
            aday.update(self._vergi_idx.get(vergi, ()))
        for dizge in _altdizgiler(desc_norm, self._unvan_uzunluk, _kelime_siniri):
            if dizge in self._unvan_idx:
                aday.update(self._unvan_idx[dizge])

        for p in sorted(aday):
            c = self._cariler[p]
            skor = Decimal(0)
            if c.vergi_no and c.vergi_no in vergi_nolar:
                skor = Decimal(80)
            skor = max(skor, _unvan_skor(c.tokens, desc_tokens, desc_norm, c.unvan_norm))
            if skor > 0:
                skorlar[c.id] = max(skorlar.get(c.id, Decimal(0)), skor)

        if not skorlar:
            return BOS

        sirali = sorted(skorlar.items(), key=lambda kv: kv[1], reverse=True)
        top_id, top_skor = sirali[0]
        if len(sirali) > 1 and top_skor - sirali[1][1] < AMBIGUITY_GAP:
            return BOS

        fatura_id: uuid.UUID | None = None
        bonus = Decimal(0)
        if top_id in fatura_no_cari:
            f = fatura_no_cari[top_id]
            fatura_id = f.id
            if f.genel_toplam == mutlak:
                bonus = Decimal(10)
        else:
            esler = self._esler.get((top_id, yon, mutlak), [])
            if esler:
                bonus = Decimal(20)
                if len(esler) == 1:
                    fatura_id = esler[0].id

        guven = min(Decimal(100), top_skor + bonus)
        if guven < MIN_GUVEN:
            return BOS
        return Oneri(top_id, fatura_id, guven)


def eslestir(
    aciklama: str | None,
    referans: str | None,
    tutar: Decimal,
    cariler: Sequence[CariAday],
    faturalar: Sequence[FaturaAday],
) -> Oneri:
    return Eslestirici(cariler, faturalar).eslestir(aciklama, referans, tutar)
