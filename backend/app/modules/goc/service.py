from __future__ import annotations

import io
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.cari.kimlik import ad_soyad_ayir, kimlik_hatasi
from app.modules.cari.models import Cari
from app.modules.cari_hareket.models import CariHareket
from app.modules.cari_hareket.service import get_bakiyeler
from app.modules.goc.mapping import (
    BASLIKLAR,
    OTOMATIK,
    ORNEK,
    PROFILLER,
    ZORUNLU,
    alan_secenekleri,
    eslestir,
    normalize,
)
from app.modules.goc.parsing import HamTablo, baslik_bul, parse_decimal, tablo_kur
from app.modules.goc.schemas import (
    DOGRULANAMADI,
    CariBakiyeOut,
    HataOut,
    MukerrerOut,
    MutabakatOut,
    OnizlemeOut,
    ProfilAdayOut,
    ProfilOut,
    Strateji,
    SutunOut,
    UygulaOut,
)
from app.modules.stok import service as stok_service
from app.modules.stok.models import StokHareket, Urun
from app.modules.stok.schemas import barkod_normalize

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_LIMIT = Decimal("999999999999999")
_Q4 = Decimal("0.0001")


class UygulamaHatasi(Exception):
    def __init__(self, mesaj: str, detay: dict[str, Any] | None = None) -> None:
        super().__init__(mesaj)
        self.mesaj = mesaj
        self.detay = detay or {}


@dataclass
class Satir:
    no: int
    veri: dict[str, Any] = field(default_factory=dict)
    hatalar: list[tuple[str, str]] = field(default_factory=list)
    mukerrer: tuple[str, int | None, str] | None = None
    aksiyon: str = "olustur"
    mevcut: Any = None
    birlesti: bool = False
    atla: bool = False


@dataclass
class Hazir:
    tur: str
    satirlar: list[Satir]
    esle: dict[str, str]
    eslesmeyen: list[str]
    sutun_hatalari: list[str]
    uyarilar: list[str]
    cariler: list[Cari] = field(default_factory=list)
    profil: str = "genel"
    profil_otomatik: bool = False
    profil_adaylari: list[ProfilAdayOut] = field(default_factory=list)
    baslik_no: int = 1
    ustte_atlanan: int = 0
    sutunlar: list[SutunOut] = field(default_factory=list)


