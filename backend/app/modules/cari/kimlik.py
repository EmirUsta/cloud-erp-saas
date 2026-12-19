from __future__ import annotations

from app.domain.kimlik_no import tckn_gecerli_mi, vkn_gecerli_mi


def ad_soyad_ayir(unvan: str) -> tuple[str | None, str | None]:
    parcalar = unvan.split()
    if not parcalar:
        return None, None
    soyad = parcalar[-1]
    ad = " ".join(parcalar[:-1]) or None
    return ad, soyad


def kimlik_hatasi(vergi_no: str | None, ad: str | None, soyad: str | None) -> str | None:
    if not vergi_no:
        return None
    if len(vergi_no) == 10:
        return None if vkn_gecerli_mi(vergi_no) else "Geçersiz VKN (vergi kimlik numarası)"
    if len(vergi_no) == 11:
        if not tckn_gecerli_mi(vergi_no):
            return "Geçersiz TCKN"
        if not (ad or "").strip() or not (soyad or "").strip():
            return "TCKN ile kayıtlı carilerde ad ve soyad zorunludur"
        return None
    return "Vergi no 10 haneli VKN veya 11 haneli TCKN olmalıdır"
