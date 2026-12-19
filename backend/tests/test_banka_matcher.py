from __future__ import annotations

import random
import re
import time
import uuid
from decimal import Decimal

from app.modules.banka.matcher import (
    BOS,
    AMBIGUITY_GAP,
    MIN_GUVEN,
    CariAday,
    Eslestirici,
    FaturaAday,
    Oneri,
    _unvan_skor,
    _unvan_tokens,
    eslestir,
)
from app.modules.banka.normalize import compact, normalize

_ESKI_STOPWORDS = frozenset(
    {
        "as", "a", "s", "ltd", "sti", "san", "tic", "ve", "ticaret", "sanayi", "anonim",
        "sirketi", "limited", "koll", "ith", "ihr", "pazarlama", "ve",
    }
)
_ESKI_TAX_RE = re.compile(r"(?<!\d)(\d{10,11})(?!\d)")


def _eski_unvan_tokens(unvan: str) -> list[str]:
    seen: list[str] = []
    for tok in normalize(unvan).split():
        if len(tok) >= 3 and tok not in _ESKI_STOPWORDS and tok not in seen:
            seen.append(tok)
    return seen


def _eski_unvan_skor(tokens: list[str], desc_tokens: set[str], desc_norm: str, unvan_norm: str) -> Decimal:
    if not tokens:
        return Decimal(0)
    if unvan_norm and f" {unvan_norm} " in f" {desc_norm} ":
        return Decimal(65)
    hit = sum(1 for t in tokens if t in desc_tokens)
    if hit == len(tokens):
        return Decimal(65)
    if hit >= 2 and hit * 2 >= len(tokens):
        return Decimal(45)
    return Decimal(0)


def _eski_eslestir(aciklama, referans, tutar, cariler, faturalar) -> Oneri:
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

    for f in faturalar:
        no = compact(f.no)
        if no and re.search(r"(?<!\d)" + re.escape(no) + r"(?!\d)", desc_compact):
            skorlar[f.cari_id] = max(skorlar.get(f.cari_id, Decimal(0)), Decimal(90))
            fatura_no_cari[f.cari_id] = f

    vergi_nolar = set(_ESKI_TAX_RE.findall(text.replace(" ", "")))
    for c in cariler:
        skor = Decimal(0)
        if c.vergi_no and c.vergi_no in vergi_nolar:
            skor = Decimal(80)
        skor = max(
            skor, _eski_unvan_skor(_eski_unvan_tokens(c.unvan), desc_tokens, desc_norm, normalize(c.unvan))
        )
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
        esler = [f for f in faturalar if f.cari_id == top_id and f.tip == yon and f.genel_toplam == mutlak]
        if esler:
            bonus = Decimal(20)
            if len(esler) == 1:
                fatura_id = esler[0].id

    guven = min(Decimal(100), top_skor + bonus)
    if guven < MIN_GUVEN:
        return BOS
    return Oneri(top_id, fatura_id, guven)


_KELIMELER = [
    "ozkan", "insaat", "yildiz", "gida", "isik", "kunduz", "marmara", "ege", "anadolu",
    "tekstil", "makina", "lojistik", "nakliye", "ticaret", "demir", "celik", "ankara",
    "izmir", "sisli", "guzel", "kahve", "pasta", "ofis", "sigorta", "danismanlik",
    "elektrik", "boya", "cam", "mermer", "su", "ab", "ars", "omer",
]
_EKLER = ["ltd", "sti", "as", "san", "tic", "ve", "sirketi", "a.s.", "ltd. sti.", "ith", "ihr"]
_TR_KELIMELER = ["İNŞAAT", "Ödeme", "Tahsilat", "havale", "EFT", "Kira", "fatura", "nolu", "ŞİRKET", "Gıda"]


def _rastgele_unvan(rnd: random.Random) -> str:
    parcalar = [rnd.choice(_KELIMELER).upper() if rnd.random() < 0.3 else rnd.choice(_KELIMELER)
                for _ in range(rnd.randint(1, 4))]
    if rnd.random() < 0.5:
        parcalar.append(rnd.choice(_EKLER))
    return " ".join(parcalar)


