from __future__ import annotations


def tckn_gecerli_mi(deger: str) -> bool:
    if len(deger) != 11 or not deger.isdigit() or deger[0] == "0":
        return False
    d = [int(c) for c in deger]
    onuncu = ((d[0] + d[2] + d[4] + d[6] + d[8]) * 7 - (d[1] + d[3] + d[5] + d[7])) % 10
    if onuncu != d[9]:
        return False
    return sum(d[:10]) % 10 == d[10]


def vkn_gecerli_mi(deger: str) -> bool:
    if len(deger) != 10 or not deger.isdigit():
        return False
    d = [int(c) for c in deger]
    toplam = 0
    for i in range(9):
        tmp = (d[i] + 9 - i) % 10
        agirlikli = (tmp * pow(2, 9 - i)) % 9
        if tmp != 0 and agirlikli == 0:
            agirlikli = 9
        toplam += agirlikli
    return (10 - toplam % 10) % 10 == d[9]
