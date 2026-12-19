from __future__ import annotations

import re

DEFAULT_UNIT_CODE = "C62"

BIRIM_KODLARI: dict[str, str] = {
    "adet": "C62",
    "ad": "C62",
    "kg": "KGM",
    "gr": "GRM",
    "g": "GRM",
    "ton": "TNE",
    "lt": "LTR",
    "l": "LTR",
    "mt": "MTR",
    "m": "MTR",
    "cm": "CMT",
    "mm": "MMT",
    "m2": "MTK",
    "m3": "MTQ",
    "paket": "PA",
    "koli": "BX",
    "kutu": "BX",
    "cift": "PR",
    "takim": "SET",
    "set": "SET",
    "saat": "HUR",
    "gun": "DAY",
    "ay": "MON",
    "yil": "ANN",
    "kwh": "KWH",
}

_TURKISH = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
_UNECE = re.compile(r"^[A-Z0-9]{2,3}$")


def _normalize(ad: str) -> str:
    return ad.translate(_TURKISH).strip().lower().replace(".", "")


def birim_kodu(ad: str, *, strict: bool = False) -> str:
    key = _normalize(ad)
    if key in BIRIM_KODLARI:
        return BIRIM_KODLARI[key]
    raw = ad.strip()
    if _UNECE.match(raw):
        return raw
    if strict:
        raise ValueError(f"unknown unit: {ad!r}")
    return DEFAULT_UNIT_CODE