def _rastgele_veri(rnd: random.Random, n_cari: int, n_fatura: int):
    cariler = []
    for _ in range(n_cari):
        vergi = None
        if rnd.random() < 0.5:
            vergi = "".join(rnd.choice("0123456789") for _ in range(rnd.choice([10, 11])))
        cariler.append(CariAday(uuid.uuid4(), _rastgele_unvan(rnd), vergi))
    if cariler and rnd.random() < 0.5:
        cariler.append(CariAday(uuid.uuid4(), cariler[0].unvan, cariler[0].vergi_no))

    faturalar = []
    tutarlar = [Decimal("1200"), Decimal("300"), Decimal("45.5"), Decimal("1200.00"), Decimal("99")]
    for i in range(n_fatura):
        cari = rnd.choice(cariler)
        no = f"{rnd.choice(['SAT', 'ALS', 'FTR'])}2026{i + 1:09d}"
        faturalar.append(
            FaturaAday(
                uuid.uuid4(), no, cari.id, rnd.choice(["satis", "alis"]), rnd.choice(tutarlar)
            )
        )
    return cariler, faturalar


def _rastgele_aciklama(rnd: random.Random, cariler, faturalar) -> tuple[str, str | None]:
    parcalar: list[str] = []
    for _ in range(rnd.randint(0, 5)):
        secim = rnd.random()
        if secim < 0.3:
            parcalar.append(rnd.choice(_KELIMELER + _TR_KELIMELER))
        elif secim < 0.45 and cariler:
            unvan = normalize(rnd.choice(cariler).unvan)
            if rnd.random() < 0.5:
                parcalar.append(unvan.replace(" ", ""))
            else:
                parcalar.append(unvan.upper())
        elif secim < 0.55 and cariler:
            vergi = rnd.choice(cariler).vergi_no
            if vergi:
                parcalar.append(vergi)
            else:
                parcalar.append(str(rnd.randint(10**9, 10**11 - 1)))
        elif secim < 0.7 and faturalar:
            no = rnd.choice(faturalar).no
            kip = rnd.random()
            if kip < 0.4:
                parcalar.append(no)
            elif kip < 0.6:
                parcalar.append(no.lower())
            elif kip < 0.8:
                parcalar.append(no[:-1])
            else:
                parcalar.append(no + str(rnd.randint(0, 9)))
        else:
            parcalar.append(str(rnd.randint(0, 99999)))
    aciklama = " ".join(parcalar)
    referans = None
    if rnd.random() < 0.3:
        referans = rnd.choice(["D1", "REF-2026-55", "99887766554", "SAT 2026 000000002", ""])
    return aciklama, referans or None


def _rastgele_tutar(rnd: random.Random) -> Decimal:
    tutar = rnd.choice([Decimal("1200"), Decimal("300"), Decimal("45.5"), Decimal("99"), Decimal("7")])
    return tutar if rnd.random() < 0.5 else -tutar


def test_eslestirici_ayni_sonuc_eski_algoritma_ile() -> None:
    sayac_eslesen = 0
    for seed in range(12):
        rnd = random.Random(seed)
        cariler, faturalar = _rastgele_veri(rnd, n_cari=30, n_fatura=25)
        eslestirici = Eslestirici(cariler, faturalar)
        for _ in range(300):
            aciklama, referans = _rastgele_aciklama(rnd, cariler, faturalar)
            tutar = _rastgele_tutar(rnd)
            beklenen = _eski_eslestir(aciklama, referans, tutar, cariler, faturalar)
            yeni = eslestirici.eslestir(aciklama, referans, tutar)
            assert yeni == beklenen, (aciklama, referans, tutar)
            assert eslestir(aciklama, referans, tutar, cariler, faturalar) == beklenen
            if beklenen.cari_id is not None:
                sayac_eslesen += 1
    assert sayac_eslesen > 200


