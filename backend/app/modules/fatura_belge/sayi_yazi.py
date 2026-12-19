from __future__ import annotations

from decimal import Decimal

from app.domain.money import round_amount

BIRLER = ("", "Bir", "İki", "Üç", "Dört", "Beş", "Altı", "Yedi", "Sekiz", "Dokuz")
ONLAR = ("", "On", "Yirmi", "Otuz", "Kırk", "Elli", "Altmış", "Yetmiş", "Seksen", "Doksan")
BINLIKLER = ("", "Bin", "Milyon", "Milyar", "Trilyon", "Katrilyon")
PARA_BIRIMI = "Türk Lirası"
KURUS_BIRIMI = "Kuruş"


def _yuzler(sayi: int) -> str:
    yuz, kalan = divmod(sayi, 100)
    parcalar: list[str] = []
    if yuz == 1:
        parcalar.append("Yüz")
    elif yuz > 1:
        parcalar.append(f"{BIRLER[yuz]} Yüz")
    on, bir = divmod(kalan, 10)
    if on:
        parcalar.append(ONLAR[on])
    if bir:
        parcalar.append(BIRLER[bir])
    return " ".join(parcalar)


def tam_sayi_yazi(sayi: int) -> str:
    if sayi < 0:
        raise ValueError("negatif tam sayı yazıya çevrilemez")
    if sayi == 0:
        return "Sıfır"
    gruplar: list[int] = []
    kalan = sayi
    while kalan:
        kalan, grup = divmod(kalan, 1000)
        gruplar.append(grup)
    if len(gruplar) > len(BINLIKLER):
        raise ValueError("sayı yazıya çevirmek için çok büyük")
    parcalar: list[str] = []
    for indeks in range(len(gruplar) - 1, -1, -1):
        grup = gruplar[indeks]
        if grup == 0:
            continue
        ad = BINLIKLER[indeks]
        if indeks == 1 and grup == 1:
            parcalar.append(ad)
            continue
        metin = _yuzler(grup)
        parcalar.append(f"{metin} {ad}" if ad else metin)
    return " ".join(parcalar)


def para_yazi(tutar: Decimal | int | str) -> str:
    yuvarlanmis = round_amount(tutar)
    isaret = "Eksi " if yuvarlanmis < 0 else ""
    mutlak = abs(yuvarlanmis)
    lira = int(mutlak)
    kurus = int((mutlak - lira) * 100)
    metin = f"{isaret}{tam_sayi_yazi(lira)} {PARA_BIRIMI}"
    if kurus:
        metin = f"{metin} {tam_sayi_yazi(kurus)} {KURUS_BIRIMI}"
    return metin
