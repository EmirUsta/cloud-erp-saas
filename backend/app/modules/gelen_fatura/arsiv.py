from __future__ import annotations

import io
import os
import zipfile
from dataclasses import dataclass

from app.modules.gelen_fatura.errors import GelenFaturaHata

MAX_DOSYA_BAYT = 5 * 1024 * 1024
MAX_ZIP_UYE = 50
MAX_ZIP_ACILMIS_BAYT = 25 * 1024 * 1024
MAX_ZIP_ORAN = 100
ZIP_ORAN_KONTROL_ESIGI = 100 * 1024
ZIP_SIHIRLI = b"PK\x03\x04"
SIFRELI_BAYRAK = 0x1


@dataclass(frozen=True)
class Ayiklama:
    dosyalar: list[tuple[str, bytes]]
    zip_mi: bool


def ayikla(dosya_adi: str, icerik: bytes) -> Ayiklama:
    if len(icerik) > MAX_DOSYA_BAYT:
        raise GelenFaturaHata(413, "Dosya boyutu en fazla 5 MB olabilir")
    if icerik.startswith(ZIP_SIHIRLI):
        return Ayiklama(dosyalar=_zip_xmlleri(icerik), zip_mi=True)
    return Ayiklama(dosyalar=[(dosya_adi, icerik)], zip_mi=False)


def _zip_xmlleri(icerik: bytes) -> list[tuple[str, bytes]]:
    try:
        zf = zipfile.ZipFile(io.BytesIO(icerik))
    except zipfile.BadZipFile:
        raise GelenFaturaHata(422, "ZIP dosyası bozuk")
    with zf:
        girdiler = [g for g in zf.infolist() if not g.is_dir()]
        if len(girdiler) > MAX_ZIP_UYE:
            raise GelenFaturaHata(422, f"ZIP en fazla {MAX_ZIP_UYE} dosya içerebilir")
        if sum(g.file_size for g in girdiler) > MAX_ZIP_ACILMIS_BAYT:
            raise GelenFaturaHata(422, "ZIP açılmış boyutu sınırı aşıyor")
        xml_girdileri = [g for g in girdiler if g.filename.lower().endswith(".xml")]
        for g in xml_girdileri:
            if g.flag_bits & SIFRELI_BAYRAK:
                raise GelenFaturaHata(422, "Şifreli ZIP dosyaları desteklenmez")
            if g.file_size > MAX_DOSYA_BAYT:
                raise GelenFaturaHata(422, f"{os.path.basename(g.filename)} 5 MB sınırını aşıyor")
            if g.file_size > ZIP_ORAN_KONTROL_ESIGI and g.file_size > MAX_ZIP_ORAN * max(g.compress_size, 1):
                raise GelenFaturaHata(422, "ZIP sıkıştırma oranı şüpheli, dosya reddedildi")
        if not xml_girdileri:
            raise GelenFaturaHata(422, "ZIP içinde XML dosyası bulunamadı")

        sonuc: list[tuple[str, bytes]] = []
        okunan = 0
        for g in xml_girdileri:
            with zf.open(g) as dosya:
                veri = dosya.read(MAX_DOSYA_BAYT + 1)
            okunan += len(veri)
            if len(veri) > MAX_DOSYA_BAYT:
                raise GelenFaturaHata(422, f"{os.path.basename(g.filename)} 5 MB sınırını aşıyor")
            if okunan > MAX_ZIP_ACILMIS_BAYT:
                raise GelenFaturaHata(422, "ZIP açılmış boyutu sınırı aşıyor")
            sonuc.append((os.path.basename(g.filename), veri))
    return sonuc
