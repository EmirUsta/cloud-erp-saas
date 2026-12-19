from __future__ import annotations

import csv
import io
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from openpyxl import load_workbook

MAX_BYTES = 5 * 1024 * 1024
MAX_SATIR = 20_000
TARAMA_SATIRI = 10

HamSatir = tuple[int, list[str | None]]


class DosyaHatasi(Exception):
    def __init__(self, mesaj: str, status: int = 422) -> None:
        super().__init__(mesaj)
        self.mesaj = mesaj
        self.status = status


@dataclass
class HamTablo:
    satirlar: list[HamSatir]


@dataclass
class Tablo:
    basliklar: list[str]
    satirlar: list[HamSatir]
    baslik_no: int
    ustte_atlanan: int


def _hucre(v: Any) -> str | None:
    if v is None:
        return None
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        d = Decimal(repr(v))
        if d == d.to_integral_value():
            return str(int(d))
        return format(d, "f")
    if isinstance(v, Decimal):
        return format(v, "f")
    s = str(v).strip()
    return s or None


def decode_csv(data: bytes) -> str:
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        pass
    try:
        return data.decode("cp1254")
    except UnicodeDecodeError:
        return data.decode("latin-1")


def _ayrac(metin: str) -> str:
    satirlar = [s for s in metin.splitlines()[: TARAMA_SATIRI + 20] if s.strip()]
    en, en_puan = ";", 0
    for d in (";", "\t", ","):
        sayilar = [c for c in (s.count(d) for s in satirlar) if c > 0]
        if not sayilar:
            continue
        deger, frekans = Counter(sayilar).most_common(1)[0]
        puan = deger * frekans
        if puan > en_puan:
            en, en_puan = d, puan
    return en


def _bos(satir: list[str | None]) -> bool:
    return all(c is None for c in satir)


def _satirlar(ham: list[list[str | None]]) -> HamTablo:
    satirlar: list[HamSatir] = []
    for no, satir in enumerate(ham, start=1):
        if _bos(satir):
            continue
        satirlar.append((no, satir))
        if len(satirlar) > MAX_SATIR + TARAMA_SATIRI:
            raise DosyaHatasi(f"Dosya en fazla {MAX_SATIR} veri satırı içerebilir.", 413)
    return HamTablo(satirlar)


def oku(dosya_adi: str, data: bytes) -> HamTablo:
    if len(data) > MAX_BYTES:
        raise DosyaHatasi(f"Dosya boyutu en fazla {MAX_BYTES // (1024 * 1024)} MB olabilir.", 413)
    if not data:
        raise DosyaHatasi("Dosya boş.")
    ad = (dosya_adi or "").lower()
    if ad.endswith(".xlsx") or data[:2] == b"PK":
        try:
            wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        except Exception:
            raise DosyaHatasi("Excel dosyası okunamadı; geçerli bir .xlsx dosyası yükleyin.")
        ws = wb.worksheets[0]
        ham: list[list[str | None]] = []
        for row in ws.iter_rows(values_only=True):
            ham.append([_hucre(c) for c in row])
            if len(ham) > MAX_SATIR + 1000:
                raise DosyaHatasi(f"Dosya en fazla {MAX_SATIR} veri satırı içerebilir.", 413)
        wb.close()
        return _satirlar(ham)
    if ad.endswith(".csv") or ad.endswith(".txt") or not ad.endswith(".xls"):
        metin = decode_csv(data)
        okuyucu = csv.reader(io.StringIO(metin, newline=""), delimiter=_ayrac(metin))
        ham = [[_hucre(c) for c in satir] for satir in okuyucu]
        return _satirlar(ham)
    raise DosyaHatasi("Desteklenmeyen dosya türü: yalnızca .xlsx veya .csv yükleyin.", 415)


def baslik_bul(ham: HamTablo, puanla: Callable[[list[str | None]], int]) -> tuple[int, int]:
    if not ham.satirlar:
        raise DosyaHatasi("Dosya boş: başlık satırı bulunamadı.")
    en_iyi, en_puan = 0, 0
    for i, (_, satir) in enumerate(ham.satirlar[:TARAMA_SATIRI]):
        p = puanla(satir)
        if p > en_puan:
            en_iyi, en_puan = i, p
    return en_iyi, en_puan


def tablo_kur(ham: HamTablo, baslik_idx: int) -> Tablo:
    if len(ham.satirlar) - baslik_idx - 1 > MAX_SATIR:
        raise DosyaHatasi(f"Dosya en fazla {MAX_SATIR} veri satırı içerebilir.", 413)
    no, satir = ham.satirlar[baslik_idx]
    return Tablo(
        basliklar=[c or "" for c in satir],
        satirlar=ham.satirlar[baslik_idx + 1 :],
        baslik_no=no,
        ustte_atlanan=baslik_idx,
    )


_AMBIGU = re.compile(r"^\d{1,3}\.\d{3}$")


def parse_decimal(s: str) -> Decimal:
    t = s.strip().replace(" ", "").replace(" ", "")
    t = re.sub(r"(?i)(tl|try|₺)", "", t)
    negatif = False
    if t.startswith("(") and t.endswith(")"):
        negatif = True
        t = t[1:-1]
    if t.startswith("-"):
        negatif = True
        t = t[1:]
    elif t.startswith("+"):
        t = t[1:]
    if t.endswith("-"):
        negatif = True
        t = t[:-1]
    if not t or not re.fullmatch(r"[0-9.,]+", t):
        raise ValueError("sayı değil")
    if "." in t and "," in t:
        if t.rfind(",") > t.rfind("."):
            t = t.replace(".", "").replace(",", ".")
        else:
            t = t.replace(",", "")
    elif "," in t:
        if t.count(",") > 1:
            raise ValueError("belirsiz sayı biçimi")
        t = t.replace(",", ".")
    elif "." in t:
        if t.count(".") > 1:
            t = t.replace(".", "")
        elif _AMBIGU.match(t) and not t.startswith("0."):
            raise ValueError("belirsiz sayı biçimi (1.234 binlik mi ondalık mı?); 1.234,00 veya 1234.000 yazın")
    try:
        d = Decimal(t)
    except InvalidOperation:
        raise ValueError("sayı değil")
    return -d if negatif else d
