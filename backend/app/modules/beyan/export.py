from __future__ import annotations

from app.modules.beyan.schemas import KdvBeyanOzeti, MuhtasarOzeti
from app.modules.rapor.export import build_pdf, build_xlsx

HEADERS = ["Bölüm", "Kalem", "Matrah", "KDV", "Tevkif Edilen KDV", "Beyan / İndirilecek KDV"]


def _rows(o: KdvBeyanOzeti) -> list[list]:
    rows: list[list] = []
    for s in o.satis.oranlar:
        rows.append(["Satış", f"KDV %{s.kdv_orani}", s.matrah, s.kdv, None, None])
    for t in o.satis.tevkifatlar:
        rows.append(
            [
                "Satış - Tevkifat",
                f"{t.tevkifat_kodu or 'KOD EKSİK'} {t.pay}/{t.payda}",
                t.matrah,
                t.hesaplanan_kdv,
                t.tevkif_edilen_kdv,
                t.beyan_edilecek_kdv,
            ]
        )
    for i in o.satis.istisnalar:
        rows.append(
            ["Satış - İstisna", f"{i.istisna_kodu or 'KOD EKSİK'} ({i.satir_adedi} satır)", i.matrah, None, None, None]
        )
    for a in o.alis.oranlar:
        rows.append(["Alış", f"KDV %{a.kdv_orani}", a.matrah, a.kdv, None, None])
    for t in o.alis.tevkifatlar:
        rows.append(
            [
                "Alış - Tevkifat (KDV2)",
                f"{t.tevkifat_kodu or 'KOD EKSİK'} {t.pay}/{t.payda}",
                t.matrah,
                t.kdv,
                t.tevkif_edilen_kdv,
                t.indirilecek_kdv,
            ]
        )
    z = o.ozet
    rows.extend(
        [
            ["Özet", "Hesaplanan KDV", None, None, None, z.hesaplanan_kdv],
            ["Özet", "İndirilecek KDV", None, None, None, z.indirilecek_kdv],
            ["Özet", "Fark (hesaplanan - indirilecek)", None, None, None, z.fark],
            ["Özet", "Önceki dönemden devreden KDV", None, None, None, z.onceki_devreden_kdv],
            ["Özet", "Ödenecek KDV", None, None, None, z.odenecek_kdv],
            ["Özet", "Sonraki döneme devreden KDV", None, None, None, z.sonraki_doneme_devreden_kdv],
            ["Bilgi", "Sorumlu sıfatıyla tevkif edilen KDV (KDV2)", None, None, None, z.sorumlu_tevkif_kdv2_bilgi],
        ]
    )
    for u in o.uyarilar:
        rows.append(["Uyarı", u.mesaj, None, None, None, u.adet])
    return rows


def _preamble(o: KdvBeyanOzeti) -> list[tuple[str, object]]:
    return [
        ("Dönem", f"{o.yil}-{o.ay:02d}"),
        ("Dönem Aralığı", f"{o.donem_baslangic.isoformat()} / {o.donem_bitis.isoformat()}"),
        ("Bilgi", o.bilgi),
    ]


def build_beyan_xlsx(o: KdvBeyanOzeti) -> bytes:
    return build_xlsx("KDV Beyan Hazirlik", HEADERS, _rows(o), _preamble(o))


def build_beyan_pdf(o: KdvBeyanOzeti) -> bytes:
    return build_pdf("KDV Beyanname Hazırlık Raporu", HEADERS, _rows(o), _preamble(o))


MUHTASAR_HEADERS = ["Bölüm", "Kalem", "Matrah", "Kesilen Vergi"]


def _muhtasar_rows(o: MuhtasarOzeti) -> list[list]:
    rows: list[list] = []
    for s in o.ozet:
        rows.append(["Özet", f"{s.etiket} ({s.dayanak}, %{s.oran}) - {s.satir_adedi} satır", s.matrah, s.kesilen_vergi])
    for b in o.belgeler:
        rows.append(
            [
                "Belge",
                f"{b.tarih.isoformat()} {b.fatura_no or ''} | {b.cari_unvan} (VKN/TCKN: {b.vergi_no or 'EKSİK'}) | "
                f"{b.stopaj_turu} %{b.oran}",
                b.matrah,
                b.kesilen_vergi,
            ]
        )
    rows.append(["Toplam", "Toplam stopaj", o.toplam_matrah, o.toplam_kesilen_vergi])
    for u in o.uyarilar:
        rows.append(["Uyarı", u.mesaj, None, u.adet])
    return rows


def _muhtasar_preamble(o: MuhtasarOzeti) -> list[tuple[str, object]]:
    return [
        ("Dönem", f"{o.yil}-{o.ay:02d}"),
        ("Dönem Aralığı", f"{o.donem_baslangic.isoformat()} / {o.donem_bitis.isoformat()}"),
        ("Bilgi", o.bilgi),
    ]


def build_muhtasar_xlsx(o: MuhtasarOzeti) -> bytes:
    return build_xlsx("Muhtasar Hazirlik", MUHTASAR_HEADERS, _muhtasar_rows(o), _muhtasar_preamble(o))


def build_muhtasar_pdf(o: MuhtasarOzeti) -> bytes:
    return build_pdf("Muhtasar Beyanname Hazırlık Raporu", MUHTASAR_HEADERS, _muhtasar_rows(o), _muhtasar_preamble(o))