def sablon_xlsx(tur: str) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = tur[:31]
    ws.append([b for _, b in BASLIKLAR[tur]])
    for c in ws[1]:
        c.font = Font(bold=True)
    ws.append(ORNEK[tur])
    for i, (alan, b) in enumerate(BASLIKLAR[tur], start=1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = max(14, len(b) + 4)
        if alan in ("vergi_no", "telefon", "kod"):
            for r in range(2, 502):
                ws.cell(r, i).number_format = "@"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _metin(satir: Satir, v: dict[str, str | None], alan: str, uzunluk: int, zorunlu: bool = False, ad: str | None = None) -> str | None:
    ham = v.get(alan)
    etiket = ad or alan
    if ham is None:
        if zorunlu:
            satir.hatalar.append((alan, f"{etiket} boş olamaz."))
        return None
    if len(ham) > uzunluk:
        satir.hatalar.append((alan, f"{etiket} en fazla {uzunluk} karakter olabilir (şu an {len(ham)})."))
        return None
    return ham


def _sayi(satir: Satir, v: dict[str, str | None], alan: str, ad: str, negatif: bool = False) -> Decimal | None:
    ham = v.get(alan)
    if ham is None:
        return None
    try:
        d = parse_decimal(ham)
    except ValueError as e:
        satir.hatalar.append((alan, f"{ad} sayı olarak okunamadı ('{ham}'): {e}."))
        return None
    if not negatif and d < 0:
        satir.hatalar.append((alan, f"{ad} negatif olamaz ('{ham}')."))
        return None
    if abs(d) > _LIMIT:
        satir.hatalar.append((alan, f"{ad} çok büyük ('{ham}')."))
        return None
    return d.quantize(_Q4, rounding=ROUND_HALF_UP)


def _vergi_no(satir: Satir, v: dict[str, str | None]) -> str | None:
    ham = v.get("vergi_no")
    if ham is None:
        return None
    t = re.sub(r"[\s.\-]", "", ham)
    if not t.isdigit() or len(t) not in (10, 11):
        satir.hatalar.append(("vergi_no", f"Vergi No 10 haneli VKN veya 11 haneli TCKN olmalıdır ('{ham}')."))
        return None
    return t


def _dogrula_cari(satir: Satir, v: dict[str, str | None]) -> None:
    d = satir.veri
    d["unvan"] = _metin(satir, v, "unvan", 255, True, "Ünvan")
    d["vergi_no"] = _vergi_no(satir, v)
    d["ad"] = _metin(satir, v, "ad", 64, ad="Ad") or None
    d["soyad"] = _metin(satir, v, "soyad", 64, ad="Soyad") or None
    vergi = d["vergi_no"]
    if vergi is not None and len(vergi) == 11 and d["ad"] is None and d["soyad"] is None:
        d["ad"], d["soyad"] = ad_soyad_ayir(d["unvan"] or "")
    if vergi is not None:
        hata = kimlik_hatasi(vergi, d["ad"], d["soyad"])
        if hata is not None:
            satir.hatalar.append(("vergi_no", hata))
    tip = v.get("tip")
    if tip is None:
        d["tip"] = "musteri"
    else:
        n = normalize(tip)
        if n in ("musteri", "alici"):
            d["tip"] = "musteri"
        elif n in ("tedarikci", "satici"):
            d["tip"] = "tedarikci"
        else:
            d["tip"] = None
            satir.hatalar.append(("tip", f"Tip 'musteri' veya 'tedarikci' olmalıdır ('{tip}')."))
    d["telefon"] = _metin(satir, v, "telefon", 32, ad="Telefon")
    email = _metin(satir, v, "email", 255, ad="E-posta")
    if email is not None and not _EMAIL.match(email):
        satir.hatalar.append(("email", f"E-posta adresi geçersiz ('{email}')."))
        email = None
    d["email"] = email
    d["adres"] = v.get("adres")
    d["il"] = _metin(satir, v, "il", 64, ad="İl")
    d["ilce"] = _metin(satir, v, "ilce", 64, ad="İlçe")
    d["vergi_dairesi"] = _metin(satir, v, "vergi_dairesi", 128, ad="Vergi Dairesi")


def _urun_tipi(satir: Satir, v: dict[str, str | None]) -> str | None:
    ham = v.get("tip")
    if ham is None or not ham.strip():
        return None
    tip = normalize(ham)
    if tip in ("stoklu", "stok"):
        return "stoklu"
    if tip == "hizmet":
        return "hizmet"
    satir.hatalar.append(("tip", f"Ürün tipi 'stoklu' veya 'hizmet' olmalıdır ('{ham}')."))
    return None


def _barkod(satir: Satir, v: dict[str, str | None]) -> str | None:
    ham = _metin(satir, v, "barkod", 32, ad="Barkod")
    if ham is None:
        return None
    try:
        return barkod_normalize(ham)
    except ValueError:
        satir.hatalar.append(("barkod", f"Barkod geçersiz ('{ham}')."))
        return None


def _dogrula_stok(satir: Satir, v: dict[str, str | None]) -> None:
    d = satir.veri
    d["kod"] = _metin(satir, v, "kod", 64, True, "Kod")
    d["ad"] = _metin(satir, v, "ad", 255, True, "Ad")
    d["birim"] = _metin(satir, v, "birim", 16, ad="Birim") or "adet"
    d["tip"] = _urun_tipi(satir, v)
    d["barkod"] = _barkod(satir, v)
    kdv_ham = v.get("kdv_orani")
    kdv = 20
    if kdv_ham is not None:
        try:
            k = parse_decimal(kdv_ham.replace("%", ""))
            if k != k.to_integral_value() or int(k) not in (0, 1, 10, 20):
                raise ValueError
            kdv = int(k)
        except ValueError:
            satir.hatalar.append(("kdv_orani", f"KDV oranı 0, 1, 10 veya 20 olmalıdır ('{kdv_ham}')."))
    d["kdv_orani"] = kdv
    d["alis_fiyati"] = _sayi(satir, v, "alis_fiyati", "Alış fiyatı") or Decimal("0")
    d["satis_fiyati"] = _sayi(satir, v, "satis_fiyati", "Satış fiyatı") or Decimal("0")
    d["acilis_miktari"] = _sayi(satir, v, "acilis_miktari", "Açılış miktarı")
    if d["tip"] == "hizmet" and d["acilis_miktari"]:
        satir.hatalar.append(("acilis_miktari", "Hizmet ürününde açılış miktarı girilemez."))


def _dogrula_acilis(satir: Satir, v: dict[str, str | None], by_vergi: dict[str, list[Cari]], by_unvan: dict[str, list[Cari]]) -> None:
    d = satir.veri
    vergi_no = _vergi_no(satir, v)
    unvan = v.get("unvan")
    cari: Cari | None = None
    if vergi_no is None and unvan is None:
        satir.hatalar.append(("vergi_no", "Cari eşleştirmek için Vergi No veya Ünvan gerekli."))
    elif vergi_no is not None:
        adaylar = by_vergi.get(vergi_no, [])
        if not adaylar:
            satir.hatalar.append(("vergi_no", f"Bu Vergi No ile kayıtlı cari bulunamadı ('{vergi_no}'). Önce cari göçünü yapın."))
        else:
            cari = adaylar[0]
    elif unvan is not None:
        adaylar = by_unvan.get(normalize(unvan), [])
        if not adaylar:
            satir.hatalar.append(("unvan", f"Bu ünvanla kayıtlı cari bulunamadı ('{unvan}'). Önce cari göçünü yapın."))
        elif len(adaylar) > 1:
            satir.hatalar.append(("unvan", f"Bu ünvanla birden fazla cari var ('{unvan}'); Vergi No ile eşleştirin."))
        else:
            cari = adaylar[0]
    borc = _sayi(satir, v, "borc", "Borç")
    alacak = _sayi(satir, v, "alacak", "Alacak")
    bakiye = _sayi(satir, v, "bakiye", "Bakiye", negatif=True)
    net: Decimal | None = None
    if borc is not None or alacak is not None:
        net = (borc or Decimal("0")) - (alacak or Decimal("0"))
        if bakiye is not None and bakiye != net and not satir.hatalar:
            satir.hatalar.append(("bakiye", f"Bakiye ({bakiye}) Borç - Alacak ({net}) ile tutmuyor."))
    elif bakiye is not None:
        net = bakiye
    elif not satir.hatalar:
        satir.hatalar.append(("borc", "Borç, Alacak veya Bakiye değeri gerekli."))
    d["cari"] = cari
    d["net"] = net
    d["bakiye"] = bakiye
    d["aciklama"] = v.get("aciklama")


def _anahtar(tur: str, veri: dict[str, Any]) -> str | None:
    if tur == "cari":
        return veri.get("vergi_no")
    if tur == "stok":
        return veri.get("kod")
    cari = veri.get("cari")
    return str(cari.id) if cari is not None else None


def _etiket(tur: str, veri: dict[str, Any], anahtar: str) -> str:
    if tur == "acilis-bakiye" and veri.get("cari") is not None:
        return veri["cari"].unvan
    return anahtar


def _planla(tur: str, satirlar: list[Satir], mevcut: dict[str, Any], strateji: Strateji, kararlar: dict[int, Strateji]) -> None:
    ilk: dict[str, Satir] = {}
    for s in satirlar:
        if s.hatalar:
            continue
        key = _anahtar(tur, s.veri)
        if key is None:
            continue
        etiket = _etiket(tur, s.veri, key)
        st = kararlar.get(s.no, strateji)
        if key in ilk:
            f = ilk[key]
            s.mukerrer = ("dosya", f.no, etiket)
            if st == Strateji.hata:
                s.hatalar.append(("mukerrer", f"Dosyada tekrar eden kayıt ({etiket}); ilk görüldüğü satır {f.no}."))
            elif st == Strateji.atla:
                s.atla = True
            else:
                for k, val in s.veri.items():
                    if val is not None:
                        f.veri[k] = val
                s.birlesti = True
            continue
        if key in mevcut:
            s.mukerrer = ("veritabani", None, etiket)
            if st == Strateji.hata:
                s.hatalar.append(("mukerrer", f"Veritabanında zaten kayıtlı ({etiket})."))
                continue
            if st == Strateji.atla:
                s.atla = True
                ilk[key] = s
                continue
            s.aksiyon = "guncelle"
            s.mevcut = mevcut[key]
        ilk[key] = s


def _elle_esle(
    tur: str, basliklar: list[str], esleme: dict[int, str | None]
) -> tuple[dict[int, str], list[str], list[str]]:
    secenek = alan_secenekleri(tur)
    esle_idx: dict[int, str] = {}
    hatalar: list[str] = []
    for i, alan in sorted(esleme.items()):
        if alan is None:
            continue
        if not 0 <= i < len(basliklar):
            hatalar.append(f"Geçersiz sütun numarası: {i}.")
        elif alan not in secenek:
            hatalar.append(f"Bilinmeyen alan: '{alan}'.")
        elif alan in esle_idx.values():
            hatalar.append(f"'{secenek[alan]}' birden fazla sütuna eşlenemez.")
        else:
            esle_idx[i] = alan
    eslesmeyen = [b for i, b in enumerate(basliklar) if b.strip() and i not in esle_idx]
    return esle_idx, eslesmeyen, hatalar


def profil_sec(tur: str, ham: HamTablo, profil: str) -> tuple[str, int, list[ProfilAdayOut]]:
    kume = list(PROFILLER) if profil == OTOMATIK else [profil]
    sonuc: list[tuple[str, int, int]] = []
    for pid in kume:
        idx, puan = baslik_bul(ham, lambda cells, pid=pid: len(eslestir(tur, cells, pid)[0]))
        sonuc.append((pid, idx, puan))
    pid, idx, puan = max(sonuc, key=lambda x: x[2])
    if puan == 0:
        idx = 0
    adaylar = [ProfilAdayOut(id=p, ad=PROFILLER[p].ad, puan=pu) for p, _, pu in sonuc]
    return pid, idx, adaylar


async def _barkod_cakisma_kontrol(session: AsyncSession, tenant_id: uuid.UUID, satirlar: list[Satir]) -> None:
    barkodlar = {s.veri["barkod"] for s in satirlar if s.veri.get("barkod")}
    sahipler: dict[str, str] = {}
    if barkodlar:
        rows = await session.execute(
            select(Urun.barkod, Urun.kod).where(Urun.tenant_id == tenant_id, Urun.barkod.in_(barkodlar))
        )
        sahipler = {barkod: kod for barkod, kod in rows}
    dosyada: dict[str, str | None] = {}
    for s in satirlar:
        barkod = s.veri.get("barkod")
        if not barkod or s.hatalar:
            continue
        kod = s.veri.get("kod")
        if barkod in sahipler and sahipler[barkod] != kod:
            s.hatalar.append(("barkod", "Barkod başka bir üründe kayıtlı."))
        elif barkod in dosyada and dosyada[barkod] != kod:
            s.hatalar.append(("barkod", "Barkod dosyada başka bir ürün için tekrar ediyor."))
        else:
            dosyada.setdefault(barkod, kod)


async def hazirla(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    tur: str,
    ham: HamTablo,
    strateji: Strateji,
    profil: str = OTOMATIK,
    esleme: dict[int, str | None] | None = None,
    kararlar: dict[int, Strateji] | None = None,
) -> Hazir:
    pid, baslik_idx, adaylar = profil_sec(tur, ham, profil)
    tablo = tablo_kur(ham, baslik_idx)
    onerilen_idx, eslesmeyen_oto = eslestir(tur, tablo.basliklar, pid)
    if esleme is None:
        esle_idx, eslesmeyen, sutun_hatalari = onerilen_idx, eslesmeyen_oto, []
    else:
        esle_idx, eslesmeyen, sutun_hatalari = _elle_esle(tur, tablo.basliklar, esleme)
    alanlar = set(esle_idx.values())
    for z in ZORUNLU[tur]:
        if z not in alanlar:
            baslik = dict(BASLIKLAR[tur])[z]
            sutun_hatalari.append(f"Zorunlu sütun bulunamadı: '{baslik}'.")
    if tur == "acilis-bakiye":
        if not ({"vergi_no", "unvan"} & alanlar):
            sutun_hatalari.append("Cari eşleştirmek için 'Vergi No' veya 'Ünvan' sütunu gerekli.")
        if not ({"borc", "alacak", "bakiye"} & alanlar):
            sutun_hatalari.append("'Borç', 'Alacak' veya 'Bakiye' sütunlarından en az biri gerekli.")
    uyarilar: list[str] = []
    if tablo.ustte_atlanan:
        uyarilar.append(f"Başlık satırı {tablo.baslik_no} bulundu; üstteki {tablo.ustte_atlanan} satır yok sayıldı.")
    if eslesmeyen:
        uyarilar.append("Eşleşmeyen sütunlar yok sayıldı: " + ", ".join(eslesmeyen))

    by_vergi: dict[str, list[Cari]] = {}
    by_unvan: dict[str, list[Cari]] = {}
    cariler: list[Cari] = []
    if tur == "acilis-bakiye":
        cariler = list((await session.scalars(select(Cari).where(Cari.tenant_id == tenant_id))).all())
        for c in cariler:
            if c.vergi_no:
                by_vergi.setdefault(c.vergi_no, []).append(c)
            by_unvan.setdefault(normalize(c.unvan), []).append(c)

    satirlar: list[Satir] = []
    for no, hucreler in tablo.satirlar:
        ilk_dolu = next((c for c in hucreler if c is not None), None)
        if ilk_dolu is not None and ilk_dolu.startswith("ÖRNEK"):
            if not any("örnek satır" in u for u in uyarilar):
                uyarilar.append(f"Satır {no}: 'ÖRNEK' ile başlayan örnek satır yok sayıldı.")
            continue
        v = {alan: (hucreler[i] if i < len(hucreler) else None) for i, alan in esle_idx.items()}
        s = Satir(no=no)
        if tur == "cari":
            _dogrula_cari(s, v)
        elif tur == "stok":
            _dogrula_stok(s, v)
        else:
            _dogrula_acilis(s, v, by_vergi, by_unvan)
        satirlar.append(s)

    mevcut: dict[str, Any] = {}
    if tur == "cari":
        keys = {s.veri["vergi_no"] for s in satirlar if s.veri.get("vergi_no")}
        if keys:
            rows = await session.scalars(select(Cari).where(Cari.tenant_id == tenant_id, Cari.vergi_no.in_(keys)))
            mevcut = {c.vergi_no: c for c in rows}
    elif tur == "stok":
        keys = {s.veri["kod"] for s in satirlar if s.veri.get("kod")}
        if keys:
            rows = await session.scalars(select(Urun).where(Urun.tenant_id == tenant_id, Urun.kod.in_(keys)))
            mevcut = {u.kod: u for u in rows}
        await _barkod_cakisma_kontrol(session, tenant_id, satirlar)
    else:
        ids = await session.scalars(
            select(CariHareket.cari_id).where(CariHareket.tenant_id == tenant_id, CariHareket.kaynak_tip == "acilis").distinct()
        )
        mevcut = {str(i): i for i in ids}
    _planla(tur, satirlar, mevcut, strateji, kararlar or {})
    sutunlar = [
        SutunOut(indeks=i, baslik=b, alan=esle_idx.get(i), onerilen=onerilen_idx.get(i))
        for i, b in enumerate(tablo.basliklar)
        if b.strip()
    ]
    return Hazir(
        tur=tur,
        satirlar=satirlar,
        esle={tablo.basliklar[i]: a for i, a in esle_idx.items()},
        eslesmeyen=eslesmeyen,
        sutun_hatalari=sutun_hatalari,
        uyarilar=uyarilar,
        cariler=cariler,
        profil=pid,
        profil_otomatik=profil == OTOMATIK,
        profil_adaylari=adaylar,
        baslik_no=tablo.baslik_no,
        ustte_atlanan=tablo.ustte_atlanan,
        sutunlar=sutunlar,
    )


def _hatalar(h: Hazir) -> list[HataOut]:
    return [HataOut(satir=s.no, alan=a, mesaj=m) for s in h.satirlar for a, m in s.hatalar]


def _profil_uyari(profil: str) -> str:
    p = PROFILLER[profil]
    if not p.program:
        return DOGRULANAMADI
    if p.ornek_dogrulandi:
        return ""
    return (
        f"Doğrulanamadı: '{p.ad}' profili gerçek {p.ad} dışa aktarım örnekleriyle doğrulanmadı; "
        "başlıklar ek eşanlamlılarla eşlendi. Sütun eşlemesini kontrol edin."
    )


def onizleme(h: Hazir) -> OnizlemeOut:
    hatali = sum(1 for s in h.satirlar if s.hatalar)
    muk = [MukerrerOut(satir=s.no, anahtar=s.mukerrer[2], kaynak=s.mukerrer[0], ilk_satir=s.mukerrer[1]) for s in h.satirlar if s.mukerrer]
    gecerli = 0 if h.sutun_hatalari else len(h.satirlar) - hatali
    dosya_net = toplam_borc = toplam_alacak = bakiye_toplami = None
    if h.tur == "acilis-bakiye":
        yazilacak = [s for s in h.satirlar if not s.hatalar and not s.atla and not s.birlesti]
        netler = [s.veri["net"] for s in yazilacak]
        dosya_net = sum(netler, Decimal("0"))
        toplam_borc = sum((n for n in netler if n > 0), Decimal("0"))
        toplam_alacak = -sum((n for n in netler if n < 0), Decimal("0"))
        if any(s.veri.get("bakiye") is not None for s in yazilacak):
            bakiye_toplami = sum(
                (s.veri["bakiye"] if s.veri.get("bakiye") is not None else s.veri["net"] for s in yazilacak),
                Decimal("0"),
            )
    return OnizlemeOut(
        tur=h.tur,
        toplam_satir=len(h.satirlar),
        gecerli_sayisi=gecerli,
        hatali_sayisi=hatali if not h.sutun_hatalari else len(h.satirlar),
        mukerrer_sayisi=len(muk),
        hatalar=_hatalar(h),
        mukerrerler=muk,
        sutun_hatalari=h.sutun_hatalari,
        eslesen_sutunlar=h.esle,
        eslesmeyen_sutunlar=h.eslesmeyen,
        uyarilar=h.uyarilar,
        dogrulanamadi=_profil_uyari(h.profil),
        profil=h.profil,
        profil_otomatik=h.profil_otomatik,
        profil_adaylari=h.profil_adaylari,
        baslik_satiri=h.baslik_no,
        ustte_atlanan=h.ustte_atlanan,
        sutunlar=h.sutunlar,
        alan_secenekleri=alan_secenekleri(h.tur),
        toplam_borc=toplam_borc,
        toplam_alacak=toplam_alacak,
        dosya_net=dosya_net,
        bakiye_toplami=bakiye_toplami,
    )


async def uygula(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    h: Hazir,
    atla_hatalilari: bool,
    tarih: datetime | None,
    beklenen_bakiye: Decimal | None,
) -> UygulaOut:
    if h.sutun_hatalari:
        raise UygulamaHatasi("Dosya sütunları geçersiz; hiçbir kayıt yazılmadı.", {"sutun_hatalari": h.sutun_hatalari})
    hatalar = _hatalar(h)
    if hatalar and not atla_hatalilari:
        raise UygulamaHatasi(
            f"{len({e.satir for e in hatalar})} satırda hata var; hiçbir kayıt yazılmadı. "
            "Yalnızca geçerli satırları almak için atla_hatalilari=true verin.",
            {"hatalar": [e.model_dump() for e in hatalar]},
        )
    gecerli = [s for s in h.satirlar if not s.hatalar]
    atlanan_hatali = len(h.satirlar) - len(gecerli)
    atlanan_muk = sum(1 for s in gecerli if s.atla)
    yazilacak = [s for s in gecerli if not s.atla and not s.birlesti]
    birlesen = sum(1 for s in gecerli if s.birlesti)
    olusturulan = guncellenen = 0
    uyarilar = list(h.uyarilar)
    cikti = UygulaOut(
        tur=h.tur, toplam_satir=len(h.satirlar), olusturulan=0, guncellenen=0,
        atlanan_mukerrer=atlanan_muk, atlanan_hatali=atlanan_hatali, hatalar=hatalar, uyarilar=uyarilar,
    )

    if h.tur == "cari":
        for s in yazilacak:
            if s.aksiyon == "guncelle":
                for k, val in s.veri.items():
                    if val is not None:
                        setattr(s.mevcut, k, val)
                guncellenen += 1
            else:
                session.add(Cari(tenant_id=tenant_id, **s.veri))
                olusturulan += 1
    elif h.tur == "stok":
        for s in yazilacak:
            acilis = s.veri.get("acilis_miktari")
            alanlar = {k: v for k, v in s.veri.items() if k != "acilis_miktari"}
            if s.aksiyon == "guncelle":
                for k in ("tip", "barkod"):
                    if alanlar.get(k) is None:
                        alanlar.pop(k, None)
                if "tip" in alanlar and alanlar["tip"] != s.mevcut.tip and await stok_service.tipi_kilitli_mi(session, s.mevcut.id):
                    alanlar.pop("tip")
                    uyarilar.append(f"Satır {s.no}: ürünün stok veya fatura hareketi var; tip değiştirilmedi.")
                for k, val in alanlar.items():
                    setattr(s.mevcut, k, val)
                guncellenen += 1
                if acilis:
                    uyarilar.append(f"Satır {s.no}: mevcut ürün güncellendi, açılış miktarı yazılmadı.")
            else:
                alanlar["tip"] = alanlar.get("tip") or "stoklu"
                urun = Urun(tenant_id=tenant_id, **alanlar)
                session.add(urun)
                olusturulan += 1
                if acilis and acilis > 0:
                    await session.flush()
                    varsayilan = await stok_service.varsayilan_depo(session, tenant_id)
                    session.add(
                        StokHareket(
                            tenant_id=tenant_id, urun_id=urun.id, depo_id=varsayilan.id, miktar=acilis,
                            tip="giris", kaynak_tip="acilis", aciklama="Açılış stoğu (göç)",
                        )
                    )
        await session.flush()
    else:
        return await _uygula_acilis(session, tenant_id, h, yazilacak, cikti, tarih, beklenen_bakiye, birlesen)

    await session.flush()
    cikti.olusturulan = olusturulan
    cikti.guncellenen = guncellenen + birlesen
    return cikti


async def _uygula_acilis(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    h: Hazir,
    yazilacak: list[Satir],
    cikti: UygulaOut,
    tarih: datetime | None,
    beklenen_bakiye: Decimal | None,
    birlesen: int,
) -> UygulaOut:
    planlanan = [s for s in yazilacak]
    cari_idleri = list({s.veri["cari"].id: None for s in planlanan})
    onceki: dict[uuid.UUID, Decimal] = await get_bakiyeler(session, cari_idleri)
    for s in planlanan:
        cari = s.veri["cari"]
        if s.aksiyon == "guncelle":
            await session.execute(
                delete(CariHareket).where(
                    CariHareket.tenant_id == tenant_id, CariHareket.cari_id == cari.id, CariHareket.kaynak_tip == "acilis"
                )
            )
    onceki_sonra: dict[uuid.UUID, Decimal] = await get_bakiyeler(session, cari_idleri)
    beklenen_satir = Decimal("0")
    toplam_borc = Decimal("0")
    toplam_alacak = Decimal("0")
    niyet: dict[uuid.UUID, Decimal] = {}
    for s in planlanan:
        net: Decimal = s.veri["net"]
        cari = s.veri["cari"]
        niyet[cari.id] = net
        if s.veri.get("bakiye") is not None:
            beklenen_satir += s.veri["bakiye"]
        else:
            beklenen_satir += net
        if net == 0:
            continue
        tip = "borc" if net > 0 else "alacak"
        h_obj = CariHareket(
            tenant_id=tenant_id, cari_id=cari.id, tip=tip, tutar=abs(net), kaynak_tip="acilis",
            aciklama=s.veri.get("aciklama") or "Açılış bakiyesi (göç)",
        )
        if tarih is not None:
            h_obj.tarih = tarih
        session.add(h_obj)
        if net > 0:
            toplam_borc += net
        else:
            toplam_alacak += -net
    await session.flush()

    yazilan_net = Decimal("0")
    cariler: list[CariBakiyeOut] = []
    yeni_bakiyeler = await get_bakiyeler(session, cari_idleri)
    for s in planlanan:
        cari = s.veri["cari"]
        yeni = yeni_bakiyeler[cari.id]
        fark = yeni - onceki_sonra[cari.id]
        if fark != niyet[cari.id]:
            raise UygulamaHatasi(
                f"Mutabakat hatası: {cari.unvan} için yazılan bakiye farkı {fark}, beklenen {niyet[cari.id]}. İşlem geri alındı.",
            )
        yazilan_net += fark
        cariler.append(
            CariBakiyeOut(
                cari_id=cari.id, unvan=cari.unvan, vergi_no=cari.vergi_no,
                onceki_bakiye=onceki[cari.id], yazilan_net=fark, sonuc_bakiye=yeni,
            )
        )
    if yazilan_net != toplam_borc - toplam_alacak:
        raise UygulamaHatasi("Mutabakat hatası: borç/alacak toplamı tutmuyor. İşlem geri alındı.")
    kaynak = "dosya"
    beklenen: Decimal | None = None
    if any(s.veri.get("bakiye") is not None for s in planlanan):
        beklenen = beklenen_satir
    if beklenen_bakiye is not None:
        beklenen = beklenen_bakiye
        kaynak = "parametre"
    uyusuyor = beklenen is None or beklenen == yazilan_net
    mut = MutabakatOut(beklenen_bakiye=beklenen, yazilan_net=yazilan_net, uyusuyor=uyusuyor, kaynak=kaynak if beklenen is not None else "yok")
    if not uyusuyor:
        raise UygulamaHatasi(
            f"Mutabakat uyuşmuyor: beklenen toplam {beklenen}, yazılan {yazilan_net}. İşlem geri alındı.",
            {"mutabakat": mut.model_dump(mode="json")},
        )
    cikti.olusturulan = sum(1 for s in planlanan if s.aksiyon == "olustur")
    cikti.guncellenen = sum(1 for s in planlanan if s.aksiyon == "guncelle") + birlesen
    cikti.toplam_borc = toplam_borc
    cikti.toplam_alacak = toplam_alacak
    cikti.cariler = cariler
    cikti.mutabakat = mut
    return cikti


def profil_listesi() -> list[ProfilOut]:
    return [
        ProfilOut(id=p.id, ad=p.ad, aciklama=p.aciklama, program=p.program, ornek_dogrulandi=p.ornek_dogrulandi)
        for p in PROFILLER.values()
    ]
