from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from app.modules.banka.normalize import normalize


class ParseError(Exception):
    pass


@dataclass(frozen=True)
class ParsedRow:
    tarih: date
    aciklama: str
    tutar: Decimal
    bakiye: Decimal | None
    referans: str | None


ALIASES: dict[str, tuple[str, ...]] = {
    "tarih": ("tarih", "islem tarihi", "islem tarih", "valor", "date"),
    "aciklama": ("aciklama", "islem aciklamasi", "aciklamasi", "description", "detay"),
    "tutar": ("tutar", "islem tutari", "amount"),
    "borc": ("borc", "borc tutari", "cikis", "debit"),
    "alacak": ("alacak", "alacak tutari", "giris", "credit"),
    "bakiye": ("bakiye", "balance", "kalan bakiye"),
    "referans": ("referans", "dekont no", "dekont", "referans no", "islem no", "fis no"),
}

_DATE_RES = (
    (re.compile(r"^(\d{1,2})\.(\d{1,2})\.(\d{4})"), "dmy"),
    (re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})"), "dmy"),
    (re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})"), "ymd"),
)
_THOUSANDS = re.compile(r"^\d{1,3}(\.\d{3})+$")


def decode_bytes(data: bytes) -> str:
    for enc in ("utf-8-sig", "cp1254"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def detect_delimiter(text: str) -> str:
    lines = [ln for ln in text.splitlines()[:20] if ln.strip()]
    best, best_score = ";", -1
    for delim in (";", "\t", "|", ","):
        counts = [ln.count(delim) for ln in lines]
        if not counts or min(counts) == 0 and max(counts) == 0:
            continue
        score = sorted(counts)[len(counts) // 2]
        if score > best_score:
            best, best_score = delim, score
    return best


def parse_decimal(value: object) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(repr(value))
    s = str(value).strip()
    if not s:
        return None
    negative = False
    if s.startswith("(") and s.endswith(")"):
        negative = True
        s = s[1:-1]
    s = re.sub(r"(?i)\b(tl|try)\b|₺", "", s).replace(" ", "").replace(" ", "")
    if s.endswith("-"):
        negative = not negative
        s = s[:-1]
    if s.startswith("-"):
        negative = not negative
        s = s[1:]
    elif s.startswith("+"):
        s = s[1:]
    if not s:
        return None
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        if s.count(",") > 1:
            s = s.replace(",", "")
        else:
            s = s.replace(",", ".")
    elif "." in s and _THOUSANDS.match(s):
        s = s.replace(".", "")
    try:
        result = Decimal(s)
    except InvalidOperation:
        return None
    return -result if negative else result


def parse_date(value: object) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if value is None:
        return None
    s = str(value).strip()
    for rx, order in _DATE_RES:
        m = rx.match(s)
        if m:
            a, b, c = (int(x) for x in m.groups())
            try:
                return date(a, b, c) if order == "ymd" else date(c, b, a)
            except ValueError:
                return None
    return None


def _map_header(cells: list[object]) -> dict[str, int] | None:
    mapping: dict[str, int] = {}
    for idx, cell in enumerate(cells):
        name = normalize(str(cell)) if cell is not None else ""
        if not name:
            continue
        for key, aliases in ALIASES.items():
            if key not in mapping and name in aliases:
                mapping[key] = idx
                break
    if "tarih" in mapping and ("tutar" in mapping or "borc" in mapping or "alacak" in mapping):
        return mapping
    return None


def _clean(value: object) -> str | None:
    if value is None:
        return None
    s = str(value).strip()
    return s or None


def _rows_to_parsed(rows: list[list[object]]) -> list[ParsedRow]:
    header_idx = None
    mapping: dict[str, int] = {}
    for i, row in enumerate(rows[:50]):
        found = _map_header(row)
        if found:
            header_idx, mapping = i, found
            break
    if header_idx is None:
        raise ParseError("Başlık satırı bulunamadı (Tarih ve Tutar veya Borç/Alacak gerekli)")

    def cell(row: list[object], key: str) -> object:
        idx = mapping.get(key)
        if idx is None or idx >= len(row):
            return None
        return row[idx]

    out: list[ParsedRow] = []
    for row in rows[header_idx + 1 :]:
        if not any(c is not None and str(c).strip() for c in row):
            continue
        tarih = parse_date(cell(row, "tarih"))
        if tarih is None:
            continue
        if "tutar" in mapping:
            tutar = parse_decimal(cell(row, "tutar"))
            if tutar is None:
                continue
        else:
            borc = parse_decimal(cell(row, "borc")) or Decimal(0)
            alacak = parse_decimal(cell(row, "alacak")) or Decimal(0)
            tutar = abs(alacak) - abs(borc)
        if tutar == 0:
            continue
        out.append(
            ParsedRow(
                tarih=tarih,
                aciklama=_clean(cell(row, "aciklama")) or "",
                tutar=tutar,
                bakiye=parse_decimal(cell(row, "bakiye")),
                referans=_clean(cell(row, "referans")),
            )
        )
    if not out:
        raise ParseError("Dosyada işlenebilir satır yok")
    return out


def parse_csv(data: bytes) -> list[ParsedRow]:
    text = decode_bytes(data)
    delim = detect_delimiter(text)
    rows = [list(r) for r in csv.reader(io.StringIO(text), delimiter=delim)]
    return _rows_to_parsed(rows)


def parse_xlsx(data: bytes) -> list[ParsedRow]:
    from openpyxl import load_workbook

    try:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:
        raise ParseError("Geçersiz xlsx dosyası") from exc
    ws = wb.active
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    wb.close()
    return _rows_to_parsed(rows)


def parse_file(filename: str, data: bytes) -> list[ParsedRow]:
    lower = filename.lower()
    if lower.endswith(".csv"):
        return parse_csv(data)
    if lower.endswith(".xlsx"):
        return parse_xlsx(data)
    raise ParseError("Yalnızca .csv ve .xlsx desteklenir")