def test_eslestirici_bos_ve_belirsiz_durumlar_eski_ile_ayni() -> None:
    c1, c2 = uuid.uuid4(), uuid.uuid4()
    cariler = [
        CariAday(c1, "Özkan İnşaat A.Ş.", "1234567890"),
        CariAday(c2, "Özkan Gıda Ltd. Şti.", None),
    ]
    f1 = FaturaAday(uuid.uuid4(), "SAT2026000000001", c1, "satis", Decimal("1200"))
    faturalar = [f1]
    ornekler = [
        ("", None, Decimal("5")),
        ("   ", "  ", Decimal("5")),
        ("ozkan", None, Decimal("5")),
        ("ozkan insaat", None, Decimal("5")),
        ("1234567890", None, Decimal("-1")),
        ("SAT2026000000001", None, Decimal("1200")),
        ("SAT20260000000012", None, Decimal("1200")),
        ("SAT2026000000001 ozkan gida", None, Decimal("1200")),
        ("ozkaninsaat1234567890", None, Decimal("1200")),
        ("1SAT2026000000001", None, Decimal("1200")),
        ("KADAR ODEME", None, Decimal("5")),
    ]
    for aciklama, referans, tutar in ornekler:
        beklenen = _eski_eslestir(aciklama, referans, tutar, cariler, faturalar)
        assert Eslestirici(cariler, faturalar).eslestir(aciklama, referans, tutar) == beklenen


def test_cari_unvan_kelime_siniri_alt_dizge_eslesmez() -> None:
    ada = uuid.uuid4()
    cariler = [CariAday(ada, "Ada", None)]
    assert eslestir("KADAR ODEME", None, Decimal("5"), cariler, []) == BOS
    assert eslestir("ADAKAR ODEME", None, Decimal("5"), cariler, []) == BOS
    assert eslestir("ODEME ADA", None, Decimal("5"), cariler, []) == Oneri(ada, None, Decimal(65))
    assert eslestir("ADA-ODEME", None, Decimal("5"), cariler, []) == Oneri(ada, None, Decimal(65))


def test_fatura_no_sol_siniri_rakam_ile_eslesmez() -> None:
    c1 = uuid.uuid4()
    cariler = [CariAday(c1, "Acme", None)]
    f1 = FaturaAday(uuid.uuid4(), "SAT2026000000001", c1, "satis", Decimal("1200"))
    faturalar = [f1]
    assert eslestir("1SAT2026000000001", None, Decimal("1200"), cariler, faturalar) == BOS
    assert eslestir("12 SAT2026000000001", None, Decimal("1200"), cariler, faturalar) == BOS
    assert eslestir("ODEME SAT2026000000001", None, Decimal("1200"), cariler, faturalar) == Oneri(
        c1, f1.id, Decimal(100)
    )


def test_eslestirici_yardimcilar_degismedi() -> None:
    assert _unvan_tokens("Özkan İnşaat A.Ş.") == ["ozkan", "insaat"]
    assert _unvan_skor(["ozkan", "insaat"], {"ozkan", "insaat"}, "ozkan insaat", "ozkan insaat") == Decimal(65)
    assert _unvan_skor(["ozkan", "insaat", "gida", "x"], {"ozkan", "insaat"}, "ozkan insaat", "") == Decimal(45)


def test_eslestirici_buyuk_veri_iki_saniye_alti() -> None:
    rnd = random.Random(2026)
    cariler, faturalar = _rastgele_veri(rnd, n_cari=2000, n_fatura=2000)
    satirlar = [
        (*_rastgele_aciklama(rnd, cariler, faturalar), _rastgele_tutar(rnd)) for _ in range(500)
    ]

    baslangic = time.perf_counter()
    eslestirici = Eslestirici(cariler, faturalar)
    sonuclar = [eslestirici.eslestir(aciklama, referans, tutar) for aciklama, referans, tutar in satirlar]
    sure = time.perf_counter() - baslangic

    assert len(sonuclar) == 500
    assert sure < 2.0, f"eşleştirme {sure:.2f} sn sürdü"
